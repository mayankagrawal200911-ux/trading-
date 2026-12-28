"""Intraday forecast on Angel One data. Keep beside intraday_forecast.py and run: python angel_forecast.py
It only reads prices. It has no order code."""
import base64, getpass, hmac, json, struct, time, urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
import intraday_forecast as app

BASE = "https://apiconnect.angelone.in/rest/"
IST = timezone(timedelta(hours=5, minutes=30))
jwt, tokens = None, {}

def totp(secret):
    secret = secret.replace(" ", "").upper()
    key = base64.b32decode(secret + "=" * (-len(secret) % 8))
    mac = hmac.new(key, struct.pack(">Q", int(time.time()) // 30), "sha1").digest()
    start = mac[-1] & 15
    return f"{(struct.unpack('>I', mac[start:start+4])[0] & 0x7fffffff) % 1000000:06d}"

def post(path, body):
    headers = {"Content-Type": "application/json", "Accept": "application/json",
               "X-UserType": "USER", "X-SourceID": "WEB", "X-PrivateKey": API_KEY,
               "X-ClientLocalIP": "127.0.0.1", "X-ClientPublicIP": "127.0.0.1",
               "X-MACAddress": "00:00:00:00:00:00"}
    if jwt: headers["Authorization"] = "Bearer " + jwt
    req = urllib.request.Request(BASE + path, json.dumps(body).encode(), headers)
    r = json.load(urllib.request.urlopen(req, timeout=15))
    if not r.get("status"): raise ValueError(f"Angel One: {r.get('message')} {r.get('errorcode', '')}")
    return r["data"]

def login():
    global jwt
    jwt = None
    jwt = post("auth/angelbroking/user/v1/loginByPassword",
               {"clientcode": CLIENT, "password": PIN, "totp": totp(SECRET)})["jwtToken"].removeprefix("Bearer ")

def candles(symbol):
    name = symbol.upper().removesuffix(".NS")
    try:
        if not jwt: login()
        if name not in tokens:
            found = post("secure/angelbroking/order/v1/searchScrip", {"exchange": "NSE", "searchscrip": name})
            tokens[name] = next((x["symboltoken"] for x in found if x["tradingsymbol"] == name + "-EQ"), None)
        if not tokens[name]: raise ValueError("NSE share not found: " + name)
        now = datetime.now(IST)
        rows = post("secure/angelbroking/historical/v1/getCandleData", {
            "exchange": "NSE", "symboltoken": tokens[name], "interval": "ONE_MINUTE",
            "fromdate": (now - timedelta(days=10)).strftime("%Y-%m-%d %H:%M"),
            "todate": now.strftime("%Y-%m-%d %H:%M")})
    except Exception:
        globals()["jwt"] = None   # log in again on the next refresh
        raise
    out = []
    for stamp, _, high, low, close, volume in rows:
        t = int(datetime.fromisoformat(stamp).timestamp())
        if t + 60 <= time.time():
            out.append(dict(t=t, day=(t + 19800) // 86400, h=high, l=low, c=close, v=volume))
    return out

if __name__ == "__main__":
    API_KEY = getpass.getpass("SmartAPI key (hidden): ").strip()
    CLIENT = input("Angel One client code: ").strip()
    PIN = getpass.getpass("PIN (hidden): ").strip()
    SECRET = getpass.getpass("TOTP secret (hidden): ").strip()
    login()
    app.candles = candles
    print("Logged in. Open http://localhost:8000")
    ThreadingHTTPServer(("127.0.0.1", 8000), app.App).serve_forever()
