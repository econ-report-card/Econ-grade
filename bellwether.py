"""Example Company watch: layoff pressure at one bellwether US company (0-100, higher = cuts more likely),
used as a proxy for how US companies are doing. Writes docs/bellwether.json.

The real company is named only in the WATCH_CONFIG secret / local watch_config.json (watchcfg.py); everything
published says "Example Co.", "Example Co.'s owner" and "a sister company".

A judgment scale, not a tested model: there is no track record to score it against. Five factors come
from public reporting (bellwether_factors.json, updated when the news changes them); two are recalculated
from live data each run:
  - Housing market: 30-year mortgage rate and existing-home sales vs a year ago (FRED, keyless)
  - Owner's strength: adjusted by the owner's stock drop from its 52-week high (Yahoo chart feed, keyless)
A state layoff notice (WARN) from Example Co., its owner or a sister company in the last 120 days lifts the score to at
least 80 (Warning); each other warning signal marked "yes" adds 5.

Usage: python bellwether.py [--offline]
"""
import json
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT / "docs" / "bellwether.json"
BANDS = [(0, 19, "Calm", "good"), (20, 39, "Normal", "good"), (40, 59, "Watch", "warning"),
         (60, 79, "Caution", "serious"), (80, 100, "Warning", "critical")]
RECENT_DAYS = 120
clamp = lambda v: max(0.0, min(100.0, v))


def band(score):
    return next(b for b in BANDS if b[0] <= round(score) <= b[1])


def housing(refresh):
    from score import fetch
    rate, sales = fetch("MORTGAGE30US", refresh), fetch("EXHOSLUSM495S", refresh)
    r = float(rate.iloc[-1])
    yago = sales.index[-1] - timedelta(days=360)
    prev = sales[sales.index <= yago]
    yoy = float((sales.iloc[-1] / prev.iloc[-1] - 1) * 100) if len(prev) else None
    s_rate = clamp(70 + 15 * (r - 7))                 # 6% -> 55, 7% -> 70, 8% -> 85
    s_sales = clamp(60 - 2 * yoy) if yoy is not None else s_rate   # -10% a year -> 80, +10% -> 40
    return {"score": round((s_rate + s_sales) / 2), "mortgage_rate": round(r, 2), "rate_as_of": rate.index[-1].strftime("%Y-%m-%d"),
            "home_sales_m": round(float(sales.iloc[-1]) / 1e6, 2), "home_sales_yoy": None if yoy is None else round(yoy, 1),
            "sales_as_of": sales.index[-1].strftime("%Y-%m-%d")}


def stock():
    import watchcfg
    tk = (watchcfg.load() or {}).get("ticker")
    if not tk:
        raise LookupError("no ticker configured")
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{tk}?interval=1d&range=1y"
    req = urllib.request.Request(url, headers={"User-Agent": "econ-grade/1.0"})
    r = json.loads(urllib.request.urlopen(req, timeout=30).read())["chart"]["result"][0]
    closes = [c for c in r["indicators"]["quote"][0]["close"] if c is not None]
    last, hi = closes[-1], max(closes)
    q = closes[-64] if len(closes) > 64 else closes[0]
    return {"from_high": round((last / hi - 1) * 100, 1), "chg_3m": round((last / q - 1) * 100, 1),
            "as_of": date.fromtimestamp(r["timestamp"][-1]).isoformat()}


def warn_recent():
    import csv
    import io
    from warn_watch import URL, WATCH, describe, matches
    if not WATCH:
        raise LookupError("no watch config")
    req = urllib.request.Request(URL, headers={"User-Agent": "econ-grade/1.0"})
    rows = csv.DictReader(io.StringIO(urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "replace")))
    hits = list(matches(rows))
    cut = (date.today() - timedelta(days=RECENT_DAYS)).isoformat()
    recent = [describe(w, r) for w, r in hits if (r.get("notice_date") or "") >= cut]
    dated = sorted((r.get("notice_date") or "", describe(w, r)) for w, r in hits if r.get("notice_date"))
    return {"recent": recent, "last": dated[-1][1] if dated else None}


def build(refresh=True, offline=False):
    cfg = json.loads((ROOT / "bellwether_factors.json").read_text())
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    live, notes = {}, []
    for key, fn in (("housing", lambda: housing(refresh)), ("stock", stock), ("warn", warn_recent)):
        if offline and key != "housing":
            live[key] = (prev.get("live") or {}).get(key)
            continue
        try:
            live[key] = fn()
        except Exception as e:
            live[key] = (prev.get("live") or {}).get(key)       # keep last good reading
            notes.append(f"{key} unavailable this run ({type(e).__name__}); showing the last reading")
    factors = []
    for f in cfg["factors"]:
        f = dict(f)
        if f["key"] == "housing" and live.get("housing"):
            h = live["housing"]
            f["score"] = h["score"]
            f["reading"] = (f"30-year mortgage rate {h['mortgage_rate']:.2f}%; existing-home sales {h['home_sales_m']}M a year"
                            + (f", {h['home_sales_yoy']:+.1f}% vs a year ago" if h["home_sales_yoy"] is not None else ""))
        if f["key"] == "strength" and live.get("stock"):
            k = live["stock"]
            f["score"] = round(clamp(f["score"] + min(40, max(0, -k["from_high"] - 15))))
            f["reading"] = f"Owner's stock {k['from_high']:+.1f}% from its 52-week high, {k['chg_3m']:+.1f}% in 3 months"
        factors.append(f)
    total = sum(f["weight"] for f in factors)
    base = sum(f["weight"] * f["score"] for f in factors) / total
    signals = []
    for s in cfg["signals"]:
        s = dict(s)
        if s["key"] == "warn":
            w = live.get("warn")
            s["status"] = "unknown" if w is None else ("yes" if w["recent"] else "no")
            s["note"] = ("; ".join(w["recent"]) if w and w["recent"] else
                         f"None in the last {RECENT_DAYS} days." + (f" Last: {w['last']}" if w and w.get("last") else ""))
        signals.append(s)
    bumps = sum(5 for s in signals if s["status"] == "yes" and s["key"] != "warn")
    score = clamp(base + bumps)
    if any(s["key"] == "warn" and s["status"] == "yes" for s in signals):
        score = max(score, 80)
    score = round(score)
    lo, hi, level, tone = band(score)
    stale = (date.today() - date.fromisoformat(cfg["updated"])).days > 60
    hist = [h for h in prev.get("history", []) if h[0] != date.today().isoformat()][-400:] + [[date.today().isoformat(), score]]
    top = sorted(factors, key=lambda f: -f["weight"] * f["score"])[:2]
    text = (f"{level}: {'several pressures lining up' if score >= 60 else 'some pressure'}. Biggest drivers: "
            f"{top[0]['name'].lower()} and {top[1]['name'].lower()}."
            + (" A layoff notice has been filed." if any(s['key'] == 'warn' and s['status'] == 'yes' for s in signals) else ""))
    return {"score": score, "level": level, "tone": tone, "text": text, "base": round(base, 1), "bumps": bumps,
            "bands": [{"min": a, "max": b, "name": n, "tone": t} for a, b, n, t in BANDS],
            "change": (score - prev["score"]) if prev.get("score") is not None else 0,
            "factors": factors, "signals": signals, "live": live, "notes": notes,
            "judgment_updated": cfg["updated"], "stale": stale, "history": hist,
            "generated": date.today().isoformat()}


if __name__ == "__main__":
    out = build(refresh="--offline" not in sys.argv, offline="--offline" in sys.argv)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(f"Example Company watch: layoff pressure {out['score']}/100 ({out['level']}); base {out['base']}, +{out['bumps']}")
    for n in out["notes"]:
        print("  note:", n)
