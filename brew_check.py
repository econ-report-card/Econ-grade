"""Check docs/brew.json before publishing: required fields, sizes, links, banned hype words.

Usage: python brew_check.py [docs/brew.json]   (exit 1 with a list of problems)
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).parent
HYPE = re.compile(r"\b(plung\w*|soar\w*|panic\w*|crash\w*|bloodbath|meltdown|explod\w*|collaps\w*|tank(s|ed|ing)?)\b", re.I)
DIRECTIONS = {"improving", "worsening", "mixed", "steady"}
CONF = {"high", "medium", "low"}
PAYWALLED = re.compile(r"https?://([^/]+\.)?(nytimes|wsj|ft|bloomberg|economist|washingtonpost|barrons|theatlantic|"
                       r"newyorker|businessinsider|wired|foreignaffairs|politico\.com/pro|inman|crainsdetroit|therealdeal|bizjournals|"
                       r"seattletimes|marketwatch|theinformation|nationalmortgagenews|americanbanker|reuters\.com/pro)\.", re.I)


def check(path):
    b = json.loads(Path(path).read_text())
    errs = []
    for k in ("date", "headline", "summary", "themes", "calendar", "question"):
        if not b.get(k):
            errs.append(f"missing {k}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(b.get("date", ""))):
        errs.append("date must be YYYY-MM-DD")
    th = b.get("themes") or []
    if not 2 <= len(th) <= 6:
        errs.append(f"{len(th)} themes (want 3-5)")
    links = []
    for i, t in enumerate(th, 1):
        for k in ("title", "direction", "area", "dashboard", "body", "confidence", "sources"):
            if not t.get(k):
                errs.append(f"theme {i}: missing {k}")
        if t.get("direction") not in DIRECTIONS:
            errs.append(f"theme {i}: direction must be one of {sorted(DIRECTIONS)}")
        if t.get("confidence") not in CONF:
            errs.append(f"theme {i}: confidence must be one of {sorted(CONF)}")
        links += [s.get("url") for s in t.get("sources", [])]
    q = b.get("question") or {}
    links += [r.get("url") for r in q.get("reading", [])]
    links += [h.get("url") for h in b.get("headlines", [])]
    TONES = {"good", "warning", "serious", "critical", "neutral"}
    rc = b.get("recap") or []
    if len(rc) > 5:
        errs.append(f"{len(rc)} recap cards (want 2-5)")
    for i, c in enumerate(rc, 1):
        for k in ("kick", "hl", "why"):
            if not c.get(k):
                errs.append(f"recap card {i}: missing {k}")
        if c.get("tone", "neutral") not in TONES:
            errs.append(f"recap card {i}: tone must be one of {sorted(TONES)}")
        if len(c.get("hl", "")) > 120:
            errs.append(f"recap card {i}: hl too long (120 chars max)")
        links += [s.get("url") for s in c.get("sources", [])]
    for u in links:
        if not u or not re.match(r"https?://", u):
            errs.append(f"bad link: {u!r}")
        elif PAYWALLED.match(u):
            errs.append(f"paywalled link (not allowed): {u}")
    # our own words only: quoted article titles may use whatever words their publishers chose
    own = [b.get("headline"), b.get("summary"), (b.get("question") or {}).get("text")]
    own += [t.get(k) for t in th for k in ("title", "body", "dashboard")]
    own += [c.get(k) for c in rc for k in ("kick", "hl", "why", "watch")]
    aw = b.get("ai_watch")
    if not aw or not aw.get("take") or not aw.get("signals"):
        errs.append("missing ai_watch (summary, take, signals)")
    else:
        for i, x in enumerate(aw["signals"], 1):
            if not x.get("name") or "fits" not in x or not x.get("reading"):
                errs.append(f"ai_watch signal {i}: needs name, fits, reading")
        own.append(aw.get("take", ""))
    rw = b.get("company_watch")
    if not rw or not rw.get("take") or not rw.get("companies"):
        errs.append("missing company_watch (take, companies, articles)")
    else:
        for i, a in enumerate(rw.get("articles", []), 1):
            if not a.get("title") or not a.get("why") or not a.get("company"):
                errs.append(f"company_watch article {i}: needs company, title, url, why")
            links.append(a.get("url"))
        own.append(rw.get("take", ""))
    for u in links[len(links) - len((rw or {}).get("articles", [])):] if rw else []:
        if not u or not re.match(r"https?://", u):
            errs.append(f"bad link: {u!r}")
        elif PAYWALLED.match(u):
            errs.append(f"paywalled link (not allowed): {u}")
    text = " ".join(x for x in own if x)
    for m in set(m.group(0).lower() for m in HYPE.finditer(text)):
        errs.append(f"hype word: {m}")
    if len(b.get("headline", "")) > 220:
        errs.append("headline too long (220 chars max)")
    return errs


if __name__ == "__main__":
    errs = check(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "brew.json")
    print("\n".join(errs) if errs else "brew.json OK")
    sys.exit(1 if errs else 0)
