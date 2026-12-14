import requests, json, time, datetime
o=open("tmp/out/resumen.txt","w")
def p(*a): print(*a,file=o,flush=True)
H={"User-Agent":"Mozilla/5.0","Content-Type":"application/json"}
B="https://open.bymadata.com.ar/vanoms-be-core/rest/api/bymadata/free/chart/historical-series/history"
f0=int(time.mktime((2024,12,1,0,0,0,0,0,0))); f1=int(time.time())
for s in ["SPY 24HS","ANET 24HS","GLD 24HS","NVDA 24HS","YPFD 24HS","SPY"]:
    try:
        r=requests.get(B,params={"symbol":s,"resolution":"D","from":f0,"to":f1},headers=H,timeout=60)
        d=r.json(); p(s,r.status_code,str(d)[:200])
        if isinstance(d,dict) and d.get("t"):
            ts=[datetime.datetime.utcfromtimestamp(x).strftime("%Y-%m-%d") for x in d["t"]]
            p(" n",len(ts),ts[0],ts[-1],[(a,b) for a,b in zip(ts,d["c"]) if a.startswith("2026-05-2")])
    except Exception as e: p(s,"ERR",repr(e)[:300])
import yfinance as yf
for t in ["NFLX","XLE","DD","HUT","HWM"]:
    try: p(t,"splits",{str(k)[:10]:v for k,v in yf.Ticker(t).splits.tail(3).items()})
    except Exception as e: p(t,"ERR",e)
