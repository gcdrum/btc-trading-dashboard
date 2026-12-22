import json, time, urllib.request, datetime, math
from pathlib import Path

def candles(g):
    url=f"https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity={g}"
    req=urllib.request.Request(url,headers={"User-Agent":"BTC-paper-dashboard/1"})
    with urllib.request.urlopen(req,timeout=25) as r:
        a=sorted((x for x in json.load(r) if x[0]+g<=time.time()),key=lambda x:x[0])
    if not a or time.time()-a[-1][0]>2.5*g:
        raise ValueError(f"Stale {g}s candles; count={len(a)}")
    # Keep only the contiguous recent suffix; never fabricate candles.
    tail=[a[-1]]
    for x in reversed(a[:-1]):
        if tail[-1][0]-x[0]!=g: break
        tail.append(x)
    a=list(reversed(tail))
    if len(a)<51:
        raise ValueError(f"Insufficient contiguous {g}s candles: {len(a)}")
    return a

def ema(a,n):
    v=a[0]
    for x in a[1:]: v+=(x-v)*2/(n+1)
    return v

def stats(a):
    c=[x[4] for x in a]
    ds=[y-x for x,y in zip(c,c[1:])][-14:]
    gain=sum(max(d,0) for d in ds); loss=sum(max(-d,0) for d in ds)
    atr=sum(max(y[2]-y[1],abs(y[2]-x[4]),abs(y[1]-x[4])) for x,y in list(zip(a,a[1:]))[-14:])/14
    return {"candle_count":len(c),"ema20":ema(c,20),"ema50":ema(c,50),"ema100":ema(c,100) if len(c)>=100 else None,"ema200":ema(c,200) if len(c)>=200 else None,"rsi_simple":100-100/(1+gain/loss) if loss else (100 if gain else 50),"atr":atr,"macd":ema(c,12)-ema(c,26)}

def analyze():
    a,h=[candles(g) for g in (900,3600)]
    s,hs=map(stats,(a,h))
    try: fs=stats(candles(21600))
    except Exception as exc: fs={"unavailable":str(exc)}
    b,r=a[-2:]; prior=a[-22:-2]; res=max(x[2] for x in prior)
    avg=sum(x[5] for x in prior)/len(prior)
    e=r[4]; stop=min(r[1],res)-s["atr"]*.5
    k=.0055; q=10000/e; financing=10
    risk=q*(e-stop)+q*(e+stop)*k+financing
    target=(3*risk/q+e*(1+k)+financing/q)/(1-k)
    overhead=min((x[2] for x in h[-48:] if x[2]>e),default=math.inf)
    checks={"hourly_uptrend":hs["ema20"]>hs["ema50"] and hs["ema20"]>stats(h[:-1])["ema20"],"rsi":50<=s["rsi_simple"]<=70,"breakout":b[4]>res,"volume":b[5]>avg*1.2,"retest":r[1]<=res+s["atr"]*.3 and r[4]>res,"stop_distance":0<stop<e and stop>e*.92,"target_room":overhead>=target}
    out={"status":"PAPER LONG CANDIDATE" if all(checks.values()) else "WAIT","source":"Coinbase Exchange public closed candles","candle_time":datetime.datetime.fromtimestamp(r[0]+900,datetime.timezone.utc).isoformat(),"last_close":e,"resistance":res,"checks":checks,"indicators":{"15m":s,"1h":hs,"6h":fs},"cost_assumptions":{"fee_and_slippage_per_side_pct":.55,"financing_usd":financing},"limitations":"6h used instead of 4h; RSI is simple rather than Wilder; no order book, funding or backtest yet. No execution."}
    if all(checks.values()):
        out["paper_setup"]={"entry":e,"stop":stop,"target":target,"collateral":1000,"leverage":10,"estimated_loss":risk,"estimated_profit":3*risk,"net_reward_risk":3}
    return out

if __name__=="__main__":
    try: out=analyze()
    except Exception as exc: out={"status":"DATA UNAVAILABLE","error":str(exc)}
    out["timestamp"]=datetime.datetime.now(datetime.timezone.utc).isoformat()
    Path("signal.json").write_text(json.dumps(out,indent=2,allow_nan=False)+"\n")
    print(json.dumps(out,indent=2))
