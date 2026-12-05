"""Check docs/brew.json, then archive it as docs/brew/DATE.json and update docs/brew/index.json."""
import json
import shutil
import sys
from pathlib import Path

from brew_check import check

ROOT = Path(__file__).parent
src = ROOT / "docs" / "brew.json"
errs = check(src)
if errs:
    print("Not published:\n" + "\n".join(errs))
    sys.exit(1)
b = json.loads(src.read_text())
arch = ROOT / "docs" / "brew"
arch.mkdir(exist_ok=True)
shutil.copy(src, arch / f"{b['date']}.json")
dates = sorted((p.stem for p in arch.glob("????-??-??.json")), reverse=True)
(arch / "index.json").write_text(json.dumps(dates))
print(f"brew.json OK; archived {b['date']} ({len(dates)} editions)")
