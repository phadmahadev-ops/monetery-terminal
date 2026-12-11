"""Live prices from YOUR OWN Angel One SmartAPI account (optional).

Two ways to get prices, chosen on the page (button "Live prices", bottom right):
  free   - the default. Public data polled every few seconds (Yahoo Finance charts, NSE's public website).
  angel  - your own Angel One SmartAPI keys: one WebSocket 2.0 connection streams every tick for ~500 stocks
           and the indices, pushed to the page every 250 ms.

Your keys are saved only on this computer, in data/settings.json (the data/ folder is never uploaded to GitHub:
see .gitignore). They are sent to one place only: Angel One's own login server. They are never printed, logged,
or sent back to the page. Market data only: this module never places orders."""
import base64
import hashlib
import hmac
import json
import os
import struct
import threading
import time
import urllib.request

try:
    import websocket                       # websocket-client (in requirements.txt)
except ImportError:                        # an older install: run install.bat / install.sh again
    websocket = None

from sm import market as M

SETTINGS = M.DATA / "settings.json"
OLD_SECRETS = M.DATA / "secrets.json"       # earlier versions kept the keys here; still read
DIR = M.DATA / "angel"
DIR.mkdir(exist_ok=True)
TOKENS = DIR / "tokens.json"
SCRIP_URL = "https://margincalculator.angelone.in/OpenAPI_File/files/OpenAPIScripMaster.json"
LOGIN_URL = "https://apiconnect.angelone.in/rest/auth/angelbroking/user/v1/loginByPassword"
WS_URL = "wss://smartapisocket.angelone.in/smart-stream"
INDEX_TOKENS = {"NIFTY": ("NSE", "99926000"), "BANKNIFTY": ("NSE", "99926009"), "FINNIFTY": ("NSE", "99926037"),
                "MIDCPNIFTY": ("NSE", "99926074"), "SENSEX": ("BSE", "99919000")}
EXCH = {"NSE": 1, "BSE": 3}
FIELDS = ("api_key", "client_code", "mpin", "totp_secret")

HUB = {}            # symbol -> {"ltp", "open", "high", "low", "prev", "vol", "t"}
MIN = {}            # symbol -> {minute_start_epoch: last price in that minute}  (today's 1-minute closes from live ticks)
_MIN_DAY = {"d": None}
STATUS = {"state": "free", "since": None, "ticks": 0, "error": None, "subscribed": 0, "login": None}
_SESSION = {}
_LOCK = threading.Lock()
_WAKE = threading.Event()
_CUR = {"feed": None}


# ----------------------------------------------------------------------------- settings (kept on this computer only)
def _read():
    for p in (SETTINGS, OLD_SECRETS):
        try:
            d = json.loads(p.read_text())
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def _keys(d=None):
    a = (d if d is not None else _read()).get("angel") or {}
    return {k: str(a.get(k, "")).strip() for k in FIELDS}


def has_keys(d=None):
    return all(_keys(d).values())


def mode():
    d = _read()
    m = d.get("mode")
    if m in ("free", "angel"):
        return m
    return "angel" if has_keys(d) else "free"


def enabled():
    return mode() == "angel" and has_keys()


def _write(d):
    tmp = SETTINGS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=1))
    try:
        os.chmod(tmp, 0o600)                 # readable only by you (no effect on Windows)
    except Exception:
        pass
    os.replace(tmp, SETTINGS)
    if OLD_SECRETS.exists():                 # one place for the keys from now on
        try:
            old = json.loads(OLD_SECRETS.read_text())
            if "angel" in old:
                old.pop("angel")
                if old:
                    OLD_SECRETS.write_text(json.dumps(old, indent=1))
                else:
                    OLD_SECRETS.unlink()
        except Exception:
            pass


def public_status():
    """What the page may see: the mode and the feed state. Never a key, not even part of one."""
    return {"mode": mode(), "has_keys": has_keys(), "state": STATUS["state"], "error": STATUS["error"],
            "subscribed": STATUS["subscribed"], "ticks": STATUS["ticks"], "since": STATUS["since"],
            "library": websocket is not None}


def set_mode(m):
    if m not in ("free", "angel"):
        raise ValueError("mode must be free or angel")
    if m == "angel" and not has_keys():
        raise ValueError("Save your Angel One keys first.")
    d = _read()
    _write({"mode": m, "angel": _keys(d)} if has_keys(d) else {"mode": m})
    restart()


def save_keys(k):
    """Check the keys with a real Angel One login first; save them only if Angel One accepts them."""
    keys = {f: str(k.get(f, "")).strip() for f in FIELDS}
    missing = [f for f, v in keys.items() if not v]
    if missing:
        raise ValueError("Fill in every box: " + ", ".join(missing).replace("_", " "))
    if websocket is None:
        raise ValueError("A library is missing. Close the dashboard, run install.bat (Windows) or install.sh (Mac) again, then start it.")
    _login(keys)                             # raises with Angel One's own message when the keys are wrong
    _write({"mode": "angel", "angel": keys})
    restart()


def forget_keys():
    _write({"mode": "free"})
    restart()


# ----------------------------------------------------------------------------- Angel One login and feed
def _totp(secret):
    sec = secret.replace(" ", "").upper()
    try:
        key = base64.b32decode(sec + "=" * (-len(sec) % 8))
    except Exception:
        raise ValueError("The TOTP secret is not valid. Copy the text key shown under the QR code on smartapi.angelone.in/enable-totp.")
    h = hmac.new(key, struct.pack(">Q", int(time.time()) // 30), hashlib.sha1).digest()
    o = h[-1] & 15
    return str((struct.unpack(">I", h[o:o + 4])[0] & 0x7fffffff) % 1000000).zfill(6)


def _login(s):
    headers = {"Content-Type": "application/json", "Accept": "application/json", "X-UserType": "USER", "X-SourceID": "WEB",
               "X-ClientLocalIP": "127.0.0.1", "X-ClientPublicIP": "127.0.0.1", "X-MACAddress": "00:00:00:00:00:00", "X-PrivateKey": s["api_key"]}
    body = json.dumps({"clientcode": s["client_code"], "password": s["mpin"], "totp": _totp(s["totp_secret"])}).encode()
    try:
        r = json.loads(urllib.request.urlopen(urllib.request.Request(LOGIN_URL, data=body, headers=headers), timeout=20).read())
    except Exception as e:
        raise ValueError(f"Could not reach Angel One ({str(e)[:80]}). Check your internet connection.")
    if not r.get("status") or not (r.get("data") or {}).get("feedToken"):
        raise ValueError(f"Angel One refused the login: {r.get('message') or 'unknown reason'} {r.get('errorcode') or ''}".strip())
    return r["data"]


def login():
    s = _keys()
    d = _login(s)
    _SESSION.update(jwt=d["jwtToken"], feed=d["feedToken"], api_key=s["api_key"], client=s["client_code"], day=M.now_ist().date())
    STATUS["login"] = int(time.time())


def token_map(symbols):
    """NSE cash symbol -> Angel token, from Angel's instrument list (refreshed once a day)."""
    if not TOKENS.exists() or time.time() - TOKENS.stat().st_mtime > 20 * 3600:
        d = json.loads(urllib.request.urlopen(SCRIP_URL, timeout=120).read())
        m = {x["symbol"][:-3]: x["token"] for x in d if x.get("exch_seg") == "NSE" and str(x.get("symbol", "")).endswith("-EQ")}
        TOKENS.write_text(json.dumps(m))
    m = json.loads(TOKENS.read_text())
    out = {k: v for k, v in INDEX_TOKENS.items()}
    for s in symbols:
        if s in m:
            out[s] = ("NSE", m[s])
    return out


# ---------- option chain + option history (read-only REST on the feed session) ----------
_OC_CACHE = {}
_NFO_TOKENS = DIR / "nfo_tokens.json"

def _fmt_expiry(exp):
    exp = str(exp or "").strip().upper()
    if "-" in exp:
        import datetime as _d
        try:
            d = _d.datetime.strptime(exp[:10], "%Y-%m-%d")
            return d.strftime("%d%b%Y").upper()
        except Exception:
            return exp
    return exp

def _auth_headers():
    if not has_keys():
        raise ValueError("Angel One keys are not saved on this computer.")
    if _SESSION.get("day") != M.now_ist().date() or not _SESSION.get("jwt"):
        login()
    s = _keys()
    return {"Content-Type": "application/json", "Accept": "application/json", "X-UserType": "USER", "X-SourceID": "WEB",
            "X-ClientLocalIP": "127.0.0.1", "X-ClientPublicIP": "127.0.0.1", "X-MACAddress": "00:00:00:00:00:00",
            "X-PrivateKey": s["api_key"], "Authorization": f"Bearer {_SESSION['jwt']}",
            "x-api-key": s["api_key"], "x-client-code": s["client_code"],
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

def _post(url, body):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=_auth_headers(), method="POST")
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=30).read())
    except Exception as e:
        raise ValueError(f"Angel One request failed ({str(e)[:80]})")
    if not r.get("status"):
        raise ValueError(f"Angel One: {r.get('message') or 'unknown'} {r.get('errorcode') or ''}".strip())
    return r.get("data")

def _f(v, d=0.0):
    try:
        return float(v)
    except Exception:
        return d

def nfo_tokens():
    """Option contract symbol -> Angel token, from the scrip master (refreshed daily)."""
    if not _NFO_TOKENS.exists() or time.time() - _NFO_TOKENS.stat().st_mtime > 20 * 3600:
        d = json.loads(urllib.request.urlopen(SCRIP_URL, timeout=120).read())
        m = {x["symbol"]: x["token"] for x in d if x.get("exch_seg") == "NFO" and str(x.get("instrumenttype", "")).startswith("OPT")}
        _NFO_TOKENS.write_text(json.dumps(m))
    return json.loads(_NFO_TOKENS.read_text())

def _exp_date(exp):
    """Any expiry spelling (2026-12-15 / 15DEC2026 / 15DEC26) -> datetime.date or None."""
    import datetime as _dt
    s = str(exp or "").strip().upper()
    for fmt in ("%Y-%m-%d", "%d%b%Y", "%d%b%y"):
        try:
            return _dt.datetime.strptime(s, fmt).date()
        except Exception:
            continue
    return None

def _opt_symbol(name, expiry, strike, suf):
    # scrip-master pattern: NIFTY22DEC2625900CE (2-digit year, plain strike)
    d = _exp_date(expiry)
    code = d.strftime("%d%b%y").upper() if d else _fmt_expiry(expiry)
    return f"{name}{code}{int(float(strike))}{suf}"

def _nearest_expiry(name, toks):
    """Nearest listed option expiry (>= today) for this underlying, from scrip symbols."""
    import datetime as _dt, re as _re
    today = M.now_ist().date()
    best = None
    pat = _re.compile(r"^" + _re.escape(name) + r"(\d{2}[A-Z]{3}\d{2})\d+(?:CE|PE)$")
    for s in toks:
        m = pat.match(s)
        if not m:
            continue
        try:
            d = _dt.datetime.strptime(m.group(1), "%d%b%y").date()
        except Exception:
            continue
        if d >= today and (best is None or d < best):
            best = d
    return best

def option_chain(name, expiry=""):
    """Greeks/IV/volume (optionGreek, best-effort) merged with LTP/OI (FULL quote) per strike."""
    import datetime as _dt
    name = (name or "NIFTY").upper()
    try:
        toks = nfo_tokens()
    except Exception:
        toks = {}
    exp_date = _exp_date(expiry) or _nearest_expiry(name, toks)
    if exp_date is None:
        raise ValueError(f"No listed option expiry for {name}")
    expiry = exp_date.strftime("%d%b%Y").upper()
    key = (name, expiry)
    if key in _OC_CACHE and time.time() - _OC_CACHE[key][0] < 20:
        return _OC_CACHE[key][1]
    strikes = {}
    try:
        data = _post("https://apiconnect.angelone.in/rest/secure/angelbroking/marketData/v1/optionGreek",
                     {"name": name, "expirydate": expiry}) or []
    except Exception:
        data = []  # greeks unavailable (e.g. after hours) — quote-only chain below
    for r in data:
        k = _f(r.get("strikePrice"))
        if not k:
            continue
        side = "ce" if str(r.get("optionType", "")).upper().endswith("CE") else "pe"
        strikes.setdefault(k, {})[side] = {"delta": _f(r.get("delta")), "gamma": _f(r.get("gamma")), "theta": _f(r.get("theta")),
                                            "vega": _f(r.get("vega")), "iv": _f(r.get("impliedVolatility")), "tradeVolume": _f(r.get("tradeVolume"))}
    if not strikes:
        # fallback: strikes straight from scrip-master tokens for this expiry
        pref = f"{name}{exp_date.strftime('%d%b%y').upper()}"
        for sym in toks:
            if sym.startswith(pref) and (sym.endswith("CE") or sym.endswith("PE")):
                try:
                    k = float(sym[len(pref):-2])
                except Exception:
                    continue
                strikes.setdefault(k, {})["ce" if sym.endswith("CE") else "pe"] = {}
    spot = (HUB.get(name) or {}).get("ltp")
    near = sorted(strikes, key=lambda k: abs(k - spot))[:25] if spot else sorted(strikes)[:40]
    want = []
    for k in near:
        for suf in ("CE", "PE"):
            t = toks.get(_opt_symbol(name, expiry, k, suf))
            if t:
                want.append(t)
    qmap = {}
    for i in range(0, len(want), 50):
        try:
            q = _post("https://apiconnect.angelone.in/rest/secure/angelbroking/market/v1/quote/",
                      {"mode": "FULL", "exchangeTokens": {"NFO": want[i:i + 50]}}) or {}
            for f in q.get("fetched") or []:
                qmap[str(f.get("symbolToken"))] = f
        except Exception:
            pass
    rows = []
    for k in sorted(strikes):
        row = {"strike": int(k) if float(k).is_integer() else k}
        for side, suf in (("ce", "CE"), ("pe", "PE")):
            tok = toks.get(_opt_symbol(name, expiry, k, suf))
            f = qmap.get(str(tok)) if tok else None
            row[side] = {**strikes[k].get(side, {}), "ltp": _f((f or {}).get("ltp")),
                         "oi": _f((f or {}).get("opnInterest") or (f or {}).get("oi")),
                         "open": _f((f or {}).get("open")), "close": _f((f or {}).get("close")), "token": tok,
                         "depth": (f or {}).get("depth")}
        rows.append(row)
    out = {"symbol": name, "expiry": expiry, "spot": spot, "rows": rows}
    _OC_CACHE[key] = (time.time(), out)
    return out

def option_history(name, expiry, strike, side, interval="5"):
    """Premium candles for one option contract (Angel historical API)."""
    import datetime as _dt
    name = (name or "NIFTY").upper()
    expiry = _fmt_expiry(expiry)
    tok = nfo_tokens().get(_opt_symbol(name, expiry, strike, str(side).upper()))
    if not tok:
        raise ValueError(f"Token not found for {name} {expiry} {strike} {side}")
    ivmap = {"1": "ONE_MINUTE", "5": "FIVE_MINUTE", "15": "FIFTEEN_MINUTE", "1d": "ONE_DAY", "3mo": "ONE_DAY", "1y": "ONE_DAY"}
    now = M.now_ist()
    days = {"1": 7, "5": 7, "15": 30, "1d": 365, "3mo": 365, "1y": 1825}.get(str(interval), 7)
    data = []
    last_err = None
    for d_try in dict.fromkeys([days, 3, 1]):
        frm = (now - _dt.timedelta(days=d_try)).strftime("%Y-%m-%d %H:%M")
        try:
            data = _post("https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getCandleData",
                         {"exchange": "NFO", "symboltoken": tok, "interval": ivmap.get(str(interval), "FIVE_MINUTE"),
                          "fromdate": frm, "todate": now.strftime("%Y-%m-%d %H:%M")}) or []
            if data:
                break
        except Exception as e:
            last_err = e
            data = []
    if not data and last_err is not None:
        raise last_err
    out = []
    for c in data:
        try:
            ts = _dt.datetime.fromisoformat(str(c[0]).replace("Z", "+00:00"))
            out.append({"time": int(ts.timestamp()), "open": float(c[1]), "high": float(c[2]), "low": float(c[3]),
                        "close": float(c[4]), "volume": float(c[5]) if len(c) > 5 else 0})
        except Exception:
            continue
    return out


_OI_OPEN_CACHE = {}
_FLOW_CACHE = {}

def _oi_open(token):
    """Session-open OI (first point) for one option token, cached per session day.
    Before today's 09:15 (or weekends) the last trading day's session is used."""
    import datetime as _dt
    now = M.now_ist()
    day = now.date()
    if day.weekday() >= 5 or (now.hour, now.minute) < (9, 15):
        day -= _dt.timedelta(days=1)
        while day.weekday() >= 5:
            day -= _dt.timedelta(days=1)
        to_s = f"{day} 15:30"
    else:
        to_s = now.strftime("%Y-%m-%d %H:%M")
    skey = day.isoformat()
    hit = _OI_OPEN_CACHE.get(token)
    if hit and hit[0] == skey:
        return hit[1]
    val = None
    try:
        data = _post("https://apiconnect.angelone.in/rest/secure/angelbroking/historical/v1/getOIData",
                     {"exchange": "NFO", "symboltoken": token, "interval": "FIVE_MINUTE",
                      "fromdate": f"{skey} 09:15", "todate": to_s}) or []
        if data:
            val = _f(data[0].get("oi"))
    except Exception:
        val = None
    _OI_OPEN_CACHE[token] = (skey, val)
    return val

def _buildup(oi_chg, ltp_chg):
    if oi_chg is None or not ltp_chg:
        return 0, ""
    if oi_chg > 0 and ltp_chg > 0:
        return 1, "Long Buildup"
    if oi_chg > 0 and ltp_chg < 0:
        return -1, "Short Buildup"
    if oi_chg < 0 and ltp_chg > 0:
        return 1, "Short Covering"
    if oi_chg < 0 and ltp_chg < 0:
        return -1, "Long Unwinding"
    return 0, ""

def option_flow(name, expiry=""):
    """Options order flow: per-strike OI change vs day open + premium move + buildup labels."""
    name = (name or "NIFTY").upper()
    chain = option_chain(name, expiry)
    key = (name, chain.get("expiry"))
    if key in _FLOW_CACHE and time.time() - _FLOW_CACHE[key][0] < 30:
        return _FLOW_CACHE[key][1]
    spot = chain.get("spot") or 0
    step = {"BANKNIFTY": 100, "SENSEX": 100, "MIDCPNIFTY": 25}.get(name, 50)
    atm = int(round(spot / step) * step) if spot else 0
    rows_all = chain.get("rows") or []
    today = M.now_ist().date().isoformat()
    out_rows = []
    tot_ce = sum((r.get("ce") or {}).get("oi", 0) for r in rows_all)
    tot_pe = sum((r.get("pe") or {}).get("oi", 0) for r in rows_all)
    for r in sorted([x for x in rows_all if atm and abs(x["strike"] - atm) <= 6 * step], key=lambda x: x["strike"]):
        row = {"strike": r["strike"]}
        for side in ("ce", "pe"):
            s = r.get(side) or {}
            tok = s.get("token")
            fresh = bool(tok) and tok not in _OI_OPEN_CACHE
            open_oi = _oi_open(tok) if tok else None
            if fresh:
                time.sleep(0.35)  # historical API spacing on first-load cache misses
            oi_chg = (s.get("oi", 0) - open_oi) if open_oi is not None else None
            ltp_chg = (s.get("ltp", 0) - s.get("close", 0)) if s.get("close") else None
            d, label = _buildup(oi_chg, ltp_chg)
            row[side + "_ltp"] = s.get("ltp", 0)
            row[side + "_ltp_chg"] = ltp_chg
            row[side + "_ltp_pct"] = round(ltp_chg / s["close"] * 100, 2) if ltp_chg is not None and s.get("close") else None
            row[side + "_oi"] = s.get("oi", 0)
            row[side + "_oi_chg"] = oi_chg
            row[side + "_delta"] = s.get("delta")
            row[side + "_iv"] = s.get("iv")
            row[side + "_depth"] = s.get("depth")
            row[side + "_label"] = label
            row[side + "_dir"] = d
        out_rows.append(row)
    pos_ce = sum(max(r["ce_oi_chg"], 0) for r in out_rows if r["ce_oi_chg"] is not None)
    pos_pe = sum(max(r["pe_oi_chg"], 0) for r in out_rows if r["pe_oi_chg"] is not None)
    net_ce = sum(r["ce_oi_chg"] for r in out_rows if r["ce_oi_chg"] is not None)
    net_pe = sum(r["pe_oi_chg"] for r in out_rows if r["pe_oi_chg"] is not None)
    cands = sorted({r["strike"] for r in rows_all if (r.get("ce") or {}).get("oi", 0) or (r.get("pe") or {}).get("oi", 0)})
    mp = None; best = None
    for K in cands:
        tot = sum((r.get("ce") or {}).get("oi", 0) * max(spot - K, 0) + (r.get("pe") or {}).get("oi", 0) * max(K - spot, 0) for r in rows_all)
        if best is None or tot < best:
            best, mp = tot, K
    res = [r["strike"] for r in sorted(rows_all, key=lambda x: -((x.get("ce") or {}).get("oi", 0)))[:2]]
    sup = [r["strike"] for r in sorted(rows_all, key=lambda x: -((x.get("pe") or {}).get("oi", 0)))[:2]]
    out = {"symbol": name, "expiry": chain.get("expiry"), "spot": spot, "atm": atm,
           "tot_ce": tot_ce, "tot_pe": tot_pe, "pcr": round(tot_pe / tot_ce, 2) if tot_ce else 0,
           "pos_ce_chg": pos_ce, "pos_pe_chg": pos_pe, "net_ce_chg": net_ce, "net_pe_chg": net_pe,
           "pcr_chg": round(net_pe / net_ce, 2) if net_ce > 0 else 0,
           "max_pain": mp, "res": res, "sup": sup, "rows": out_rows}
    _FLOW_CACHE[key] = (time.time(), out)
    return out


def _parse(b):
    """WebSocket 2.0 binary tick (little-endian). Prices arrive in paise."""
    mode_ = b[0]
    token = b[2:27].split(b"\x00", 1)[0].decode()
    t_ms, ltp = struct.unpack_from("<qq", b, 35)
    tick = {"token": token, "ltp": ltp / 100, "t": t_ms / 1000}
    if mode_ >= 2 and len(b) >= 123:
        vol = struct.unpack_from("<q", b, 67)[0]
        o, h, l, c = struct.unpack_from("<qqqq", b, 91)
        tick.update(vol=vol, open=o / 100, high=h / 100, low=l / 100, prev=c / 100)
    return tick


class Feed:
    def __init__(self, symbols, log=print):
        self.symbols, self.log = symbols, log
        self.by_token, self.ws, self.stop = {}, None, False

    def _subscribe(self, ws):
        tm = token_map(self.symbols)
        self.by_token = {tok: sym for sym, (ex, tok) in tm.items()}
        groups = {}
        for sym, (ex, tok) in tm.items():
            groups.setdefault(EXCH[ex], []).append(tok)
        lst = [{"exchangeType": k, "tokens": v} for k, v in groups.items()]
        ws.send(json.dumps({"correlationID": "marketlab01", "action": 1, "params": {"mode": 2, "tokenList": lst}}))
        STATUS["subscribed"] = len(tm)
        self.log(f"live feed: subscribed {len(tm)} symbols")

    def _on_message(self, ws, msg):
        if self.stop or isinstance(msg, str):
            return                               # "pong" or an error text
        try:
            k = _parse(msg)
        except Exception:
            return
        sym = self.by_token.get(k.pop("token"))
        if not sym:
            return
        with _LOCK:
            cur = HUB.get(sym, {})
            cur.update({kk: v for kk, v in k.items() if v or kk == "ltp"})
            cur["seq"] = STATUS["ticks"]
            HUB[sym] = cur
            # record the 1-minute close from live ticks (exchange time, session hours only)
            t = k.get("t") or time.time()
            if abs(time.time() - t) < 300 and k.get("ltp"):
                ist = M.now_ist()
                if _MIN_DAY["d"] != ist.date():
                    MIN.clear(); _MIN_DAY["d"] = ist.date()
                mins = ist.hour * 60 + ist.minute
                if 555 <= mins <= 930:
                    MIN.setdefault(sym, {})[int(t) // 60 * 60] = k["ltp"]
        STATUS["ticks"] += 1

    def _ping(self):
        while not self.stop and self.ws:
            time.sleep(25)
            try:
                self.ws.send("ping")
            except Exception:
                return

    def close(self):
        self.stop = True
        try:
            if self.ws:
                self.ws.close()
        except Exception:
            pass

    def run_once(self):
        if _SESSION.get("day") != M.now_ist().date():
            STATUS["state"] = "connecting"
            login()
        headers = [f"Authorization: Bearer {_SESSION['jwt']}", f"x-api-key: {_SESSION['api_key']}",
                   f"x-client-code: {_SESSION['client']}", f"x-feed-token: {_SESSION['feed']}"]

        def on_open(ws):
            STATUS.update(state="live", since=int(time.time()), error=None)
            self._subscribe(ws)
            threading.Thread(target=self._ping, daemon=True).start()

        def on_error(ws, e):
            STATUS["error"] = str(e)[:160]

        self.ws = websocket.WebSocketApp(WS_URL, header=headers, on_open=on_open, on_message=self._on_message, on_error=on_error)
        self.ws.run_forever()
        if not self.stop:
            STATUS["state"] = "reconnecting"


def _clear():
    with _LOCK:
        HUB.clear()
        MIN.clear()
    STATUS.update(since=None, subscribed=0, error=None)


def restart():
    """Apply a new choice at once: drop the current connection; the run loop picks up the new mode and keys."""
    _SESSION.clear()
    f = _CUR.get("feed")
    if f:
        f.close()
    _clear()
    STATUS["state"] = "connecting" if enabled() else "free"
    _WAKE.set()


def run(symbols_fn, log=print):
    """Keep the feed up while the Angel One mode is on: log in each morning, reconnect with back-off.
    In the free mode it just waits, so switching on the page takes effect without a restart."""
    wait = 2
    while True:
        if not enabled() or websocket is None:
            if STATUS["state"] not in ("free",) and not enabled():
                _clear()
            STATUS["state"] = "free" if not enabled() else "library missing"
            _WAKE.wait(5)
            _WAKE.clear()
            continue
        try:
            f = _CUR["feed"] = Feed(symbols_fn(), log)
            f.run_once()
            wait = 2
        except Exception as e:
            if enabled():
                STATUS.update(state="error", error=str(e)[:160])
                log(f"live feed error: {str(e)[:120]}")
            _SESSION.pop("day", None)
        finally:
            _CUR["feed"] = None
        if _WAKE.wait(wait):
            _WAKE.clear()
            wait = 2
            continue
        wait = min(wait * 2, 120)


def minute_closes(sym):
    """Today's 1-minute closes for `sym` built from Angel One live ticks: {minute_epoch: close}, or {}."""
    with _LOCK:
        return dict(MIN.get(sym) or {})


def snapshot(since=-1):
    """Ticks changed after sequence number `since` (all of them when since < 0)."""
    with _LOCK:
        if since < 0:
            return {s: dict(v) for s, v in HUB.items()}
        return {s: dict(v) for s, v in HUB.items() if v.get("seq", 0) > since}
