import csv
import json
import datetime as dt
from pathlib import Path

import modelo

DATA = Path(__file__).resolve().parent.parent / "data"


def leer(p, d=None):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return d


NOMBRES = {"ficha": "la ficha", "fcf": "flujo libre", "sol": "solidez", "d200": "precio contra la MA200", "rev": "revisiones"}


def sin_datos():
    try:
        T = json.loads((DATA / "tecnico.json").read_text(encoding="utf-8"))["tickers"]
        with (DATA / "modelo.csv").open(encoding="utf-8") as fh:
            act = [r for r in csv.DictReader(fh) if not r.get("hasta")]
        faltan = {}
        modelo.datos(T, faltan)
    except Exception as e:
        return [{"byma": "Modelo", "tipo": "sin_datos", "texto": f"No se pudo revisar el Modelo: {e}"}]
    out = []
    for r in act:
        if r["ticker"] in faltan:
            n = [NOMBRES.get(k, k) for k in faltan[r["ticker"]]]
            q = n[0] if len(n) == 1 else ", ".join(n[:-1]) + " y " + n[-1]
            out.append({"byma": r["ticker"], "tipo": "sin_datos", "texto": f"Está en {r['tipo']} en el Modelo pero le falta {q}: el Modelo no la puede revisar y no sale sola"})
    return out


def ratios(E):
    cc = [(x["px_ars"] * x["ratio_num"] / x["precio"], x["byma"]) for x in E if x.get("precio") and x.get("px_ars") and x.get("ratio_num")]
    if len(cc) < 20:
        return []
    med = sorted(c for c, _ in cc)[len(cc) // 2]
    PRE = {x["byma"]: x.get("premio") for x in E}
    return [{"byma": b, "tipo": "ratio", "texto": f"El precio del CEDEAR implica un CCL de {c:,.0f} contra {med:,.0f} del resto: revisar el ratio o qué acción sigue".replace(",", ".")}
            for c, b in cc if abs(c / med - 1) > 0.2 and (PRE.get(b) is None or abs(PRE[b]) > 0.2)]


def main():
    E = leer(DATA / "empresas.json", {}).get("empresas", [])
    H = (leer(DATA / "seguimiento.json", {}) or {}).get("historia") or {}
    hoy = dt.date.today()
    fechas = H.get("fechas") or []
    idx = max((i for i, f in enumerate(fechas) if (hoy - dt.date.fromisoformat(f)).days >= 5), default=None)
    out = []
    for x in E:
        t, b = x["ticker"], x["byma"]
        p = DATA / "fichas" / f"{b}.json"
        if not p.exists():
            p = DATA / "fichas" / f"{t}.json"
        f = leer(p)
        if not f:
            out.append({"byma": b, "tipo": "sin_ficha", "texto": "No tiene ficha"})
            continue
        an, tr = f.get("anual") or [], [q for q in f.get("trimestral") or [] if q.get("ventas")]
        sor = ((f.get("analistas") or {}).get("sorpresas") or [{}])[0].get("fecha")
        reciente = sor and (hoy - dt.date.fromisoformat(sor)).days <= 21
        if sor and tr and (dt.date.fromisoformat(sor) - dt.date.fromisoformat(tr[-1]["trimestre"] + "-01")).days > 125:
            out.append({"byma": b, "tipo": "pendiente", "texto": f"Presentó balance el {sor[8:10]}/{sor[5:7]}, pero las cifras del trimestre todavía no están publicadas: márgenes y ventas son del trimestre anterior"})
        if len(tr) >= 2:
            ds = [(dt.date.fromisoformat(b_["trimestre"] + "-01") - dt.date.fromisoformat(a_["trimestre"] + "-01")).days for a_, b_ in zip(tr[-5:], tr[-4:])]
            if any(d > 120 for d in ds):
                out.append({"byma": b, "tipo": "hueco", "texto": "Falta un trimestre en los últimos 12 meses (se descartó por dato fuera de escala o no se publicó): los márgenes usan el balance anual"})
        cal = (f.get("notas_detalle") or {}).get("calidad") or {}
        u = an[-1] if an else {}
        mc = f.get("mcap") or 0
        if x.get("tipo") == "cripto":
            mc = 0
        if mc > 2e10 and (u.get("m_ebit") or 0) > 0 and cal.get("Margen EBIT") is not None and abs(cal["Margen EBIT"] - u["m_ebit"]) > 0.12:
            out.append({"byma": b, "tipo": "margen", "texto": f"Margen EBIT de 12 meses {cal['Margen EBIT']*100:.0f}% contra {u['m_ebit']*100:.0f}% del último año: verificar si es real"})
        if mc > 2e10 and (u.get("m_fcf") or 0) > 0 and (u.get("m_ebit") or 0) > 0 and cal.get("Margen flujo libre") is not None and abs(cal["Margen flujo libre"] - u["m_fcf"]) > 0.12:
            out.append({"byma": b, "tipo": "margen", "texto": f"Margen de caja de 12 meses {cal['Margen flujo libre']*100:.0f}% contra {u['m_fcf']*100:.0f}% del último año: verificar si es real"})
        if x.get("dato_dudoso"):
            out.append({"byma": b, "tipo": "dudoso", "texto": "Tiene múltiplos con datos dudosos: no se usan en la nota"})
        g = (x.get("notas") or {}).get("general")
        serie = (H.get("notas") or {}).get(t) or []
        if idx is not None and g is not None and idx < len(serie) and serie[idx] is not None and abs(g - serie[idx]) > 0.5 and not reciente:
            out.append({"byma": b, "tipo": "salto", "texto": f"La nota pasó de {serie[idx]:.1f} a {g:.1f} sin balance reciente: revisar qué la movió"})
    out += sin_datos()
    out += ratios(E)
    orden = {"sin_datos": -1, "ratio": -0.5, "salto": 0, "margen": 1, "hueco": 2, "pendiente": 3, "dudoso": 4, "sin_ficha": 5}
    out.sort(key=lambda r: (orden.get(r["tipo"], 9), r["byma"]))
    (DATA / "control.json").write_text(json.dumps({"fecha": hoy.isoformat(), "items": out}, ensure_ascii=False), encoding="utf-8")
    print(f"Control: {len(out)} avisos")


if __name__ == "__main__":
    main()
