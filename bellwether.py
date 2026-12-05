"""Company watch: layoff pressure at three large US companies in different industries (housing & mortgage,
retail, shipping), each 0-100 (higher = cuts more likely), as a real-life look at how US companies are doing.
Writes docs/bellwether.json.

The companies are shown by industry only. Their names, tickers and search terms live in the WATCH_CONFIG
secret / a local watch_config.json (watchcfg.py), never in this repo.

A judgment scale, not a tested model: there is no track record to score it against. Most factors come from
public reporting (bellwether_factors.json, updated when the news changes them); factors with an "auto" kind are
recalculated from live data each run:
  housing      30-year mortgage rate and existing-home sales vs a year ago (FRED)
  retail       inflation-adjusted retail sales vs a year ago and consumer sentiment (FRED)
  freight      freight shipments and real goods spending vs a year ago (FRED)
  jobs:SERIES  jobs in the company's industry vs a year ago (FRED)
  stock        the company's (or owner's) stock vs its 52-week high (Yahoo chart feed, keyless)
State layoff notices (WARN) from the last 120 days: for a company marked warn_floor, any notice lifts its score
to at least 80 (Warning); otherwise a notice counts like any other warning signal. Each signal marked "yes"
adds 5.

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


def yoy(s):
    s = s.dropna()
    prev = s[s.index <= s.index[-1] - timedelta(days=360)]
    return float((s.iloc[-1] / prev.iloc[-1] - 1) * 100) if len(prev) else None


def auto_score(kind, refresh):
    """Live score (0-100, higher = more pressure) and a plain-language reading for one auto factor."""
    from score import fetch
    f = lambda sid: fetch(sid, refresh)
    if kind == "housing":
        rate, sales = f("MORTGAGE30US"), f("EXHOSLUSM495S")
        r, y = float(rate.iloc[-1]), yoy(sales)
        s1 = clamp(70 + 15 * (r - 7))                      # 6% -> 55, 7% -> 70, 8% -> 85
        s2 = clamp(60 - 2 * y) if y is not None else s1   # -10% a year -> 80, +10% -> 40
        return round((s1 + s2) / 2), (f"30-year mortgage rate {r:.2f}%; existing-home sales {float(sales.iloc[-1]) / 1e6:.2f}M a year"
                                      + (f", {y:+.1f}% vs a year ago" if y is not None else ""))
    if kind == "retail":
        sales, mood = f("RRSFS"), f("UMCSENT")
        y = yoy(sales)
        pct = float((mood.loc["1990":] < mood.iloc[-1]).mean() * 100)
        s1 = clamp(66 - 8 * y)                             # +2% real growth -> 50, -2% -> 82
        s2 = clamp(100 - pct)                              # gloomier than usual -> more pressure
        return round(0.7 * s1 + 0.3 * s2), (f"Retail sales after inflation {y:+.1f}% vs a year ago; consumer sentiment {float(mood.iloc[-1]):.0f}, "
                                            + (f"higher than {pct:.0f}% of months since 1990" if pct >= 1 else "the lowest since at least 1990"))
    if kind == "freight":
        ship, goods = f("FRGSHPUSM649NCIS"), f("DGDSRX1")
        y1, y2 = yoy(ship), yoy(goods)
        s1 = clamp(55 - 2.5 * y1)                          # -10% shipments -> 80
        s2 = clamp(62 - 6 * y2)                            # +2% real goods spending -> 50, -2% -> 74
        return round((s1 + s2) / 2), f"Freight shipments {y1:+.1f}% vs a year ago; spending on goods after inflation {y2:+.1f}%"
    if kind.startswith("jobs:"):
        s = f(kind[5:])
        y = yoy(s)
        return round(clamp(50 - 10 * y)), f"{float(s.iloc[-1]) / 1000:.2f} million jobs nationwide, {y:+.1f}% vs a year ago"
    raise ValueError(kind)


def stock(ticker):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?interval=1d&range=1y"
    req = urllib.request.Request(url, headers={"User-Agent": "econ-grade/1.0"})
    r = json.loads(urllib.request.urlopen(req, timeout=30).read())["chart"]["result"][0]
    closes = [c for c in r["indicators"]["quote"][0]["close"] if c is not None]
    last, hi = closes[-1], max(closes)
    q = closes[-64] if len(closes) > 64 else closes[0]
    return {"from_high": round((last / hi - 1) * 100, 1), "chg_3m": round((last / q - 1) * 100, 1),
            "as_of": date.fromtimestamp(r["timestamp"][-1]).isoformat()}


def warn_recent(cfg):
    """{company key: {"recent": [...], "last": str}} from the open WARN compilation."""
    import csv
    import io
    from warn_watch import URL, describe, matchers
    req = urllib.request.Request(URL, headers={"User-Agent": "econ-grade/1.0"})
    rows = list(csv.DictReader(io.StringIO(urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "replace"))))
    cut = (date.today() - timedelta(days=RECENT_DAYS)).isoformat()
    out = {}
    for key, match in matchers(cfg).items():
        hits = list(match(rows))
        recent = [describe(w, r) for w, r in hits if (r.get("notice_date") or "") >= cut]
        dated = sorted((r.get("notice_date") or "", describe(w, r)) for w, r in hits if r.get("notice_date"))
        out[key] = {"recent": recent, "last": dated[-1][1] if dated else None}
    return out


def build(refresh=True, offline=False):
    import watchcfg
    cfg = watchcfg.load()
    spec = json.loads((ROOT / "bellwether_factors.json").read_text())
    prev = json.loads(OUT.read_text()) if OUT.exists() else {}
    prev_by = {c["key"]: c for c in prev.get("companies", [])}
    notes = []
    warn = None
    if cfg and not offline:
        try:
            warn = warn_recent(cfg)
        except Exception as e:
            notes.append(f"layoff notices unavailable this run ({type(e).__name__})")
    today = date.today().isoformat()
    companies = []
    for c in spec["companies"]:
        pc = prev_by.get(c["key"], {})
        live = dict(pc.get("live") or {})
        ccfg = watchcfg.company(cfg, c["key"])
        if ccfg.get("ticker") and not offline:
            try:
                live["stock"] = stock(ccfg["ticker"])
            except Exception as e:
                notes.append(f"{c['short']} stock unavailable this run ({type(e).__name__}); showing the last reading")
        if warn is not None:
            live["warn"] = warn.get(c["key"])
        factors = []
        for f in c["factors"]:
            f = dict(f)
            kind = f.get("auto")
            if kind == "stock":
                k = live.get("stock")
                if k:
                    f["score"] = round(clamp(f["score"] + min(40, max(0, -k["from_high"] - 15))))
                    f["reading"] = f"Stock {k['from_high']:+.1f}% from its 52-week high, {k['chg_3m']:+.1f}% in 3 months"
            elif kind:
                try:
                    f["score"], f["reading"] = auto_score(kind, refresh)
                except Exception as e:
                    old = next((x for x in pc.get("factors", []) if x["key"] == f["key"]), None)
                    if old:
                        f["score"], f["reading"] = old["score"], old.get("reading")
                    notes.append(f"{c['short']} {f['name'].lower()} unavailable ({type(e).__name__})")
            factors.append(f)
        base = sum(f["weight"] * f["score"] for f in factors) / sum(f["weight"] for f in factors)
        signals = []
        for s in c["signals"]:
            s = dict(s)
            if s["key"] == "warn":
                w = live.get("warn")
                s["status"] = "unknown" if w is None else ("yes" if w["recent"] else "no")
                s["note"] = ("; ".join(w["recent"][:4]) + (f" (+{len(w['recent']) - 4} more)" if len(w["recent"]) > 4 else "")
                             if w and w["recent"] else
                             f"None in the last {RECENT_DAYS} days." + (f" Last: {w['last']}" if w and w.get("last") else ""))
            signals.append(s)
        floor = c.get("warn_floor") and any(s["key"] == "warn" and s["status"] == "yes" for s in signals)
        bumps = sum(5 for s in signals if s["status"] == "yes" and not (s["key"] == "warn" and c.get("warn_floor")))
        score = clamp(base + bumps)
        if floor:
            score = max(score, 80)
        score = round(score)
        lo, hi, level, tone = band(score)
        top = sorted(factors, key=lambda f: -f["weight"] * f["score"])[:2]
        text = (f"{level}. Biggest pressures: {top[0]['name'].lower()} and {top[1]['name'].lower()}."
                + (" A state layoff notice has been filed." if floor else ""))
        hist = [h for h in pc.get("history", []) if h[0] != today][-400:] + [[today, score]]
        companies.append({k: c[k] for k in ("key", "label", "short", "icon", "why")} | {"warn_floor": bool(c.get("warn_floor")),
            "score": score, "level": level, "tone": tone, "text": text, "base": round(base, 1), "bumps": bumps,
            "change": (score - pc["score"]) if pc.get("score") is not None else 0,
            "factors": factors, "signals": signals, "live": live, "judgment_updated": c["updated"],
            "stale": (date.today() - date.fromisoformat(c["updated"])).days > 60, "history": hist})
    avg = round(sum(c["score"] for c in companies) / len(companies))
    return {"companies": companies, "average": avg, "average_level": band(avg)[2], "average_tone": band(avg)[3],
            "bands": [{"min": a, "max": b, "name": n, "tone": t} for a, b, n, t in BANDS],
            "notes": notes, "generated": today}


if __name__ == "__main__":
    out = build(refresh="--offline" not in sys.argv, offline="--offline" in sys.argv)
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    for c in out["companies"]:
        print(f"{c['label']:28} {c['score']:3}/100 {c['level']:8} base {c['base']}, +{c['bumps']}")
    for n in out["notes"]:
        print("  note:", n)
