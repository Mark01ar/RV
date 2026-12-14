import os, sys, json
os.environ["PUB_OUT"] = "tmp/out"
sys.path.insert(0, "scripts")
import publicar
publicar.OUT.mkdir(parents=True, exist_ok=True)
publicar.mensuales()
d = json.load(open("tmp/out/precios_mensuales.json"))
with open("tmp/out/resumen.txt", "w") as o:
    print("fechas", d["fechas"], file=o)
    print("n", len(d["precios"]), "tipos", {k: list(d["tipos"].values()).count(k) for k in set(d["tipos"].values())}, file=o)
    print("sin_datos", d["sin_datos"], file=o)
    for t in ("SPY", "QQQ", "YPFD", "GGAL", "AAPL", "GLD", "NVDA", "BRKB"):
        print(t, d["precios"].get(t), file=o)
    print("huecos", {t: sum(v is None for v in x) for t, x in d["precios"].items() if None in x}, file=o)
    for c in d["cambios_ratio"]:
        print(c, file=o)
