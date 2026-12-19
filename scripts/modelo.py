import csv
import json
import pandas as pd
import sys
import datetime as dt
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
DATA = RAIZ / "data"
ARCH = DATA / "modelo.csv"
TOPE = 4

ENTRA_OW = {"fcf": 0.20, "ebit": 0.20, "sol": 6.5, "d200": 0.0, "d50": -0.05, "rev": 0.0}
SALE_OW = {"fcf": 0.15, "ebit": 0.15, "sol": 5.5, "d200": -0.05, "d50": -0.10, "rev": -0.03}
ENTRA_UW = {"fcf": 0.05, "sol": 4.0, "d200": 0.0, "rev": 0.0}
SALE_UW = {"fcf": 0.10, "sol": 5.0, "d200": 0.05, "rev": 0.02}


def leer():
    if not ARCH.exists():
        return []
    with ARCH.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def escribir(filas):
    with ARCH.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["ticker", "tipo", "desde", "px", "spy", "hasta", "px_fin", "spy_fin", "motivo"])
        w.writeheader()
        for x in filas:
            w.writerow({k: x.get(k, "") for k in w.fieldnames})


def avance_fy(f):
    a, t = f.get("anual") or [], f.get("trimestral") or []
    u = (f.get("ultimo_balance") or {}).get("trimestre") or (t[-1]["trimestre"] if t else None)
    if not u:
        return None
    c = str((a[-1].get("cierre") if a else None) or "")
    fin = int(c[5:7]) if len(c) >= 7 else 12
    m = int(u[5:7])
    s = ((f.get("analistas") or {}).get("sorpresas") or [{}])[0].get("fecha")
    if s:
        lim = pd.Timestamp(s) - pd.Timedelta(days=10)
        ult = max((pd.Timestamp(year=y, month=mm, day=1) for y in (lim.year - 1, lim.year) for mm in range(1, 13)
                   if (mm - fin) % 3 == 0 and pd.Timestamp(year=y, month=mm, day=1) <= lim), default=None)
        if ult is not None and ult > pd.Timestamp(u + "-01"):
            m = ult.month
    return ((m - fin) % 12) / 12


def revision(f, base):
    a = f.get("analistas") or {}
    r0, r1, w = a.get("rev_0y_90"), a.get("rev_+1y_90"), avance_fy(f)
    if r1 is not None and (base == "no_recurrente" or r0 is None or abs(r0) > 1):
        r = r1
    elif r0 is not None and r1 is not None and w and (a.get("eps_0y") or 0) > 0 and (a.get("eps_+1y") or 0) > 0:
        r = (1 - w) * r0 + w * r1
    else:
        r = r0
    return None if r is None else max(-0.3, min(0.3, r))


def datos(T):
    E = json.loads((DATA / "empresas.json").read_text(encoding="utf-8"))["empresas"]
    out = {}
    for x in E:
        if x.get("tipo") in ("banco", "cripto", "etf"):
            continue
        p = DATA / "fichas" / f"{x['byma']}.json"
        if not p.exists():
            p = DATA / "fichas" / f"{x['ticker']}.json"
        if not p.exists():
            continue
        f = json.loads(p.read_text(encoding="utf-8"))
        cal = (f.get("notas_detalle") or {}).get("calidad") or {}
        t = T.get(x.get("ticker")) or {}
        e50 = ((t.get("ema") or {}).get("50") or {}).get("d")
        d = {"fcf": cal.get("Margen flujo libre"), "ebit": cal.get("Margen EBIT"), "sol": (x.get("notas") or {}).get("solidez"),
             "d200": t.get("d200"), "d50": e50, "rev": revision(f, x.get("base_distorsionada")),
             "nota": (x.get("notas") or {}).get("general"), "sector": x.get("sector"), "px": t.get("precio"),
             "pico": (x.get("ciclo_val") or {}).get("estado") == "pico"}
        if any(d[k] is None for k in ("fcf", "sol", "d200", "rev")):
            continue
        out[x["byma"]] = d
    return out


def cumple_ow(d, r):
    return (d["fcf"] >= r["fcf"] and (d["ebit"] or -1) >= r["ebit"] and d["sol"] >= r["sol"] and d["d200"] >= r["d200"]
            and (d["d50"] if d["d50"] is not None else -1) >= r["d50"] and d["rev"] >= r["rev"] and not d.get("pico"))


def sigue_ow(d, r):
    return not (d["fcf"] < r["fcf"] or (d["ebit"] or -1) < r["ebit"] or d["sol"] < r["sol"] or d["d200"] < r["d200"]
                or (d["d50"] if d["d50"] is not None else -1) < r["d50"] or d["rev"] < r["rev"] or d.get("pico"))


def cumple_uw(d, r):
    return d["fcf"] < r["fcf"] and d["sol"] < r["sol"] and d["d200"] < r["d200"] and d["rev"] < r["rev"]


def sigue_uw(d, r):
    return not (d["fcf"] >= r["fcf"] or d["sol"] >= r["sol"] or d["d200"] >= r["d200"] or d["rev"] >= r["rev"])


def falla_ow(d, r):
    f = []
    if d["fcf"] < r["fcf"]: f.append(["fcf", d["fcf"], r["fcf"]])
    if (d["ebit"] if d["ebit"] is not None else -1) < r["ebit"]: f.append(["ebit", d["ebit"], r["ebit"]])
    if d["sol"] < r["sol"]: f.append(["sol", d["sol"], r["sol"]])
    if d["d200"] < r["d200"]: f.append(["d200", d["d200"], r["d200"]])
    if (d["d50"] if d["d50"] is not None else -1) < r["d50"]: f.append(["d50", d["d50"], r["d50"]])
    if d["rev"] < r["rev"]: f.append(["rev", d["rev"], r["rev"]])
    if d.get("pico"): f.append(["pico", None, None])
    return f


def radar(T=None):
    T = T or json.loads((DATA / "tecnico.json").read_text(encoding="utf-8"))["tickers"]
    activas = {x["ticker"]: x for x in leer() if not x.get("hasta")}
    D = datos(T)
    ow = []
    for t, d in D.items():
        if t in activas:
            continue
        f = falla_ow(d, ENTRA_OW)
        if len(f) != 1:
            continue
        lleno = sum(1 for k, x in activas.items() if x["tipo"] == "OW" and D.get(k, {}).get("sector") == d["sector"]) >= TOPE
        ow.append({"ticker": t, "nota": d["nota"], "sector": d["sector"], "falta": f[0][0], "valor": f[0][1], "pide": f[0][2], "sector_lleno": lleno})
    ow.sort(key=lambda x: -(x["nota"] or 0))
    fechas = [v.get("fecha") for v in T.values() if v.get("fecha")]
    (DATA / "radar.json").write_text(json.dumps({"fecha": max(fechas) if fechas else None, "ow": ow}, ensure_ascii=False), encoding="utf-8")
    print(f"Radar: {[x['ticker'] for x in ow]}")


def main():
    T = json.loads((DATA / "tecnico.json").read_text(encoding="utf-8"))["tickers"]
    fechas = [v.get("fecha") for v in T.values() if v.get("fecha")]
    hoy = max(set(fechas), key=fechas.count) if fechas else dt.date.today().isoformat()
    spy = (T.get("SPY") or {}).get("precio")
    filas = leer()
    activas = {x["ticker"]: x for x in filas if not x.get("hasta")}
    D = datos(T)
    nuevas = {"OW": [], "UW": []}
    for t, x in list(activas.items()):
        d = D.get(t)
        if d is None:
            continue
        ok = sigue_ow(d, SALE_OW) if x["tipo"] == "OW" else sigue_uw(d, SALE_UW)
        if not ok:
            x["hasta"] = hoy
            x["px_fin"] = (d or {}).get("px") or ""
            x["spy_fin"] = spy or ""
            del activas[t]
    for t, d in D.items():
        if t in activas:
            continue
        if cumple_ow(d, ENTRA_OW):
            nuevas["OW"].append(t)
        elif cumple_uw(d, ENTRA_UW):
            nuevas["UW"].append(t)
    for tipo, lista in nuevas.items():
        lista.sort(key=lambda t: (D[t]["nota"] or 0) * (1 if tipo == "OW" else -1), reverse=True)
        for t in lista:
            sec = D[t]["sector"]
            n = sum(1 for k, x in activas.items() if x["tipo"] == tipo and D.get(k, {}).get("sector") == sec)
            if n >= TOPE:
                continue
            if not D[t].get("px") or not spy:
                continue
            fila = {"ticker": t, "tipo": tipo, "desde": hoy, "px": D[t]["px"], "spy": spy, "hasta": "",
                    "motivo": "Cumple el perfil: mucha caja, poca deuda, tendencia firme y estimaciones estables o subiendo" if tipo == "OW"
                    else "Perfil opuesto: poca caja, mucha deuda, tendencia bajista y estimaciones bajando"}
            filas.append(fila)
            activas[t] = fila
    escribir(filas)
    ow = sorted(k for k, x in activas.items() if x["tipo"] == "OW")
    uw = sorted(k for k, x in activas.items() if x["tipo"] == "UW")
    print(f"Modelo: {len(ow)} OW {ow} | {len(uw)} UW {uw}")


if __name__ == "__main__":
    if sys.argv[1:] == ["radar"]:
        radar()
    else:
        main()
        radar()
