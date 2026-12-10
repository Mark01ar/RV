import json
import datetime as dt
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
SALIDA = DATA / "seguimiento.json"


def r(x, d=4):
    try:
        x = float(x)
    except (TypeError, ValueError):
        return None
    return round(x, d) if np.isfinite(x) else None


def fotos():
    out = []
    for p in sorted((DATA / "snapshots").glob("foto_*.csv.gz")):
        d = pd.read_csv(p, usecols=lambda c: c in ("ticker", "fecha", "precio_usd", "s_total"))
        if d.empty or "s_total" not in d:
            continue
        f = pd.Timestamp(p.name[5:15])
        d = d.dropna(subset=["precio_usd"]).set_index("ticker")
        out.append((f, d))
    return out


def notas():
    out = []
    for p in sorted((DATA / "snapshots").glob("nota_*.csv")):
        d = pd.read_csv(p)
        d = d.dropna(subset=["precio_usd", "general"]).set_index("ticker")
        if not d.empty:
            out.append((pd.Timestamp(p.name[5:15]), d))
    return out


def guardar_nota(hoy, fhoy):
    previas = [pd.Timestamp(p.name[5:15]) for p in (DATA / "snapshots").glob("nota_*.csv")]
    if previas and max(previas) > fhoy - pd.Timedelta(days=6):
        return
    E = json.loads((DATA / "empresas.json").read_text(encoding="utf-8"))
    filas = [{"ticker": x.get("ticker"), "general": (x.get("notas") or {}).get("general"), "precio_usd": hoy.get(x.get("ticker"))} for x in E.get("empresas", [])]
    d = pd.DataFrame(filas).dropna()
    if len(d) >= 25:
        d.to_csv(DATA / "snapshots" / f"nota_{fhoy:%Y-%m-%d}.csv", index=False)


def nota_previa(ns):
    E = json.loads((DATA / "empresas.json").read_text(encoding="utf-8"))
    f0 = pd.Timestamp(str(E.get("actualizado", ""))[:10] or None)
    prev = [(f, d) for f, d in ns if pd.notna(f0) and f < f0]
    if not prev:
        return None
    f, d = prev[-1]
    return {"fecha": f.strftime("%Y-%m-%d"), "notas": {t: round(float(v), 1) for t, v in d["general"].items()}}


def precios_hoy():
    t = json.loads((DATA / "tecnico.json").read_text(encoding="utf-8"))
    px = {k: v["precio"] for k, v in t["tickers"].items() if v.get("precio")}
    fechas = pd.Series([v["fecha"] for v in t["tickers"].values()]).value_counts()
    return px, pd.Timestamp(fechas.index[0])


def quintiles(s):
    s = s.dropna()
    if len(s) < 25:
        return None
    return pd.qcut(s.rank(method="first", ascending=False), 5, labels=[1, 2, 3, 4, 5])


def precio_en(serie, f):
    s = serie[serie.index <= f]
    return float(s.iloc[-1]) if len(s) else np.nan


def ranking(fs, hoy, fhoy, col):
    w = pd.read_csv(DATA / "precios_semanales.csv", index_col=0, parse_dates=True)
    spy_s = w["SPY"].dropna() if "SPY" in w.columns else pd.Series(dtype=float)
    tramos = []
    for i, (f, d) in enumerate(fs):
        if i + 1 < len(fs):
            f2, d2 = fs[i + 1]
            p2 = d2["precio_usd"]
        else:
            f2, p2 = fhoy, pd.Series(hoy)
        if f2 <= f:
            continue
        q = quintiles(d[col])
        if q is None:
            continue
        ret = (p2.reindex(d.index) / d["precio_usd"] - 1).replace([np.inf, -np.inf], np.nan)
        ret = ret[ret.abs() < 1.5]
        g = ret.groupby(q.reindex(ret.index)).mean()
        s0 = precio_en(spy_s, f)
        s1 = hoy.get("SPY") if i + 1 >= len(fs) and hoy.get("SPY") else precio_en(spy_s, f2)
        spy = s1 / s0 - 1 if s0 and np.isfinite(s0) and np.isfinite(s1) else None
        tod = ret.mean()
        tramos.append({"desde": f.strftime("%Y-%m-%d"), "hasta": f2.strftime("%Y-%m-%d"),
                       "q": {str(k): r(v) for k, v in g.items()}, "spy": r(spy), "todas": r(tod), "n": int(ret.notna().sum())})
    acum = {str(k): 1.0 for k in range(1, 6)}
    acum["spy"] = 1.0
    acum["todas"] = 1.0
    serie = [{"f": tramos[0]["desde"], **{k: 0.0 for k in acum}}] if tramos else []
    for t in tramos:
        for k in range(1, 6):
            v = t["q"].get(str(k))
            if v is not None:
                acum[str(k)] *= 1 + v
        for k in ("spy", "todas"):
            if t[k] is not None:
                acum[k] *= 1 + t[k]
        serie.append({"f": t["hasta"], **{k: r(v - 1) for k, v in acum.items()}})
    semanas = [t["q"].get("1", 0) - t["q"].get("5", 0) for t in tramos if t["q"].get("1") is not None and t["q"].get("5") is not None]
    gana = sum(1 for x in semanas if x > 0)
    return {"tramos": tramos, "serie": serie, "acumulado": {k: r(v - 1) for k, v in acum.items()},
            "semanas": len(semanas), "semanas_mejor_gana": gana}


def ideas(hoy, fhoy):
    p = DATA / "ideas.csv"
    if not p.exists():
        return []
    w = pd.read_csv(DATA / "precios_semanales.csv", index_col=0, parse_dates=True)
    out = []
    for _, x in pd.read_csv(p).iterrows():
        t, tipo, desde = str(x["ticker"]), str(x["tipo"]).upper(), pd.Timestamp(x["desde"])
        if t not in w.columns or "SPY" not in w.columns:
            continue
        s = w[t].dropna()
        sp = w["SPY"].dropna()
        b = s[s.index <= desde + pd.Timedelta(days=6)]
        bs = sp[sp.index <= desde + pd.Timedelta(days=6)]
        if not len(b) or not len(bs):
            continue
        hasta = str(x.get("hasta") or "").strip()
        if hasta and hasta != "nan":
            fin = pd.Timestamp(hasta)
            e1, es = s[s.index <= fin + pd.Timedelta(days=6)], sp[sp.index <= fin + pd.Timedelta(days=6)]
            if not len(e1) or not len(es):
                continue
            p1, s1 = e1.iloc[-1], es.iloc[-1]
        else:
            fin = None
            p1 = hoy.get(t) or s.iloc[-1]
            s1 = hoy.get("SPY") or sp.iloc[-1]
        ret, rs = p1 / b.iloc[-1] - 1, s1 / bs.iloc[-1] - 1
        fav = (ret - rs) if tipo == "OW" else (rs - ret)
        out.append({"ticker": t, "tipo": tipo, "desde": desde.strftime("%Y-%m-%d"), "ret": r(ret), "spy": r(rs), "a_favor": r(fav),
                    "dias": int(((fin or fhoy) - desde).days), "cerrada": fin.strftime("%Y-%m-%d") if fin is not None else None})
    return out


def modelo(hoy, fhoy):
    p = DATA / "modelo.csv"
    if not p.exists():
        return []
    E = {x.get("byma"): x for x in json.loads((DATA / "empresas.json").read_text(encoding="utf-8")).get("empresas", [])}
    out = []
    for _, x in pd.read_csv(p, dtype={"hasta": str}).iterrows():
        t = str(x["ticker"])
        tk = (E.get(t) or {}).get("ticker") or t
        px0, sp0 = float(x["px"]), float(x["spy"])
        cerrada = isinstance(x.get("hasta"), str) and x["hasta"].strip() not in ("", "nan")
        if cerrada:
            px1, sp1 = float(x["px_fin"]), float(x["spy_fin"])
        else:
            px1, sp1 = hoy.get(tk), hoy.get("SPY")
        if not px1 or not sp1:
            continue
        ret, rs = px1 / px0 - 1, sp1 / sp0 - 1
        fav = (ret - rs) if x["tipo"] == "OW" else (rs - ret)
        fin = pd.Timestamp(x["hasta"]) if cerrada else fhoy
        out.append({"ticker": t, "nombre": (E.get(t) or {}).get("nombre"), "tipo": x["tipo"], "desde": str(x["desde"]), "ret": r(ret), "spy": r(rs),
                    "a_favor": r(fav), "dias": int((fin - pd.Timestamp(x["desde"])).days), "cerrada": x["hasta"] if cerrada else None})
    return out


def historia(ns):
    if not ns:
        return None
    fechas = [f.strftime("%Y-%m-%d") for f, _ in ns]
    tk = sorted(set().union(*[set(d.index) for _, d in ns]))
    notas = {t: [round(float(d["general"][t]), 1) if t in d.index else None for _, d in ns] for t in tk}
    return {"fechas": fechas, "notas": notas}


def main():
    fs = fotos()
    hoy, fhoy = precios_hoy()
    guardar_nota(hoy, fhoy)
    ns = notas()
    rf = ranking(fs, hoy, fhoy, "s_total") if fs else {}
    rl = ranking(ns, hoy, fhoy, "general") if ns else {}
    usa_lista = bool(rl.get("tramos"))
    rk = rl if usa_lista else rf
    ids = ideas(hoy, fhoy)
    mod = modelo(hoy, fhoy)
    res = {"actualizado": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "precios_al": fhoy.strftime("%Y-%m-%d"),
           "inicio": (ns if usa_lista else fs)[0][0].strftime("%Y-%m-%d") if (ns if usa_lista else fs) else None, "fotos": len(ns if usa_lista else fs),
           "fuente": "lista" if usa_lista else "factores", "lista_desde": ns[0][0].strftime("%Y-%m-%d") if ns else None, "ranking": rk, "factores": rf, "modelo": mod, "ideas": ids, "nota_previa": nota_previa(ns), "historia": historia(ns)}
    SALIDA.write_text(json.dumps(res, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    a = rk.get("acumulado", {})
    print(f"fotos {len(fs)} | mejor 20% {a.get('1')} | peor 20% {a.get('5')} | SPY {a.get('spy')} | ideas {len(ids)}")


if __name__ == "__main__":
    main()
