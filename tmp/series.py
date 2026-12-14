import requests, json
from pathlib import Path
W = {"User-Agent": "Mozilla/5.0"}
out = []
for s in ["GLD", "RSP", "XLK", "XLV", "SPY"]:
    try:
        r = requests.get(f"https://data912.com/historical/cedears/{s}", headers=W, timeout=40)
        out.append(f"{s} {r.status_code} {r.text[:200]}")
    except Exception as e:
        out.append(f"{s} ERR {e}")
live = requests.get("https://data912.com/live/arg_cedears", headers=W, timeout=40).json()
syms = sorted(x.get("symbol") for x in live if isinstance(x, dict))
out.append("live n=%d" % len(syms))
out.append("match " + str([x for x in syms if any(x.startswith(p) for p in ("GLD","RSP","XL","SPY"))]))
Path("tmp/out").mkdir(parents=True, exist_ok=True)
Path("tmp/out/resumen.txt").write_text("\n".join(out))
