import requests, json
W={"User-Agent":"Mozilla/5.0"}
B="https://data912.com"
o=open("tmp/out/resumen.txt","w")
def p(*a): print(*a,file=o,flush=True)
for u in ["/live/arg_cedears","/live/arg_stocks","/live/arg_stocks_general","/live/arg_general"]:
    try:
        r=requests.get(B+u,headers=W,timeout=60);d=r.json()
        p(u,r.status_code,type(d).__name__,len(d) if hasattr(d,'__len__') else '',json.dumps(d[:2] if isinstance(d,list) else d)[:400])
        if isinstance(d,list): p("SYMS",u,",".join(sorted(x.get("symbol","") for x in d)))
    except Exception as e: p(u,"ERR",e)
for u in ["/historical/cedears/SPY","/historical/stocks/YPFD","/historical/cedears/GLD","/historical/stocks/CEPU"]:
    try:
        r=requests.get(B+u,headers=W,timeout=60);d=r.json()
        p(u,r.status_code,len(d),json.dumps(d[:1] if isinstance(d,list) else d)[:300])
        if isinstance(d,list):
            p(" first",d[0].get("date"),"last",d[-1].get("date"))
            p(" mayo",[ (x["date"],x.get("c")) for x in d if str(x.get("date","")).startswith("2026-05-2")])
    except Exception as e: p(u,"ERR",e)
for u in ["/docs","/openapi.json"]:
    try:
        r=requests.get(B+u,headers=W,timeout=60)
        if u=="/openapi.json": p("PATHS",list(r.json().get("paths",{}).keys()))
    except Exception as e: p(u,"ERR",e)
