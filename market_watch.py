"""Market-drop alert: ping the phone when the stock market falls 5% or more in one day.

Uses daily closes from FRED (Nasdaq Composite and Nasdaq-100; FRED's S&P 500 posts a day later).
FRED adds each close the evening it happens or the next morning, so the alert arrives within hours
of the close, not during the trading day.

Usage: python market_watch.py STATE.json
STATE.json remembers the last close checked so each day alerts once. It is kept in the Actions cache.
"""
import json
import sys
import urllib.request
from datetime import date, timedelta
from io import StringIO

import pandas as pd

from alerts import send

THRESHOLD = -5.0
INDEXES = {"NASDAQCOM": "Nasdaq Composite", "NASDAQ100": "Nasdaq-100"}


def closes(sid):
    url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
    req = urllib.request.Request(url, headers={"User-Agent": "econ-grade/1.0"})
    df = pd.read_csv(StringIO(urllib.request.urlopen(req, timeout=60).read().decode()))
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    return s.dropna()


def check(state):
    # first run, or the cache was lost: look back 3 days rather than miss a drop
    seen = state.get("last_date") or str(date.today() - timedelta(days=3))
    moves, newest = {}, seen
    for sid, name in INDEXES.items():
        s = closes(sid)
        for d in s.index[-5:]:
            ds = d.strftime("%Y-%m-%d")
            if ds <= seen:
                continue
            i = s.index.get_loc(d)
            moves.setdefault(ds, []).append((name, (s.iloc[i] / s.iloc[i - 1] - 1) * 100, s.iloc[i]))
            newest = max(newest, ds)
    for ds in sorted(moves):
        worst = min(moves[ds], key=lambda m: m[1])
        print(ds, ", ".join(f"{n} {c:+.1f}%" for n, c, _ in moves[ds]))
        if worst[1] <= THRESHOLD:
            day = pd.Timestamp(ds).strftime("%a %b %-d")
            body = (" · ".join(f"{n} {c:+.1f}% to {v:,.0f}" for n, c, v in moves[ds])
                    + f" on {day}. A one-day fall this big is rare (about once a year on average, bunched in "
                      "turbulent periods). Check the stress test on the dashboard.")
            send(f"Stock market down {abs(worst[1]):.1f}% in a day", body, "rotating_light", 5)
    state["last_date"] = newest
    return state


if __name__ == "__main__":
    path = sys.argv[1]
    try:
        state = json.load(open(path))
    except (OSError, ValueError):
        state = {}
    json.dump(check(state), open(path, "w"))
