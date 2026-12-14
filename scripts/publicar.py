import json
import os
import sys
import time
import datetime as dt
from pathlib import Path

import pandas as pd
import requests

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
OUT = Path(os.environ.get("PUB_OUT") or DATA)
D912 = "https://data912.com"
ADAT = "https://api.argentinadatos.com/v1/cotizaciones/dolares"
DESDE = "2025-01-01"
WEB = {"User-Agent": "Mozilla/5.0"}

TEC_IND = {"Internet Retail"}
TEC_TICK = {"TSLA", "ABNB", "BKNG", "EXPE", "DASH", "UBER", "LYFT"}
NO_TEC_IND = {"Telecom Services"}

ETF_BENCH = {
    "SPY": "spx", "IVV": "spx", "RSP": "spx", "IVE": "spx", "IVW": "spx", "SPHQ": "spx", "VIG": "spx", "ESGU": "spx",
    "SH": "spx", "SPXL": "spx", "QQQ": "ndx", "TQQQ": "ndx", "PSQ": "ndx", "DIA": "dow", "IWM": "russell2000",
    "IJH": "midcap", "EEM": "em", "IEMG": "em", "EWZ": "em", "FXI": "em", "ILF": "em", "EWY": "em",
    "EFA": "desarrollados", "VEA": "desarrollados", "IEUR": "desarrollados", "EWJ": "desarrollados", "BBAX": "desarrollados",
    "BBCA": "desarrollados", "ACWI": "global", "GLD": "oro", "SLV": "plata", "GDX": "oro", "IBIT": "bitcoin", "ETHA": "ethereum",
    "USO": "petroleo", "GSG": "commodities", "CORN": "agro", "SOYB": "agro", "COPX": "commodities", "URA": "commodities",
    "XME": "commodities", "VXX": "vix",
}
ETF_TEC = {"QQQ", "TQQQ", "PSQ", "XLK", "XLC", "SMH", "CIBR", "ARKK", "IGV"}
SERIES = ["SPY", "QQQ", "EEM", "GLD", "DIA", "IWM", "RSP", "XLB", "XLC", "XLE", "XLF", "XLI", "XLK", "XLP", "XLRE", "XLU", "XLV", "XLY"]


def ratio_num(r):
    try:
        a, b = str(r).strip().split(":")
        return round(float(a) / float(b), 4)
    except Exception:
        return None


def grupo_empresa(x):
    if x.get("tipo") == "etf":
        return "tecnologia" if x["byma"] in ETF_TEC else "resto"
    if x.get("byma") in TEC_TICK or x.get("ticker") in TEC_TICK or x.get("industria") in TEC_IND:
        return "tecnologia"
    if x.get("sector_en") in ("Technology", "Communication Services") and x.get("industria") not in NO_TEC_IND:
        return "tecnologia"
    return "resto"


def empresas():
    p = DATA / "empresas.json"
    j = json.loads(p.read_text(encoding="utf-8"))
    for x in j["empresas"]:
        x["ticker_byma"] = x.get("byma")
        x["ratio_num"] = ratio_num(x.get("ratio"))
        x["grupo"] = grupo_empresa(x)
    (OUT / "empresas.json").write_text(json.dumps(j, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"empresas: {len(j['empresas'])} · tecnologia {sum(x['grupo'] == 'tecnologia' for x in j['empresas'])}")


def bench_etf(t):
    if t in ETF_BENCH:
        return ETF_BENCH[t]
    return "sector"


def rend(c):
    c = c.dropna()
    if len(c) < 2:
        return {"r1m": None, "r3m": None, "ytd": None, "r12m": None}
    u = c.iloc[-1]
    def atras(d):
        s = c[c.index <= c.index[-1] - pd.Timedelta(days=d)]
        return round(float(u / s.iloc[-1] - 1), 4) if len(s) else None
    prev = c[c.index < pd.Timestamp(year=c.index[-1].year, month=1, day=1)]
    return {"r1m": atras(30), "r3m": atras(91), "ytd": round(float(u / prev.iloc[-1] - 1), 4) if len(prev) else None, "r12m": atras(365)}


def etfs():
    import yfinance as yf
    u = pd.read_csv(DATA / "universo_rv.csv", dtype=str).fillna("")
    u = u[u["motivo"].str.upper().str.contains("ETF")]
    tick = list(u["ticker_us"])
    px = yf.download(tick, period="2y", interval="1d", auto_adjust=True, progress=False, threads=True)["Close"]
    out = []
    sin_h = []
    for _, r in u.iterrows():
        t = r["ticker_us"]
        h = []
        try:
            th = yf.Ticker(t).funds_data.top_holdings
            if th is not None and not th.empty:
                col = next((c for c in th.columns if "ercent" in c), None)
                for sym, row in th.head(10).iterrows():
                    h.append({"ticker": str(sym), "nombre": str(row.get("Name") or ""), "peso": round(float(row[col]), 4) if col else None})
        except Exception as e:
            print(f"holdings {t}: {e}", file=sys.stderr)
        if not h:
            sin_h.append(t)
        rr = rend(px[t]) if t in px.columns else {"r1m": None, "r3m": None, "ytd": None, "r12m": None}
        out.append({"ticker_byma": r["byma"], "ticker_us": t, "nombre": r["nombre"], "ratio": r["ratio"], "ratio_num": ratio_num(r["ratio"]),
                    "benchmark": bench_etf(t), "grupo": "tecnologia" if t in ETF_TEC else "resto", "holdings": h, **rr})
        time.sleep(0.3)
    (OUT / "etfs.json").write_text(json.dumps({"actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "etfs": out}, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"etfs: {len(out)} · sin holdings: {sin_h}")


def d912(sym):
    for i in range(3):
        try:
            r = requests.get(f"{D912}/historical/cedears/{sym}", headers=WEB, timeout=40)
            if r.ok:
                d = r.json()
                if isinstance(d, dict):
                    d = next((v for v in d.values() if isinstance(v, list)), [])
                df = pd.DataFrame(d)
                cf = next((c for c in ("date", "fecha", "d") if c in df.columns), None)
                cc = next((c for c in ("c", "close", "cierre") if c in df.columns), None)
                if cf and cc:
                    s = pd.Series(pd.to_numeric(df[cc], errors="coerce").values, index=pd.DatetimeIndex(pd.to_datetime(df[cf], errors="coerce")).normalize())
                    return s[~s.index.isna()].dropna().groupby(level=0).last()
        except Exception as e:
            print(f"data912 {sym}: {e}", file=sys.stderr)
        time.sleep(3)
    return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def dolar(casa):
    try:
        d = requests.get(f"{ADAT}/{casa}", headers=WEB, timeout=40).json()
        s = pd.Series({pd.Timestamp(x["fecha"]): x.get("venta") for x in d if x.get("venta")})
        return s.groupby(level=0).last().sort_index()
    except Exception as e:
        print(f"dolar {casa}: {e}", file=sys.stderr)
        return pd.Series(dtype=float, index=pd.DatetimeIndex([]))


def series():
    import yfinance as yf
    usd = yf.download(SERIES, start=DESDE, interval="1d", auto_adjust=False, progress=False, threads=True)["Close"]
    usd.index = pd.to_datetime(usd.index).normalize()
    ars = {t: d912(t) for t in SERIES}
    mep, ccl = dolar("bolsa"), dolar("contadoconliqui")
    ini = pd.Timestamp(DESDE)
    fechas = set(usd.index[usd.index >= ini])
    for s in ars.values():
        fechas |= set(s.index[s.index >= ini])
    fechas = sorted(fechas)
    def lista(s, dec=4):
        s = s.reindex(fechas)
        return [None if pd.isna(v) else round(float(v), dec) for v in s]
    try:
        prev = json.loads((OUT / "series.json").read_text(encoding="utf-8"))
        pf = prev.get("fechas") or []
        for t in SERIES:
            pa = ((prev.get("series") or {}).get(t) or {}).get("ars") or []
            viejo = pd.Series({pd.Timestamp(f): v for f, v in zip(pf, pa) if v is not None}, dtype=float)
            if len(viejo):
                ars[t] = ars[t].combine_first(viejo) if len(ars[t]) else viejo
    except Exception:
        pass
    faltan = [t for t in SERIES if not len(ars[t]) or ars[t].index.max() < max((s.index.max() for s in ars.values() if len(s)), default=pd.Timestamp(DESDE))]
    ref = ars.get("SPY")
    if faltan and ref is not None and len(ref):
        try:
            vivo = {x.get("symbol"): x.get("c") for x in requests.get(f"{D912}/live/arg_cedears", headers=WEB, timeout=40).json() if isinstance(x, dict) and x.get("c")}
            ult = ref.index.max()
            for t in faltan:
                if vivo.get(t):
                    ars[t] = pd.concat([ars[t][ars[t].index != ult], pd.Series({ult: float(vivo[t])})]).sort_index()
        except Exception as e:
            print(f"data912 live: {e}", file=sys.stderr)
    fechas = sorted(set(fechas) | {f for s in ars.values() for f in s.index if f >= ini})
    m, c = lista(mep, 2), lista(ccl, 2)
    canje = [round(b / a - 1, 4) if a and b else None for a, b in zip(m, c)]
    out = {"actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "desde": DESDE,
           "fechas": [f.strftime("%Y-%m-%d") for f in fechas], "mep": m, "ccl": c, "canje": canje,
           "series": {t: {"usd": lista(usd[t]) if t in usd.columns else [None] * len(fechas), "ars": lista(ars[t], 2)} for t in SERIES}}
    (OUT / "series.json").write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    vac = {t: [k for k in ("usd", "ars") if not any(v is not None for v in out["series"][t][k])] for t in SERIES}
    print(f"series: {len(fechas)} fechas desde {out['fechas'][0] if fechas else None} · mep {sum(v is not None for v in m)} · ccl {sum(v is not None for v in c)} · vacías {[(t, v) for t, v in vac.items() if v]}")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    pasos = {"empresas": empresas, "etfs": etfs, "series": series}
    for f in [pasos[a] for a in sys.argv[1:] if a in pasos] or pasos.values():
        try:
            f()
        except Exception as e:
            print(f"{f.__name__}: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
