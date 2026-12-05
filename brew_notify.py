"""Send the morning-brew push notification (run by GitHub Actions when docs/brew.json changes)."""
import json
from datetime import date
from pathlib import Path

from alerts import DASH, send

b = json.loads((Path(__file__).parent / "docs" / "brew.json").read_text())
day = date.fromisoformat(b["date"]).strftime("%a %b %-d")
arrow = {"improving": "↑", "worsening": "↓", "mixed": "↕", "steady": "→"}
body = b["headline"] + "\n" + "\n".join(f"{arrow.get(t['direction'], '•')} {t['title']}" for t in b["themes"])
if b.get("ai_watch"):
    body += "\nAI & work: " + b["ai_watch"]["summary"]
cw = b.get("company_watch") or {}
if cw.get("companies"):
    body += "\nCompany watch: " + " · ".join(f"{c.get('short') or c['label'].split()[0]} {c['score']}" for c in cw["companies"])
send(f"☕ Morning brew · {day}", body, "coffee", 3, click=DASH + "brew.html")
