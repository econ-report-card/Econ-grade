"""24-hour market-drop alert (rolling window, built for round-the-clock trading).

Every run (about every 15 minutes) it records the latest price of QQQ (tracks the Nasdaq-100) and SPY
(tracks the S&P 500), keeps the last 24 hours of prices, and alerts when the price is 5% or more below
its highest point in that window. After an alert it stays quiet until the drop recovers to under 3%,
so a slide doesn't ping you every 15 minutes.

Prices come from Finnhub's quote API (free key from finnhub.io, saved as the FINNHUB_API_KEY GitHub
secret). Without a key the script does nothing. The daily-close alert (market_watch.py) is the backup.

Usage: python live_watch.py STATE.json   (state is kept in the Actions cache)
"""
import json
import os
import sys
import time
import urllib.request

from alerts import send

SYMBOLS = {"QQQ": "Nasdaq-100 (QQQ)", "SPY": "S&P 500 (SPY)"}
ALERT_AT, RESET_AT = -5.0, -3.0
WINDOW = 24 * 3600
MIN_COVERAGE = 6 * 3600        # need at least 6 hours of history before judging a drop


def quote(sym, key):
    req = urllib.request.Request(f"https://finnhub.io/api/v1/quote?symbol={sym}",
                                 headers={"X-Finnhub-Token": key, "User-Agent": "econ-grade/1.0"})
    q = json.load(urllib.request.urlopen(req, timeout=20))
    return (int(q["t"]), float(q["c"])) if q.get("c") and q.get("t") else None


def step(state, sym, ts, price, now):
    """Add one price and return (drop_pct, should_alert, peak). Pure function of state, for testing."""
    s = state.setdefault(sym, {"prices": [], "alerted": False})
    if not s["prices"] or ts > s["prices"][-1][0]:      # a new trade, not the same quote as last run
        s["prices"].append([ts, price])
    s["prices"] = [p for p in s["prices"] if p[0] >= now - WINDOW - 3600]
    window = [p for p in s["prices"] if p[0] >= ts - WINDOW]
    if not window or ts - window[0][0] < MIN_COVERAGE and len(window) < 8:
        return None, False, None
    peak = max(p[1] for p in window)
    drop = (price / peak - 1) * 100
    fire = drop <= ALERT_AT and not s["alerted"]
    if fire:
        s["alerted"] = True
    elif drop > RESET_AT:
        s["alerted"] = False
    return drop, fire, peak


def run(state, key, now=None):
    now = now or int(time.time())
    for sym, name in SYMBOLS.items():
        try:
            q = quote(sym, key)
        except Exception as e:
            print(sym, "quote failed:", type(e).__name__)
            continue
        if not q:
            continue
        ts, price = q
        drop, fire, peak = step(state, sym, ts, price, now)
        print(f"{sym} {price:.2f}" + (f", {drop:+.1f}% from 24h high {peak:.2f}" if drop is not None else ", building history"))
        if fire:
            send(f"Stock market down {abs(drop):.1f}% in 24 hours",
                 f"{name} is at {price:,.2f}, {abs(drop):.1f}% below its high of {peak:,.2f} in the last 24 hours. "
                 "A fall this fast is rare. Check the stress test on the dashboard.", "rotating_light", 5)
    return state


if __name__ == "__main__":
    key = os.environ.get("FINNHUB_API_KEY", "").strip()
    if not key:
        print("FINNHUB_API_KEY not set; skipping the 24-hour market check.")
        sys.exit(0)
    path = sys.argv[1]
    try:
        state = json.load(open(path))
    except (OSError, ValueError):
        state = {}
    json.dump(run(state, key), open(path, "w"))
