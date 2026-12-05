# Economy Report Card

**Live:** https://johnsmcadam.github.io/Econ-grade/

A mobile-friendly weekly grade (A–F) for the US economy, built from public [FRED](https://fred.stlouisfed.org) data.

- **Graded (5 areas):** Labor, Growth, Inflation, Financial conditions, Consumer
- **Context only (not graded):** Housing, Stock market
- **Scoring:** each indicator = 70% level vs. history since 1990 + 30% 13-week momentum, as percentiles. Areas and the overall score are re-ranked against their own history (80 = better than 80% of weeks since 1990).
- **Updates:** GitHub Action runs `score.py` every Friday and Monday and commits `docs/grade.json`. No API key needed.
- **Site:** GitHub Pages serves `docs/`. On iPhone: open in Safari → Share → Add to Home Screen.

Run locally: `pip install pandas numpy && python score.py --refresh && python -m http.server -d docs`
