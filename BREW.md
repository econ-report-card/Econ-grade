# Morning brew: how to write it

A daily brief, ready by 5:30 am ET every day, that tells the reader what they should know about the
US economy, drawn from a fixed set of reliable publications and tied to what the dashboard tracks.
It is an analysis of directional themes across sources, not a news roundup.

## Steps (run in the repository root)

1. `git pull` so you have this morning's `docs/brew_inputs.json` (GitHub Actions fetches it around
   3:20–4:20 am ET). If its `fetched` time is more than 8 hours old, run `python3 brew_fetch.py` yourself
   (some sources may be unreachable from the session; work with what loads).
2. Read `docs/brew_inputs.json`: the `sources` (items with `new_24h: true` first) and the `dashboard`
   snapshot. Read yesterday's `docs/brew.json` so you don't repeat it: carry a theme forward only if
   there is something new, and say what changed.
3. Open the full text of the 3–6 most important items (official and analysis sources) when the excerpt
   isn't enough. Open the `pages` for today's release calendar and the live GDP/inflation nowcasts when
   they matter. **Nothing paywalled**: every link must open free. If a page you open asks for a
   subscription or sign-in to read (some analysts' posts are subscriber-only), don't use or link it.
4. Write `docs/brew.json` (schema below).
5. Run `python3 brew_publish.py`: it checks the file (fix anything it reports and re-run) and archives it
   to `docs/brew/`.
6. Commit `docs/brew.json` and `docs/brew/`, then push to `main` (retry with `git pull --rebase` if the
   push is rejected). The push sends the phone notification.

## What makes a good brew

- **3 to 5 themes**, each a direction, not an event: "Hiring weakness is broadening", "Inflation's
  last mile is getting stuck in services". Each theme draws on at least two sources where possible
  and says where they agree, where they disagree, and how confident one should be.
- **Tie every theme to the dashboard**: name the area, indicator, stress-test tripwire, K-shape or
  cushion measure it bears on, with its current reading from the snapshot. That is what makes this
  useful rather than generic.
- **Calm, precise tone.** No "plunge", "soar", "panic", "crash", "bloodbath", "shock" unless quoting an
  official source. State magnitudes and uncertainty. Prefer "slowed from X to Y" to adjectives.
  It is fine to say a day is quiet.
- **Primary sources outrank commentary**: Fed, NY Fed, St. Louis Fed, BLS/BEA, then independent analysts,
  then news headlines.
- **One thought-provoking question** that the evidence leaves open, with 2–3 links for further reading
  (free, substantive pieces only).
- **AI & work watch** (every edition): the reader worries that companies will use AI to do more with
  fewer people, until a downturn turns quiet non-backfilling into mass layoffs that hit the middle
  class. `ai_watch` in the inputs scores 8 signals of what companies *do* (output vs hours, labor share,
  profits vs pay, exposed-field jobs and postings, young graduates, software investment, hiring vs
  layoffs). Copy its readings into `ai_watch` (below) and write a 1–2 sentence `take`: what changed,
  which signal had new data this week (compare `as_of` with yesterday's brew), and whether the
  layoff trigger is closer. Treat companies' stated reasons for cuts (in either direction) as
  unreliable, never as evidence. Say plainly that "fits" means consistent with, not proof of, AI as the
  cause. If an AI-and-work story appears in the sources, it can be a theme; tie it to these signals.
  On Sundays, give the whole scorecard a short paragraph of interpretation.
- **Example Company watch** (every edition): one large US company is followed as a bellwether, a proxy for
  US company health. `company_watch` in the inputs has its layoff-pressure gauge (score, level, factors,
  warning signals) and `news`: the past week's news about Example Co., its owner and a sister company, the
  company's own posts, the owner's press releases, and real-estate and mortgage layoffs. **Never use the real
  names of Example Co., its owner, the sister company or their executives, anywhere** (this site is public): the inputs
  already mask them as [Example Co.], [Example Co.'s owner], [a sister company] and [an executive]; write "Example
  Co.", "its owner", "a sister company", "the CEO". `brew_check.py` rejects the names. Pick the 0–4 items
  that bear on the gauge's factors or signals (cost cutting, the new CEO's moves, AI and automation, housing
  volume, competitors' cuts, buyouts, earnings, job postings), use the masked title as given, and say in one
  line each why it matters. Items with `link_withheld` have no public link: mention them in the `take`
  instead. Skip listings, home-price PR and passing mentions. Write a 1–2 sentence `take`: the score and
  level, what moved it, what it suggests about US company health more broadly, and the next date to watch.
  It's fine to say nothing new happened. If reporting clearly changes a judgment factor or warning signal
  (a buyout round, restructuring charges, a peer cutting jobs), update `bellwether_factors.json` (that
  factor's `score`, `evidence` and `updated`, or the signal's `status` to `yes` and `note`; and the top-level
  `updated`) in the same unnamed wording, leaving `sources` empty if a link would name the real company. Then run
  `python3 bellwether.py --offline` and commit `bellwether_factors.json` and `docs/bellwether.json` with the
  brew. Move a score only on reported facts, by 5–10 points at a time, never on rumor.
- **Calendar**: releases and Fed events today (and on Sunday, the week ahead), with why each matters for
  the dashboard. Times in ET.
- Never invent a link, number or quote. Every link must come from the inputs or a page you opened.
- **Sunday edition**: themes cover the past week; calendar covers the week ahead.

## docs/brew.json schema

```json
{
  "date": "YYYY-MM-DD",
  "edition": "daily | sunday",
  "headline": "One sentence: the single most useful thing to know today.",
  "summary": "2–3 sentences tying the themes together.",
  "themes": [
    {
      "title": "Short directional statement",
      "direction": "improving | worsening | mixed | steady",
      "area": "Labor | Growth | Inflation | Financial | Consumer | Housing | Markets | Policy | Global",
      "dashboard": "Which dashboard reading it bears on, with the current value",
      "body": "3–5 sentences of analysis: the evidence, agreement/disagreement, what would change the view.",
      "confidence": "high | medium | low",
      "sources": [{"name": "Publication", "title": "Article title", "url": "https://..."}]
    }
  ],
  "calendar": [{"when": "8:30 am ET", "what": "Release or event", "why": "What it means for the dashboard"}],
  "question": {"text": "An open question worth thinking about", "reading": [{"name": "", "title": "", "url": ""}]},
  "headlines": [{"source": "Publication", "title": "Headline", "url": "https://..."}],
  "ai_watch": {
    "summary": "N of 8 signals are consistent with AI-driven restructuring.",
    "take": "1–2 sentences: what changed and what it means.",
    "trigger": false,
    "signals": [{"name": "", "fits": true, "reading": "", "as_of": "YYYY-MM-DD", "new": false}]
  },
  "company_watch": {
    "score": 68, "level": "Caution",
    "take": "1–2 sentences: where the gauge stands, what (if anything) moved it, what to watch next.",
    "articles": [{"source": "Publisher", "title": "Headline", "url": "https://...", "why": "One line: which factor or signal it bears on"}]
  },
  "sources_used": ["Publication names actually drawn on"]
}
```

`headlines`: up to 6 notable economy headlines from the free news sources (Axios, Marketplace), as
"what's being discussed". Leave out politics and other news unrelated to the economy.
