# Economy Report Card

**Live:** https://johnsmcadam.github.io/Econ-grade/

A mobile-friendly weekly grade (A–F) for the US economy, built from public [FRED](https://fred.stlouisfed.org) data.

- **Graded (5 areas):** Labor, Growth, Inflation, Financial conditions, Consumer
- **Context only (not graded):** Housing, Stock market
- **Scoring:** each indicator = 70% level vs. history since 1990 + 30% 13-week momentum, as percentiles. Areas and the overall score are re-ranked against their own history (80 = better than 80% of weeks since 1990).
- **Updates:** GitHub Action runs `score.py` every Friday and Monday and commits `docs/grade.json`. No API key needed.
- **Site:** GitHub Pages serves `docs/`. On iPhone: open in Safari → Share → Add to Home Screen.

Run locally: `pip install pandas numpy && python score.py --refresh && python -m http.server -d docs`

## Outlook (forecast models)

`forecast.py` runs on every refresh and writes `forecast` into `docs/grade.json`:

1. **Grade forecast** — overall and area scores 13 weeks ahead (ridge regression on each score's level and momentum plus yield curve, financial conditions, jobless-claims trend, credit spreads and stocks).
2. **Recession odds** — probability of a recession within 6 months (logistic regression on the 10y–3m curve, NFCI, claims trend, Sahm rule).
3. **Key numbers** — unemployment rate (3 months ahead) and CPI / core PCE inflation (known year-ago base effects + run-rate + gas-price model).

Each model is back-tested out-of-sample year by year since 2003 against a "no change" benchmark; any forecast without a tested edge falls back to "no change". 80% ranges come from the models' own historical misses. The 2020 pandemic window is excluded from training and scoring.
