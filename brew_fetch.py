"""Collect the morning brew's raw material: recent items from a fixed list of reliable sources.

Writes docs/brew_inputs.json: for each source, items published in the last few days (title, link, date,
short excerpt), plus a snapshot of the dashboard. The written brief itself is produced from this file
each morning (see BREW.md). Runs in GitHub Actions before 5 am ET; standard library only.

Usage: python brew_fetch.py [OUT.json]
"""
import html
import json
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

from brew_check import PAYWALLED

ROOT = Path(__file__).parent
UA = "Mozilla/5.0 (compatible; econ-grade morning brew)"

# (id, name, kind, role, [feed urls to try in order], lookback days)
# kind: official | analysis | news. Free sources only: nothing behind a paywall.
SOURCES = [
    ("fed_press", "Federal Reserve: press releases", "official", "Policy decisions, statements, minutes",
     ["https://www.federalreserve.gov/feeds/press_all.xml"], 3),
    ("fed_speeches", "Federal Reserve: speeches", "official", "What Fed officials are signaling",
     ["https://www.federalreserve.gov/feeds/speeches.xml"], 7),
    ("fed_notes", "Federal Reserve: FEDS Notes", "official", "Staff research on current questions",
     ["https://www.federalreserve.gov/feeds/feds_notes.xml"], 10),
    ("liberty", "NY Fed: Liberty Street Economics", "official", "Household debt, credit, consumer expectations",
     ["https://libertystreeteconomics.newyorkfed.org/feed/"], 14),
    ("fredblog", "St. Louis Fed: FRED Blog", "official", "Short explainers on the data we grade",
     ["https://fredblog.stlouisfed.org/feed/"], 7),
    ("hiringlab", "Indeed Hiring Lab", "analysis", "Job postings and hiring demand",
     ["https://www.hiringlab.org/feed/"], 7),
    ("employamerica", "Employ America", "analysis", "Labor market and Fed policy, worker-focused",
     ["https://www.employamerica.org/feed/"], 7),
    ("apricitas", "Apricitas Economics (Joseph Politano)", "analysis", "Chart-heavy deep dives",
     ["https://www.apricitas.io/feed"], 21),
    ("piie", "Peterson Institute (PIIE)", "analysis", "Trade, tariffs, global economy",
     ["https://www.piie.com/rss/update.xml", "https://www.piie.com/rss.xml", "https://www.piie.com/feed"], 5),
    ("axios", "Axios (Macro and markets)", "news", "Concise, even-toned news",
     ["https://api.axios.com/feed/"], 2),
    ("marketplace", "Marketplace", "news", "Plain-language economic news",
     ["https://www.marketplace.org/feed/", "https://www.marketplace.org/feed/podcast/marketplace/"], 2),
]
# Company watch: news bearing on the three companies' layoff-pressure gauges (bellwether.py).
# Their own feeds come from the private watch config (watchcfg.py); every title and excerpt is masked so the
# public inputs show industry labels only. Google News search feeds are free headline aggregators; items
# from paywalled publishers are dropped.
GN = "https://news.google.com/rss/search?hl=en-US&gl=US&ceid=US:en&q="
INDUSTRY_SOURCES = [
    ("cw_industry", "News: layoffs in real estate, mortgage, retail and delivery", "news", "What each industry is doing",
     [GN + "layoffs+(%22real+estate%22+OR+mortgage+OR+retailer+OR+retail+OR+%22parcel+delivery%22+OR+logistics)+when:7d"], 7),
]
# Pages to read for live numbers and the day's schedule (opened by the writer, not parsed here)
PAGES = [
    ("Atlanta Fed GDPNow (live GDP estimate)", "https://www.atlantafed.org/cqer/research/gdpnow"),
    ("Cleveland Fed inflation nowcast", "https://www.clevelandfed.org/indicators-and-data/inflation-nowcasting"),
    ("BEA release schedule", "https://www.bea.gov/news/schedule"),
    ("BLS release calendar", "https://www.bls.gov/schedule/news_release/"),
    ("Fed calendar (speeches, meetings)", "https://www.federalreserve.gov/newsevents/calendar.htm"),
]
NEWS_EXCERPT = 0          # news sources: headline only
EXCERPT = 700


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/rss+xml, application/xml, text/xml, */*"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def text(s, n):
    s = html.unescape(re.sub(r"<[^>]+>", " ", s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def when(s):
    if not s:
        return None
    s = s.strip()
    try:
        d = parsedate_to_datetime(s)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(s.replace("Z", "+00:00"))
        except ValueError:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse(raw):
    """RSS 2.0, RSS 1.0/RDF or Atom -> [(title, link, date, summary)]."""
    raw = re.sub(rb"^[^<]*", b"", raw, count=1)
    xml_ents = {b"amp", b"lt", b"gt", b"quot", b"apos"}
    def ent(m):   # HTML entities like &nbsp; aren't valid XML
        name = m.group(1)
        if name in xml_ents:
            return m.group(0)
        ch = html.unescape("&" + name.decode() + ";")
        return ch.encode() if ch != "&" + name.decode() + ";" else b""
    raw = re.sub(rb"&([A-Za-z][A-Za-z0-9]*);", ent, raw)
    root = ET.fromstring(raw)
    strip = lambda t: t.split("}", 1)[-1]
    out = []
    for el in root.iter():
        if strip(el.tag) not in ("item", "entry"):
            continue
        f = {}
        for c in el:
            tag = strip(c.tag)
            if tag == "link":
                href = c.get("href")
                if href and c.get("rel", "alternate") == "alternate":
                    f.setdefault("link", href)
                elif c.text and c.text.strip():
                    f.setdefault("link", c.text.strip())
            elif tag == "source":
                f["source"], f["source_url"] = (c.text or "").strip(), c.get("url", "")
            elif tag in ("title", "pubDate", "published", "updated", "date", "description", "summary", "encoded", "content"):
                f.setdefault(tag, (c.text or "") if len(c) == 0 else ET.tostring(c, encoding="unicode", method="text"))
        d = when(f.get("pubDate") or f.get("published") or f.get("date") or f.get("updated"))
        summ = f.get("description") or f.get("summary") or f.get("encoded") or f.get("content") or ""
        title = text(f.get("title"), 300)
        if f.get("source"):            # Google News: keep the publisher, drop paywalled ones
            if PAYWALLED.match(f.get("source_url", "")):
                continue
            title = re.sub(r"\s+-\s+" + re.escape(f["source"]) + r"$", "", title)
            summ = f"Publisher: {f['source']} ({f.get('source_url', '')})"
        out.append((title, f.get("link"), d, summ))
    return out


def dashboard():
    """A compact snapshot of what we track, so the brief can tie news to it."""
    try:
        g = json.loads((ROOT / "docs" / "grade.json").read_text())
    except (OSError, ValueError):
        return None
    snap = {"overall": {k: g["overall"].get(k) for k in ("grade", "score", "change_1w")},
            "summary": g.get("summary"),
            "areas": {k: {"name": a["name"], "grade": a["grade"], "score": a["score"]} for k, a in g["areas"].items()}}
    e = (g.get("early") or {}).get("early", {}).get("signal")
    if e:
        snap["early_warning"] = {"level": e.get("level"), "recession_rate": e.get("rate"), "base_rate": e.get("base_rate")}
    st = g.get("stress")
    if st:
        snap["stress_test"] = {"stage": st["stage"], "straws": {x["name"]: x["status"] for x in st["straws"]},
                               "wires": [f"{w['label']}: {w['value']}{w['unit']} ({w['status']})" for w in st["wires"]]}
    f = g.get("forecast") or {}
    if f:
        snap["outlook"] = f.get("summary")
        snap["recession_odds_6m"] = (f.get("recession") or {}).get("prob")
        snap["watch_list"] = [f"{w['label']}: {w['value']}{w['unit']} ({w['status']})" for w in f.get("watch", [])]
    k = g.get("kshape")
    if k and k.get("signal"):
        snap["kshape"] = {"lower_income_strain": k["signal"]["stress_level"], "gap": k["signal"]["split_level"],
                          "text": k["signal"].get("text")}
    c = (g.get("cushions") or {}).get("cushions", {}).get("signal")
    if c:
        snap["cushions"] = {"level": c["level"], "text": c["text"]}
    for grp in ("areas", "context"):
        for a in g.get(grp, {}).values():
            for i in a.get("indicators", []):
                snap.setdefault("indicators", {})[i["label"]] = {
                    "value": i.get("value"), "unit": i.get("unit"), "as_of": i.get("as_of"), "score": i.get("score")}
    return snap


MARKETS = [("SP500", "S&P 500", "index"), ("NASDAQCOM", "Nasdaq", "index"), ("DGS10", "10-year Treasury yield", "rate"),
           ("DCOILWTICO", "Oil (WTI)", "price"), ("DTWEXBGS", "US dollar (broad index)", "index")]


def markets():
    """Latest daily moves from FRED (keyless): last close, change on the day and over a week."""
    out = []
    for sid, name, kind in MARKETS:
        try:
            start = (datetime.now(timezone.utc) - timedelta(days=30)).strftime("%Y-%m-%d")
            req = urllib.request.Request(f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}",
                                         headers={"User-Agent": UA})   # an RSS Accept header makes FRED hang
            raw = urllib.request.urlopen(req, timeout=20).read()
            rows = [r.split(",") for r in raw.decode().strip().splitlines()[1:]]
            pts = [(d, float(v)) for d, v in rows if v not in ("", ".")][-8:]
            (d0, v0), (d1, v1) = pts[-2], pts[-1]
            wk = next((v for d, v in reversed(pts) if (datetime.fromisoformat(d1) - datetime.fromisoformat(d)).days >= 7), pts[0][1])
            chg = (lambda a, b: round(b - a, 2)) if kind == "rate" else (lambda a, b: round((b / a - 1) * 100, 2))
            out.append({"id": sid, "name": name, "kind": kind, "date": d1, "value": v1,
                        "day": chg(v0, v1), "week": chg(wk, v1), "unit": "pts" if kind == "rate" else "%"})
        except Exception as e:
            print(f"{name}: unavailable ({type(e).__name__})")
    return out


def source(now, sid, name, kind, role, urls, days):
    entry = {"id": sid, "name": name, "kind": kind, "role": role, "items": [], "status": "failed"}
    for url in urls:
        try:
            items = parse(get(url))
        except Exception as e:
            entry["error"] = f"{type(e).__name__}: {str(e)[:120]}"
            continue
        cut = now - timedelta(days=days)
        keep = []
        for title, link, d, summ in items:
            if d is not None and d < cut:
                continue
            if d is None and len(keep) >= 5:      # undated feed: take the first few
                continue
            keep.append({"title": title, "url": link, "date": d.isoformat(timespec="minutes") if d else None,
                         "new_24h": bool(d and d >= now - timedelta(hours=26)),
                         "excerpt": summ if summ.startswith("Publisher:") else
                         (text(summ, NEWS_EXCERPT if kind == "news" else EXCERPT) or None)})
        dated = [d for _, _, d, _ in items if d]
        entry.update(items=keep[:12], status="ok", feed=url, feed_items=len(items),
                     latest=max(dated).isoformat(timespec="minutes") if dated else None)
        entry.pop("error", None)
        break
    print(f"{entry['status']:6} {len(entry['items']):3} items  {name}  latest={entry.get('latest')} of {entry.get('feed_items')}" + (f"  ({entry.get('error')})" if entry["status"] != "ok" else ""))
    return entry


def main(out_path):
    now = datetime.now(timezone.utc)
    result = {"fetched": now.isoformat(timespec="seconds"), "sources": [], "pages": [{"name": n, "url": u} for n, u in PAGES]}
    result["sources"] = [source(now, *x) for x in SOURCES]
    import watchcfg
    mask = watchcfg.masker(watchcfg.load())
    for src in result["sources"]:          # general news can mention the real company too
        for it in src["items"]:
            it["title"], it["excerpt"] = mask(it["title"]), mask(it["excerpt"])
    result["dashboard"] = dashboard()
    result["markets"] = markets()
    if result["markets"]:   # small public file the dashboard reads for its daily recap
        (ROOT / "docs" / "markets.json").write_text(json.dumps({"fetched": result["fetched"], "markets": result["markets"]}, indent=1))
    try:   # AI and the middle class: what companies do, not what they say (see aiwatch.py)
        import aiwatch
        result["ai_watch"] = aiwatch.build(refresh=True)
    except Exception as e:
        print("AI watch unavailable:", type(e).__name__, e)
    try:   # Company watch: layoff pressure at three companies, shown by industry only
        import bellwether
        g = bellwether.build(refresh=True)
        bellwether.OUT.write_text(json.dumps(g, indent=1, ensure_ascii=False))
        cw = {"companies": [{k: c[k] for k in ("key", "label", "score", "level", "text", "change", "signals", "live",
                                              "judgment_updated", "stale")}
                            | {"factors": [{k: f.get(k) for k in ("key", "name", "weight", "score", "reading", "updated")}
                                           for f in c["factors"]]} for c in g["companies"]],
              "average": g["average"]}
    except Exception as e:
        print("Company watch unavailable:", type(e).__name__, e)
        cw = {}
    cfg = watchcfg.load()
    cw["news"] = []
    for key, feed, extra in watchcfg.feeds(cfg) + [("all", x, None) for x in (INDUSTRY_SOURCES if cfg else [])]:
        src = source(now, *feed)
        src["company"] = key
        fmask = watchcfg.masker(cfg, extra)
        src.pop("feed", None)                 # feed addresses can name the real company
        src.pop("error", None)
        for it in src["items"]:
            it["title"], it["excerpt"] = fmask(it["title"]), fmask(it["excerpt"])
            if it.get("url") and fmask(it["url"]) != it["url"]:   # an address that names the real company
                it["url"], it["link_withheld"] = None, True
        cw["news"].append(src)
    result["company_watch"] = cw
    Path(out_path).write_text(json.dumps(result, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else ROOT / "docs" / "brew_inputs.json")
