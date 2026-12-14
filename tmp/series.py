import os, sys, json
os.environ["PUB_OUT"] = "tmp/out"
sys.path.insert(0, "scripts")
import publicar
publicar.OUT.mkdir(parents=True, exist_ok=True)
publicar.mensuales()
d = json.load(open("tmp/out/precios_mensuales.json"))
with open("tmp/out/resumen.txt", "w") as o:
    print("fechas", d["fechas"][0], d["fechas"][-3:], len(d["fechas"]), file=o)
    print("n", len(d["precios"]), {k: list(d["tipos"].values()).count(k) for k in set(d["tipos"].values())}, file=o)
    print("largos", {len(v) for v in d["precios"].values()}, file=o)
    print("sin_datos", len(d["sin_datos"]), d["sin_datos"], file=o)
    print("completos", sum(None not in v for v in d["precios"].values()), file=o)
    print("desde_nov25", sorted(t for t, v in d["precios"].items() if None in v and v[11] is not None and v[10] is None), file=o)
    print("otros_huecos", {t: sum(x is None for x in v) for t, v in d["precios"].items() if None in v and not (v[11] is not None and v[10] is None)}, file=o)
    for c in d["cambios_ratio"]:
        print(c, file=o)
    print("SUF", sorted(t for t in d["precios"] if t[-1:] in "CD"), file=o)
