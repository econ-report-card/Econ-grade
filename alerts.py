"""Push notifications via ntfy (https://ntfy.sh) when something meaningful changes.

Usage: python alerts.py PREVIOUS_grade.json NEW_grade.json
Env:   NTFY_TOPIC  - your private ntfy topic name (GitHub secret).
       TELEGRAM_BOT_TOKEN - token from @BotFather (GitHub secret). Message your bot once first.
       TELEGRAM_CHAT_ID   - optional; found automatically from the first person who messaged the bot.
       With neither channel set, prints instead of sending.
       DIGEST=1    - also send the weekly summary.
       DASH_URL    - link opened when you tap the notification.
"""
import json
import os
import sys
import urllib.request

DASH = os.environ.get("DASH_URL", "https://econ-report-card.github.io/Econ-grade/")
BANDS = "FDCBA"


def band(g):
    return BANDS.index(g[0]) if g and g[0] in BANDS else None


def changes(prev, new):
    alerts = []
    po, no = prev.get("overall", {}), new["overall"]
    if prev and band(po.get("grade")) is not None and band(no["grade"]) != band(po["grade"]):
        up = band(no["grade"]) > band(po["grade"])
        alerts.append(("Grade " + ("up" if up else "down") + f": {po['grade']} → {no['grade']}",
                       f"Overall score {po['score']:.0f} → {no['score']:.0f}. {new.get('summary', '')}",
                       "chart_with_upwards_trend" if up else "chart_with_downwards_trend", 4))
    pe = prev.get("early", {}).get("early", {}).get("signal", {})
    ne = new.get("early", {}).get("early", {}).get("signal", {})
    order = ["Warning", "Caution", "Watch", "Normal", "Calm"]
    if pe.get("level") and ne.get("level") and pe["level"] != ne["level"]:
        up = order.index(ne["level"]) > order.index(pe["level"])
        alerts.append((f"Early warning: {pe['level']} → {ne['level']}",
                       f"Readings like this were followed by a recession within a year {ne['rate']}% of the time "
                       f"(normal: {ne['base_rate']}%).", "eyes", 3 if up else 4))
    pw = {w["label"]: w["status"] for w in prev.get("forecast", {}).get("watch", [])}
    for w in new.get("forecast", {}).get("watch", []):
        before = pw.get(w["label"])
        if w["status"] == "tripped" and before != "tripped":
            alerts.append((f"Warning sign tripped: {w['label']}",
                           f"Now {w['value']}{w['unit']} (alert {w['side']} {w['threshold']}{w['unit']}). {w['why']}.",
                           "rotating_light", 5))
        elif before == "tripped" and w["status"] != "tripped":
            alerts.append((f"Warning sign cleared: {w['label']}", f"Now {w['value']}{w['unit']}.", "white_check_mark", 3))
    alerts += stress_changes(prev.get("stress") or {}, new.get("stress") or {})
    p_old = prev.get("forecast", {}).get("recession", {}).get("prob")
    p_new = new.get("forecast", {}).get("recession", {}).get("prob")
    if p_old is not None and p_new is not None:
        for lvl in (25, 50):
            if (p_old < lvl) != (p_new < lvl):
                alerts.append((f"Recession odds {'above' if p_new >= lvl else 'back below'} {lvl}%",
                               f"Next-6-month odds {p_old:.0f}% → {p_new:.0f}%.", "warning", 4))
    return alerts


STAGES = ["Holding", "Strained", "Breaking"]


def stress_changes(ps, ns):
    """Stress test: alert when a straw moves to watch or tripped, clears, or the overall stage changes."""
    alerts = []
    if not ns:
        return alerts
    if ps.get("stage") and ps["stage"] != ns["stage"]:
        worse = STAGES.index(ns["stage"]) > STAGES.index(ps["stage"])
        alerts.append((f"Stress test: {ps['stage']} → {ns['stage']}", ns["text"],
                       "rotating_light" if worse else "white_check_mark", 5 if ns["stage"] == "Breaking" else 4 if worse else 3))
    before = {x["key"]: x["status"] for x in ps.get("straws", [])}
    rank = {"ok": 0, "watch": 1, "tripped": 2}
    for x in ns.get("straws", []):
        b, a = before.get(x["key"]), x["status"]
        if b is None or a == b:
            continue
        wires = [w for w in ns["wires"] if w["straw"] == x["key"] and w["status"] != "ok"] or \
                [w for w in ns["wires"] if w["straw"] == x["key"]]
        detail = " ".join(f"{w['label']}: {w['value']}{w['unit']} (watch {w['watch']}{w['unit']}, "
                          f"trips at {w['trip']}{w['unit']})." for w in wires)
        if rank[a] > rank[b]:
            word = "TRIPPED" if a == "tripped" else "on watch"
            alerts.append((f"Stress test – {x['name']}: {word}", detail + " " + wires[0]["why"],
                           "warning" if a == "tripped" else "eyes", 4 if a == "tripped" else 3))
        elif b == "tripped":   # stepping down from watch to clear is silent, to avoid back-and-forth pings
            alerts.append((f"Stress test – {x['name']}: {'eased to watch' if a == 'watch' else 'cleared'}",
                           detail, "white_check_mark", 2))
    return alerts


def digest(new):
    o = new["overall"]
    f = new.get("forecast", {})
    fo = f.get("grade", {}).get("overall", {})
    areas = " · ".join(f"{a['name'].split()[0]} {a['grade']}" for a in new["areas"].values())
    if new.get("early", {}).get("early"):
        sig = new["early"]["early"].get("signal", {})
        areas += f"\nEarly warning: {sig.get('level')} ({sig.get('rate')}% recession odds historically, normal {sig.get('base_rate')}%)"
    if new.get("stress"):
        st = new["stress"]
        on = [x["name"].lower() for x in st["straws"] if x["status"] != "ok"]
        areas += f"\nStress test: {st['stage']}" + (f" (watching: {', '.join(on)})" if on else "")
    body = (f"{o['grade']} ({o['score']:.0f}/100, {o['change_1w']:+.0f} vs last week). {new.get('summary', '')}\n"
            f"{areas}\n")
    if fo:
        body += (f"Outlook: {fo['grade_forecast']} ({fo['forecast']:.0f}) in 13 wks; "
                 f"recession odds {f['recession']['prob']:.0f}%.")
    return (f"Economy this week: {o['grade']}", body, "bar_chart", 3)


def telegram_chat(token):
    chat = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if chat:
        return chat
    with urllib.request.urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=20) as r:
        updates = json.load(r).get("result", [])
    for u in updates:
        c = (u.get("message") or {}).get("chat", {})
        if c.get("type") == "private":
            print("Telegram chat id:", c["id"], "- save it as the TELEGRAM_CHAT_ID secret to pin it")
            return str(c["id"])
    print("Telegram: no chat found. Open your bot in Telegram and send it any message, then re-run.")
    return None


def send(title, body, tag, priority, click=None):
    topic = os.environ.get("NTFY_TOPIC", "").strip()
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    if not topic and not token:
        print(f"[dry run] {title}\n  {body}")
        return
    if topic:
        msg = {"topic": topic, "title": title, "message": body, "tags": [tag],
               "priority": priority, "click": click or DASH}
        req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(msg).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        urllib.request.urlopen(req, timeout=20)
        print("sent (ntfy):", title)
    if token:
        chat = telegram_chat(token)
        if chat:
            text = f"{title}\n\n{body}\n\n{click or DASH}"
            data = json.dumps({"chat_id": chat, "text": text, "disable_web_page_preview": True,
                               "disable_notification": priority < 3}).encode()
            req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data,
                                         method="POST", headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=20)
            print("sent (telegram):", title)


if __name__ == "__main__":
    prev_path, new_path = sys.argv[1], sys.argv[2]
    try:
        prev = json.load(open(prev_path))
    except (OSError, ValueError):
        prev = {}
    new = json.load(open(new_path))
    msgs = changes(prev, new)
    if os.environ.get("DIGEST") == "1":
        msgs.insert(0, digest(new))
    for m in msgs:
        send(*m)
    if not msgs:
        print("no alerts")
