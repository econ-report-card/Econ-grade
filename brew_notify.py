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
if b.get("exampleco_watch"):
    body += f"\nExample Co. watch: {b['exampleco_watch']['score']} · {b['exampleco_watch']['level']}"
send(f"☕ Morning brew · {day}", body, "coffee", 3, click=DASH + "brew.html")
