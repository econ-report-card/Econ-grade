"""Economy grade: fetch FRED series (no API key), score vs history, write JSON.

Score per indicator = 70% level percentile + 30% momentum percentile (13-week change),
both oriented so 100 = best. Area score = mean of its indicators. Overall = mean of 5 areas.
Housing and Markets are scored for context but are NOT part of the overall grade.
"""
import io, json, sys, urllib.request
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
RAW = ROOT / "data" / "raw"
BASELINE_START = "1990-01-01"
LEVEL_W, MOM_W, MOM_WEEKS = 0.7, 0.3, 13

# id, label, transform, direction ('up' higher better, 'down' lower better, ('target', x)), unit
AREAS = {
    "labor": ("Labor", [
        # job growth carries 40% of the labor grade; the other four share the rest
        ("PAYEMS", "Payroll growth (3-mo avg, k/mo)", "chg3_avg", "up", "k", 0.40),
        ("UNRATE", "Unemployment rate", "level", "down", "%", 0.15),
        ("ICSA", "Initial jobless claims (4-wk avg)", "ma4", "down", "k", 0.15),
        ("SAHMREALTIME", "Sahm recession indicator", "level", "down", "pts", 0.15),
        ("JTSHIR", "Hiring rate (JOLTS, % of jobs)", "level", "up", "%", 0.15),
    ]),
    "growth": ("Growth", [
        ("GDPC1", "Real GDP growth (YoY)", "yoy", "up", "%"),
        ("INDPRO", "Industrial production (YoY)", "yoy", "up", "%"),
        ("WEI", "NY Fed Weekly Economic Index", "level", "up", "%"),
    ]),
    "inflation": ("Inflation", [
        ("PCEPILFE", "Core PCE inflation (YoY)", "yoy", ("target", 2.0), "%"),
        ("CPIAUCSL", "CPI inflation (YoY)", "yoy", ("target", 2.0), "%"),
        ("T5YIFR", "5y5y inflation expectations", "level", ("target", 2.2), "%"),
        ("GASREGW", "Gas prices (YoY change)", "yoy", "down", "%"),
    ]),
    "financial": ("Financial conditions", [
        ("NFCI", "Chicago Fed financial conditions", "level", "down", "idx"),
        ("T10Y2Y", "Yield curve (10y-2y)", "level", "up", "%"),
        ("BAA10Y", "Corporate credit spread (Baa-10y)", "level", "down", "%"),
    ]),
    "consumer": ("Consumer", [
        ("RRSFS", "Real retail sales (YoY)", "yoy", "up", "%"),
        ("UMCSENT", "Consumer sentiment (UMich)", "level", "up", "idx"),
        ("DSPIC96", "Real disposable income (YoY)", "yoy", "up", "%"),
    ]),
}
CONTEXT = {
    "housing": ("Housing", [
        ("HOUST", "Housing starts (k, annualized)", "level", "up", "k"),
        ("MORTGAGE30US", "30-yr mortgage rate", "level", "down", "%"),
        ("CSUSHPISA", "Home prices, Case-Shiller (YoY)", "yoy", ("target", 4.0), "%"),
        ("MSACSR", "New-home months of supply", "level", ("target", 6.0), "mo"),
    ]),
    "markets": ("Stock market", [
        ("NASDAQCOM", "Nasdaq Composite (YoY)", "yoy", "up", "%"),
        ("SP500", "S&P 500 (YoY)", "yoy", "up", "%"),
        ("VIXCLS", "VIX volatility", "level", "down", "idx"),
    ]),
}

# Early warning: leading indicators only. Shown beside the grade, not part of it.
EARLY = {
    "early": ("Early warning", [
        ("ICSA", "Jobless claims trend (6-mo change)", "chg26", "down", "%"),
        ("T10Y3M", "Yield curve (10y-3m)", "level", "up", "%"),
        ("BAA10Y", "Corporate credit spread (Baa-10y)", "level", "down", "%"),
        ("NFCI", "Chicago Fed financial conditions", "level", "down", "idx"),
        ("PERMIT", "Building permits (YoY)", "yoy", "up", "%"),
        ("AWHMAN", "Factory workweek (avg hours)", "level", "up", "hrs"),
        ("UMCSENT", "Consumer sentiment (UMich)", "level", "up", "idx"),
        ("NASDAQCOM", "Stock market, Nasdaq (YoY)", "yoy", "up", "%"),
    ]),
}

# Cushions: how well households could absorb a shock. Context only: not graded, not used in
# forecasts (back-testing showed they don't improve recession prediction).
CUSHIONS = {
    "cushions": ("Cushions", [
        ("W875RX1", "Real income excl. government benefits (YoY)", "yoy", "up", "%"),
        ("PSAVERT", "Personal saving rate", "level", "up", "%"),
        ("TDSP", "Household debt payments (% of income)", "level", "down", "%"),
        ("DRCCLACBS", "Credit card delinquency rate", "level", "down", "%"),
        ("BAA10Y", "Corporate credit spread (Baa-10y)", "level", "down", "%"),
    ]),
}

# Leading = tends to turn before the economy; coincident = moves with it; lagging = after it.
TYPE = {
    "ICSA": "leading", "T10Y3M": "leading", "T10Y2Y": "leading", "BAA10Y": "leading", "NFCI": "leading",
    "PERMIT": "leading", "AWHMAN": "leading", "UMCSENT": "leading", "NASDAQCOM": "leading",
    "SP500": "leading", "VIXCLS": "leading", "T5YIFR": "leading", "HOUST": "leading",
    "MORTGAGE30US": "leading", "GASREGW": "leading",
    "PAYEMS": "coincident", "JTSHIR": "coincident", "INDPRO": "coincident", "WEI": "coincident",
    "RRSFS": "coincident", "DSPIC96": "coincident", "GDPC1": "coincident",
    "UNRATE": "lagging", "SAHMREALTIME": "lagging", "CPIAUCSL": "lagging", "PCEPILFE": "lagging",
    "CSUSHPISA": "lagging", "MSACSR": "lagging",
    "W875RX1": "coincident", "PSAVERT": "coincident", "TNWBSHNO": "lagging", "TDSP": "lagging", "DRCCLACBS": "lagging",
}


def fetch(sid, refresh):
    path = RAW / f"{sid}.csv"
    if refresh or not path.exists():
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}"
        req = urllib.request.Request(url, headers={"User-Agent": "econ-grade/1.0"})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    df = pd.read_csv(path)
    s = pd.to_numeric(df.iloc[:, 1], errors="coerce")
    s.index = pd.to_datetime(df.iloc[:, 0])
    return s.dropna()


def transform(s, how):
    if how == "level":
        return s
    if how == "ma4":
        return s.rolling(4).mean() / 1000
    if how == "chg26":   # 6-month % change in the 4-week average (weekly data)
        return np.log(s.rolling(4).mean()).diff(26) * 100
    if how == "chg3_avg":
        return s.diff(3) / 3
    if how == "yoy":
        # compare with the same date a year earlier (date-based, so a missing month such as
        # the Oct-2025 shutdown gap can't shift the comparison)
        step = np.median(np.diff(s.index.values).astype("timedelta64[D]").astype(int))
        if step > 20:   # monthly / quarterly: fill gaps geometrically, then exact year-ago match
            freq = "MS" if step < 60 else "QS"
            s = np.exp(np.log(s.resample(freq).mean()).interpolate())
            prev = s.reindex(s.index - pd.DateOffset(years=1)).values
        else:           # weekly / daily: weekly grid, nearest observation ~52 weeks earlier
            if step < 5:
                s = s.resample("W-FRI").last().dropna()
            prev = s.reindex(s.index - pd.Timedelta(weeks=52), method="nearest",
                             tolerance=pd.Timedelta(days=6)).values
        return (s / prev - 1) * 100
    raise ValueError(how)


def orient(x, direction):
    """Return a series where higher = better."""
    if direction == "up":
        return x
    if direction == "down":
        return -x
    return -(x - direction[1]).abs()


def pct_rank(series, baseline):
    """Percentile (0-100) of each value vs the baseline distribution."""
    b = np.sort(baseline.dropna().values)
    return pd.Series(np.searchsorted(b, series.values, side="right") / len(b) * 100, index=series.index)


def score_indicator(sid, how, direction, refresh, grid):
    raw = fetch(sid, refresh)
    val = transform(raw, how).dropna()
    weekly = val.reindex(val.index.union(grid)).ffill().reindex(grid)
    good = orient(weekly, direction)
    base = good[good.index >= BASELINE_START]
    level = pct_rank(good, base)
    mom_raw = good.diff(MOM_WEEKS)
    mom = pct_rank(mom_raw, mom_raw[mom_raw.index >= BASELINE_START])
    mom[mom_raw.isna()] = np.nan
    score = LEVEL_W * level + MOM_W * mom.fillna(50)
    score[weekly.isna()] = np.nan
    return raw, weekly, score, level, mom


def letter(x):
    if x is None or np.isnan(x):
        return "–"
    x = round(x)  # grade follows the score as displayed
    for cut, g in [(93, "A+"), (85, "A"), (80, "A-"), (75, "B+"), (70, "B"), (65, "B-"),
                   (58, "C+"), (52, "C"), (45, "C-"), (40, "D+"), (35, "D"), (30, "D-")]:
        if x >= cut:
            return g
    return "F"


def run(refresh=False):
    grid = pd.date_range("1985-01-04", pd.Timestamp.today(), freq="W-FRI")
    out = {"areas": {}, "context": {}}
    area_scores = {}
    out["early"], out["cushions"] = {}, {}
    for group, key in [(AREAS, "areas"), (CONTEXT, "context"), (EARLY, "early"), (CUSHIONS, "cushions")]:
        for aid, (aname, inds) in group.items():
            ind_scores, ind_out, weights = [], [], []
            for sid, label, how, direction, unit, *w in inds:
                weights.append(w[0] if w else 1.0)
                raw, weekly, score, level, mom = score_indicator(sid, how, direction, refresh, grid)
                ind_scores.append(score.rename(sid))
                hist = weekly[weekly.index >= "2000-01-01"].resample("ME").last().dropna()
                base = weekly[weekly.index >= BASELINE_START].dropna()
                ind_out.append({
                    "id": sid, "label": label, "unit": unit, "type": TYPE.get(sid, "coincident"),
                    "value": round(float(weekly.dropna().iloc[-1]), 2),
                    "as_of": raw.index[-1].strftime("%Y-%m-%d"),
                    "score": round(float(score.dropna().iloc[-1]), 1),
                    "level_pct": round(float(level.dropna().iloc[-1]), 1),
                    "momentum_pct": round(float(mom.dropna().iloc[-1]), 1),
                    "baseline_median": round(float(base.median()), 2),
                    "baseline_p10": round(float(base.quantile(.1)), 2),
                    "baseline_p90": round(float(base.quantile(.9)), 2),
                    "direction": direction if isinstance(direction, str) else f"target {direction[1]}",
                    "history": [[d.strftime("%Y-%m"), round(float(v), 2)] for d, v in hist.items()],
                })
            # weighted average of the indicators available each week (weights re-normalised,
            # e.g. before the JOLTS hiring data begins in 2001)
            S = pd.concat(ind_scores, axis=1)
            W = S.notna().mul(weights, axis=1)
            a = (S.fillna(0) * W).sum(axis=1) / W.sum(axis=1).replace(0, np.nan)
            wsum = sum(weights)
            if len(set(weights)) > 1:   # only label weights where they differ
                for i, wt in zip(ind_out, weights):
                    i["weight"] = round(wt / wsum * 100)
            area_scores[aid] = a
            out[key][aid] = {"name": aname, "indicators": ind_out}
    overall = pd.concat([area_scores[a] for a in AREAS], axis=1).mean(axis=1)
    # Averaging percentiles compresses toward 50; re-rank each composite vs its own
    # history so 90 means "better than 90% of weeks since 1990".
    calib = lambda s: pct_rank(s, s[s.index >= BASELINE_START]).where(s.notna())
    area_scores = {k: calib(v) for k, v in area_scores.items()}
    overall = calib(overall)

    def summarize(s):
        s = s.dropna()
        return {"score": round(float(s.iloc[-1]), 1), "grade": letter(s.iloc[-1]),
                "change_1w": round(float(s.iloc[-1] - s.iloc[-2]), 1),
                "change_13w": round(float(s.iloc[-1] - s.iloc[-14]), 1),
                "history": [[d.strftime("%Y-%m-%d"), round(float(v), 1)]
                            for d, v in s[s.index >= "1990-01-01"].resample("ME").last().items()]}

    for key, group in [("areas", AREAS), ("context", CONTEXT), ("early", EARLY), ("cushions", CUSHIONS)]:
        for aid in group:
            out[key][aid].update(summarize(area_scores[aid]))
    out["overall"] = summarize(overall)
    # plain-English one-liner: strongest and weakest graded areas
    ranked = sorted(AREAS, key=lambda a: out["areas"][a]["score"], reverse=True)
    nm = lambda a: out["areas"][a]["name"].split()[0].lower()
    hi = [a for a in ranked if out["areas"][a]["score"] >= 65]
    lo = [a for a in ranked[::-1] if out["areas"][a]["score"] < 40]
    parts = []
    if hi: parts.append(" and ".join(nm(a) for a in hi[:2]).capitalize() + (" solid" if len(hi[:2]) > 1 else " is solid"))
    if lo: parts.append(" and ".join(nm(a) for a in lo[:2]) + (" are a drag" if len(lo[:2]) > 1 else " is a drag"))
    out["summary"] = ("; ".join(parts) + ".") if parts else "Mixed picture, no area far from normal."
    out["summary"] = out["summary"][0].upper() + out["summary"][1:]
    rec = fetch("USREC", refresh)
    rec = rec[rec.index >= "1990-01-01"]
    spans, start = [], None
    for d, v in rec.items():
        if v == 1 and start is None: start = d
        if v == 0 and start is not None:
            spans.append([start.strftime("%Y-%m-%d"), d.strftime("%Y-%m-%d")]); start = None
    out["recessions"] = spans
    # Early warning -> plain level, with how often a recession followed readings in that band
    e = area_scores["early"]
    e = e[e.index >= BASELINE_START]
    r = rec.reindex(e.index, method="ffill")
    ahead = pd.concat([r.shift(-k) for k in range(53)], axis=1).max(axis=1)   # recession within 12 months
    ok = (e.index <= rec.index[-1] - pd.DateOffset(months=12)) & (r == 0)
    levels = [(65, "Calm", "good"), (50, "Normal", "good"), (35, "Watch", "warning"),
              (20, "Caution", "serious"), (0, "Warning", "critical")]
    bands, upper = [], 101
    for lo_, name, tone in levels:
        inband = ok & (e >= lo_) & (e < upper)
        bands.append({"name": name, "tone": tone, "min": lo_, "max": upper - 1,
                      "rate": round(float(ahead[inband].mean()) * 100)})
        upper = lo_
    cur = float(e.iloc[-1])
    band = next(b for b in bands if cur >= b["min"])
    inds = out["early"]["early"]["indicators"]
    short = lambda i: (i["label"].split(" (")[0].replace("Chicago Fed ", "").replace("Corporate ", "")
                       .replace(", Nasdaq", "").lower())
    out["early"]["early"]["signal"] = {
        "level": band["name"], "tone": band["tone"], "rate": band["rate"],
        "base_rate": round(float(ahead[ok].mean()) * 100),
        "bands": bands,
        "weak": [short(i) for i in sorted(inds, key=lambda i: i["score"]) if i["score"] < 35],
        "strong": [short(i) for i in sorted(inds, key=lambda i: -i["score"]) if i["score"] >= 65],
    }

    # Cushions -> plain level, split into cash flow (paychecks, savings) vs debt stress (can households
    # and firms keep paying their bills). Household net worth is deliberately NOT counted: it is paper
    # wealth at market prices, concentrated at the top, and looks strongest at market peaks.
    c = out["cushions"]["cushions"]
    by_id = {i["id"]: i["score"] for i in c["indicators"]}
    cash = float(np.mean([by_id["W875RX1"], by_id["PSAVERT"]]))
    debt = float(np.mean([by_id["TDSP"], by_id["DRCCLACBS"], by_id["BAA10Y"]]))

    def lvl(x):
        return ("Strong", "good") if x >= 65 else ("Adequate", "good") if x >= 45 else \
               ("Thin", "serious") if x >= 30 else ("Very thin", "critical")

    def dlvl(x):
        return ("Low", "good") if x >= 65 else ("Normal", "good") if x >= 45 else \
               ("Elevated", "serious") if x >= 30 else ("High", "critical")

    if abs(cash - debt) >= 25:
        level, tone = "Mixed", "warning"
        if debt > cash:
            text = ("Households aren't overloaded with debt (payments are manageable, few are falling behind, "
                    "credit is available), but paychecks and savings are thin. A downturn would hit spending "
                    "quickly, and the wealth that looks like a buffer is mostly held by the top and depends on markets.")
        else:
            text = ("Paychecks and savings are healthy, but debt stress is building (payments, delinquencies or "
                    "credit conditions). Households can keep spending from income, with less room if a shock hits.")
    else:
        level, tone = lvl((cash + debt) / 2)
        text = {"Strong": "Households have plenty of room to absorb a shock: income and savings are healthy and debt stress is low.",
                "Adequate": "Households have a reasonable buffer if the economy hits a rough patch.",
                "Thin": "Households have less room than usual to absorb a shock, so a downturn would bite faster.",
                "Very thin": "Households have little buffer; a shock would quickly force spending cuts."}[level]
    # paper wealth, shown separately with who actually holds it
    nw = fetch("TNWBSHNO", refresh)
    top1 = fetch("WFRBST01134", refresh)
    shortc = lambda i: i["label"].split(" (")[0].lower()
    c["signal"] = {
        "level": level, "tone": tone, "text": text,
        "parts": [{"name": "Cash flow", "detail": "income growth, saving rate", "score": round(cash),
                   "level": lvl(cash)[0], "tone": lvl(cash)[1]},
                  {"name": "Debt stress", "detail": "debt payments, card delinquencies, credit spreads",
                   "score": round(debt), "level": dlvl(debt)[0], "tone": dlvl(debt)[1]}],
        "paper_wealth": {
            "networth_yoy": round(float((nw.iloc[-1] / nw.iloc[-5] - 1) * 100), 1),
            "networth_trillions": round(float(nw.iloc[-1]) / 1e6),
            "as_of": nw.index[-1].strftime("%Y-%m-%d"),
            "top1_share": round(float(top1.iloc[-1]), 1),
            "top1_share_1990": round(float(top1["1990"].mean()), 1),
            "mid40_share": round(float(fetch("WFRBSN09161", refresh).iloc[-1]), 1),
            "bottom50_share": round(float(fetch("WFRBSB50215", refresh).iloc[-1]), 1),
        },
        "weak": [shortc(i) for i in sorted(c["indicators"], key=lambda i: i["score"]) if i["score"] < 35],
        "strong": [shortc(i) for i in sorted(c["indicators"], key=lambda i: -i["score"]) if i["score"] >= 65],
    }
    out["generated"] = pd.Timestamp.today().strftime("%Y-%m-%d")
    out["week_of"] = grid[-1].strftime("%Y-%m-%d")
    return out, overall, area_scores


if __name__ == "__main__":
    refresh = "--refresh" in sys.argv
    out, overall, areas = run(refresh)
    from forecast import build
    out["forecast"] = build(out, overall, areas, refresh)
    try:
        import stress
        out["stress"] = stress.build(out["recessions"], refresh)
    except Exception as e:  # context panel only: never block the grade
        print("Stress test skipped:", type(e).__name__, e)
    try:
        import funidx
        out["fun"] = funidx.build(refresh)
    except Exception as e:  # just-for-fun panel: never block the grade
        print("Fun indexes skipped:", type(e).__name__, e)
    try:
        import kshape
        out["kshape"] = kshape.build(refresh)
    except Exception as e:  # context panel only: never block the grade
        print("K-shape panel skipped:", type(e).__name__, e)
    import track
    track.update(out, overall)
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "grade.json").write_text(json.dumps(out, separators=(",", ":")))
    print("Overall:", out["overall"]["grade"], out["overall"]["score"])
    print("Outlook:", out["forecast"]["summary"])
