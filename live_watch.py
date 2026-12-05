"""24-hour market-drop alert (rolling window, built for round-the-clock trading).

Every run (about every 15 minutes) it pulls the last two days of 15-minute prices for QQQ (tracks the
Nasdaq-100) and SPY (tracks the S&P 500), including pre- and after-market trading, and alerts when the
latest price is 5% or more below its highest point in the past 24 hours. After an alert it stays quiet
until the drop recovers to under 3%, so a slide doesn't ping you every 15 minutes.

Prices come from Yahoo Finance's public chart feed: no account or key needed. It is unofficial and could
change; if it fails, the run logs it and the daily-close alert (market_watch.py, FRED) is the backup.

Usage: python live_watch.py STATE.json   (remembers which drops were already alerted; kept in the Actions cache)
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


def history(sym):
    """[(unix_ts, price)] at 15-minute steps over the last 2 days, pre/after-market included."""
    url = (f"https://query1.finance.yahoo.com/v8/finance/chart/{sym}"
           "?interval=15m&range=2d&includePrePost=true")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    r = json.load(urllib.request.urlopen(req, timeout=20))["chart"]["result"][0]
    pts = [(t, c) for t, c in zip(r["timestamp"], r["indicators"]["quote"][0]["close"]) if c]
    live = r["meta"].get("regularMarketPrice"), r["meta"].get("regularMarketTime")
    if live[0] and live[1] and live[1] > pts[-1][0]:
        pts.append((live[1], live[0]))
    return pts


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


def run(state, now=None):
    now = now or int(time.time())
    fired = []
    for sym, name in SYMBOLS.items():
        try:
            pts = history(sym)
        except Exception as e:
            print(sym, "price feed failed:", type(e).__name__, e)
            continue
        st = state.setdefault(sym, {"prices": [], "alerted": False})
        st["prices"] = [list(p) for p in pts[:-1]]          # the feed already holds the window
        drop, fire, peak = step(state, sym, pts[-1][0], pts[-1][1], now)
        st["prices"] = []                                    # only the alert flag needs keeping
        ts = time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(pts[-1][0]))
        print(f"{sym} {pts[-1][1]:.2f} at {ts}" + (f", {drop:+.1f}% vs 24h high {peak:.2f}" if drop is not None else ""))
        if fire:
            fired.append((drop, f"{name} is at {pts[-1][1]:,.2f}, {abs(drop):.1f}% below its 24-hour high of {peak:,.2f}."))
    if fired:   # one notification even if both indexes trip together
        worst = min(d for d, _ in fired)
        send(f"Stock market down {abs(worst):.1f}% in 24 hours",
             " ".join(t for _, t in fired) + " A fall this fast is rare. Check the stress test on the dashboard.",
             "rotating_light", 5)
    return state


if __name__ == "__main__":
    path = sys.argv[1]
    try:
        state = json.load(open(path))
    except (OSError, ValueError):
        state = {}
    json.dump(run(state), open(path, "w"))
