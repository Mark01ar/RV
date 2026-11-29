import os
import sys
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests
import yfinance as yf

AQUI = Path(__file__).resolve().parent
OUT = AQUI / "out"
OUT.mkdir(exist_ok=True)
REV = [("us-gaap", "Revenues"), ("us-gaap", "RevenueFromContractWithCustomerExcludingAssessedTax"), ("us-gaap", "RevenueFromContractWithCustomerIncludingAssessedTax"),
       ("us-gaap", "SalesRevenueNet"), ("us-gaap", "SalesRevenueGoodsNet"), ("ifrs-full", "Revenue"), ("ifrs-full", "RevenueFromContractsWithCustomers")]
OPI = [("us-gaap", "OperatingIncomeLoss"), ("ifrs-full", "ProfitLossFromOperatingActivities")]
ACT = [("us-gaap", "Assets"), ("ifrs-full", "Assets")]
INICIO = "2014-01-31"


def sesion():
    ua = " ".join(os.environ.get("SEC_UA", "").split())
    if not ua:
        print("Falta el secret SEC_UA")
        sys.exit(0)
    s = requests.Session()
    s.headers.update({"User-Agent": ua, "Accept-Encoding": "gzip, deflate"})
    return s


def unidad(u):
    if "USD" in u:
        return u["USD"]
    return u[sorted(u, key=lambda k: -len(u[k]))[0]] if u else []


def hechos(f, conceptos, dur):
    filas = []
    for pr, (tax, c) in enumerate(conceptos):
        x = f.get(tax, {}).get(c)
        if not x:
            continue
        for v in unidad(x.get("units", {})):
            if v.get("val") is None or not v.get("filed") or not v.get("end"):
                continue
            filas.append({"pr": pr, "start": v.get("start"), "end": v["end"], "val": float(v["val"]), "filed": v["filed"]})
    if not filas:
        return pd.DataFrame()
    d = pd.DataFrame(filas)
    d["end"] = pd.to_datetime(d["end"], errors="coerce")
    d["filed"] = pd.to_datetime(d["filed"], errors="coerce")
    if dur:
        d["start"] = pd.to_datetime(d["start"], errors="coerce")
        d["dias"] = (d["end"] - d["start"]).dt.days
        d = d.dropna(subset=["start", "end", "filed"])
    else:
        d = d.dropna(subset=["end", "filed"])
    d = d.sort_values(["filed", "pr"])
    k = ["start", "end"] if dur else ["end"]
    d = d.groupby(k, as_index=False).first()
    return d


def ttm(d):
    if d.empty:
        return pd.DataFrame(columns=["end", "val", "disp"])
    q = d[(d["dias"] >= 80) & (d["dias"] <= 100)].sort_values("filed").drop_duplicates("end").set_index("end")
    a = d[(d["dias"] >= 350) & (d["dias"] <= 380)].sort_values("filed").drop_duplicates("end").set_index("end")
    qs = {e: (r["val"], r["filed"]) for e, r in q.iterrows()}
    for e, r in a.iterrows():
        if e in qs:
            continue
        prev = [x for x in qs if e - pd.Timedelta(days=330) < x < e - pd.Timedelta(days=20)]
        if len(prev) == 3:
            qs[e] = (r["val"] - sum(qs[x][0] for x in prev), r["filed"])
    out = {}
    ks = sorted(qs)
    for i in range(3, len(ks)):
        w = ks[i - 3:i + 1]
        if (w[-1] - w[0]).days > 300:
            continue
        out[w[-1]] = (sum(qs[x][0] for x in w), max(qs[x][1] for x in w))
    for e, r in a.iterrows():
        if e not in out:
            out[e] = (r["val"], r["filed"])
    if not out:
        return pd.DataFrame(columns=["end", "val", "disp"])
    return pd.DataFrame([(e, v, f) for e, (v, f) in out.items()], columns=["end", "val", "disp"]).sort_values("end")


def fundamentales(t, s, cik):
    for _ in range(3):
        try:
            r = s.get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{int(cik):010d}.json", timeout=60)
            break
        except Exception:
            time.sleep(3)
            r = None
    if r is None or r.status_code != 200:
        return None
    f = r.json().get("facts", {})
    rv, op = ttm(hechos(f, REV, True)), ttm(hechos(f, OPI, True))
    ac = hechos(f, ACT, False)
    if rv.empty or op.empty:
        return None
    m = rv.merge(op, on="end", suffixes=("_r", "_o"))
    m = m[m["val_r"] > 0]
    if m.empty:
        return None
    m["disp"] = m[["disp_r", "disp_o"]].max(axis=1)
    m["marg"] = m["val_o"] / m["val_r"]
    if not ac.empty:
        ac = ac.sort_values("end")[["end", "val"]].rename(columns={"val": "act"})
        m = pd.merge_asof(m.sort_values("end"), ac, on="end", direction="backward", tolerance=pd.Timedelta(days=120))
        m["roa"] = m["val_o"] / m["act"]
    else:
        m["roa"] = np.nan
    m = m.sort_values("end").reset_index(drop=True)
    z, med, sd = [], [], []
    for i, r in m.iterrows():
        h = m[(m["end"] < r["end"]) & (m["end"] >= r["end"] - pd.Timedelta(days=1830))]
        if len(h) >= 4 and (r["end"] - h["end"].min()).days >= 1000:
            md, s_ = h["marg"].median(), h["marg"].std()
            med.append(md)
            sd.append(s_)
            z.append((r["marg"] - md) / max(s_ if s_ == s_ else 0, 0.02))
        else:
            med.append(np.nan)
            sd.append(np.nan)
            z.append(np.nan)
    m["med"], m["sd"], m["z"] = med, sd, z
    m["ticker"] = t
    return m[["ticker", "end", "disp", "marg", "roa", "med", "sd", "z"]]


def bajar(tks):
    out = []
    for i in range(0, len(tks), 40):
        lote = tks[i:i + 40]
        df = None
        for _ in range(3):
            try:
                df = yf.download(lote, start="2012-06-01", interval="1d", auto_adjust=True, progress=False, threads=False, group_by="column")["Close"]
                break
            except Exception:
                time.sleep(10)
        if df is None:
            continue
        if isinstance(df, pd.Series):
            df = df.to_frame(lote[0])
        out.append(df)
    return pd.concat(out, axis=1)


def stats(r, base, spy):
    r = r.dropna()
    if len(r) < 24:
        return None
    b, s_ = base.reindex(r.index), spy.reindex(r.index)
    ex = r - b
    anual = (1 + r).prod() ** (12 / len(r)) - 1
    ab = (1 + b).prod() ** (12 / len(r)) - 1
    asp = (1 + s_.fillna(0)).prod() ** (12 / len(r)) - 1
    t = ex.mean() / (ex.std() / np.sqrt(len(ex))) if ex.std() > 0 else np.nan
    eq = (1 + r).cumprod()
    dd = (eq / eq.cummax() - 1).min()
    return {"meses": len(r), "anual": anual, "vs_univ": anual - ab, "vs_spy": anual - asp, "t": t, "gana": (ex > 0).mean(), "dd": dd}


def bajar_sec(tks):
    s = sesion()
    mapa = {v["ticker"].upper().replace(".", "-"): v["cik_str"] for v in s.get("https://www.sec.gov/files/company_tickers.json", timeout=60).json().values()}
    partes, sin = [], []
    for t in tks:
        c = mapa.get(t)
        if c is None:
            sin.append(t)
            continue
        try:
            m = fundamentales(t, s, c)
        except Exception as e:
            print(t, "error", e)
            m = None
        if m is None or m.empty:
            sin.append(t)
        else:
            partes.append(m)
        time.sleep(0.12)
    F = pd.concat(partes, ignore_index=True)
    F.to_csv(OUT / "fund_hist.csv.gz", index=False)
    print("con fundamentales", F["ticker"].nunique(), "sin", len(sin))
    return F, sin


def main():
    u = json.loads((AQUI / "universo.json").read_text(encoding="utf-8"))
    tks = sorted({x["ticker"] for x in u["tickers"] if x.get("ticker")})
    cache = OUT / "fund_hist.csv.gz"
    if cache.exists():
        F = pd.read_csv(cache, parse_dates=["end", "disp"])
        sin = sorted(set(tks) - set(F["ticker"]))
    else:
        F, sin = bajar_sec(tks)
    px = bajar(tks + ["SPY"])
    pm = px.resample("ME").last()
    ret = pm.pct_change(fill_method=None).shift(-1)
    mom = pm.shift(1) / pm.shift(12) - 1
    meses = pm.index[(pm.index >= INICIO)][:-1]
    filas = []
    for t, g in F.groupby("ticker"):
        if t not in pm.columns:
            continue
        g = g.sort_values("disp")
        g["disp"] = g["disp"].astype("datetime64[ns]")
        d = pd.merge_asof(pd.DataFrame({"fecha": pd.DatetimeIndex(meses).astype("datetime64[ns]")}), g, left_on="fecha", right_on="disp", direction="backward", tolerance=pd.Timedelta(days=200))
        d["ticker"] = t
        filas.append(d)
    P = pd.concat(filas, ignore_index=True).dropna(subset=["marg"])
    P["mom"] = [mom.at[f, t] for f, t in zip(P["fecha"], P["ticker"])]
    P["fwd"] = [ret.at[f, t] for f, t in zip(P["fecha"], P["ticker"])]
    P = P.dropna(subset=["mom", "fwd"])
    P = P[P["fwd"].abs() < 3]
    P["estab"] = -P["sd"]
    port = {k: {} for k in ("Universo", "Momentum (30% mejor)", "Calidad (50% mejor)", "Momentum + calidad", "Momentum + calidad + NO inflada",
                            "Momentum + calidad + inflada", "Momentum + inflada", "Momentum + NO inflada", "Inflada (todas)", "NO inflada (todas)",
                            "Momentum + calidad + NO inflada (z>1)", "Momentum + calidad + inflada (z>1)")}
    cuenta = {k: [] for k in port}
    for f, g in P.groupby("fecha"):
        if len(g) < 40:
            continue
        g = g.copy()
        q = pd.concat([g["roa"].rank(pct=True), g["estab"].rank(pct=True), g["marg"].rank(pct=True)], axis=1).mean(axis=1)
        g["cal"] = q.rank(pct=True)
        g["mo"] = g["mom"].rank(pct=True)
        M, C = g["mo"] >= 0.7, g["cal"] >= 0.5
        I = (g["z"] > 1.5) & (g["marg"] - g["med"] > 0.05)
        I1 = (g["z"] > 1.0) & (g["marg"] - g["med"] > 0.03)
        N, N1 = g["z"].notna() & ~I, g["z"].notna() & ~I1
        sets = {"Universo": g.index == g.index, "Momentum (30% mejor)": M, "Calidad (50% mejor)": C, "Momentum + calidad": M & C,
                "Momentum + calidad + NO inflada": M & C & N, "Momentum + calidad + inflada": M & C & I, "Momentum + inflada": M & I,
                "Momentum + NO inflada": M & N, "Inflada (todas)": I, "NO inflada (todas)": N,
                "Momentum + calidad + NO inflada (z>1)": M & C & N1, "Momentum + calidad + inflada (z>1)": M & C & I1}
        for k, msk in sets.items():
            x = g.loc[np.asarray(msk), "fwd"]
            if len(x) >= 3:
                port[k][f] = x.mean()
                cuenta[k].append(len(x))
    R = pd.DataFrame(port)
    R.to_csv(OUT / "carteras.csv")
    spy = ret["SPY"].reindex(R.index)
    base = R["Universo"]
    L = [f"Meses {R.index.min():%Y-%m} a {R.index.max():%Y-%m} | acciones con datos {P['ticker'].nunique()} | sin datos SEC {len(sin)}",
         "Rebalanceo mensual, peso igual, rinde el mes siguiente. 'vs univ' = contra el promedio de todas las acciones del universo con datos.", ""]
    L.append(f"{'Cartera':48s} {'meses':>5s} {'n prom':>6s} {'anual':>7s} {'vs univ':>8s} {'t':>5s} {'vs SPY':>7s} {'gana':>5s} {'peor caída':>10s}")
    for k in R.columns:
        st = stats(R[k], base, spy)
        if st is None:
            L.append(f"{k:48s} pocos meses")
            continue
        L.append(f"{k:48s} {st['meses']:5d} {np.mean(cuenta[k]):6.1f} {st['anual']*100:6.1f}% {st['vs_univ']*100:+7.1f}% {st['t']:5.1f} {st['vs_spy']*100:+6.1f}% {st['gana']*100:4.0f}% {st['dd']*100:9.1f}%")
    for a, b in (("Momentum + calidad + NO inflada", "Momentum + calidad + inflada"), ("Momentum + NO inflada", "Momentum + inflada"), ("NO inflada (todas)", "Inflada (todas)")):
        d = (R[a] - R[b]).dropna()
        if len(d) > 24:
            L.append(f"\nDiferencia {a} menos {b}: {d.mean()*1200:+.1f}% anual | t={d.mean()/(d.std()/np.sqrt(len(d))):.1f} | meses {len(d)} | gana {(d>0).mean()*100:.0f}%")
    L.append("\n## Por año: Momentum + calidad + NO inflada vs universo | Momentum + calidad vs universo | Momentum + inflada vs universo")
    for a, g in R.groupby(R.index.year):
        def an(k):
            x = g[k].dropna()
            return ((1 + x).prod() - (1 + g["Universo"].reindex(x.index)).prod()) * 100 if len(x) else np.nan
        L.append(f"  {a}: {an('Momentum + calidad + NO inflada'):+6.1f}% | {an('Momentum + calidad'):+6.1f}% | {an('Momentum + inflada'):+6.1f}%")
    L.append("\n## Control: márgenes vs su historia en casos conocidos (z>1,5 = inflada)")
    for t in ("MU", "DELL", "NVDA", "WDC", "INTC", "CAT", "X", "AMD", "AAPL", "MSFT", "COST"):
        g = F[F["ticker"] == t].dropna(subset=["z"]).sort_values("end")
        if g.empty:
            continue
        g = g[g["end"].dt.month.isin([g["end"].dt.month.iloc[-1]])].tail(9)
        L.append(f"  {t}: " + " | ".join(f"{e:%Y}: {m*100:.0f}% (hist {md*100:.0f}%, z {z:+.1f})" for e, m, md, z in zip(g["end"], g["marg"], g["med"], g["z"])))
    L.append(f"\nSin datos SEC: {', '.join(sin)}")
    (OUT / "resumen.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
