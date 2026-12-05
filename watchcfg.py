"""Which real company the Example Company watch follows, kept out of the public repo.

The names, search terms and ticker live in the WATCH_CONFIG secret (GitHub Actions) or in a local,
git-ignored watch_config.json. Everything published refers only to "Example Co.", "Example Co.'s owner" and
"a sister company". Without a config, the watch's live parts (layoff notices, stock, news) are skipped.
"""
import json
import os
import re
from pathlib import Path

PATH = Path(__file__).parent / "watch_config.json"


def load():
    raw = os.environ.get("WATCH_CONFIG") or (PATH.read_text() if PATH.exists() else "")
    return json.loads(raw) if raw.strip() else None


def masker(cfg):
    """Replace the watched names with generic labels. Without a config, a fallback still hides any word
    on the hashed list in brew_check.py (so nothing published names the real company even then)."""
    import hashlib
    from brew_check import UNNAMED
    rules = [(re.compile(p, re.I), label) for p, label in (cfg or {}).get("mask", [])]
    hashed = lambda m: "[Example Co.]" if hashlib.sha256(m.group(0).lower().encode()).hexdigest()[:16] in UNNAMED else m.group(0)
    def mask(s):
        if not s:
            return s
        for rx, label in rules:
            s = rx.sub(label, s)
        return re.sub(r"[A-Za-z]+", hashed, s)
    return mask
