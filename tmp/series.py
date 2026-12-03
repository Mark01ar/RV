import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

AQUI = Path(__file__).resolve().parent
OUT = AQUI / "out"
OUT.mkdir(exist_ok=True)
UMBRAL = 0.08


def bajar(tks):
    cache = OUT / "diario.pkl"
    if cache.exists():
        return pd.read_pickle(cache)
    c, v = [], []
    for i in range(0, len(tks), 30):
        lote = tks[i:i + 30]
        d = None
        for _ in range(3):
            try:
                d = yf.download(lote, start="2013-01-01", interval="1d", auto_adjust=True, progress=False, threads=False, group_by="column")
                break
            except Exception:
                time.sleep(10)
        if d is None or d.empty:
            continue
        cc, vv = d["Close"], d["Volume"]
        if isinstance(cc, pd.Series):
            cc, vv = cc.to_frame(lote[0]), vv.to_frame(lote[0])
        c.append(cc)
        v.append(vv)
    out = {"c": pd.concat(c, axis=1), "v": pd.concat(v, axis=1)}
    pd.to_pickle(out, cache)
    return out


def tramos(px, vn, fechas):
    p = px.values
    idx = px.index
    fset = set(fechas)
    estado, ext, iext = None, p[0], 0
    piso_actual = 0
    prev_sube = None
    res = {}
    for i in range(1, len(p)):
        x = p[i]
        if np.isnan(x):
            continue
        if estado is None:
            if x >= ext * (1 + UMBRAL):
                estado, ext, iext = "up", x, i
            elif x <= ext * (1 - UMBRAL):
                estado, ext, iext = "down", x, i
        elif estado == "up":
            if x > ext:
                ext, iext = x, i
            elif x <= ext * (1 - UMBRAL):
                prev_sube = (piso_actual, iext)
                estado, ext, iext = "down", x, i
        else:
            if x < ext:
                ext, iext = x, i
            elif x >= ext * (1 + UMBRAL):
                piso_actual = iext
                estado, ext, iext = "up", x, i
        if idx[i] in fset and estado == "up" and prev_sube is not None and i - piso_actual >= 10:
            a, b = prev_sube
            v_prev = np.nanmean(vn[a + 1:b + 1]) if b > a else np.nan
            v_cur = np.nanmean(vn[piso_actual + 1:i + 1])
            if np.isfinite(v_prev) and np.isfinite(v_cur) and v_prev > 0:
                res[idx[i]] = v_cur / v_prev
    return res


def resumen(nombre, s, L):
    r = s.dropna()
    if len(r) < 24:
        L.append(f"  {nombre:58s} pocos meses ({len(r)})")
        return
    t = r.mean() / (r.std() / np.sqrt(len(r)))
    L.append(f"  {nombre:58s} {r.mean()*100:+6.2f}%  t={t:+5.1f}  meses {len(r):3d}  positivo {(r>0).mean()*100:3.0f}%")


def main():
    u = json.loads((AQUI / "universo.json").read_text(encoding="utf-8"))
    tks = sorted({x["ticker"] for x in u["tickers"] if x.get("ticker")})
    D = bajar(tks)
    C, V = D["c"].sort_index(), D["v"].sort_index()
    C = C.loc[:, C.notna().sum() > 500]
    V = V.reindex(columns=C.columns)
    V = V.where(V > 0)
    base = V.rolling(252, min_periods=150).mean().shift(1)
    vn = V / base
    me = C.resample("ME").last().index
    me = [C.index[C.index <= f][-1] for f in me if (C.index <= f).any()]
    me = [f for f in me if f >= pd.Timestamp("2014-06-30")]
    pm = C.reindex(me)
    f1 = pm.shift(-1) / pm - 1
    f3 = pm.shift(-3) / pm - 1
    f1 = f1.sub(f1.mean(axis=1), axis=0)
    f3 = f3.sub(f3.mean(axis=1), axis=0)
    mom = pm.shift(1) / pm.shift(12) - 1
    vr3 = (V.rolling(63, min_periods=40).mean() / V.rolling(252, min_periods=150).mean()).reindex(me)
    vsp = (V.rolling(5).mean() / base).reindex(me)
    r = C.pct_change(fill_method=None)
    vu = V.where(r > 0, 0).rolling(50, min_periods=35).sum()
    vd = V.where(r < 0, 0).rolling(50, min_periods=35).sum()
    ud = np.log((vu / vd).replace([np.inf, 0], np.nan)).reindex(me)
    leg = {}
    for t in C.columns:
        s = C[t].dropna()
        if len(s) < 300:
            continue
        leg[t] = tramos(s, vn[t].reindex(s.index).values, me)
    LG = pd.DataFrame(leg).reindex(me)
    L = ["Prueba de volumen en CEDEARs (datos de EE.UU.), meses " + f"{me[0]:%Y-%m} a {me[-4]:%Y-%m}, {C.shape[1]} acciones",
         "Rinde = exceso contra el promedio de todas ese mes. t>2,5 para tomarlo en serio (se prueban muchas cosas a la vez).", ""]

    def quint(sig, fw, msk=None):
        out = {}
        for f in me[:-3]:
            x = sig.loc[f]
            if msk is not None:
                x = x.where(msk.loc[f])
            x = x.dropna()
            y = fw.loc[f].reindex(x.index)
            ok = y.notna()
            x, y = x[ok], y[ok]
            if len(x) < 25:
                continue
            q = pd.qcut(x.rank(method="first"), 5, labels=False)
            out[f] = y[q == 4].mean() - y[q == 0].mean()
        return pd.Series(out)

    def cada3(s):
        return s.iloc[::3]

    L.append("## 1. Tu idea: suba actual con menos volumen que la suba anterior (tramos de 8%, volumen relativo a su año)")
    for nom, fw, step in (("1 mes", f1, False), ("3 meses", f3, True)):
        g = {"menos (<0,8x)": {}, "parecido": {}, "más (>1,2x)": {}}
        for f in me[:-3]:
            x = LG.loc[f].dropna()
            y = fw.loc[f].reindex(x.index)
            ok = y.notna()
            x, y = x[ok], y[ok]
            if len(x) < 8:
                continue
            for k, m_ in (("menos (<0,8x)", x < 0.8), ("parecido", (x >= 0.8) & (x <= 1.2)), ("más (>1,2x)", x > 1.2)):
                if m_.sum() >= 2:
                    g[k][f] = y[m_].mean()
        for k in g:
            s = pd.Series(g[k])
            resumen(f"{nom} · suba con volumen {k}", cada3(s) if step else s, L)
        a, b = pd.Series(g["menos (<0,8x)"]), pd.Series(g["más (>1,2x)"])
        d = (a - b).dropna()
        resumen(f"{nom} · diferencia menos − más volumen", cada3(d) if step else d, L)
    n_ev = LG.notna().sum().sum()
    L.append(f"  (casos: {int(n_ev)} acción-mes en suba con una suba previa para comparar)")
    L.append("")
    L.append("## 2. Volumen de los últimos 3 meses contra su año (alto − bajo, quintiles)")
    resumen("todas · 1 mes", quint(vr3, f1), L)
    resumen("todas · 3 meses", cada3(quint(vr3, f3)), L)
    mw = mom.rank(axis=1, pct=True) >= 0.7
    resumen("solo las que vienen subiendo (30% mejor momentum) · 1 mes", quint(vr3, f1, mw), L)
    resumen("solo las que vienen subiendo · 3 meses", cada3(quint(vr3, f3, mw)), L)
    L.append("")
    L.append("## 3. Pico de volumen en la última semana (alto − bajo)")
    resumen("1 mes", quint(vsp, f1), L)
    resumen("3 meses", cada3(quint(vsp, f3)), L)
    L.append("")
    L.append("## 4. Volumen en días de suba contra días de baja, 50 ruedas (más en subas − más en bajas)")
    resumen("1 mes", quint(ud, f1), L)
    resumen("3 meses", cada3(quint(ud, f3)), L)
    resumen("solo las que vienen subiendo · 1 mes", quint(ud, f1, mw), L)
    L.append("")
    L.append("## Por mitades (1 mes, alto − bajo)")
    for nom, sig in (("2. volumen 3m vs año", vr3), ("3. pico semanal", vsp), ("4. subas vs bajas", ud)):
        s = quint(sig, f1)
        a, b = s[s.index < "2020-01-01"], s[s.index >= "2020-01-01"]
        L.append(f"  {nom:24s} 2014-2019: {a.mean()*100:+.2f}% (t {a.mean()/(a.std()/np.sqrt(len(a))):+.1f}) | 2020-2026: {b.mean()*100:+.2f}% (t {b.mean()/(b.std()/np.sqrt(len(b))):+.1f})")
    rng = np.random.default_rng(1)
    falsos = []
    for _ in range(40):
        z = pd.DataFrame(rng.normal(size=vr3.shape), index=vr3.index, columns=vr3.columns).where(vr3.notna())
        s = quint(z, f1)
        falsos.append(abs(s.mean() / (s.std() / np.sqrt(len(s)))))
    L.append(f"\nControl con señales al azar (40 pruebas): |t| máximo {max(falsos):.1f}, promedio {np.mean(falsos):.1f}")
    (OUT / "resumen.txt").write_text("\n".join(L), encoding="utf-8")
    print("\n".join(L))


if __name__ == "__main__":
    main()
