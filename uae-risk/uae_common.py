"""Shared core for the UAE day-trader skill pack.

Original code, MIT licensed (see LICENSE in the repo root). An identical copy
of this file ships inside every skill folder so each skill works standalone.

Market facts encoded here were checked on 2026-12-13 against DFM/ADX
circulars and published broker fee schedules; see README.md for sources.
Free data comes from TradingView's unofficial public endpoints (scanner +
chart websocket). That data can lag, break, or be withdrawn at any time;
nothing here is exchange-official. Paper trading is the default everywhere.
"""
import base64
import datetime as dt
import hashlib
import json
import math
import os
import socket
import ssl
import struct
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

GST = dt.timezone(dt.timedelta(hours=4), "GST")  # UAE: UTC+4, no DST
STATE_DIR = "trader-ae"
USER_AGENT = "Mozilla/5.0 (uae-day-trader-skill; paper-trading tooling)"

# --------------------------------------------------------------------------
# Market calendar and session clock (DFM and ADX share the same clock)
# --------------------------------------------------------------------------
# DFM securities-market holidays 2026 (Dubai Clear circular DClear/2025/12).
# Islamic dates are tentative and confirmed by circular near the time.
# Users should refresh this table (or trader-ae/holidays.json) every year.
HOLIDAYS_2026 = {
    "2026-01-01": "New Year's Day",
    "2026-03-02": "Market closure (exceptional, 2026)",
    "2026-03-03": "Market closure (exceptional, 2026)",
    "2026-03-19": "Eid Al Fitr (tentative)",
    "2026-03-20": "Eid Al Fitr (tentative)",
    "2026-03-21": "Eid Al Fitr (tentative)",
    "2026-05-26": "Arafah Day (tentative)",
    "2026-05-27": "Eid Al Adha (tentative)",
    "2026-05-28": "Eid Al Adha (tentative)",
    "2026-05-29": "Eid Al Adha (tentative)",
    "2026-06-16": "Hijri New Year (tentative)",
    "2026-08-25": "Prophet Muhammad's Birthday (tentative)",
    "2026-12-02": "UAE National Day",
    "2026-12-03": "UAE National Day",
    "2027-01-01": "New Year's Day",
}

SESSION = {
    "pre_open": dt.time(9, 30),
    "open": dt.time(10, 0),
    "pre_close": dt.time(14, 45),      # closing auction starts
    "trade_at_last": dt.time(14, 55),
    "close": dt.time(15, 0),
}


def load_holidays(state_dir=STATE_DIR):
    """Built-in table, optionally extended by trader-ae/holidays.json
    (a JSON object of {"YYYY-MM-DD": "name"})."""
    holidays = dict(HOLIDAYS_2026)
    path = os.path.join(state_dir, "holidays.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as fh:
                extra = json.load(fh)
            if isinstance(extra, dict):
                holidays.update({str(k): str(v) for k, v in extra.items()})
        except (OSError, ValueError):
            pass
    return holidays


def is_trading_day(day, holidays=None):
    if day.weekday() >= 5:  # Saturday/Sunday weekend since Jan 2022
        return False
    holidays = HOLIDAYS_2026 if holidays is None else holidays
    return day.isoformat() not in holidays


def session_phase(now):
    """now: aware datetime. Returns (phase, is_trading_day)."""
    now = now.astimezone(GST)
    if not is_trading_day(now.date()):
        return "closed (weekend/holiday)", False
    t = now.time()
    if t < SESSION["pre_open"]:
        return "before pre-open", True
    if t < SESSION["open"]:
        return "pre-open auction", True
    if t < SESSION["pre_close"]:
        return "continuous trading", True
    if t < SESSION["trade_at_last"]:
        return "pre-close auction", True
    if t < SESSION["close"]:
        return "trade at last price", True
    return "closed", True


def parse_hhmm(text):
    hh, mm = str(text).split(":")
    return dt.time(int(hh), int(mm))


def now_gst():
    return dt.datetime.now(GST)


def parse_now(text):
    """Parse 'YYYY-MM-DD HH:MM' (GST) or ISO with offset; for --now testing."""
    if not text:
        return now_gst()
    text = text.strip().replace("Z", "+00:00")
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError:
        parsed = dt.datetime.strptime(text, "%Y-%m-%d %H:%M")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=GST)
    return parsed.astimezone(GST)


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------
DEFAULT_CONFIG = {
    # EXAMPLE defaults only. Set your own numbers in trader-ae/config.json.
    "budget_aed": 20000,
    "cash_buffer_pct": 10,
    "max_position_pct": 75,
    "max_order_aed": 15000,
    "min_order_aed": 500,
    "max_loss_per_trade_aed": 200,
    "max_daily_loss_aed": 600,
    "max_trades_per_day": 3,
    "max_orders_per_day": 10,
    "min_reward_risk": 1.0,
    "require_stop": True,
    "no_entries_before": "10:15",
    "no_entries_after": "14:30",
    "flat_by": "14:40",
    "paper": True,
    "blocked": [],
    "allow_short": False,
    "allow_margin": False,
    "allow_options": False,
    # Daily price limits vs previous close. Normal UAE limits are
    # +15% / -10%; since 4 Mar 2026 both exchanges temporarily set the
    # lower limit to -5% (no lifting announcement found as of Dec 2026).
    "limit_up_pct": 15.0,
    "limit_down_pct": 5.0,
    # Published 2026 fee schedules; adjust to your broker.
    "charges": {
        "DFM": {"pct": 0.275, "fixed_aed": 10.0, "vat_exempt_pct": 0.05},
        "ADX": {"pct": 0.15, "fixed_aed": 0.0, "vat_exempt_pct": 0.025},
        "vat_pct": 5.0,
    },
    "min_price_aed": 0.50,
    "min_turnover_aed": 1000000,
}


def load_config(path=None, state_dir=STATE_DIR):
    cfg = json.loads(json.dumps(DEFAULT_CONFIG))  # deep copy
    path = path or os.path.join(state_dir, "config.json")
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            user = json.load(fh)
        for key, value in user.items():
            if key == "charges" and isinstance(value, dict):
                for sub, subval in value.items():
                    if isinstance(subval, dict) and isinstance(cfg["charges"].get(sub), dict):
                        cfg["charges"][sub].update(subval)
                    else:
                        cfg["charges"][sub] = subval
            else:
                cfg[key] = value
    return cfg


# --------------------------------------------------------------------------
# Symbols, ticks, price limits, charges
# --------------------------------------------------------------------------
EXCHANGES = ("DFM", "ADX")


def normalize_symbol(text, universe=None):
    """'EMAAR' / 'dfm:emaar' -> 'DFM:EMAAR'. Bare symbols need a universe
    list of 'EXCHANGE:SYMBOL' strings to resolve the exchange."""
    text = str(text).strip().upper()
    if ":" in text:
        exch, sym = text.split(":", 1)
        if exch not in EXCHANGES:
            raise ValueError(f"unknown exchange in {text!r}; use DFM:SYMBOL or ADX:SYMBOL")
        return f"{exch}:{sym}"
    if universe:
        matches = [u for u in universe if u.split(":", 1)[-1] == text]
        if len(matches) == 1:
            return matches[0]
        if len(matches) > 1:
            raise ValueError(f"{text} is listed on more than one exchange: {matches}")
    raise ValueError(f"cannot tell which exchange {text} is on; write DFM:{text} or ADX:{text}")


def split_symbol(symbol):
    exch, sym = symbol.split(":", 1)
    return exch, sym


def tick_size(price, exchange="DFM"):
    """Minimum price increment in AED.
    DFM (from 28 Sep 2026): <1: 0.001, 1-1.995: 0.005, 2-9.99: 0.01,
    10-49.98: 0.02, 50-99.95: 0.05, >=100: 0.10.
    ADX: same except no 0.005 band (1-9.99: 0.01)."""
    price = abs(float(price))
    if price < 1:
        return 0.001
    if price < 2:
        return 0.005 if exchange == "DFM" else 0.01
    if price < 10:
        return 0.01
    if price < 50:
        return 0.02
    if price < 100:
        return 0.05
    return 0.10


def round_to_tick(price, exchange="DFM", direction="nearest"):
    tick = tick_size(price, exchange)
    units = float(price) / tick
    if direction == "down":
        units = math.floor(units + 1e-9)
    elif direction == "up":
        units = math.ceil(units - 1e-9)
    else:
        units = round(units)
    return round(units * tick, 3)


def price_limits(prev_close, cfg=None):
    cfg = cfg or DEFAULT_CONFIG
    up = prev_close * (1 + cfg["limit_up_pct"] / 100.0)
    down = prev_close * (1 - cfg["limit_down_pct"] / 100.0)
    return down, up


def charges_aed(value_aed, exchange, cfg=None):
    """One-side trading cost in AED for an order of value_aed.
    DFM: 0.275% + AED 10, 5% VAT on all but the regulator's 0.05%.
    ADX: 0.15%, 5% VAT on all but the regulator's 0.025% (typical bank
    broker; some brokers charge 0.05% total - edit config)."""
    cfg = cfg or DEFAULT_CONFIG
    spec = cfg["charges"][exchange]
    pct_part = value_aed * spec["pct"] / 100.0
    exempt = value_aed * spec.get("vat_exempt_pct", 0.0) / 100.0
    vat_base = max(pct_part - exempt, 0.0) + spec.get("fixed_aed", 0.0)
    vat = vat_base * cfg["charges"].get("vat_pct", 5.0) / 100.0
    return pct_part + spec.get("fixed_aed", 0.0) + vat


def round_trip_charges_aed(entry_value, exit_value, exchange, cfg=None):
    return charges_aed(entry_value, exchange, cfg) + charges_aed(exit_value, exchange, cfg)


def fmt_aed(value):
    return f"AED {value:,.2f}"


# --------------------------------------------------------------------------
# State files
# --------------------------------------------------------------------------
def state_path(name, state_dir=STATE_DIR):
    return os.path.join(state_dir, name)


def read_json(path, default=None):
    if path and os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def write_json(path, data):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


# --------------------------------------------------------------------------
# TradingView unofficial data layer (scanner + chart websocket)
# --------------------------------------------------------------------------
SCANNER_URL = "https://scanner.tradingview.com/uae/scan"
SCANNER_COLUMNS = ["name", "description", "exchange", "close", "open", "high",
                   "low", "volume", "change", "sector", "market_cap_basic",
                   "average_volume_10d_calc", "price_52_week_high",
                   "price_52_week_low"]


def _cache_path(key, state_dir=STATE_DIR):
    digest = hashlib.sha1(key.encode()).hexdigest()[:16]
    return os.path.join(state_dir, "cache", digest + ".json")


def _cache_get(key, ttl_seconds, state_dir=STATE_DIR):
    path = _cache_path(key, state_dir)
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl_seconds:
        try:
            return read_json(path)
        except (OSError, ValueError):
            return None
    return None


def _cache_put(key, data, state_dir=STATE_DIR):
    try:
        write_json(_cache_path(key, state_dir), data)
    except OSError:
        pass


def scanner_query(columns=None, tickers=None, limit=200, sort_by="volume",
                  cache_ttl=300, state_dir=STATE_DIR, offline=None):
    """One POST to TradingView's unofficial UAE scanner. Returns list of
    dicts keyed by column name plus 'symbol' ('DFM:EMAAR')."""
    columns = columns or SCANNER_COLUMNS
    if offline:
        payload = read_json(offline)
        rows = payload["data"] if isinstance(payload, dict) else payload
        return [_scanner_row(r, columns) for r in rows]
    body = {"columns": columns, "range": [0, limit],
            "sort": {"sortBy": sort_by, "sortOrder": "desc"}}
    if tickers:
        body = {"columns": columns, "symbols": {"tickers": tickers}}
    cache_key = "scanner:" + json.dumps(body, sort_keys=True)
    cached = _cache_get(cache_key, cache_ttl, state_dir)
    if cached is not None:
        return cached
    req = urllib.request.Request(
        SCANNER_URL, data=json.dumps(body).encode(),
        headers={"User-Agent": USER_AGENT, "Content-Type": "application/json",
                 "Origin": "https://www.tradingview.com",
                 "Referer": "https://www.tradingview.com/"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    rows = [_scanner_row(r, columns) for r in payload.get("data", [])]
    _cache_put(cache_key, rows, state_dir)
    return rows


def _scanner_row(row, columns):
    out = {"symbol": row.get("s")}
    out.update(dict(zip(columns, row.get("d", []))))
    return out


# --- minimal websocket client (stdlib only, proxy-aware) -------------------
def _ws_connect(host, path, timeout=30):
    proxy = urllib.request.getproxies().get("https")
    if proxy:
        u = urllib.parse.urlparse(proxy)
        raw = socket.create_connection((u.hostname, u.port or 3128), timeout=timeout)
        auth = ""
        if u.username:
            cred = base64.b64encode(
                f"{urllib.parse.unquote(u.username)}:{urllib.parse.unquote(u.password or '')}"
                .encode()).decode()
            auth = f"Proxy-Authorization: Basic {cred}\r\n"
        raw.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n{auth}\r\n".encode())
        resp = b""
        while b"\r\n\r\n" not in resp:
            chunk = raw.recv(4096)
            if not chunk:
                break
            resp += chunk
        if b" 200" not in resp.split(b"\r\n")[0]:
            raise ConnectionError("proxy CONNECT failed: " + resp.split(b"\r\n")[0].decode("utf-8", "replace"))
    else:
        raw = socket.create_connection((host, 443), timeout=timeout)
    ctx = ssl.create_default_context()
    sock = ctx.wrap_socket(raw, server_hostname=host)
    key = base64.b64encode(os.urandom(16)).decode()
    sock.sendall((
        f"GET {path} HTTP/1.1\r\nHost: {host}\r\nUpgrade: websocket\r\n"
        f"Connection: Upgrade\r\nSec-WebSocket-Key: {key}\r\n"
        f"Sec-WebSocket-Version: 13\r\nOrigin: https://www.tradingview.com\r\n"
        f"User-Agent: {USER_AGENT}\r\n\r\n").encode())
    resp = b""
    while b"\r\n\r\n" not in resp:
        chunk = sock.recv(4096)
        if not chunk:
            break
        resp += chunk
    if b"101" not in resp.split(b"\r\n")[0]:
        raise ConnectionError("websocket handshake failed: " +
                              resp.split(b"\r\n")[0].decode("utf-8", "replace"))
    leftover = resp.split(b"\r\n\r\n", 1)[1] if b"\r\n\r\n" in resp else b""
    return sock, leftover


def _ws_send(sock, text):
    data = text.encode()
    mask = os.urandom(4)
    ln = len(data)
    if ln < 126:
        hdr = struct.pack("BB", 0x81, 0x80 | ln)
    elif ln < 65536:
        hdr = struct.pack("!BBH", 0x81, 0x80 | 126, ln)
    else:
        hdr = struct.pack("!BBQ", 0x81, 0x80 | 127, ln)
    sock.sendall(hdr + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(data)))


def _ws_messages(sock, buf, timeout=30):
    """Yield text messages until series_completed or timeout."""
    sock.settimeout(timeout)
    deadline = time.time() + timeout
    while time.time() < deadline:
        while len(buf) < 2:
            chunk = sock.recv(65536)
            if not chunk:
                return
            buf += chunk
        b0, b1 = buf[0], buf[1]
        ln, off = b1 & 0x7F, 2
        if ln == 126:
            while len(buf) < off + 2:
                buf += sock.recv(65536)
            ln = struct.unpack("!H", buf[off:off + 2])[0]
            off += 2
        elif ln == 127:
            while len(buf) < off + 8:
                buf += sock.recv(65536)
            ln = struct.unpack("!Q", buf[off:off + 8])[0]
            off += 8
        mask = None
        if b1 & 0x80:
            while len(buf) < off + 4:
                buf += sock.recv(65536)
            mask = buf[off:off + 4]
            off += 4
        while len(buf) < off + ln:
            chunk = sock.recv(65536)
            if not chunk:
                break
            buf += chunk
        payload, buf = buf[off:off + ln], buf[off + ln:]
        if mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        opcode = b0 & 0x0F
        if opcode == 9:      # ping -> pong (echo payload as text frame)
            _ws_send(sock, payload.decode("utf-8", "replace"))
            continue
        if opcode == 8:
            return
        text = payload.decode("utf-8", "replace")
        yield text
        if "series_completed" in text:
            return


def _tv_frame(obj):
    payload = json.dumps(obj, separators=(",", ":"))
    return f"~m~{len(payload)}~m~{payload}"


def fetch_bars(symbol, timeframe="5", bars=300, cache_ttl=120,
               state_dir=STATE_DIR, offline=None, timeout=30):
    """OHLCV bars for 'DFM:EMAAR' from TradingView's unofficial chart
    websocket. timeframe: '5' (5-minute) or '1D'. Returns list of dicts
    {ts (epoch), time (GST iso), o,h,l,c,v} oldest first.
    offline: path to a JSON file with that same list (fixtures / CSV import
    converted by the user) - no network."""
    if offline:
        return read_json(offline, [])
    cache_key = f"bars:{symbol}:{timeframe}:{bars}"
    cached = _cache_get(cache_key, cache_ttl, state_dir)
    if cached is not None:
        return cached
    sock, buf = _ws_connect("data.tradingview.com",
                            "/socket.io/websocket?from=chart%2F&type=chart",
                            timeout=timeout)
    series = []
    try:
        cs = "cs_" + base64.b32encode(os.urandom(6)).decode().lower().rstrip("=")
        for obj in (
            {"m": "set_auth_token", "p": ["unauthorized_user_token"]},
            {"m": "chart_create_session", "p": [cs, ""]},
            {"m": "resolve_symbol", "p": [cs, "sds_sym_1",
             json.dumps({"symbol": symbol, "adjustment": "splits",
                         "session": "regular"})]},
            {"m": "create_series", "p": [cs, "sds_1", "s1", "sds_sym_1",
                                          timeframe, bars, ""]},
        ):
            # resolve_symbol expects the symbol spec prefixed with '='
            if obj["m"] == "resolve_symbol":
                obj["p"][2] = "=" + obj["p"][2]
            _ws_send(sock, _tv_frame(obj))
        for text in _ws_messages(sock, buf, timeout=timeout):
            rest = text
            while rest.startswith("~m~"):
                try:
                    _, ln, rest = rest.split("~m~", 2)
                    ln = int(ln)
                except ValueError:
                    break
                payload, rest = rest[:ln], rest[ln:]
                if payload.startswith("~h~"):
                    _ws_send(sock, f"~m~{len(payload)}~m~{payload}")
                    continue
                try:
                    obj = json.loads(payload)
                except ValueError:
                    continue
                if obj.get("m") in ("timescale_update", "du"):
                    for value in obj["p"][1].values():
                        if isinstance(value, dict) and "s" in value:
                            series = value["s"]
                elif obj.get("m") in ("symbol_error", "series_error", "critical_error"):
                    raise ConnectionError(f"TradingView error for {symbol}: {obj}")
    finally:
        try:
            sock.close()
        except OSError:
            pass
    out = []
    for row in series:
        v = row["v"]
        out.append({"ts": int(v[0]),
                    "time": dt.datetime.fromtimestamp(v[0], GST).isoformat(),
                    "o": v[1], "h": v[2], "l": v[3], "c": v[4],
                    "v": v[5] if len(v) > 5 else 0})
    out.sort(key=lambda b: b["ts"])
    if out:
        _cache_put(cache_key, out, state_dir)
    return out


def bars_by_day(bars):
    """Group intraday bars by GST calendar date."""
    days = {}
    for bar in bars:
        day = dt.datetime.fromtimestamp(bar["ts"], GST).date()
        days.setdefault(day, []).append(bar)
    return days


def opening_range(day_bars, minutes=15):
    """High/low of the first `minutes` of continuous trading (from 10:00)."""
    start = dt.time(10, 0)
    end_min = 10 * 60 + minutes
    window = []
    for bar in day_bars:
        t = dt.datetime.fromtimestamp(bar["ts"], GST)
        if start <= t.time() and t.hour * 60 + t.minute < end_min:
            window.append(bar)
    if not window:
        return None
    return {"high": max(b["h"] for b in window),
            "low": min(b["l"] for b in window),
            "bars": len(window)}


# --------------------------------------------------------------------------
# Indicators and setup detection (daily bars)
# --------------------------------------------------------------------------
def sma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def rsi(closes, period=14):
    if len(closes) <= period:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        diff = closes[i] - closes[i - 1]
        gains.append(max(diff, 0.0))
        losses.append(max(-diff, 0.0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    return 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)


def atr(bars, period=14):
    if len(bars) <= period:
        return None
    ranges = []
    for i in range(1, len(bars)):
        ranges.append(max(bars[i]["h"] - bars[i]["l"],
                          abs(bars[i]["h"] - bars[i - 1]["c"]),
                          abs(bars[i]["l"] - bars[i - 1]["c"])))
    return sum(ranges[-period:]) / period


def daily_setups(bars):
    """Rule-based daily setups on the last completed bar. A setup is a
    chart matching a rule, not a recommendation."""
    if len(bars) < 25:
        return []
    closes = [b["c"] for b in bars]
    last, prev = bars[-1], bars[-2]
    found = []
    prior20_high = max(b["h"] for b in bars[-21:-1])
    if last["c"] > prior20_high:
        found.append({"setup": "20-day closing-high breakout",
                      "level": round(prior20_high, 3)})
    sma20 = sma(closes, 20)
    if sma20 and prev["c"] < sma(closes[:-1], 20) and last["c"] > sma20:
        found.append({"setup": "reclaimed 20-day average", "level": round(sma20, 3)})
    r = rsi(closes)
    if r is not None and r < 30:
        found.append({"setup": "oversold (RSI14 < 30)", "level": round(r, 1)})
    if r is not None and 30 <= r < 45 and last["c"] > prev["c"] > bars[-3]["c"]:
        prev_rsi = rsi(closes[:-1])
        if prev_rsi is not None and prev_rsi < 32:
            found.append({"setup": "oversold bounce", "level": round(r, 1)})
    # bull flag: strong 5-day rise then 3 tight, slightly lower closes
    if len(bars) >= 10:
        pole = closes[-6] / closes[-11] - 1 if closes[-11] else 0
        flag = bars[-4:]
        flag_range = (max(b["h"] for b in flag) - min(b["l"] for b in flag))
        if pole > 0.06 and flag_range < 0.5 * (max(b["h"] for b in bars[-11:-5]) -
                                              min(b["l"] for b in bars[-11:-5])):
            found.append({"setup": "bull flag (approx.)",
                          "level": round(max(b["h"] for b in flag), 3)})
    return found


# --------------------------------------------------------------------------
# Sizing and risk
# --------------------------------------------------------------------------
def size_position(entry, stop, target, exchange, cfg):
    """Shares limited by budget, max position %, max order and max loss
    including round-trip charges. Returns dict with the binding limit."""
    if entry <= 0 or stop <= 0 or stop >= entry:
        raise ValueError("long-only sizing needs 0 < stop < entry")
    usable = cfg["budget_aed"] * (1 - cfg["cash_buffer_pct"] / 100.0)
    caps = {
        "budget": usable,
        "max_position_pct": cfg["budget_aed"] * cfg["max_position_pct"] / 100.0,
        "max_order": cfg["max_order_aed"],
    }
    by_value = min(caps.values())
    shares_by_value = int(by_value // entry)
    # max loss per share incl. charges both ways (approx at entry/stop values)
    loss_per_share = (entry - stop)
    shares = shares_by_value
    while shares > 0:
        total_loss = shares * loss_per_share + round_trip_charges_aed(
            shares * entry, shares * stop, exchange, cfg)
        if total_loss <= cfg["max_loss_per_trade_aed"]:
            break
        shares -= 1
    binding = "max_loss" if shares < shares_by_value else min(caps, key=caps.get)
    value = shares * entry
    est_charges = round_trip_charges_aed(value, shares * stop, exchange, cfg) if shares else 0.0
    reward = shares * (target - entry) - round_trip_charges_aed(
        value, shares * target, exchange, cfg) if shares and target else None
    risk = shares * loss_per_share + est_charges if shares else None
    return {
        "shares": shares, "value_aed": round(value, 2),
        "binding_limit": binding,
        "est_round_trip_charges_aed": round(est_charges, 2),
        "max_loss_aed": round(risk, 2) if risk is not None else None,
        "reward_aed": round(reward, 2) if reward is not None else None,
        "reward_risk": round(reward / risk, 2) if reward and risk else None,
    }


def risk_check(order, cfg, now=None, portfolio=None, prev_close=None):
    """order: {symbol, side, shares, entry, stop, target}. Returns
    (passed: bool, reasons: list[str]). Every BLOCK reason is listed."""
    now = now or now_gst()
    reasons = []
    symbol = order["symbol"]
    exchange, _ = split_symbol(symbol)
    entry, stop, target = order.get("entry"), order.get("stop"), order.get("target")
    shares = order.get("shares") or 0
    if symbol in cfg.get("blocked", []) or symbol.split(":")[-1] in cfg.get("blocked", []):
        reasons.append(f"{symbol} is on your blocked list")
    if order.get("side", "buy") != "buy" and not cfg.get("allow_short"):
        reasons.append("short selling is disabled in config (allow_short=false); "
                       "UAE retail shorting needs a regulated securities-lending arrangement")
    if cfg.get("require_stop") and not stop:
        reasons.append("no stop-loss set (require_stop=true)")
    if stop and entry and stop >= entry:
        reasons.append("stop must be below entry for a long trade")
    phase, trading = session_phase(now)
    if not trading:
        reasons.append(f"market is not trading today ({phase})")
    else:
        t = now.astimezone(GST).time()
        if t < parse_hhmm(cfg["no_entries_before"]):
            reasons.append(f"before your no-entries-before time {cfg['no_entries_before']} GST")
        if t > parse_hhmm(cfg["no_entries_after"]):
            reasons.append(f"after your no-entries-after time {cfg['no_entries_after']} GST")
        if t >= SESSION["pre_close"]:
            reasons.append("continuous trading has ended (pre-close auction from 14:45)")
    if entry and shares:
        value = entry * shares
        if value > cfg["max_order_aed"]:
            reasons.append(f"order value {fmt_aed(value)} exceeds max_order_aed "
                           f"{fmt_aed(cfg['max_order_aed'])}")
        if value < cfg["min_order_aed"]:
            reasons.append(f"order value {fmt_aed(value)} below min_order_aed "
                           f"{fmt_aed(cfg['min_order_aed'])} (DFM fixed AED 10 fee bites)")
        if stop:
            loss = shares * (entry - stop) + round_trip_charges_aed(
                value, shares * stop, exchange, cfg)
            if loss > cfg["max_loss_per_trade_aed"]:
                reasons.append(f"max loss {fmt_aed(loss)} incl. charges exceeds "
                               f"{fmt_aed(cfg['max_loss_per_trade_aed'])} per trade")
            if target:
                reward = shares * (target - entry) - round_trip_charges_aed(
                    value, shares * target, exchange, cfg)
                if loss > 0 and reward / loss < cfg["min_reward_risk"]:
                    reasons.append(f"reward:risk {reward/loss:.2f} below your minimum "
                                   f"{cfg['min_reward_risk']}")
    if prev_close and entry:
        down, up = price_limits(prev_close, cfg)
        if entry > up:
            reasons.append(f"entry above today's limit-up {up:.3f} "
                           f"(+{cfg['limit_up_pct']}% vs prev close {prev_close})")
        if entry < down:
            reasons.append(f"entry below today's limit-down {down:.3f} "
                           f"(-{cfg['limit_down_pct']}% vs prev close {prev_close})")
        if stop and stop < down:
            reasons.append(f"stop {stop} is below today's limit-down {down:.3f}; "
                           "it cannot execute today if the stock locks limit-down")
    if portfolio:
        today = now.astimezone(GST).date().isoformat()
        todays = [t for t in portfolio.get("trades", [])
                  if str(t.get("date", "")).startswith(today)]
        if len(todays) >= cfg["max_trades_per_day"]:
            reasons.append(f"already {len(todays)} trades today "
                           f"(max {cfg['max_trades_per_day']})")
        realized = sum(t.get("pnl_aed", 0) for t in todays)
        if realized <= -cfg["max_daily_loss_aed"]:
            reasons.append(f"daily loss limit hit ({fmt_aed(realized)} realized today)")
    return (not reasons), reasons


# --------------------------------------------------------------------------
# Google News RSS (news + disclosures)
# --------------------------------------------------------------------------
def google_news(query, limit=10, offline=None):
    if offline:
        with open(offline, encoding="utf-8") as fh:
            xml_text = fh.read()
    else:
        url = ("https://news.google.com/rss/search?q=" +
               urllib.parse.quote(query) + "&hl=en-AE&gl=AE&ceid=AE:en")
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=30) as resp:
            xml_text = resp.read().decode("utf-8", "replace")
    root = ET.fromstring(xml_text)
    items = []
    for item in root.iter("item"):
        def text(tag):
            el = item.find(tag)
            return el.text.strip() if el is not None and el.text else ""
        source = item.find("source")
        items.append({"title": text("title"), "link": text("link"),
                      "published": text("pubDate"),
                      "source": source.text.strip() if source is not None and source.text else ""})
        if len(items) >= limit:
            break
    return items


DISCLOSURE_KEYWORDS = {
    "results": ("results", "profit", "earnings", "revenue", "quarter", "half-year", "full-year"),
    "dividend": ("dividend", "distribution", "payout"),
    "board": ("board", "general assembly", "agm", "meeting"),
    "disclosure": ("disclosure", "announces", "announcement", "material"),
    "capital": ("rights issue", "capital increase", "share buyback", "buy-back", "ipo", "listing"),
}


def classify_disclosure(title):
    low = title.lower()
    for label, words in DISCLOSURE_KEYWORDS.items():
        if any(w in low for w in words):
            return label
    return "other"
