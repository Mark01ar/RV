import yfinance as yf
from pathlib import Path
out = []
for t in ["TSM", "AMD", "NIO"]:
    k = yf.Ticker(t)
    for nombre in ["quarterly_income_stmt", "income_stmt"]:
        df = getattr(k, nombre)
        out.append(f"{t} {nombre}: " + " | ".join(df.index))
        r = [i for i in df.index if "evenue" in i or "Sales" in i]
        for i in r:
            out.append(f"   {i}: {list(df.loc[i].values[:3])}")
Path("tmp/out").mkdir(parents=True, exist_ok=True)
Path("tmp/out/resumen.txt").write_text("\n".join(out))
