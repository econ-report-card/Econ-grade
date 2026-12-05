"""Last line of defense for the Company watch: before the morning-brew notification goes out, replace any
real company name that slipped into docs/brew.json (or its archive copy) with its industry label.

Runs in GitHub Actions, where the private WATCH_CONFIG secret holds the names (watchcfg.py), so the public
repo never needs to list them. Prints only whether anything changed. Exit 0 either way.
"""
import json
from pathlib import Path

import watchcfg

ROOT = Path(__file__).parent


def main():
    cfg = watchcfg.load()
    if not cfg:
        print("No watch config: nothing to check.")
        return
    mask = watchcfg.masker(cfg)
    def walk(x):
        if isinstance(x, dict):
            return {k: walk(v) for k, v in x.items()}
        if isinstance(x, list):
            return [walk(v) for v in x]
        return mask(x) if isinstance(x, str) and not x.startswith("http") else x
    changed = []
    b = json.loads((ROOT / "docs" / "brew.json").read_text())
    for p in (ROOT / "docs" / "brew.json", ROOT / "docs" / "brew" / f"{b['date']}.json"):
        if p.exists():
            d = json.loads(p.read_text())
            m = walk(d)
            if m != d:
                p.write_text(json.dumps(m, indent=1, ensure_ascii=False))
                changed.append(str(p.relative_to(ROOT)))
    print("Masked a company name in: " + ", ".join(changed) if changed else "No company names found.")


if __name__ == "__main__":
    main()
