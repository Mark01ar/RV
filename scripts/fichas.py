import json
import math
import os
import sys
import time
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualizar as A

sys.path.insert(0, str(Path(__file__).resolve().parent))
import actualizar as A

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OUT = DATA / "fichas"
UA = {"User-Agent": "MR RV research marcosracimo@gmail.com"}
ETF_SECTOR = {"Technology": "XLK", "Communication Services": "XLC", "Consumer Cyclical": "XLY", "Consumer Defensive": "XLP",
              "Financial Services": "XLF", "Healthcare": "XLV", "Industrials": "XLI", "Energy": "XLE", "Basic Materials": "XLB",
              "Real Estate": "XLRE", "Utilities": "XLU"}
SECTOR_ES = {"Technology": "Tecnología", "Communication Services": "Comunicaciones", "Consumer Cyclical": "Consumo discrecional",
             "Consumer Defensive": "Consumo básico", "Financial Services": "Financiero", "Healthcare": "Salud", "Industrials": "Industria",
             "Energy": "Energía", "Basic Materials": "Materiales", "Real Estate": "Inmobiliario", "Utilities": "Servicios públicos"}
CRIPTO = {"MSTR", "HUT", "IREN", "RIOT", "COIN"}
RECIEN_DIAS = 365


def num(x):
    try:
        v = float(x)
        return v if math.isfinite(v) else None
    except Exception:
        return None


def lin(x, pts):
    if x is None:
        return None
    xs, ys = zip(*pts)
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    for (a, fa), (b, fb) in zip(pts, pts[1:]):
        if a <= x <= b:
            return fa + (fb - fa) * (x - a) / (b - a)


def media(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 1) if v else None


def liquidez(m):
    if m is None:
        return "Sin dato"
    return "Alta" if m >= 1e6 else "Media" if m >= 2e5 else "Baja" if m >= 3e4 else "Muy baja"


def riesgo(f):
    pb = f.get("precio_bloque") or {}
    return {"vol": pb.get("vol1y"), "caida": pb.get("caida_max_5y"), "beta": pb.get("beta")}


def fila(df, *nombres):
    if df is None or getattr(df, "empty", True):
        return None
    for n in nombres:
        if n in df.index:
            return df.loc[n]
    return None


def fx_anual(cur):
    if not cur or cur == "USD":
        return lambda y: 1.0
    try:
        s = yf.download(f"{cur}=X", start="2010-01-01", progress=False, auto_adjust=True)["Close"].squeeze().dropna()
        s.index = pd.to_datetime(s.index).tz_localize(None)
        prom = s.groupby(s.index.year).mean()
        ult = float(s.iloc[-1])
        return lambda y: float(prom.get(y, ult))
    except Exception:
        return lambda y: None


SEC_C = {"rev": ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax"],
         "gp": ["GrossProfit"], "op": ["OperatingIncomeLoss"], "ni": ["NetIncomeLoss", "ProfitLoss"],
         "cfo": ["NetCashProvidedByUsedInOperatingActivities"], "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
         "da": ["DepreciationDepletionAndAmortization", "DepreciationAndAmortization", "DepreciationAmortizationAndAccretionNet"],
         "int": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
         "ta": ["Assets"], "ca": ["AssetsCurrent"], "cl": ["LiabilitiesCurrent"], "eq": ["StockholdersEquity", "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
         "cashsti": ["CashCashEquivalentsAndShortTermInvestments"],
         "cash": ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
         "sti": ["ShortTermInvestments", "MarketableSecuritiesCurrent", "AvailableForSaleSecuritiesDebtSecuritiesCurrent"],
         "ltd": ["LongTermDebtNoncurrent", "LongTermDebt"], "std": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings"],
         "rep": ["PaymentsForRepurchaseOfCommonStock"], "div": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"],
         "emis": ["ProceedsFromIssuanceOfCommonStock"], "sbc": ["ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"],
         "cogs": ["CostOfGoodsAndServicesSold", "CostOfRevenue", "CostOfGoodsSold"], "rd": ["ResearchAndDevelopmentExpense", "ResearchAndDevelopmentExpenseExcludingAcquiredInProcessCost"],
         "pti": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"]}
INST = {"ta", "ca", "cl", "eq", "cash", "cashsti", "sti", "ltd", "std"}
SEC_TRIM = {}


def sec_trim(g):
    series = {}
    for k in ("rev", "op", "ni"):
        filas = []
        for pri, n in enumerate(SEC_C[k]):
            for e in g.get(n, {}).get("units", {}).get("USD", []):
                if "start" not in e or e.get("form") not in ("10-Q", "10-Q/A", "10-K", "10-K/A"):
                    continue
                ini, fin = pd.Timestamp(e["start"]), pd.Timestamp(e["end"])
                filas.append((ini, fin, (fin - ini).days, pri, pd.Timestamp(e["filed"]), float(e["val"])))
        if not filas:
            continue
        d = pd.DataFrame(filas, columns=["ini", "fin", "dias", "pri", "filed", "val"]).sort_values(["pri", "filed"], ascending=[True, False])
        d = d.groupby(["ini", "fin"], as_index=False).first()
        q = d[(d["dias"] >= 80) & (d["dias"] <= 100)].sort_values("pri").drop_duplicates("fin").set_index("fin")["val"].to_dict()
        a = d[(d["dias"] >= 330) & (d["dias"] <= 400)].sort_values("pri").drop_duplicates("fin").set_index("fin")["val"]
        for fin, v in a.items():
            if fin in q:
                continue
            prev = [x for x in q if fin - pd.Timedelta(days=330) < x < fin - pd.Timedelta(days=20)]
            if len(prev) == 3:
                q[fin] = v - sum(q[x] for x in prev)
        series[k] = q
    if "rev" not in series:
        return []
    out = []
    for fin in sorted(series["rev"])[-16:]:
        rev = series["rev"][fin]
        op = series.get("op", {}).get(fin)
        ni = series.get("ni", {}).get(fin)
        out.append({"trimestre": fin.strftime("%Y-%m"), "ventas": rev, "ebit": op, "neto": ni,
                    "m_ebit": op / rev if rev and op is not None else None})
    return out


def unir_trim(sec, yh):
    yh = [x for x in yh if x.get("ventas")]
    if len(sec) <= len(yh):
        return yh
    ys = [pd.Timestamp(x["trimestre"]) for x in yh]
    base = [x for x in sec if all(abs((pd.Timestamp(x["trimestre"]) - y).days) > 40 for y in ys)]
    return sorted(base + yh, key=lambda x: x["trimestre"])[-12:]


def sec_anual(ticker, cik):
    c = cik.get(ticker.upper().replace("-", "."), cik.get(ticker.upper()))
    if not c:
        return None
    try:
        f = requests.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{c:010d}.json", headers=UA, timeout=60).json()
    except Exception:
        return None
    g = f.get("facts", {}).get("us-gaap", {})
    try:
        SEC_TRIM[ticker] = sec_trim(g)
    except Exception:
        SEC_TRIM[ticker] = []
    out = {}
    for k, nombres in SEC_C.items():
        rows = []
        for pri, n in enumerate(nombres):
            for u, lst in g.get(n, {}).get("units", {}).items():
                if u != "USD":
                    continue
                for e in lst:
                    if e.get("form") not in ("10-K", "10-K/A") or e.get("fp") != "FY":
                        continue
                    end = pd.Timestamp(e["end"])
                    if k not in INST:
                        if "start" not in e:
                            continue
                        d = (end - pd.Timestamp(e["start"])).days
                        if d < 330 or d > 400:
                            continue
                    rows.append((end, pd.Timestamp(e["filed"]), float(e["val"]), pri))
        if rows:
            r = pd.DataFrame(rows, columns=["end", "filed", "val", "pri"]).sort_values(["end", "pri", "filed"], ascending=[True, True, False])
            r = r.groupby("end").max() if k == "rd" else r.groupby("end").first()
            out[k] = r["val"]
    if "rev" not in out or "ni" not in out:
        return None
    sh = []
    for u, lst in f.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {}).get("units", {}).items():
        sh += [(pd.Timestamp(e["end"]), e.get("accn"), e.get("filed"), float(e["val"])) for e in lst]
    prom = {}
    for n in ("WeightedAverageNumberOfDilutedSharesOutstanding", "WeightedAverageNumberOfSharesOutstandingBasic"):
        for u, lst in g.get(n, {}).get("units", {}).items():
            if u != "shares":
                continue
            for e in lst:
                if e.get("form") not in ("10-K", "10-K/A") or e.get("fp") != "FY" or "start" not in e:
                    continue
                d = (pd.Timestamp(e["end"]) - pd.Timestamp(e["start"])).days
                if 330 <= d <= 400:
                    prom.setdefault(pd.Timestamp(e["end"]), float(e["val"]))
    df = pd.DataFrame(out)
    df = df[df.index >= df.index.max() - pd.Timedelta(days=365 * 10 + 30)]
    s = pd.Series(dtype=float, index=pd.DatetimeIndex([]))
    if sh:
        s = pd.DataFrame(sh, columns=["end", "accn", "filed", "v"]).groupby(["end", "accn", "filed"], dropna=False)["v"].sum().reset_index()
        s = s.sort_values(["end", "filed"]).groupby("end")["v"].last().sort_index()
    def acciones(e):
        v = s[(s.index >= e - pd.Timedelta(days=30)) & (s.index <= e + pd.Timedelta(days=120))]
        if len(v):
            return float(v.iloc[-1])
        p = [x for d, x in prom.items() if abs((d - e).days) <= 20]
        return p[0] if p else np.nan
    df["sh"] = [acciones(e) for e in df.index]
    if ticker.upper() == "BRK-B":
        df["sh"] = df["sh"] * 1500
    df["fuente"] = "SEC"
    return df


def moneda_real(k, info, conv):
    try:
        inc = k.income_stmt
        raw = num(fila(inc, "Total Revenue", "Operating Revenue").dropna().iloc[0])
        ttm = num(info.get("totalRevenue"))
        f = conv(dt.date.today().year)
        if raw and ttm and f and f != 1:
            if 0.4 < raw / ttm < 2.5:
                return conv
            if 0.4 < raw * f / ttm < 2.5:
                return lambda y: 1.0
    except Exception:
        pass
    return conv


def yahoo_anual(k, conv):
    inc, bal, cf = k.income_stmt, k.balance_sheet, k.cashflow
    if inc is None or inc.empty:
        return None
    rows = {}
    for fy in inc.columns:
        g = lambda df, *n: (lambda s: num(s[fy]) if s is not None and fy in s.index else None)(fila(df, *n))
        rows[pd.Timestamp(fy)] = {"rev": g(inc, "Total Revenue", "Operating Revenue"), "gp": g(inc, "Gross Profit"), "op": g(inc, "Operating Income", "EBIT"),
                                  "ni": g(inc, "Net Income", "Net Income Common Stockholders"), "da": g(cf, "Depreciation And Amortization", "Depreciation Amortization Depletion"),
                                  "int": g(inc, "Interest Expense"), "cfo": g(cf, "Operating Cash Flow"),
                                  "capex": (lambda v: -v if v is not None else None)(g(cf, "Capital Expenditure")),
                                  "ta": g(bal, "Total Assets"), "ca": g(bal, "Current Assets"), "cl": g(bal, "Current Liabilities"),
                                  "eq": g(bal, "Stockholders Equity", "Common Stock Equity"), "cashsti": g(bal, "Cash Cash Equivalents And Short Term Investments"), "cash": g(bal, "Cash And Cash Equivalents"),
                                  "ltd": g(bal, "Long Term Debt"), "std": g(bal, "Current Debt"), "sh": g(bal, "Ordinary Shares Number", "Share Issued"),
                                  "rep": (lambda v: abs(v) if v is not None else None)(g(cf, "Repurchase Of Capital Stock", "Common Stock Payments")),
                                  "div": (lambda v: abs(v) if v is not None else None)(g(cf, "Cash Dividends Paid", "Common Stock Dividend Paid")),
                                  "emis": g(cf, "Common Stock Issuance", "Issuance Of Capital Stock"), "sbc": g(cf, "Stock Based Compensation"),
                                  "cogs": g(inc, "Cost Of Revenue"), "rd": g(inc, "Research And Development"), "pti": g(inc, "Pretax Income")}
    df = pd.DataFrame(rows).T.sort_index().astype(float)
    df = df[df["rev"].notna() | df["ni"].notna()]
    for y in df.index:
        f = conv(y.year)
        if f is None:
            return None
        cols = [c for c in df.columns if c != "sh"]
        df.loc[y, cols] = df.loc[y, cols] / f
    df["fuente"] = "Yahoo"
    return df


def anual_tabla(df):
    t = []
    for e, r in df.iterrows():
        g = lambda k: num(r.get(k))
        rev, op, ni, cfo, capex = g("rev"), g("op"), g("ni"), g("cfo"), g("capex")
        if not rev and ni is None:
            continue
        gp = g("gp") if g("gp") is not None else (rev - g("cogs") if rev and g("cogs") is not None else None)
        if op is None and g("pti") is not None:
            op = g("pti") + abs(g("int") or 0)
        anio = e.year - 1 if e.month == 1 and e.day <= 20 else e.year
        deuda = (g("ltd") or 0) + (g("std") or 0) if (g("ltd") is not None or g("std") is not None) else None
        ebitda = op + (g("da") or 0) if op is not None else None
        fcf = cfo - capex if cfo is not None and capex is not None else None
        caja = g("cashsti") if g("cashsti") is not None else ((g("cash") or 0) + (g("sti") or 0) if g("cash") is not None else None)
        t.append({"anio": int(anio), "cierre": e.strftime("%Y-%m"), "ventas": rev, "bruto": gp, "ebit": op, "ebitda": ebitda, "neto": ni,
                  "fco": cfo, "capex": capex, "fcf": fcf, "deuda": deuda, "caja": caja, "patrimonio": g("eq"), "activo": g("ta"),
                  "intereses": abs(g("int")) if g("int") is not None else None, "acciones": g("sh"), "act_corr": g("ca"), "pas_corr": g("cl"),
                  "recompras": g("rep"), "dividendos": g("div"), "emisiones": g("emis"), "sbc": g("sbc"), "id": g("rd"),
                  "fcf_sbc": fcf - g("sbc") if fcf is not None and g("sbc") is not None else None,
                  "m_bruto": gp / rev if rev and gp is not None else None, "m_id": g("rd") / rev if rev and g("rd") is not None else None, "m_ebit": op / rev if rev and op is not None else None,
                  "m_neto": ni / rev if rev and ni is not None else None, "m_fcf": fcf / rev if rev and fcf is not None else None, "fuente": r.get("fuente")})
    return t


def trimestral(k, conv):
    q = k.quarterly_income_stmt
    if q is None or q.empty:
        return []
    try:
        qc = k.quarterly_cashflow
    except Exception:
        qc = None
    out = []
    for c in sorted(q.columns)[-8:]:
        g = lambda *n: (lambda s: num(s[c]) if s is not None and c in s.index else None)(fila(q, *n))
        h = lambda *n: (lambda s: num(s[c]) if s is not None and c in s.index else None)(fila(qc, *n)) if qc is not None and not qc.empty else None
        f = conv(pd.Timestamp(c).year) or 1
        rev, op, ni = g("Total Revenue", "Operating Revenue"), g("Operating Income", "EBIT"), g("Net Income", "Net Income Common Stockholders")
        cfo, capex = h("Operating Cash Flow"), h("Capital Expenditure")
        fcf = (cfo + capex if capex <= 0 else cfo - capex) / f if cfo is not None and capex is not None else None
        out.append({"trimestre": pd.Timestamp(c).strftime("%Y-%m"), "ventas": rev / f if rev is not None else None,
                    "ebit": op / f if op is not None else None, "neto": ni / f if ni is not None else None,
                    "m_ebit": op / rev if rev and op is not None else None, "fcf": fcf})
    return out


def analistas(k, info, precio, px):
    a = {"recomendacion": info.get("recommendationKey"), "n_analistas": num(info.get("numberOfAnalystOpinions")),
         "objetivo": num(info.get("targetMeanPrice")), "objetivo_alto": num(info.get("targetHighPrice")), "objetivo_bajo": num(info.get("targetLowPrice"))}
    a["potencial"] = a["objetivo"] / precio - 1 if a["objetivo"] and precio else None
    try:
        rc = k.recommendations
        if rc is not None and len(rc):
            r0 = rc.iloc[0]
            a["votos"] = {c: int(r0[c]) for c in ["strongBuy", "buy", "hold", "sell", "strongSell"] if c in rc.columns}
    except Exception:
        pass
    try:
        et = k.eps_trend
        for p in ["0y", "+1y"]:
            if p in et.index:
                r = et.loc[p]
                cur = num(r.get("current"))
                a[f"eps_{p}"] = cur
                for d in ["7daysAgo", "30daysAgo", "90daysAgo"]:
                    v = num(r.get(d))
                    a[f"rev_{p}_{d[:-7]}"] = cur / v - 1 if cur is not None and v else None
    except Exception:
        pass
    try:
        rv = k.eps_revisions
        if "0y" in rv.index:
            r = rv.loc["0y"]
            a["suben_30d"] = num(r.get("upLast30days"))
            a["bajan_30d"] = num(r.get("downLast30days"))
    except Exception:
        pass
    try:
        ge = k.revenue_estimate
        if "+1y" in ge.index:
            a["crec_ventas_1y"] = num(ge.loc["+1y"].get("growth"))
        ee = k.earnings_estimate
        if "+1y" in ee.index:
            a["crec_eps_1y"] = num(ee.loc["+1y"].get("growth"))
        if "0q" in ee.index:
            a["prox_eps"] = num(ee.loc["0q"].get("avg"))
            a["prox_eps_antes"] = num(ee.loc["0q"].get("yearAgoEps"))
        if "0q" in ge.index:
            a["prox_ventas"] = num(ge.loc["0q"].get("avg"))
            a["prox_ventas_yoy"] = num(ge.loc["0q"].get("growth"))
    except Exception:
        pass
    sorp = []
    try:
        ed = k.get_earnings_dates(limit=12)
        if ed is not None and len(ed):
            ed = ed.reset_index()
            col = ed.columns[0]
            ahora = pd.Timestamp.now(tz=ed[col].dt.tz)
            fut = ed[ed[col] > ahora]
            if len(fut):
                a["proximo_balance"] = fut[col].min().tz_convert("America/New_York").strftime("%Y-%m-%d")
            ed = ed[ed[col] <= ahora].head(4)
            for _, r in ed.iterrows():
                f = r[col].tz_convert("America/New_York")
                d0 = f.tz_localize(None).normalize()
                reac = reac5 = None
                if px is not None and len(px):
                    antes = px[px.index < d0] if f.hour < 12 else px[px.index <= d0]
                    despues = px[px.index > antes.index[-1]] if len(antes) else px.iloc[0:0]
                    if len(antes) and len(despues):
                        reac = float(despues.iloc[0] / antes.iloc[-1] - 1)
                        reac5 = float(despues.iloc[min(4, len(despues) - 1)] / antes.iloc[-1] - 1)
                sorp.append({"fecha": f.strftime("%Y-%m-%d"), "eps": num(r.get("Reported EPS")), "estimado": num(r.get("EPS Estimate")),
                             "sorpresa": (num(r.get("Surprise(%)")) or 0) / 100 if num(r.get("Surprise(%)")) is not None else None, "reaccion": reac, "reaccion_5d": reac5})
    except Exception as e:
        print(f"balances {k.ticker}: {e}", file=sys.stderr)
    a["sorpresas"] = sorp
    return a


def precio_bloque(px, spy, etf):
    s = px.dropna()
    if len(s) < 60:
        return {}
    u = float(s.iloc[-1])
    r = lambda d: float(u / s.iloc[-1 - d] - 1) if len(s) > d else None
    ma200 = float(s.tail(200).mean()) if len(s) >= 200 else None
    w = s.resample("W-FRI").last().dropna()
    sw = spy.reindex(w.index, method="pad")
    rw, rs = w.pct_change().dropna().tail(104), sw.pct_change().dropna().tail(104)
    rs = rs.reindex(rw.index)
    beta = float(np.cov(rw, rs)[0, 1] / np.var(rs)) if len(rw) > 30 else None
    s5 = s[s.index >= s.index[-1] - pd.Timedelta(days=365 * 5)]
    ys = s[s.index.year == s.index[-1].year]
    w5 = w[w.index >= w.index[-1] - pd.Timedelta(days=365 * 5)]
    serie = {"f": [d.strftime("%Y-%m-%d") for d in w5.index], "p": [round(float(x), 4) for x in w5],
             "spy": [round(float(x), 4) for x in spy.reindex(w5.index, method="pad")],
             "etf": [round(float(x), 4) for x in etf.reindex(w5.index, method="pad")] if etf is not None else None}
    r12 = r(252)
    return {"precio": u, "r1m": r(21), "r3m": r(63), "r6m": r(126), "r12m": r12, "ytd": float(u / ys.iloc[0] - 1) if len(ys) else None,
            "r12m_spy": float(spy.iloc[-1] / spy.iloc[-253] - 1) if len(spy) > 253 else None,
            "mom12_1": float(s.iloc[-22] / s.iloc[-253] - 1) if len(s) > 253 else None,
            "vs_ma200": u / ma200 - 1 if ma200 else None, "max52": float(s.tail(252).max()), "vs_max52": u / float(s.tail(252).max()) - 1,
            "vol1y": float(s.pct_change().tail(252).std() * math.sqrt(252)), "beta": beta,
            "caida_max_5y": float((s5 / s5.cummax() - 1).min()), "serie": serie}


def posicion(k, info):
    p = {"short_float": num(info.get("shortPercentOfFloat")), "short_ratio": num(info.get("shortRatio")),
         "short_cambio": (num(info.get("sharesShort")) / num(info.get("sharesShortPriorMonth")) - 1) if num(info.get("sharesShort")) and num(info.get("sharesShortPriorMonth")) else None,
         "institucionales": num(info.get("heldPercentInstitutions")), "insiders": num(info.get("heldPercentInsiders"))}
    try:
        ip = k.insider_purchases
        if ip is not None and len(ip):
            ip = ip.set_index(ip.columns[0])
            g = lambda fila_, col: num(ip.loc[fila_, col]) if fila_ in ip.index and col in ip.columns else None
            p["dir_compras"] = g("Purchases", "Trans")
            p["dir_ventas"] = g("Sales", "Trans")
            p["dir_neto_acciones"] = g("Net Shares Purchased (Sold)", "Shares")
            p["dir_neto_pct"] = g("% Net Shares Purchased (Sold)", "Shares")
    except Exception:
        pass
    return p


def ultimo_balance(a, tr):
    s = (a.get("sorpresas") or [None])[0]
    if not s:
        return None
    q = tr[-1] if tr else {}
    if q.get("trimestre") and (pd.Timestamp(s["fecha"]) - pd.Timestamp(q["trimestre"] + "-01")).days > 125:
        q = {}
    q4 = next((x for x in tr if q.get("trimestre") and 320 <= (pd.Timestamp(q["trimestre"]) - pd.Timestamp(x["trimestre"])).days <= 410), None)
    yoy = q["ventas"] / q4["ventas"] - 1 if q4 and q4.get("ventas") and q.get("ventas") else None
    sp = s.get("sorpresa")
    veredicto = None if sp is None else "Superó lo esperado" if sp > 0.02 else "No alcanzó lo esperado" if sp < -0.02 else "En línea con lo esperado"
    f = lambda x, d=2: f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")
    pc = lambda x, d=1: ("+" if x > 0 else "") + f(x * 100, d) + "%"
    partes = []
    if s.get("eps") is not None and s.get("estimado") is not None:
        partes.append(f"Ganó {f(s['eps'])} por acción contra {f(s['estimado'])} esperado" + (f": {veredicto.lower()} por {f(abs(sp) * 100, 1)}%." if sp is not None and veredicto != "En línea con lo esperado" else ", en línea con lo esperado."))
    if not q and tr:
        partes.append("Las cifras completas del trimestre todavía no están publicadas.")
    if yoy is not None:
        t = f"Ventas del trimestre {pc(yoy, 0)} contra el mismo trimestre del año anterior"
        if q.get("m_ebit") is not None and q4 and q4.get("m_ebit") is not None:
            t += f"; margen EBIT {f(q['m_ebit'] * 100, 0)}% ({f(q4['m_ebit'] * 100, 0)}% un año antes)"
        partes.append(t + ".")
    if s.get("reaccion") is not None:
        r = s["reaccion"]
        partes.append(f"Al día siguiente la acción {'subió' if r > 0 else 'cayó'} {f(abs(r) * 100, 1)}%" + (", a pesar del resultado." if (sp or 0) > 0.02 and r < -0.02 or (sp or 0) < -0.02 and r > 0.02 else "."))
    return {"fecha": s["fecha"], "eps": s.get("eps"), "estimado": s.get("estimado"), "sorpresa": sp, "veredicto": veredicto,
            "reaccion": s.get("reaccion"), "reaccion_5d": s.get("reaccion_5d"), "trimestre": q.get("trimestre"), "ventas": q.get("ventas"), "ventas_yoy": yoy,
            "m_ebit": q.get("m_ebit"), "m_ebit_prev": q4.get("m_ebit") if q4 else None, "comentario": " ".join(partes)}


def logo(t, b, info):
    d = DATA / "logos"
    d.mkdir(exist_ok=True)
    arch = d / f"{b}.png"
    if arch.exists() and arch.stat().st_size > 200:
        return
    fuentes = [f"https://financialmodelingprep.com/image-stock/{t.split('.')[0]}.png"]
    web = (info.get("website") or "").replace("https://", "").replace("http://", "").strip("/").split("/")[0]
    if web:
        fuentes.append(f"https://www.google.com/s2/favicons?domain={web}&sz=128")
    for url in fuentes:
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
            if r.ok and r.headers.get("content-type", "").startswith("image") and len(r.content) > 500:
                arch.write_bytes(r.content)
                return
        except Exception:
            pass


def ajustar_acciones(an, splits):
    for d, r in sorted(splits.items()):
        if not r or abs(r - 1) < 0.05:
            continue
        d = pd.Timestamp(d).tz_localize(None) if pd.Timestamp(d).tzinfo else pd.Timestamp(d)
        filas = [x for x in an if x.get("acciones")]
        for a, b in zip(filas, filas[1:]):
            ca, cb = pd.Timestamp(a["cierre"]), pd.Timestamp(b["cierre"])
            if not (ca - pd.Timedelta(days=60) <= d <= cb + pd.Timedelta(days=150)):
                continue
            if abs(b["acciones"] / a["acciones"] / r - 1) < 0.25:
                for x in an:
                    if x.get("acciones") and pd.Timestamp(x["cierre"]) <= ca:
                        x["acciones"] = x["acciones"] * r
                break
    filas = [x for x in an if x.get("acciones")]
    for a, b, c in zip(filas, filas[1:], filas[2:]):
        if not (a["acciones"] and b["acciones"] and c["acciones"]):
            continue
        r1, r2 = b["acciones"] / a["acciones"], c["acciones"] / b["acciones"]
        if (r1 > 1.6 and r2 < 1 / 1.6 or r1 < 1 / 1.6 and r2 > 1.6) and 0.7 < c["acciones"] / a["acciones"] < 1.4:
            b["acciones"] = None
    return an


def factor_acciones(an):
    filas = [x for x in an if x.get("acciones")]
    if not filas:
        return lambda x: 1.0
    hoy = filas[-1]["acciones"]
    def f(x):
        v = x.get("acciones")
        r = v / hoy if v else 1.0
        return r if 0.25 < r < 4 else 1.0
    return f


def banda_pe(an, s, mcap, precio):
    if not mcap or not precio or not len(s):
        return None
    fa = factor_acciones(an)
    fy = [(pd.Timestamp(x["cierre"]) + pd.offsets.MonthEnd(0) + pd.Timedelta(days=75), x["neto"] / fa(x)) for x in an if x.get("neto")]
    m = s.resample("ME").last().dropna()
    m = m[m.index >= m.index[-1] - pd.Timedelta(days=3660)]
    f_, pe_ = [], []
    for d, p in m.items():
        disp = [n for fd, n in fy if fd <= d]
        if not disp or disp[-1] <= 0:
            continue
        v = float(p) / precio * mcap / disp[-1]
        if 0 < v < 400:
            f_.append(d.strftime("%Y-%m"))
            pe_.append(round(v, 1))
    return {"f": f_, "pe": pe_} if len(pe_) >= 24 else None


def dividendos(k, info):
    d = {"tasa_anual": num(info.get("dividendRate")), "ultimo": num(info.get("lastDividendValue")), "payout": num(info.get("payoutRatio")),
         "prom_5a": (num(info.get("fiveYearAvgDividendYield")) or 0) / 100 if num(info.get("fiveYearAvgDividendYield")) is not None else None}
    try:
        cal = k.calendar or {}
        for c, n in [("Ex-Dividend Date", "fecha_corte"), ("Dividend Date", "fecha_pago")]:
            v = cal.get(c)
            if v is not None:
                d[n] = pd.Timestamp(v).strftime("%Y-%m-%d")
    except Exception:
        pass
    try:
        h = k.dividends
        if h is not None and len(h):
            h = h[h.index >= h.index[-1] - pd.Timedelta(days=400)]
            d["pagos_12m"] = int(len(h))
            d["historial"] = [{"fecha": i.strftime("%Y-%m-%d"), "monto": round(float(v), 4)} for i, v in h.tail(8).items()]
    except Exception:
        pass
    return d


def cedear_hist(b, ratio, s_usd, ccl_canasta):
    try:
        h = A.byma_historico(b)
    except Exception:
        h = None
    if h is None or not len(h) or not ratio:
        return None
    h = h.set_index("fecha")
    h = h[h.index >= h.index.max() - pd.Timedelta(days=400)]
    px = pd.to_numeric(h["c"], errors="coerce")
    usd = s_usd.reindex(px.index, method="pad")
    impl = px * ratio / usd
    prem = impl / ccl_canasta.reindex(px.index, method="pad") - 1
    prem = prem.where(prem.abs() < 0.3)
    w = pd.DataFrame({"p": prem, "m": pd.to_numeric(h["monto"], errors="coerce")}).resample("W-FRI").agg({"p": "median", "m": "sum"}).dropna(subset=["p"])
    if len(w) < 8:
        return None
    return {"f": [d.strftime("%Y-%m-%d") for d in w.index], "premio": [round(float(v), 4) for v in w["p"]], "monto_ars": [round(float(v)) for v in w["m"]]}


def sensibilidades(s, fac, reg):
    w = pd.DataFrame({"r": s.resample("W-FRI").last().pct_change()}).join(fac, how="inner").dropna()
    w = w[w.index >= w.index[-1] - pd.Timedelta(days=548)]
    out = {}
    if len(w) < 60:
        return out
    for col, esc_ in [("tasa", 0.01), ("dolar", 0.05), ("petroleo", 0.10), ("bitcoin", 0.10)]:
        X = np.column_stack([np.ones(len(w)), w["spy"].values, w[col].values])
        y = w["r"].values
        b = np.linalg.lstsq(X, y, rcond=None)[0]
        e = y - X @ b
        cov = (e @ e) / (len(y) - 3) * np.linalg.inv(X.T @ X)
        t = b[2] / math.sqrt(cov[2, 2]) if cov[2, 2] > 0 else 0
        out[col] = {"impacto": round(float(b[2] * esc_), 4), "t": round(float(t), 2)}
    X = np.column_stack([np.ones(len(w)), w["spy"].values])
    out["beta"] = round(float(np.linalg.lstsq(X, w["r"].values, rcond=None)[0][1]), 2)
    m = s.resample("ME").last().pct_change()
    sp = fac["spy_px"].resample("ME").last().pct_change()
    ex = (m - sp).dropna()
    g = pd.DataFrame({"ex": ex}).join(reg, how="inner").dropna()
    out["regimen"] = {r_: {"exceso_anual": round(float(x["ex"].mean() * 12), 4), "meses": int(len(x))} for r_, x in g.groupby("reg")}
    return out


def es_banco(info):
    ind = (info.get("industry") or "").lower()
    return info.get("sector") == "Financial Services" and any(x in ind for x in ["bank", "capital markets", "insurance", "credit services"]) and "credit services" not in ind


def esp_ajustada(esp, ventas, pe, pe_fwd, tipo):
    if tipo == "inmobiliaria":
        return None, "inmobiliaria"
    if esp is not None and ventas is not None and pe and pe_fwd and esp < -0.05 and ventas > 0.08 and 0 < pe < pe_fwd / 1.1:
        return ventas, "no_recurrente"
    return esp, None


def avance_fy(ficha):
    a, t = ficha.get("anual") or [], ficha.get("trimestral") or []
    u = (ficha.get("ultimo_balance") or {}).get("trimestre") or (t[-1]["trimestre"] if t else None)
    if not u:
        return None
    c = str((a[-1].get("cierre") if a else None) or "")
    fin = int(c[5:7]) if len(c) >= 7 else 12
    m = int(u[5:7])
    s = ((ficha.get("analistas") or {}).get("sorpresas") or [{}])[0].get("fecha")
    if s:
        lim = pd.Timestamp(s) - pd.Timedelta(days=10)
        ult = max((pd.Timestamp(year=y, month=mm, day=1) for y in (lim.year - 1, lim.year) for mm in range(1, 13)
                   if (mm - fin) % 3 == 0 and pd.Timestamp(year=y, month=mm, day=1) <= lim), default=None)
        if ult is not None and ult > pd.Timestamp(u + "-01"):
            m = ult.month
    return round(((m - fin) % 12) / 12, 2)


def revision(a, base, avance=None):
    r0, r1 = a.get("rev_0y_90"), a.get("rev_+1y_90")
    if r1 is not None and (base == "no_recurrente" or r0 is None or abs(r0) > 1):
        return r1
    if r0 is not None and r1 is not None and avance and (a.get("eps_0y") or 0) > 0 and (a.get("eps_+1y") or 0) > 0:
        return (1 - avance) * r0 + avance * r1
    return r0


def notas_absolutas(ficha):
    an = [x for x in ficha.get("anual", []) if x.get("ventas")]
    if not an:
        return {}
    u = an[-1]
    banco = ficha["tipo"] == "banco"
    det = {}
    if banco:
        roe = u["neto"] / u["patrimonio"] if u.get("neto") is not None and u.get("patrimonio") else None
        roa = u["neto"] / u["activo"] if u.get("neto") is not None and u.get("activo") else None
        eqa = u["patrimonio"] / u["activo"] if u.get("patrimonio") and u.get("activo") else None
        det["calidad"] = {"ROE": roe, "ROA": roa}
        cal = media([lin(roe, [(0, 1), (0.05, 3), (0.10, 6), (0.15, 8), (0.20, 10)]), lin(roa, [(0, 1), (0.005, 4), (0.01, 6), (0.015, 8), (0.02, 10)])])
        det["solidez"] = {"Patrimonio/activo": eqa}
        sol = media([lin(eqa, [(0.04, 2), (0.07, 5), (0.10, 7), (0.13, 9), (0.16, 10)])])
    else:
        capital = (u.get("patrimonio") or 0) + (u.get("deuda") or 0) - (u.get("caja") or 0)
        roic = u["ebit"] * 0.79 / capital if u.get("ebit") is not None and capital > 0 else None
        ms = [x["m_ebit"] for x in an[-5:] if x.get("m_ebit") is not None]
        estab = float(np.std(ms)) if len(ms) >= 3 else None
        m_eb, m_fc = u.get("m_ebit"), u.get("m_fcf")
        q4 = [q for q in ficha.get("trimestral", []) if q.get("ventas")][-4:]
        if len(q4) == 4 and q4[-1]["trimestre"] > (u.get("cierre") or "") and (pd.Timestamp(q4[-1]["trimestre"]) - pd.Timestamp(q4[0]["trimestre"])).days < 300:
            v4 = sum(q["ventas"] for q in q4)
            if v4 > 0 and all(q.get("ebit") is not None for q in q4):
                m_eb = sum(q["ebit"] for q in q4) / v4
            if v4 > 0 and all(q.get("fcf") is not None for q in q4):
                m_fc = sum(q["fcf"] for q in q4) / v4
        det["calidad"] = {"ROIC": roic, "Margen EBIT": m_eb, "Margen flujo libre": m_fc, "Variación del margen (5 años)": estab}
        cal = media([lin(roic, [(0, 1), (0.05, 4), (0.10, 6), (0.15, 7.5), (0.25, 9), (0.40, 10)]),
                     lin(m_eb, [(-0.05, 1), (0, 2), (0.10, 5), (0.20, 7), (0.30, 9), (0.40, 10)]),
                     lin(m_fc, [(-0.05, 1), (0, 3), (0.05, 5), (0.15, 7.5), (0.25, 9.5)]),
                     lin(estab, [(0.01, 10), (0.03, 8), (0.06, 5), (0.10, 2)]) if estab is not None else None])
        dn = (u.get("deuda") or 0) - (u.get("caja") or 0)
        lev = dn / u["ebitda"] if u.get("ebitda") and u["ebitda"] > 0 else (99 if dn > 0 else -1)
        cob = u["ebit"] / u["intereses"] if u.get("ebit") is not None and u.get("intereses") else None
        cr = u["act_corr"] / u["pas_corr"] if u.get("act_corr") and u.get("pas_corr") else None
        det["solidez"] = {"Deuda neta / EBITDA": lev if lev != 99 else None, "Cobertura de intereses": cob, "Liquidez corriente": cr}
        sol = media([lin(lev, [(-0.01, 10), (0.5, 9), (1, 8), (2, 6), (3, 4), (4, 2.5), (6, 1)]),
                     lin(cob, [(1, 1), (2, 3), (5, 6), (10, 8), (20, 10)]) if cob is not None else (9 if dn <= 0 else None),
                     lin(cr, [(0.7, 2), (1, 5), (1.5, 7), (2, 9)])])
    tr = [q for q in ficha.get("trimestral", []) if q.get("ventas")]
    def yoy(q):
        p = next((z for z in tr if 320 <= (pd.Timestamp(q["trimestre"]) - pd.Timestamp(z["trimestre"])).days <= 410), None)
        return q["ventas"] / p["ventas"] - 1 if p and p["ventas"] > 0 else None
    ys = [yoy(q) for q in tr]
    ys = [y for y in ys if y is not None]
    ult = ys[-1] if ys else None
    acel = ult - float(np.mean(ys[-4:-1])) if len(ys) >= 3 else None
    a = ficha.get("analistas", {})
    det["crecimiento"] = {"Ventas esperadas próximo año": a.get("crec_ventas_1y"), "Ganancia esperada próximo año": a.get("crec_eps_1y"),
                          "Ventas del último trimestre vs. año anterior": ult, "Aceleración de ventas": acel}
    pts = [(-0.10, 1), (0, 3), (0.05, 5), (0.10, 7), (0.20, 9), (0.30, 10)]
    eps_ = a.get("crec_eps_1y")
    aj_, bd_ = esp_ajustada(eps_, a.get("crec_ventas_1y"), (ficha.get("val") or {}).get("pe"), (ficha.get("val") or {}).get("pe_fwd"), ficha.get("tipo"))
    if bd_:
        eps_ = aj_
    if eps_ is not None and eps_ > 1.5:
        eps_ = None
    cre = media([lin(a.get("crec_ventas_1y"), pts), lin(eps_ if eps_ is None or eps_ <= 1 else 1, [(-0.10, 1), (0, 3), (0.08, 5), (0.15, 7), (0.25, 9), (0.40, 10)]),
                 lin(ult, pts), lin(acel, [(-0.15, 1.5), (-0.05, 3.5), (0, 5.5), (0.05, 7.5), (0.15, 10)])])
    return {"calidad": cal, "solidez": sol, "crecimiento": cre, "detalle": det}


def main():
    solo = [x.strip() for x in os.environ.get("FICHAS_SOLO", "").split(",") if x.strip()]
    u = pd.read_csv(DATA / "universo_fichas.csv")
    datos = json.loads((DATA / "datos.json").read_text())
    ccl = datos.get("ccl")
    by_t = {x["ticker"]: x for x in datos["tickers"]}
    try:
        vivo = {x["symbol"]: x for x in requests.get("https://data912.com/live/arg_cedears", timeout=30).json()}
    except Exception:
        vivo = {}
    tick = list(u["ticker_us"])
    px = yf.download(tick + ["SPY"] + list(ETF_SECTOR.values()) + ["^TNX", "DX-Y.NYB", "CL=F", "BTC-USD"], period="11y", auto_adjust=True, progress=False, threads=True)["Close"]
    px.index = pd.to_datetime(px.index).tz_localize(None)
    spy = px["SPY"].dropna()
    fw = px[["SPY", "^TNX", "DX-Y.NYB", "CL=F", "BTC-USD"]].ffill().resample("W-FRI").last()
    fac = pd.DataFrame({"spy": fw["SPY"].pct_change(), "tasa": fw["^TNX"].diff() / 100, "dolar": fw["DX-Y.NYB"].pct_change(),
                        "petroleo": fw["CL=F"].pct_change().clip(-0.5, 0.5), "bitcoin": fw["BTC-USD"].pct_change()})
    fac["spy_px"] = spy.reindex(fw.index, method="pad")
    nomreg = {"REC": "Recalentamiento", "EST": "Estanflación", "DES": "Desinflación", "CSI": "Crecimiento sin inflación"}
    try:
        rt = pd.DataFrame(json.loads((DATA / "macro.json").read_text())["historial_rt"])
        reg = pd.Series(rt["qc"].values, index=pd.to_datetime(rt["f"]) + pd.offsets.MonthEnd(0), name="reg").shift(1).dropna().map(lambda z: nomreg.get(z, z))
    except Exception:
        reg = pd.Series(dtype=object, name="reg")
    uv = pd.read_csv(DATA / "universo_rv.csv").set_index("byma")
    canasta = {}
    for cb in ["AAPL", "MSFT", "GOOGL", "KO", "AMZN", "NVDA", "SPY", "MELI"]:
        try:
            h = A.byma_historico(cb)
            rr = A.ratio_num(uv.loc[cb, "ratio"])
            tu = uv.loc[cb, "ticker_us"]
            if h is not None and len(h) and rr and tu in px.columns:
                h = h.set_index("fecha")
                canasta[cb] = pd.to_numeric(h["c"], errors="coerce") * rr / px[tu].reindex(h.index, method="pad")
        except Exception:
            pass
        time.sleep(0.5)
    ccl_canasta = pd.DataFrame(canasta).median(axis=1).dropna() if canasta else pd.Series(dtype=float)
    print(f"canasta CCL: {len(canasta)} especies", flush=True)
    try:
        mapa = requests.get("https://www.sec.gov/files/company_tickers.json", headers=UA, timeout=60).json()
        cik = {v["ticker"].upper(): int(v["cik_str"]) for v in mapa.values()}
    except Exception:
        cik = {}
    OUT.mkdir(exist_ok=True)
    previo = {}
    try:
        previo = {x["ticker"]: x for x in json.loads((DATA / "empresas.json").read_text())["empresas"]}
    except Exception:
        pass
    lista, fichas = [], {}
    for _, r in u.iterrows():
        t, b = r["ticker_us"], r["byma"]
        k = yf.Ticker(t)
        try:
            info = k.info or {}
        except Exception:
            info = {}
        try:
            logo(t, b, info)
        except Exception:
            pass
        s = px[t].dropna() if t in px.columns else pd.Series(dtype=float)
        etf_t = ETF_SECTOR.get(info.get("sector"))
        pb = precio_bloque(s, spy, px[etf_t].dropna() if etf_t in px.columns else None)
        x = by_t.get(t, {})
        ratio = [float(v) for v in str(r["ratio"]).split(":")] if ":" in str(r["ratio"]) else None
        px_ars = num(x.get("px_ars")) or num((vivo.get(b) or {}).get("c"))
        precio = pb.get("precio")
        premio = num(x.get("premio"))
        if premio is None and px_ars and precio and ratio and ccl and not t.endswith(".KS"):
            p = px_ars * ratio[0] / ratio[1] / precio / ccl - 1
            premio = p if abs(p) <= 0.3 else None
        mcap = num(info.get("marketCap"))
        if not mcap and precio:
            sh_ = num(info.get("sharesOutstanding")) or num(info.get("impliedSharesOutstanding"))
            mcap = sh_ * precio if sh_ else None
        if not mcap and num(info.get("trailingPE")) and num(info.get("netIncomeToCommon")) and info.get("financialCurrency") in (None, "USD"):
            mcap = num(info.get("trailingPE")) * num(info.get("netIncomeToCommon"))
        fxc = None
        if info.get("currency") and info.get("currency") != "USD":
            fxc = fx_anual(info["currency"])(dt.date.today().year)
            if fxc:
                mcap = mcap / fxc if mcap else None
                for c_ in ["precio", "max52"]:
                    if pb.get(c_):
                        pb[c_] = pb[c_] / fxc
        usd = info.get("financialCurrency") in (None, "USD")
        tipo = "cripto" if b in CRIPTO else "banco" if es_banco(info) or b in {"AXP"} else "inmobiliaria" if info.get("sector") == "Real Estate" else "general"
        val = {"pe": num(info.get("trailingPE")), "pe_fwd": num(info.get("forwardPE")), "ev_ebitda": num(info.get("enterpriseToEbitda")) if usd else None,
               "ps": num(info.get("priceToSalesTrailing12Months")) if usd else None, "pb": num(info.get("priceToBook")) if usd else None,
               "fcf_yield": num(info.get("freeCashflow")) / mcap if num(info.get("freeCashflow")) and mcap and usd else None,
               "div_yield": (num(info.get("dividendYield")) or 0) / 100 if num(info.get("dividendYield")) is not None else None}
        e = {"puesto": int(r["puesto"]), "byma": b, "ticker": t, "nombre": r["nombre"], "ratio": r["ratio"],
             "sector": SECTOR_ES.get(info.get("sector"), info.get("sector")), "sector_en": info.get("sector"), "industria": info.get("industry"),
             "pais": info.get("country"), "moneda_reporte": info.get("financialCurrency"), "mcap": mcap, "tipo": tipo,
             "precio": pb.get("precio"), "px_ars": px_ars, "premio": premio, "monto_usd": num(r["monto_usd_dia"]), "liquidez": liquidez(num(r["monto_usd_dia"])),
             "r1m": pb.get("r1m"), "r3m": pb.get("r3m"), "r12m": pb.get("r12m"), "vs_ma200": pb.get("vs_ma200"), "mom12_1": pb.get("mom12_1"),
             "rel6m": (pb["r6m"] - float(spy.iloc[-1] / spy.iloc[-127] - 1)) if pb.get("r6m") is not None else None, "val": val}
        if not solo or t in solo or b in solo:
            try:
                conv = moneda_real(k, info, fx_anual(info.get("financialCurrency")))
                df = sec_anual(t, cik) if info.get("financialCurrency") in (None, "USD") and info.get("country") == "United States" else None
                if df is None:
                    df = yahoo_anual(k, conv)
                an = anual_tabla(df) if df is not None else []
                if df is not None and df["fuente"].iloc[0] == "SEC":
                    y = yahoo_anual(k, conv)
                    if y is not None:
                        ya = anual_tabla(y)
                        if an and an[-1]["anio"] < dt.date.today().year - 1:
                            an = [x for x in an if x["anio"] < min(z["anio"] for z in ya)] + ya
                        else:
                            porano = {z["anio"]: z for z in ya}
                            for x in an:
                                z = porano.get(x["anio"])
                                if z:
                                    for c_ in ["deuda", "caja", "recompras", "dividendos", "emisiones", "sbc", "id", "m_id"]:
                                        if z.get(c_) is not None:
                                            x[c_] = z[c_]
                                    for c_ in ["bruto", "ebit", "ebitda", "id", "m_bruto", "m_ebit", "m_id", "capex", "fcf", "acciones"]:
                                        if x.get(c_) is None and z.get(c_) is not None:
                                            x[c_] = z[c_]
                                    if x.get("fcf") is not None and x.get("sbc") is not None:
                                        x["fcf_sbc"] = x["fcf"] - x["sbc"]
                                    if x.get("ventas"):
                                        for m_, c_ in (("m_fcf", "fcf"), ("m_ebit", "ebit"), ("m_bruto", "bruto")):
                                            if x.get(c_) is not None:
                                                x[m_] = x[c_] / x["ventas"]
                ana = analistas(k, info, precio, s)
                if fxc:
                    for c_ in ["objetivo", "objetivo_alto", "objetivo_bajo"]:
                        if ana.get(c_):
                            ana[c_] = ana[c_] / fxc
                try:
                    an = ajustar_acciones(an, k.splits.to_dict())
                except Exception:
                    pass
                if t == "BRK-B":
                    for x_ in an:
                        if x_.get("acciones") and x_["acciones"] < 1e8:
                            x_["acciones"] = x_["acciones"] * 1500
                try:
                    prev_ = json.loads((OUT / f"{t}.json").read_text()) if (OUT / f"{t}.json").exists() else {}
                except Exception:
                    prev_ = {}
                if not (an and an[-1].get("ventas")) and (prev_.get("anual") or [{}])[-1].get("ventas"):
                    an = prev_["anual"]
                fa = factor_acciones(an)
                hist_pe = []
                for x_ in an:
                    if not (x_.get("neto") and x_["neto"] > 0):
                        continue
                    d = pd.Timestamp(x_["cierre"]) + pd.offsets.MonthEnd(0)
                    p_ = s[s.index <= d]
                    if not len(p_) or (d - p_.index[-1]).days >= 10:
                        continue
                    if mcap and precio:
                        hist_pe.append({"anio": x_["anio"], "pe": float(p_.iloc[-1]) / precio * mcap * fa(x_) / x_["neto"]})
                ficha = {**{k_: v for k_, v in e.items()}, "descripcion": info.get("longBusinessSummary"), "web": info.get("website"),
                         "empleados": num(info.get("fullTimeEmployees")), "precio_bloque": pb, "anual": an, "trimestral": trimestral(k, conv),
                         "analistas": ana, "pe_historia": hist_pe, "posicion": posicion(k, info)}
                ficha["trimestral"] = unir_trim(SEC_TRIM.get(t, []), ficha["trimestral"])
                if len(ficha["trimestral"]) < 4 and len(prev_.get("trimestral") or []) > len(ficha["trimestral"]):
                    ficha["trimestral"] = prev_["trimestral"]
                tq = ficha["trimestral"]
                malos = set()
                for i in range(1, len(tq) - 1):
                    a_, q_, b_ = (tq[i - 1].get("ventas") or 0), (tq[i].get("ventas") or 0), (tq[i + 1].get("ventas") or 0)
                    if a_ > 1e8 and b_ > 1e8 and max(a_, b_) < 1.5 * min(a_, b_) and (q_ > 3 * max(a_, b_) or q_ < min(a_, b_) / 3):
                        malos.add(i)
                ficha["trimestral"] = [q for i, q in enumerate(tq) if i not in malos]
                ficha["ultimo_balance"] = ultimo_balance(ana, ficha["trimestral"])
                ficha["pe_banda"] = banda_pe(an, s, mcap, precio)
                ficha["dividendos"] = dividendos(k, info)
                ficha["sensibilidades"] = sensibilidades(s, fac, reg)
                if len(ccl_canasta) and not t.endswith(".KS"):
                    ficha["cedear_hist"] = cedear_hist(b, A.ratio_num(r["ratio"]), s, ccl_canasta)
                    time.sleep(0.5)
                tq = ficha["trimestral"][-4:]
                u_ = an[-1] if an else {}
                ventas_ttm = sum(q["ventas"] for q in tq) if len(tq) == 4 and all(q.get("ventas") for q in tq) else u_.get("ventas")
                completo = len(tq) == 4 and all(q.get("neto") is not None for q in tq)
                neto_ttm = sum(q["neto"] for q in tq) if completo else u_.get("neto")
                if mcap:
                    if ventas_ttm:
                        val["ps"] = mcap / ventas_ttm
                    if u_.get("fcf") is not None:
                        val["fcf_yield"] = u_["fcf"] / mcap
                    if u_.get("ebitda") and u_["ebitda"] > 0 and tipo != "banco":
                        val["ev_ebitda"] = (mcap + (u_.get("deuda") or 0) - (u_.get("caja") or 0)) / u_["ebitda"]
                    if not completo and usd and num(info.get("trailingPE")):
                        val["pe"] = num(info.get("trailingPE"))
                    elif neto_ttm and neto_ttm > 0:
                        val["pe"] = mcap / neto_ttm
                    elif neto_ttm is not None and neto_ttm <= 0:
                        val["pe"] = None
                if mcap:
                    if u_.get("fcf") and u_["fcf"] > 0:
                        val["pfcf"] = mcap / u_["fcf"]
                    if u_.get("patrimonio") and u_["patrimonio"] > 0:
                        val["pvl"] = mcap / u_["patrimonio"]
                    if u_.get("dividendos") is not None or u_.get("recompras") is not None:
                        val["rend_accionista"] = ((u_.get("dividendos") or 0) + (u_.get("recompras") or 0) - (u_.get("emisiones") or 0)) / mcap
                        val["recompra_yield"] = ((u_.get("recompras") or 0) - (u_.get("emisiones") or 0)) / mcap
                cr_ = ana.get("crec_eps_1y")
                if val.get("pe_fwd") and cr_ and cr_ > 0.03:
                    val["peg"] = val["pe_fwd"] / (cr_ * 100)
                if tipo == "banco":
                    val["ev_ebitda"] = None
                    val["fcf_yield"] = None
                    val["pfcf"] = None
                e["val"] = val
                ficha["val"] = val
                ficha["notas_abs"] = notas_absolutas(ficha)
                e["proximo_balance"] = ana.get("proximo_balance")
                e["crec_eps_1y"] = ana.get("crec_eps_1y")
                e["crec_ventas_1y"] = ana.get("crec_ventas_1y")
                e["crec_eps_aj"], e["base_distorsionada"] = esp_ajustada(ana.get("crec_eps_1y"), ana.get("crec_ventas_1y"), val.get("pe"), val.get("pe_fwd"), tipo)
                ana["crec_eps_aj"], ana["base_distorsionada"] = e["crec_eps_aj"], e["base_distorsionada"]
                e["px_val"] = precio
                ana["avance_fy"] = avance_fy(ficha)
                e["rev90"] = revision(ana, e["base_distorsionada"], ana["avance_fy"])
                sz_ = [max(-0.5, min(0.5, z["sorpresa"])) for z in ana.get("sorpresas", []) if z.get("sorpresa") is not None]
                e["sorpresa_media"] = round(float(np.median(sz_)), 4) if sz_ else None
                e["arriba_abajo"] = ((ana.get("suben_30d") or 0) - (ana.get("bajan_30d") or 0)) / max((ana.get("suben_30d") or 0) + (ana.get("bajan_30d") or 0), 1)
                e["notas_abs"] = {k_: v for k_, v in ficha["notas_abs"].items() if k_ != "detalle"}
                e["riesgo"] = riesgo(ficha)
                e["ficha"] = True
                fichas[t] = ficha
            except Exception as ex:
                print(f"ficha {t}: {type(ex).__name__}: {ex}", file=sys.stderr)
        elif (OUT / f"{t}.json").exists():
            try:
                fv = json.loads((OUT / f"{t}.json").read_text())
                e["notas_abs"] = {c: (fv.get("notas") or {}).get(c) for c in ["calidad", "solidez", "crecimiento"]}
                for c in ["proximo_balance", "rev90", "sorpresa_media", "arriba_abajo", "crec_eps_1y", "crec_ventas_1y", "crec_eps_aj", "base_distorsionada", "px_val"]:
                    e[c] = (previo.get(t) or {}).get(c)
                e["proximo_balance"] = e["proximo_balance"] or (fv.get("analistas") or {}).get("proximo_balance")
                e["riesgo"] = riesgo(fv)
                e["ficha"] = True
            except Exception:
                pass
        lista.append(e)
        time.sleep(0.4)
    salida(lista, fichas, ccl)


CICLICOS = {"memorias", "fabricacion", "petroleo", "mineria", "industriales"}


def margen_ciclo(f):
    try:
        tr = [q for q in (f.get("trimestral") or []) if q.get("ventas") and q.get("m_ebit") is not None][-4:]
        an = [a for a in (f.get("anual") or []) if a.get("ventas") and a.get("m_ebit") is not None]
        if len(tr) < 4 or len(an) < 5:
            return None
        v = sum(q["ventas"] for q in tr)
        m_ttm = sum(q["ventas"] * q["m_ebit"] for q in tr) / v
        ult = max(a["anio"] for a in an)
        hist = sorted(a["m_ebit"] for a in an if a["anio"] < ult)[-10:]
        if len(hist) < 4:
            return None
        m_n = float(np.median(hist))
        estado, factor = None, 1.0
        if m_ttm > 0 and m_ttm >= 1.5 * max(m_n, 0.01) and m_ttm - m_n >= 0.10:
            estado, factor = "pico", max(m_n, 0) / m_ttm
        elif m_n > 0 and m_ttm < 0.5 * m_n and m_n - m_ttm >= 0.08 and m_ttm > 0:
            estado, factor = "piso", min(m_n / m_ttm, 3.0)
        return {"m_ttm": round(m_ttm, 4), "m_normal": round(m_n, 4), "estado": estado, "factor": round(factor, 3)}
    except Exception:
        return None


def salida(lista, fichas, ccl):
    L = pd.DataFrame(lista).set_index("ticker")
    for c in ["rev90", "arriba_abajo", "sorpresa_media", "ficha", "notas_abs", "proximo_balance"]:
        if c not in L.columns:
            L[c] = None
    rk = lambda s_: s_.rank(pct=True)
    tend = (rk(L["mom12_1"]) + rk(L["vs_ma200"]) + rk(L["rel6m"])) / 3
    V = pd.DataFrame({t: x for t, x in L["val"].items()}).T.apply(pd.to_numeric, errors="coerce")
    dudoso = (V["pe"].between(0, 1, inclusive="neither") | V["pe_fwd"].between(0, 1, inclusive="neither") | (V["fcf_yield"] > 0.5) | (V["ev_ebitda"].between(0, 1, inclusive="neither")))
    for c_ in ["pe", "pe_fwd", "ev_ebitda", "fcf_yield", "ps", "pb"]:
        if c_ in V:
            V.loc[dudoso, c_] = np.nan
    V["ey"] = 1 / V["pe_fwd"].where(V["pe_fwd"] > 0)
    sin_fwd = V["ey"].isna()
    V.loc[sin_fwd, "ey"] = 1 / V.loc[sin_fwd, "pe"].where(V.loc[sin_fwd, "pe"] > 0)
    V["ee"] = 1 / V["ev_ebitda"].where(V["ev_ebitda"] > 0)
    V["sector"] = L["sector"]
    V["tipo"] = L["tipo"]
    try:
        bmap = {b_: x_["id"] for x_ in json.loads((DATA / "bloques.json").read_text())["bloques"] for b_ in x_["empresas"]}
    except Exception:
        bmap = {}
    ciclo = {}
    for t in L.index:
        f_ = fichas.get(t)
        if f_ is None and (OUT / f"{t}.json").exists():
            try:
                f_ = json.loads((OUT / f"{t}.json").read_text())
            except Exception:
                f_ = None
        if bmap.get(L.at[t, "byma"]) not in CICLICOS:
            continue
        mc = (margen_ciclo(f_) if f_ else None) or {"m_ttm": None, "m_normal": None, "estado": None, "factor": 1.0, "pares": True}
        mc["bloque"] = bmap.get(L.at[t, "byma"])
        ciclo[t] = mc
    mhist = {}
    for t in L.index:
        f_ = fichas.get(t)
        if f_ is None and (OUT / f"{t}.json").exists():
            try:
                f_ = json.loads((OUT / f"{t}.json").read_text())
            except Exception:
                f_ = None
        if f_ and L.at[t, "tipo"] not in ("banco", "cripto"):
            mh = margen_ciclo(f_)
            if mh:
                mhist[t] = {"ttm": mh["m_ttm"], "normal": mh["m_normal"]}
    for t, mc in ciclo.items():
        if mc.get("pares") and mc["bloque"] == "memorias":
            fs = [m_["factor"] for m_ in ciclo.values() if m_["bloque"] == mc["bloque"] and m_["estado"] == "pico" and not m_.get("pares")]
            if fs:
                mc["estado"], mc["factor"] = "pico", round(float(np.median(fs)), 3)
    for t, mc in ciclo.items():
        pe_ = V.at[t, "pe"]
        mc["pe_normal"] = round(float(pe_) / mc["factor"], 1) if mc["estado"] and mc["factor"] > 0 and pd.notna(pe_) and pe_ > 0 else None
        mc["ciclico"] = True
    tam = V.groupby("sector")["ey"].transform("count")
    vr = []
    for c in ["ey", "ee", "fcf_yield"]:
        por_sec = V.groupby("sector")[c].rank(pct=True)
        vr.append(por_sec.where(tam >= 5, V[c].rank(pct=True)))
    valn = pd.concat(vr, axis=1).mean(axis=1)
    for t, mc in ciclo.items():
        if not mc["estado"]:
            continue
        ref = V[V["sector"] == V.at[t, "sector"]] if tam.get(t, 0) >= 5 else V
        ref = ref.drop(index=t, errors="ignore")
        ps = []
        for c_ in ["ey", "ee", "fcf_yield"]:
            v_ = V.at[t, c_]
            col = ref[c_].dropna()
            if pd.notna(v_) and len(col):
                ps.append(float((col < v_ * mc["factor"]).mean()))
        if ps:
            valn[t] = float(np.mean(ps))
    dy = pd.to_numeric(V.get("div_yield"), errors="coerce").fillna(0).clip(0, 0.06) if "div_yield" in V else 0
    pef = V["pe_fwd"].where(V["pe_fwd"] > 0)
    exg = (pef * (1.08 - dy) ** 5 / 20) ** 0.25 - 1
    esp = pd.to_numeric(L.get("crec_eps_1y"), errors="coerce") if "crec_eps_1y" in L else pd.Series(np.nan, index=L.index)
    if "base_distorsionada" in L:
        aj = pd.to_numeric(L.get("crec_eps_aj"), errors="coerce")
        bd = L["base_distorsionada"]
        esp = esp.where(bd.isna(), aj)
    pico = pd.Series({t_: bool((ciclo.get(t_) or {}).get("estado") == "pico") for t_ in L.index})
    gap = (exg - esp).where((esp <= 1.5) & (pef <= 80) & ~pico.reindex(L.index).fillna(False).astype(bool) & (V["tipo"] != "cripto"))
    vara_r = (-gap).rank(pct=True)
    valn = pd.Series(np.where(vara_r.notna() & valn.notna(), 0.5 * valn + 0.5 * vara_r, valn), index=valn.index)
    an_n = pd.concat([rk(pd.to_numeric(L["rev90"], errors="coerce").clip(-0.3, 0.3)), rk(pd.to_numeric(L["arriba_abajo"], errors="coerce")),
                      rk(pd.to_numeric(L["sorpresa_media"], errors="coerce").clip(-0.5, 0.5))], axis=1).mean(axis=1)
    try:
        PS = pd.read_csv(DATA / "precios_semanales.csv", index_col=0, parse_dates=True)
        primera = {c_: PS[c_].first_valid_index() for c_ in PS.columns}
    except Exception:
        primera = {}
    hoy_ = pd.Timestamp.now().normalize()
    sal = []
    for t, x in L.iterrows():
        d = x.to_dict()
        d["ticker"] = t
        desde_ = primera.get(t)
        recien = desde_ is not None and (hoy_ - desde_).days < RECIEN_DIAS
        na = d.get("notas_abs") if isinstance(d.get("notas_abs"), dict) else {}
        nt = {"calidad": na.get("calidad"), "solidez": na.get("solidez"), "crecimiento": na.get("crecimiento"),
              "valuacion": None if d["tipo"] == "cripto" or pd.isna(valn.get(t)) else round(1 + 9 * float(valn[t]), 1),
              "tendencia": None if pd.isna(tend.get(t)) else round(1 + 9 * float(tend[t]), 1),
              "analistas": None if not d.get("ficha") or pd.isna(an_n.get(t)) else round(1 + 9 * float(an_n[t]), 1)}
        nt["negocio"] = media([nt["calidad"], nt["solidez"]])
        pes = {"tendencia": 30, "analistas": 20, "crecimiento": 15, "calidad": 15, "valuacion": 10, "solidez": 10}
        disp = {k_: nt[k_] for k_ in pes if nt.get(k_) is not None}
        abs_ = sum(1 for k_ in ("calidad", "solidez", "crecimiento") if nt.get(k_) is not None)
        faltan = [k_ for k_ in pes if nt.get(k_) is None and not (k_ == "valuacion" and d["tipo"] == "cripto")]
        completa = nt.get("tendencia") is not None and nt.get("analistas") is not None and abs_ >= 2
        nt["general"] = round(sum(nt[k_] * pes[k_] for k_ in disp) / sum(pes[k_] for k_ in disp), 1) if completa and len(disp) >= 3 else None
        if recien:
            nt["crecimiento"] = nt["analistas"] = nt["general"] = None
            nt["recien"] = desde_.strftime("%Y-%m-%d")
            nt["recien_hasta"] = (desde_ + pd.Timedelta(days=RECIEN_DIAS)).strftime("%Y-%m-%d")
            faltan = []
        if faltan:
            nt["faltan"] = faltan
        if bool(dudoso.get(t, False)):
            d["dato_dudoso"] = True
        d["notas"] = nt
        d["ciclo_val"] = ciclo.get(t)
        d["margen_hist"] = mhist.get(t)
        d.pop("notas_abs", None)
        d = {k_: (None if isinstance(v, float) and not math.isfinite(v) else v) for k_, v in d.items()}
        sal.append(d)
        if t in fichas:
            f = fichas[t]
            f["notas"] = nt
            f["notas_detalle"] = f["notas_abs"].get("detalle", {})
            f["notas_detalle"]["valuacion"] = {"P/E": d["val"]["pe"], "EV/EBITDA": d["val"]["ev_ebitda"], "Flujo libre / precio": d["val"]["fcf_yield"],
                                              "Precio exige (por año)": num(exg.get(t)), "Analistas esperan, próximo año": num(esp.get(t)),
                                              "Comparado contra": f"su sector ({int(tam.get(t))} empresas)" if tam.get(t, 0) >= 5 else f"todas las {len(L)}"}
            f["ciclo_val"] = ciclo.get(t)
            f["margen_hist"] = mhist.get(t)
            if (ciclo.get(t) or {}).get("ciclico") and ciclo[t]["estado"]:
                f["notas_detalle"]["valuacion"]["Ajuste por ciclo"] = "ganancias en el pico del ciclo: se mide con margen normal" if ciclo[t]["estado"] == "pico" else "ganancias en el piso del ciclo: se mide con margen normal"
            f["notas_detalle"]["tendencia"] = {"Momentum 12-1": d["mom12_1"], "Distancia a la MA200": d["vs_ma200"], "Contra el SPY, 6 meses": d["rel6m"]}
            f["notas_detalle"]["analistas"] = {"Revisión de ganancias, 90 días": d.get("rev90"), "Revisiones netas, 30 días": d.get("arriba_abajo"), "Sorpresa promedio, 4 balances": d.get("sorpresa_media")}
            f.pop("notas_abs", None)
            secv = V[V["sector"] == f["sector"]]
            f["pares"] = {c: num(secv[c].median()) for c in ["pe", "pe_fwd", "ev_ebitda", "ps", "fcf_yield"]}
            f["pares"]["n"] = int(len(secv))
            f["actualizado"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes")
            (OUT / f"{t}.json").write_text(json.dumps(f, ensure_ascii=False, default=lambda o: None, separators=(",", ":")).replace("NaN", "null"))
        elif (OUT / f"{t}.json").exists():
            try:
                f = json.loads((OUT / f"{t}.json").read_text())
                f["notas"] = nt
                f["ciclo_val"] = ciclo.get(t)
                f["margen_hist"] = mhist.get(t)
                (OUT / f"{t}.json").write_text(json.dumps(f, ensure_ascii=False, default=lambda o: None, separators=(",", ":")).replace("NaN", "null"))
            except Exception as e:
                print(f"{t}: no se pudo actualizar la nota de la ficha ({e})")
    (DATA / "empresas.json").write_text(json.dumps({"actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="minutes"), "ccl": ccl,
                                                    "empresas": sal}, ensure_ascii=False, default=lambda o: None, separators=(",", ":")).replace("NaN", "null"))
    print(f"empresas: {len(sal)}; fichas: {len(fichas)}")


if __name__ == "__main__":
    main()
