import json
import sys
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import modelo as M

DATA = M.DATA


def fund(u, fe):
    lim = (fe - pd.Timedelta(days=60)).strftime("%Y-%m")
    an = [a for a in u["an"] if a.get("cierre") and a["cierre"] <= lim and a.get("ventas") and a.get("fcf") is not None]
    fcf = an[-1]["fcf"] / an[-1]["ventas"] if an else None
    lim2 = (fe - pd.Timedelta(days=45)).strftime("%Y-%m")
    tr = [q for q in u["tr"] if q["trimestre"] <= lim2 and q.get("ventas") and q.get("ebit") is not None][-4:]
    eb = sum(q["ebit"] for q in tr) / sum(q["ventas"] for q in tr) if len(tr) == 4 else (an[-1].get("m_ebit") if an else None)
    tf = [q for q in u["tr"] if q["trimestre"] <= lim2 and q.get("ventas") and q.get("fcf") is not None][-4:]
    if len(tf) == 4:
        fcf = sum(q["fcf"] for q in tf) / sum(q["ventas"] for q in tf)
    return fcf, eb


def main():
    P = pd.read_csv(DATA / "precios_semanales.csv", index_col=0, parse_dates=True)
    E = json.loads((DATA / "empresas.json").read_text(encoding="utf-8"))["empresas"]
    U = {}
    for x in E:
        if x.get("tipo") in ("banco", "cripto", "etf") or x["ticker"] not in P.columns:
            continue
        p = DATA / "fichas" / f"{x['byma']}.json"
        if not p.exists():
            p = DATA / "fichas" / f"{x['ticker']}.json"
        sol = (x.get("notas") or {}).get("solidez")
        if not p.exists() or sol is None:
            continue
        f = json.loads(p.read_text(encoding="utf-8"))
        U[x["byma"]] = {"t": x["ticker"], "sec": x.get("sector"), "sol": sol, "an": f.get("anual") or [], "tr": f.get("trimestral") or []}
    act, desde = {}, {}
    for fe in P.loc[P.index[-1] - pd.Timedelta(days=500):].index:
        s = P.loc[:fe]
        D = {}
        for b, u in U.items():
            c = s[u["t"]].dropna()
            if len(c) < 40:
                continue
            fcf, eb = fund(u, fe)
            if fcf is None:
                continue
            px = c.iloc[-1]
            D[b] = {"fcf": fcf, "ebit": eb, "sol": u["sol"], "d200": px / c.iloc[-40:].mean() - 1,
                    "d50": px / c.ewm(span=10).mean().iloc[-1] - 1, "rev": 0.0, "sec": u["sec"]}
        for t, tp in list(act.items()):
            d = D.get(t)
            if d is None:
                continue
            sigue = M.sigue_ow(d, M.SALE_OW) if tp == "OW" else not (d["fcf"] >= M.SALE_UW["fcf"] or d["sol"] >= M.SALE_UW["sol"] or d["d200"] >= M.SALE_UW["d200"])
            if not sigue:
                del act[t]
                desde.pop(t, None)
        for t, d in D.items():
            if t in act:
                continue
            if M.cumple_ow(d, M.ENTRA_OW):
                tp = "OW"
            elif d["fcf"] < M.ENTRA_UW["fcf"] and d["sol"] < M.ENTRA_UW["sol"] and d["d200"] < M.ENTRA_UW["d200"]:
                tp = "UW"
            else:
                continue
            if sum(1 for k, v in act.items() if v == tp and U[k]["sec"] == d["sec"]) < M.TOPE:
                act[t], desde[t] = tp, str(fe.date())
    out = {"fecha": str(P.index[-1].date()), "OW": {}, "UW": {}}
    for x in M.leer():
        if x.get("hasta") or act.get(x["ticker"]) != x["tipo"]:
            continue
        if desde[x["ticker"]] < x["desde"]:
            out[x["tipo"]][x["ticker"]] = desde[x["ticker"]]
    (DATA / "reconstruccion.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"Reconstrucción: {out}")


if __name__ == "__main__":
    main()
