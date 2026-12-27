"""Arunika FX Compass — live forex bot for predicted-forex-week-01.

MPPM(gamma=10) over five forex trading-day splits punishes variance, so this
bot trades only the liquid Kraken majors (EUR/USD, GBP/USD, AUD/USD,
USD/CAD, USD/CHF) at about 6% of equity notional per pair, at most four
pairs at once. Entry needs fast/slow trend agreement on 2-minute mids from
Kraken's public ticker; every position has a hard stop and take-profit in
price terms; each trading day locks at +$90 or stops at -$70 and flattens;
everything is flat before the 16:55 New York rollover pause, so no
overnight financing and no weekend/New Year gap exposure. The market is
closed 31 Dec 17:00 to 3 Jan 17:00 New York time and the bot sleeps then.
Every race order is tagged mf1.<commit8>.<n> with a persisted counter.
Key read from CT_SECRET_FILE / CT_API_KEY, never committed.
"""
import json, os, subprocess, time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

API = "https://api.predicted.gg"
COMMIT8 = os.environ.get("RACE_COMMIT8", "")
STATE_PATH = os.environ.get("BOT_STATE", "bot-state.json")
NY = ZoneInfo("America/New_York")
DEADLINE = datetime(2027, 1, 4, 22, 0, tzinfo=timezone.utc)
# predicted symbol -> Kraken ticker pair
PAIRS = {"EUR-USD.KRAKEN": "ZEURZUSD", "GBP-USD.KRAKEN": "ZGBPZUSD",
         "AUD-USD.KRAKEN": "AUDUSD", "USD-CAD.KRAKEN": "USDCAD",
         "USD-CHF.KRAKEN": "USDCHF"}
PER_PAIR = 0.06          # notional fraction of equity per pair
MAX_POS = 4
STOP, TAKE = -0.0016, 0.0020   # price-move stop / take-profit
DAY_LOCK, DAY_STOP = 90.0, -70.0
POLL = 120
COOLDOWN = 20 * 60

def load_key():
    if os.environ.get("CT_API_KEY"):
        return os.environ["CT_API_KEY"]
    return json.load(open(os.environ["CT_SECRET_FILE"]))["api_key"]

KEY = load_key()

def curl_json(url, method="GET", body=None, auth=False):
    args = ["curl", "-s", "--http1.1", "-m", "25", "-X", method,
            "-H", "User-Agent: arunika-fx-compass/1.0", "-H", "Accept: application/json"]
    if auth:
        args += ["-H", f"Authorization: Bearer {KEY}"]
    if body is not None:
        args += ["-H", "Content-Type: application/json", "-d", json.dumps(body)]
    args.append(url)
    out = subprocess.check_output(args).decode()
    return json.loads(out) if out.strip() else {}

def log(m):
    print(f"[{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}] {m}", flush=True)

class State:
    def __init__(self):
        self.counter = 0; self.hist = {}; self.entry = {}
        self.day_anchor = {}; self.done_days = []; self.cooldown = {}
        if os.path.exists(STATE_PATH):
            s = json.load(open(STATE_PATH))
            self.counter = s.get("counter", 0); self.hist = s.get("hist", {})
            self.entry = s.get("entry", {}); self.day_anchor = s.get("day_anchor", {})
            self.done_days = s.get("done_days", []); self.cooldown = s.get("cooldown", {})
    def save(self):
        tmp = STATE_PATH + ".tmp"
        json.dump({"counter": self.counter, "hist": self.hist, "entry": self.entry,
                   "day_anchor": self.day_anchor, "done_days": self.done_days,
                   "cooldown": self.cooldown}, open(tmp, "w"))
        os.replace(tmp, STATE_PATH)
    def tag(self):
        self.counter += 1; self.save()
        return f"mf1.{COMMIT8}.{self.counter}"

def prices():
    q = ",".join(PAIRS.values())
    d = curl_json(f"https://api.kraken.com/0/public/Ticker?pair={q}")
    res = d.get("result") if isinstance(d, dict) else None
    if not isinstance(res, dict):
        raise RuntimeError(f"kraken ticker error: {d}")
    out = {}
    for sym, pair in PAIRS.items():
        r = res.get(pair)
        if isinstance(r, dict) and r.get("a") and r.get("b"):
            out[sym] = (float(r["a"][0]) + float(r["b"][0])) / 2
    return out

def positions():
    d = curl_json(API + "/v1/positions", auth=True)
    return {p["symbol"]: p for p in d.get("items", []) if float(p.get("qty", 0)) != 0}

def equity():
    return float(curl_json(API + "/v1/account", auth=True)["equity"])

def place(st, symbol, side, notional=None, qty=None):
    body = {"client_order_id": st.tag(), "symbol": symbol, "asset_class": "fx",
            "side": side, "type": "market", "time_in_force": "gtc"}
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    else:
        body["qty"] = qty
    try:
        r = curl_json(API + "/v1/orders", "POST", body, auth=True)
        log(f"{side} {symbol} {body.get('notional') or qty} -> {(r.get('order') or {}).get('status')}")
        return True
    except Exception as e:
        log(f"order refused {symbol} {side}: {e}")
        return False

def close_pos(st, symbol, pos, why):
    qty = float(pos["qty"])
    side = "sell" if qty > 0 else "buy"
    if place(st, symbol, side, qty=str(abs(qty))):
        st.entry.pop(symbol, None)
        st.cooldown[symbol] = time.time() + COOLDOWN
        log(f"closed {symbol} ({why})")

def signal(hist):
    if len(hist) < 36:
        return 0
    fast = sum(hist[-6:]) / 6; slow = sum(hist[-30:]) / 30
    drift = (hist[-1] - hist[-30]) / hist[-30]
    diff = (fast - slow) / slow
    if diff > 0.00022 and drift > 0.00055:
        return 1
    if diff < -0.00022 and drift < -0.00055:
        return -1
    return 0

def market_state(now_utc):
    """Return (open_for_entries, flatten_now, trading_day_label)."""
    ny = now_utc.astimezone(NY)
    # Closed Thu 31 Dec 17:00 NY -> Sun 3 Jan 17:00 NY.
    closed_from = datetime(2026, 12, 31, 17, 0, tzinfo=NY)
    reopen = datetime(2027, 1, 3, 17, 0, tzinfo=NY)
    if closed_from <= ny < reopen:
        return False, False, "closed-newyear"
    # Weekend before the race week proper (Sun 27 Dec evening NY opens Mon).
    if ny.weekday() == 5 or (ny.weekday() == 6 and ny.hour < 17):
        return False, False, "closed-weekend"
    # Trading day ends 17:00 NY; label by the date it ends.
    end_date = ny.date() + timedelta(days=1) if ny.hour >= 17 else ny.date()
    label = end_date.isoformat()
    mins = ny.hour * 60 + ny.minute
    if 16 * 60 + 40 <= mins < 17 * 60 + 20:
        return False, True, label          # flatten into the rollover pause
    if mins >= 17 * 60 + 20 or mins < 16 * 60 + 40:
        return True, False, label
    return False, False, label

def main():
    st = State(); log(f"start commit8={COMMIT8} counter={st.counter}")
    while True:
        try:
            now = datetime.now(timezone.utc)
            if now >= DEADLINE:
                pos = positions()
                for sym, p in list(pos.items()):
                    if sym in PAIRS:
                        close_pos(st, sym, p, "deadline")
                log("deadline reached, flat, exit"); return
            open_entries, flatten, day = market_state(now)
            if day.startswith("closed"):
                log(f"market {day}, sleeping")
                st.save(); time.sleep(900); continue
            px = prices(); pos = positions(); eq = equity()
            st.day_anchor.setdefault(day, eq)
            day_pnl = eq - st.day_anchor[day]
            for sym, p in px.items():
                h = st.hist.setdefault(sym, []); h.append(p)
                del h[:-48]
            locked = day in st.done_days or day_pnl >= DAY_LOCK or day_pnl <= DAY_STOP
            if flatten or locked:
                for sym, p in list(pos.items()):
                    if sym in PAIRS:
                        close_pos(st, sym, p, "rollover/lock")
                if (day_pnl >= DAY_LOCK or day_pnl <= DAY_STOP) and day not in st.done_days:
                    st.done_days.append(day); log(f"day lock {day} pnl={day_pnl:.2f}")
            elif open_entries:
                held = [s for s in pos if s in PAIRS]
                for sym, p in px.items():
                    cur = pos.get(sym); qty = float(cur["qty"]) if cur else 0.0
                    if cur and sym in st.entry:
                        e = st.entry[sym]
                        move = (p - e["price"]) / e["price"] * (1 if qty > 0 else -1)
                        if move <= STOP or move >= TAKE:
                            close_pos(st, sym, cur, f"stop/take {move:.3%}"); continue
                    if cur or len(held) >= MAX_POS:
                        continue
                    if time.time() < st.cooldown.get(sym, 0):
                        continue
                    sig = signal(st.hist[sym])
                    if sig == 0:
                        continue
                    if place(st, sym, "buy" if sig > 0 else "sell", notional=eq * PER_PAIR):
                        st.entry[sym] = {"price": p, "side": sig}
                        held.append(sym)
            st.save()
            log(f"eq={eq:.2f} day={day} day_pnl={day_pnl:.2f} pos={list(pos)} open={open_entries}")
        except Exception as e:
            log(f"cycle error: {e}")
        time.sleep(POLL)

if __name__ == "__main__":
    main()
