"""Which real companies the Company watch follows, kept out of the public repo.

Names, tickers, search terms and masking rules live in the WATCH_CONFIG secret (GitHub Actions) or a local,
git-ignored watch_config.json. Format:
  {"companies": {"housing": {...}, "retail": {...}, "shipping": {...}}}
where each company has: "watch" {label: regex for state layoff-notice company names}, optional "exclude"
regex, "ticker", "mask" [[regex, label], ...] applied to all published text, and "feeds"
[[id, name, kind, role, [urls], days, optional [[regex, label], ...] applied to that feed's items only]].
Everything published uses industry labels only. Without a config, the live parts are skipped.
"""
import json
import os
import re
from pathlib import Path

PATH = Path(__file__).parent / "watch_config.json"


# Short per-company secrets (WATCH_HOUSING, WATCH_RETAIL, WATCH_SHIPPING) use a compact format; the
# public labels live here so the secrets only carry what must stay private:
#   {"w": [regex per WARN label], "x": exclude regex, "t": ticker,
#    "m": [[regex, mask-label index], ...], "f": [[days, kind, [urls], [[regex, mask-label index], ...]], ...]}
LABELS = {
    "housing": {"warn": ["Housing & mortgage company", "the housing company's owner", "a sister of the housing company"],
                "mask": ["[housing company]", "[housing company's owner]", "[a sister company]", "[an executive]"],
                "feeds": ["News: housing & mortgage company", "Housing & mortgage company: its own news and data",
                          "Housing & mortgage company: owner's press releases"]},
    "retail": {"warn": ["Retail company"], "mask": ["[retail company]", "[an executive]"], "feeds": ["News: retail company"]},
    "shipping": {"warn": ["Shipping company"], "mask": ["[shipping company]", "[an executive]"], "feeds": ["News: shipping company"]},
}


def expand(key, c):
    """Compact per-company secret -> the full company config."""
    lab = LABELS[key]
    ml = lambda pairs: [[p, lab["mask"][i]] for p, i in pairs or []]
    feeds = []
    for n, f in enumerate(c.get("f", [])):
        days, kind, urls = f[0], f[1], f[2]
        feeds.append([f"cw_{key}_{n}", lab["feeds"][min(n, len(lab["feeds"]) - 1)], kind,
                      "Company news" if kind == "news" else "Company announcements", urls, days] + ([ml(f[3])] if len(f) > 3 else []))
    return {"watch": dict(zip(lab["warn"], c.get("w", []))), "exclude": c.get("x"), "ticker": c.get("t"),
            "mask": ml(c.get("m")), "feeds": feeds}


def _clean(raw):
    # tolerate common copy-paste changes: curly quotes, non-breaking spaces, a stray byte-order mark
    return (raw.strip().lstrip("\ufeff").replace("\u201c", '"').replace("\u201d", '"')
            .replace("\u2018", "'").replace("\u2019", "'").replace("\u00a0", " "))


def load():
    parts = {}
    for key in LABELS:
        raw = os.environ.get("WATCH_" + key.upper(), "")
        if raw.strip():
            try:
                parts[key] = expand(key, json.loads(_clean(raw)))
            except (ValueError, KeyError, IndexError, TypeError) as e:
                print(f"WATCH_{key.upper()} isn't usable ({type(e).__name__}, {len(raw)} characters); skipping that company.")
    raw = os.environ.get("WATCH_CONFIG") or (PATH.read_text() if PATH.exists() else "")
    if not raw.strip():
        return {"companies": parts} if parts else None
    fixed = _clean(raw)
    try:
        cfg = json.loads(fixed)
    except ValueError as e:     # never print the text itself: the logs are public
        if not parts:
            print(f"WATCH_CONFIG isn't valid JSON ({e.msg} at character {e.pos} of {len(fixed)}); "
                  "skipping the Company watch's live parts.")
        return {"companies": parts} if parts else None
    if "companies" not in cfg and "watch" in cfg:       # older one-company format
        cfg = json.loads(json.dumps(cfg).replace("Example Co.'s owner", "the housing company's owner")
                         .replace("Example Co.", "Housing & mortgage company"))
        cfg = {"companies": {"housing": cfg}}
    cfg.setdefault("companies", {}).update(parts)          # the per-company secrets win
    return cfg


def company(cfg, key):
    return ((cfg or {}).get("companies") or {}).get(key) or {}


def _rules(pairs):
    return [(re.compile(p, re.I), label) for p, label in pairs or []]


def masker(cfg, extra=None):
    """Replace the real names with industry labels: every company's rules, plus any feed-specific ones."""
    rules = _rules(extra) + [r for c in ((cfg or {}).get("companies") or {}).values() for r in _rules(c.get("mask"))]
    def mask(s):
        if not s:
            return s
        for rx, label in rules:
            s = rx.sub(label, s)
        return s
    return mask


def feeds(cfg):
    """[(company key, (id, name, kind, role, urls, days), feed-specific mask pairs)]"""
    out = []
    for key, c in ((cfg or {}).get("companies") or {}).items():
        for f in c.get("feeds", []):
            out.append((key, tuple(f[:6]), f[6] if len(f) > 6 else None))
    return out
