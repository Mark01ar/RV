import os, sys, json
os.environ["PUB_OUT"] = "tmp/out"
sys.path.insert(0, "scripts")
import publicar as P
P.OUT = P.Path("tmp/out")
P.main()
from pathlib import Path
r = []
e = json.load(open("tmp/out/etfs.json"))
r.append(f"etfs {len(e['etfs'])}")
for x in e["etfs"]:
    r.append(f"{x['ticker_byma']} {x['benchmark']} {x['grupo']} h={len(x['holdings'])} {x['holdings'][:2]} r1m={x['r1m']} ytd={x['ytd']} r12m={x['r12m']}")
s = json.load(open("tmp/out/series.json"))
r.append(f"fechas {len(s['fechas'])} {s['fechas'][:2]} {s['fechas'][-2:]}")
r.append(f"mep {s['mep'][:3]} {s['mep'][-3:]} ccl {s['ccl'][-3:]} canje {s['canje'][-3:]}")
for t, v in s["series"].items():
    nu = sum(x is not None for x in v["usd"]); na = sum(x is not None for x in v["ars"])
    fa = next((s['fechas'][i] for i, x in enumerate(v["ars"]) if x is not None), None)
    r.append(f"{t} usd {nu} ars {na} desde {fa} ult {v['usd'][-3:]} {v['ars'][-3:]}")
Path("tmp/out/resumen.txt").write_text("\n".join(r))
