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


def load():
    raw = os.environ.get("WATCH_CONFIG") or (PATH.read_text() if PATH.exists() else "")
    if not raw.strip():
        return None
    # tolerate common copy-paste changes: curly quotes, non-breaking spaces, a stray byte-order mark
    fixed = (raw.strip().lstrip("﻿").replace("“", '"').replace("”", '"')
             .replace("‘", "'").replace("’", "'").replace(" ", " "))
    try:
        cfg = json.loads(fixed)
    except ValueError as e:     # never print the text itself: the logs are public
        print(f"WATCH_CONFIG isn't valid JSON ({e.msg} at character {e.pos} of {len(fixed)}); "
              "skipping the Company watch's live parts.")
        return None
    if "companies" not in cfg and "watch" in cfg:       # older one-company format
        cfg = json.loads(json.dumps(cfg).replace("Example Co.'s owner", "the housing company's owner")
                         .replace("Example Co.", "Housing & mortgage company"))
        cfg = {"companies": {"housing": cfg}}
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
