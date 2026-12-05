"""Layoff-notice watch: ping the phone when Example Co., its owner or a sister company files a WARN notice.

WARN notices are the advance warnings (usually 60 days) that employers must file with a state before a
mass layoff or closure. Several state sites block automated readers, so this reads
Big Local News's open, daily-updated compilation of ~40 states' notices instead:
https://github.com/biglocalnews/warn-github-flow (transformer branch). Standard library only.

The companies watched (a bellwether for US company health) are set in the WATCH_CONFIG secret or a
local watch_config.json (see watchcfg.py); output names them only as "Example Co.", "Example Co.'s owner" and
"a sister company". Small cuts (under ~50 people at one site) don't require a notice, so silence isn't proof of no layoffs.

Usage: python warn_watch.py STATE.json   (remembers notices already seen; first run alerts only on recent ones)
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
CFG = watchcfg.load() or {}
WATCH = CFG.get("watch", {})
EXCLUDE = CFG.get("exclude") or r"(?!x)x"
FIRST_RUN_DAYS = 120                             # with no memory, alert only on notices this recent


def matches(rows):
    for r in rows:
        name = (r.get("company") or "").lower()
        if re.search(EXCLUDE, name):
            continue
        for who, pat in WATCH.items():
            if re.search(pat, name):
                yield who, r
                break


def describe(who, r):
    jobs = r.get("jobs") or "?"
    where = ", ".join(x for x in (r.get("location", "").split("\n")[0].strip(), r.get("postal_code")) if x)
    when = r.get("notice_date") or "date not given"
    kind = "closure" if r.get("is_closure") == "True" else "layoff"
    return f"{who[0].upper() + who[1:]}: {jobs} jobs, {kind}, {where} (dated {when})."


def main(state_path):
    if not WATCH:
        print("No watch config (WATCH_CONFIG secret or watch_config.json): nothing to check.")
        return
    sp = Path(state_path)
    state = json.loads(sp.read_text()) if sp.exists() else {}
    seen = set(state.get("seen", []))
    first = not state
    req = urllib.request.Request(URL, headers={"User-Agent": "econ-grade/1.0"})
    rows = list(csv.DictReader(io.StringIO(urllib.request.urlopen(req, timeout=120).read().decode("utf-8", "replace"))))
    hits = list(matches(rows))
    cutoff = (date.today() - timedelta(days=FIRST_RUN_DAYS)).isoformat()
    new = [(w, r) for w, r in hits if r["hash_id"] not in seen
           and (not first or (r.get("notice_date") or "") >= cutoff)]
    print(f"{len(rows)} notices, {len(hits)} from the watch list, {len(new)} new" + (" (first run)" if first else ""))
    for w, r in sorted(hits, key=lambda x: x[1].get("notice_date") or "", reverse=True)[:12]:
        print("  ", "NEW" if (w, r) in new else "   ", describe(w, r))
    if new:
        who = sorted({w for w, _ in new})   # generic labels only
        body = "\n".join(describe(w, r) for w, r in new[:6])
        if len(new) > 6:
            body += f"\n…and {len(new) - 6} more."
        body += "\nWARN notices are filed ahead of layoffs of about 50+ people at one site."
        send(f"Layoff notice filed: {', '.join(who)}", body, "office", 5, click=SOURCE)
    state = {"seen": sorted(seen | {r["hash_id"] for _, r in hits}), "checked": date.today().isoformat(),
             "notices": len(rows)}
    sp.write_text(json.dumps(state))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "warn_state.json")
