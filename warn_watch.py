"""Layoff-notice watch: ping the phone when one of the Company watch's three companies (or, for the
housing company, its owner or a sister company) files a state WARN notice.

WARN notices are the advance warnings (usually 60 days) that employers must file with a state before a
mass layoff or closure. Several state sites block automated readers, so this reads Big Local News's open,
daily-updated compilation of ~40 states' notices instead:
https://github.com/biglocalnews/warn-github-flow (transformer branch). Standard library only.

Which companies, and how their names appear in notices, is set in the WATCH_CONFIG secret or a local
watch_config.json (see watchcfg.py); output uses industry labels only. A company seen for the first time is
recorded silently (no alert for its past notices). Small cuts (under ~50 people at one site) don't require
a notice, so silence isn't proof of no layoffs.

Usage: python warn_watch.py STATE.json
"""
import csv
import io
import json
import re
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import watchcfg
from alerts import send

URL = ("https://raw.githubusercontent.com/biglocalnews/warn-github-flow/transformer/"
       "data/warn-transformer/processed/consolidated.csv")
SOURCE = "https://github.com/biglocalnews/warn-github-flow"
CFG = watchcfg.load()
FIRST_RUN_DAYS = 120                             # with no memory, alert only on notices this recent


def matchers(cfg):
    """{company key: function(rows) -> [(label, row)]} for each configured company."""
    out = {}
    for key, c in ((cfg or {}).get("companies") or {}).items():
        pats = [(label, re.compile(p, re.I)) for label, p in c.get("watch", {}).items()]
        excl = re.compile(c.get("exclude") or r"(?!x)x", re.I)
        def match(rows, pats=pats, excl=excl):
            for r in rows:
                name = (r.get("company") or "").strip().lower()
                if not pats or excl.search(name):
                    continue
                for label, rx in pats:
                    if rx.search(name):
                        yield label, r
                        break
        if pats:
            out[key] = match
    return out


def describe(who, r):
    jobs = r.get("jobs") or "?"
    where = ", ".join(x for x in (r.get("location", "").split("\n")[0].strip(), r.get("postal_code")) if x)
    when = r.get("notice_date") or "date not given"
    kind = "closure" if r.get("is_closure") == "True" else "layoff"
    return f"{who[0].upper() + who[1:]}: {jobs} jobs, {kind}, {where} (dated {when})."


def main(state_path):
    ms = matchers(CFG)
    if not ms:
        print("No watch config (WATCH_CONFIG secret or watch_config.json): nothing to check.")
        return
    sp = Path(state_path)
    state = json.loads(sp.read_text()) if sp.exists() else {}
    seen = set(state.get("seen", []))
    known = set(state.get("companies", ["housing"] if state else []))
    req = urllib.request.Request(URL, headers={"User-Agent": "econ-grade/1.0"})
    rows = list(csv.DictReader(io.StringIO(urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "replace"))))
    cutoff = (date.today() - timedelta(days=FIRST_RUN_DAYS)).isoformat()
    new, all_hits = [], []
    for key, match in ms.items():
        hits = list(match(rows))
        all_hits += hits
        fresh = [(w, r) for w, r in hits if r["hash_id"] not in seen]
        if key not in known:          # newly added company: record its history without alerting
            fresh = [] if state else [(w, r) for w, r in fresh if (r.get("notice_date") or "") >= cutoff]
        new += fresh
        print(f"{key}: {len(hits)} notices on record, {len(fresh)} new" + ("" if key in known else " (first check)"))
        for w, r in sorted(hits, key=lambda x: x[1].get("notice_date") or "", reverse=True)[:5]:
            print("  ", "NEW" if (w, r) in fresh else "   ", describe(w, r))
    if new:
        who = sorted({w for w, _ in new})
        body = "\n".join(describe(w, r) for w, r in new[:6])
        if len(new) > 6:
            body += f"\n…and {len(new) - 6} more."
        body += "\nWARN notices are filed ahead of layoffs of about 50+ people at one site."
        send(f"Layoff notice filed: {', '.join(who)}", body, "office", 5 if any("housing" in w.lower() for w in who) else 4, click=SOURCE)
    sp.write_text(json.dumps({"seen": sorted(seen | {r["hash_id"] for _, r in all_hits}), "companies": sorted(known | set(ms)),
                              "checked": date.today().isoformat(), "notices": len(rows)}))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "warn_state.json")
