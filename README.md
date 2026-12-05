# Economy Report Card

**Live:** https://econ-report-card.github.io/Econ-grade/

A mobile-friendly weekly grade (A–F) for the US economy, built from public [FRED](https://fred.stlouisfed.org) data.

- **Graded (5 areas):** Labor, Growth, Inflation, Financial conditions, Consumer. In Labor, job growth carries 40% and the other four indicators (unemployment, claims, Sahm rule, JOLTS hiring rate) 15% each.
- **Context only (not graded):** Housing, Stock market
- **Cushions (not graded, not in forecasts):** real income excl. benefits, saving rate, debt payments, credit card delinquency, credit spread — split into cash flow vs debt stress. Household net worth is shown separately as market-dependent paper wealth, with its distribution, and is not counted.
- **AI & work watch (in the morning brew):** `aiwatch.py` scores 8 signals of companies doing more with fewer people, from what they do rather than what they say: output vs hours, labor share, profits vs wages, information/computer-design jobs vs all jobs, Indeed postings for AI-exposed roles, unemployment of college grads aged 20–24 vs overall, software investment vs all investment and wages, and the hiring rate vs layoffs (with a trigger when layoffs rise while hiring stays low).
- **Splurge index (not graded):** `funidx.py` builds the Stay-In Index (going out — restaurant meals/delivery, taxis/ride-hailing — vs staying in — groceries, video streaming/rental) and the Convenience Index (real growth in going-out spending), from BEA's keyless monthly PCE-by-type bulk file (1959+). Each is scored against every recession since 1960: months of warning, misses, false alarms.
- **Morning brew (daily, 5:30 am ET):** `brew_fetch.py` (Actions, ~4 am ET) collects recent items from a fixed list of sources (Fed, NY Fed Liberty Street, FRED Blog, Indeed Hiring Lab, Employ America, Apricitas, PIIE, Axios, Marketplace; free sources only) into `docs/brew_inputs.json`. A scheduled Claude task at 5:05 am ET follows `BREW.md` to write `docs/brew.json` (3–5 directional themes tied to the dashboard, calendar, a question with further reading), checks and archives it with `brew_publish.py`, and pushes; the push sends the phone notification (`brew_notify.py`). Read it at `brew.html`.
- **Market-drop alert:** `market_watch.py` runs every 2 hours (`.github/workflows/market.yml`) and pings the phone when the Nasdaq Composite or Nasdaq-100 closes down 5% or more on the day. Uses FRED daily closes, so the alert lands within hours of the close; the last close checked is kept in the Actions cache so each day alerts once.
- **24-hour market-drop alert:** `live_watch.py` runs every 15 minutes (`.github/workflows/live-market.yml`), pulls 2 days of 15-minute QQQ and SPY prices (pre/after-market included) from Yahoo Finance's public chart feed (no key), and alerts when either is 5% or more below its high of the last 24 hours (quiet again once the drop is back under 3%). The feed is unofficial; the daily FRED alert is the backup.
- **Layoff-notice watch:** `warn_watch.py` runs Mondays and Thursdays (`.github/workflows/warn.yml`). It reads Big Local News's open compilation of state WARN notices (~40 states; several state sites block automated readers) and sends an alert when one of the Company watch's three companies (or the housing company's owner or a sister company) files a new one. Notices already seen are remembered in the Actions cache; a newly added company's past notices are recorded without alerting. WARN covers layoffs of roughly 50+ people at one site, filed about 60 days ahead, so small cuts won't show up.
- **Layoff watch:** `bellwether.py` writes `docs/bellwether.json`: a 0–100 layoff-pressure gauge (Calm, Normal, Watch, Caution, Warning) for each of three large US companies in different industries (housing & mortgage, retail, shipping), a real-life look at how US companies are doing. They are shown by industry only: names, tickers and news searches live in the `WATCH_HOUSING`, `WATCH_RETAIL` and `WATCH_SHIPPING` repository secrets (or a local, git-ignored `watch_config.json`; see `watchcfg.py`). Most factors are judgment calls from public reporting, in `bellwether_factors.json`; market factors (mortgage rates and home sales; real retail sales and sentiment; freight and goods spending), industry jobs and each stock's distance from its 52-week high update daily in the morning-brew fetch. The morning brew carries a Company watch section with related free articles, headlines masked, and `brew_guard.py` masks any name that slips into a published brew (it runs in Actions with the secret). Judgment scales, not tested models.
- **Dashboard layout:** every section below the hero is collapsed to one line with a marker (grades, level pills, key number) for fast scanning; tap to open, or use Expand all. Sections build their charts when first opened.
- **Stress test (not graded, not in forecasts):** tripwires for the shocks most likely to tip the economy (`stress.py`): stock-market drop (Nasdaq drawdown, VIX), layoffs (claims rise from 1-year low, Sahm rule), credit shock (6-month rise in the BAA spread) and inflation stuck high (core PCE). Each has watch/tripped levels; stage is Holding / Strained (one tripped) / Breaking (layoffs plus a market or credit shock, or 3+ tripped). Since 1990, Breaking appeared in every recession and only briefly outside one (2010). Phone alerts fire when a straw goes on watch or trips, clears from tripped, or the stage changes.
- **K-shape (not graded, not in forecasts):** lower-income strain vs the gap between income groups. NY Fed Survey of Consumer Expectations by income (expected missed debt payments, expected income and spending growth), real pay growth at the 10th/50th/90th percentile, sentiment vs real spending, card delinquency, and stock ownership by the top 1% and bottom 50% (`kshape.py`). The SCE file is downloaded each refresh; if it's unavailable the panel shows FRED data only. SCE data © Federal Reserve Bank of New York, used under its license terms with the required attribution shown in the app.
- **Recession watch (not graded):** leading indicators only — claims trend, yield curve, credit spread, financial conditions, building permits, factory workweek, consumer sentiment, stocks. Every indicator is tagged Leading / Coincident / Lagging.
- **Scoring:** each indicator = 70% level vs. history since 1990 + 30% 13-week momentum, as percentiles. Areas and the overall score are re-ranked against their own history (80 = better than 80% of weeks since 1990).
- **Updates:** GitHub Action runs `score.py` every Friday and Monday and commits `docs/grade.json`. No API key needed.
- **Site:** GitHub Pages serves `docs/`. On iPhone: open in Safari → Share → Add to Home Screen.

Run locally: `pip install pandas numpy && python score.py --refresh && python -m http.server -d docs`

## Outlook (forecast models)

`forecast.py` runs on every refresh and writes `forecast` into `docs/grade.json`:

1. **Grade forecast** — overall and area scores 13 weeks ahead (ridge regression on each score's level and momentum plus yield curve, financial conditions, jobless-claims trend, credit spreads and stocks).
2. **Recession odds** — probability of a recession within 6 months (logistic regression on the 10y–3m curve, NFCI, claims trend, Sahm rule, job growth).
3. **Key numbers** — unemployment rate and job growth (3 months ahead), 30-yr mortgage rate (13 weeks), CPI / core PCE inflation (known year-ago base effects + run-rate + gas-price model).

Each model is back-tested out-of-sample year by year since 2003 against a "no change" benchmark; any forecast without a tested edge falls back to "no change". 80% ranges come from the models' own historical misses. The 2020 pandemic window is excluded from training and scoring.

## Track record

`track.py` appends each run's forecast to `docs/forecast_log.json` (one entry per week) and scores entries once their target date passes. The dashboard also shows back-tested forecasts vs. actual scores.

## Phone alerts

`alerts.py` sends push notifications through [ntfy](https://ntfy.sh) when the overall letter grade changes, a recession warning sign trips or clears, or recession odds cross 25% / 50%. The Friday run also sends a weekly summary. Set the repo secret `NTFY_TOPIC` to your private topic name and subscribe to it in the ntfy app. Alternatively (more reliable on iPhone), create a Telegram bot with @BotFather, send it any message, and set the secret `TELEGRAM_BOT_TOKEN`. Without either secret, alerts are skipped.
