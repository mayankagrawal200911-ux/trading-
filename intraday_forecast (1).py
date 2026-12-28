"""Intraday forecast. Run:  python intraday_forecast.py   then open http://localhost:8000"""
import json, math, re, time, urllib.parse, urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

def candles(symbol):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.parse.quote(symbol)}?interval=1m&range=7d"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    r = json.load(urllib.request.urlopen(req, timeout=15))["chart"]["result"][0]
    q, off = r["indicators"]["quote"][0], r["meta"]["gmtoffset"]
    return [dict(t=t, day=(t + off) // 86400, h=h, l=l, c=c, v=v or 0)
            for t, h, l, c, v in zip(r.get("timestamp", []), q["high"], q["low"], q["close"], q["volume"])
            if None not in (h, l, c) and t + 60 <= time.time()]   # skip the unfinished candle

def signals(d):
    """Four strategies per candle, each +1 (up), -1 (down) or 0."""
    out, e9, e21, gain, loss, pv, vol, day = [], d[0]["c"], d[0]["c"], 0, 0, 0, 0, None
    for i, x in enumerate(d):
        c = x["c"]
        if x["day"] != day: pv, vol, day = 0, 0, x["day"]
        e9 += (c - e9) * 2 / 10
        e21 += (c - e21) * 2 / 22
        ch = c - d[i - 1]["c"] if i else 0
        gain += (max(ch, 0) - gain) / 14
        loss += (max(-ch, 0) - loss) / 14
        rsi = 100 * gain / (gain + loss) if gain + loss else 50
        pv += (x["h"] + x["l"] + c) / 3 * x["v"]
        vol += x["v"]
        mom = c - d[max(i - 5, 0)]["c"]
        out.append({
            "EMA 9/21 trend": (e9 > e21) - (e9 < e21),
            "RSI reversal": 1 if rsi < 30 else -1 if rsi > 70 else 0,
            "VWAP position": ((c > pv / vol) - (c < pv / vol)) if vol else 0,
            "5-minute momentum": (mom > 0) - (mom < 0)})
    return out

def pct(a, p):
    return a[min(len(a) - 1, int(p * len(a)))]

def forecast(d, sig, h):
    """Estimate from past moments with the same signals. Tested using only earlier data."""
    seen, every, hits, tested, result = {}, [], 0, 0, None
    at = {x["t"]: x["c"] for x in d}
    pending = []
    for i, x in enumerate(d):
        while pending and pending[0][0] <= x["t"]:
            _, k, r = pending.pop(0)
            seen.setdefault(k, []).append(r); every.append(r)
        key = tuple(sig[i].values())
        pool = seen.get(key, [])
        if len(pool) < 30: pool = every
        future = at.get(x["t"] + h * 60)
        if len(pool) >= 30:
            s = sorted(pool[-600:])
            mid = pct(s, .5)
            if i == len(d) - 1:
                c = x["c"]
                result = dict(price=c * (1 + mid), low=c * (1 + pct(s, .1)), high=c * (1 + pct(s, .9)),
                              up=100 * sum(r > 0 for r in s) / len(s), samples=len(s))
            if future and mid and future != x["c"]:
                tested += 1
                hits += (mid > 0) == (future > x["c"])
        if future: pending.append((x["t"] + h * 60, key, future / x["c"] - 1))
    if result:
        result.update(tested=tested, accuracy=100 * hits / tested if tested else None)
    return result

PAGE = """<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>Intraday forecast</title><style>
:root{color-scheme:light dark;--bg:#f3f6f8;--fg:#132a3a;--line:#c5d2da;--a:#0b6e99}
@media(prefers-color-scheme:dark){:root{--bg:#0f1f2a;--fg:#e4eef3;--line:#31495a;--a:#5cc4ee}}
body{background:var(--bg);color:var(--fg);font:16px system-ui,sans-serif;max-width:760px;margin:auto;padding:16px}
input,button{font:inherit;padding:8px}canvas{width:100%;height:260px}
section{border-top:2px solid var(--line);padding:8px 0}b{font-size:28px;color:var(--a)}</style>
<h1>Intraday forecast</h1>
<form id=f><input id=s value="RELIANCE.NS" aria-label=Symbol> <button>Watch symbol</button></form>
<p id=st>Loading…</p><canvas id=c width=760 height=260></canvas><div id=o></div>
<p>These are statistical estimates, not advice. Accuracy near 50% means no better than a coin toss, and costs are not included.</p>
<script>
let sym=s.value;const n=x=>x.toFixed(2);
async function load(){const want=sym;try{
 const r=await(await fetch('/api?symbol='+encodeURIComponent(want))).json();
 if(want!==sym)return;if(r.error)throw r.error;
 st.textContent=want+': '+n(r.price)+', candle from '+new Date(r.time*1000).toLocaleString()+(r.age>180?'. This data is old (market closed or feed delayed).':'');
 o.innerHTML=r.forecasts.map(([m,f])=>f?`<section><h2>In ${m} minutes</h2><b>${n(f.price)}</b><p>Likely range ${n(f.low)} to ${n(f.high)} (8 in 10 past cases)<br>Price rose in ${f.up.toFixed(0)}% of ${f.samples} similar cases<br>Past direction accuracy: ${f.accuracy==null?'not enough data':f.accuracy.toFixed(1)+'% of '+f.tested+' tests'}</p></section>`:`<section>Not enough data for ${m} minutes.</section>`).join('')
  +'<section><h2>Strategy signals</h2>'+Object.entries(r.signals).map(([k,v])=>k+': '+(v>0?'up':v<0?'down':'neutral')).join('<br>')+'</section>';
 const g=c.getContext('2d'),p=r.closes,a=Math.min(...p),b=Math.max(...p);g.clearRect(0,0,760,260);g.strokeStyle='#1590c4';g.lineWidth=2;g.beginPath();
 p.forEach((v,i)=>g.lineTo(i*760/(p.length-1),250-(v-a)/(b-a||1)*240));g.stroke();
}catch(e){st.textContent='Could not load '+want+'. Check the symbol and your internet. '+e;o.innerHTML='';c.getContext('2d').clearRect(0,0,760,260)}}
f.onsubmit=e=>{e.preventDefault();sym=s.value.trim().toUpperCase();load()};
load();setInterval(load,20000);
</script>"""

class App(BaseHTTPRequestHandler):
    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        kind, body = "text/html", PAGE
        if u.path == "/api":
            kind = "application/json"
            try:
                sym = urllib.parse.parse_qs(u.query).get("symbol", [""])[0]
                if not re.fullmatch(r"[A-Za-z0-9.^=&-]{1,20}", sym): raise ValueError("Invalid symbol")
                d = candles(sym)
                if len(d) < 100: raise ValueError("Not enough candles")
                sig = signals(d)
                body = json.dumps(dict(price=d[-1]["c"], time=d[-1]["t"], age=time.time() - d[-1]["t"] - 60,
                    closes=[x["c"] for x in d[-120:]], signals=sig[-1],
                    forecasts=[(m, forecast(d, sig, m)) for m in (2, 5)]))
            except Exception as e:
                body = json.dumps({"error": str(e)})
        self.send_response(200)
        self.send_header("Content-Type", kind + "; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())
    def log_message(self, *a): pass

if __name__ == "__main__":
    print("Open http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), App).serve_forever()
