import traceback
import yfinance as yf
import pandas as pd
from pathlib import Path
out = []
p = lambda *a: out.append(" ".join(str(x) for x in a))
p("yfinance", yf.__version__, "pandas", pd.__version__)
for t in ["TSM", "AMD", "NIO", "MELI", "AAPL"]:
    k = yf.Ticker(t)
    for nombre in ["quarterly_income_stmt", "quarterly_cashflow", "income_stmt", "cashflow"]:
        try:
            df = getattr(k, nombre)
            filas = list(df.index[:6]) if df is not None and not df.empty else []
            p(t, nombre, None if df is None else df.shape, "Total Revenue" in (df.index if df is not None else []), filas)
        except Exception as e:
            p(t, nombre, "ERROR", type(e).__name__, str(e)[:200])
    try:
        df = k.get_income_stmt(freq="quarterly", pretty=True)
        p(t, "get_income_stmt quarterly pretty", df.shape, list(df.index[:4]))
    except Exception as e:
        p(t, "get_income_stmt", "ERROR", type(e).__name__, str(e)[:200])
    try:
        df = k.get_income_stmt(freq="trailing")
        p(t, "trailing", df.shape)
    except Exception as e:
        p(t, "trailing", "ERROR", type(e).__name__, str(e)[:200])
Path("tmp/out").mkdir(parents=True, exist_ok=True)
Path("tmp/out/resumen.txt").write_text("\n".join(out))
print("\n".join(out))
