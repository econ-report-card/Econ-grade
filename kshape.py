"""K-shape panel: is the economy splitting into an 'upper arm' and a 'lower arm'?

Sources
  FRED (St. Louis Fed): Fed Distributional Financial Accounts (stock ownership), BLS usual weekly
  earnings by percentile, consumer sentiment, real consumer spending, credit card delinquency.
  NY Fed Survey of Consumer Expectations (SCE): expectations by household income group.

Context only: not part of the grade or the forecasts.
"""
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

from score import fetch, RAW

SCE_URL = "https://www.newyorkfed.org/medialibrary/interactives/sce/sce/downloads/data/frbny-sce-data.xlsx"
SCE_FILE = RAW / "frbny-sce-data.xlsx"
SCE_ATTRIBUTION = ("Source: Survey of Consumer Expectations, © 2013-2026 Federal Reserve Bank of New York (FRBNY). "
                   "The SCE data are available without charge at http://www.newyorkfed.org/microeconomics/sce and "
                   "may be used subject to license terms posted there. FRBNY disclaims any responsibility for this "
                   "analysis and interpretation of Survey of Consumer Expectations data.")
INCOME_COLS = {"Income under 50k": "under50k", "Income 50-100k": "50to100k", "Income Over 100k": "over100k"}


# ----------------------------------------------------------------- NY Fed SCE
def sce_sheet(name, refresh):
    """Read one '... Demo' sheet: monthly rows (yyyymm), columns by demographic group."""
    if refresh or not SCE_FILE.exists():
        req = urllib.request.Request(SCE_URL, headers={"User-Agent": "econ-grade/1.0"})
        SCE_FILE.parent.mkdir(parents=True, exist_ok=True)
        SCE_FILE.write_bytes(urllib.request.urlopen(req, timeout=120).read())
    raw = pd.read_excel(SCE_FILE, sheet_name=name, header=None)
    hdr = next(i for i in range(15) if "Income under 50k" in [str(v).strip() for v in raw.iloc[i]])
    cols = [str(v).strip() for v in raw.iloc[hdr]]
    df = raw.iloc[hdr + 1:].copy()
    df.columns = ["date"] + cols[1:]
    df = df[pd.to_numeric(df["date"], errors="coerce").notna()]
    df.index = pd.to_datetime(df["date"].astype(int).astype(str), format="%Y%m")
    out = df[list(INCOME_COLS)].apply(pd.to_numeric, errors="coerce")
    return out.rename(columns=INCOME_COLS)


# ----------------------------------------------------------------- helpers
def pct_of_history(s, x):
    s = s.dropna()
    return float((s <= x).mean() * 100)


def real_earnings_growth(sid):
    """Real weekly earnings, 4-quarter average vs the 4 quarters before (smooths noise and seasonality)."""
    nom = fetch(sid, False)
    cpi = fetch("CPIAUCSL", False).resample("QS").mean()
    real = (nom / cpi.reindex(nom.index)).dropna()
    avg4 = real.rolling(4).mean()
    return (avg4 / avg4.shift(4) - 1) * 100


def build(refresh=False):
    out = {"sources": ["FRED, Federal Reserve Bank of St. Louis"], "notes": []}

    # --- stock ownership (Fed Distributional Financial Accounts)
    top1 = fetch("WFRBST01122", refresh)
    bot50 = fetch("WFRBSB50203", refresh)
    out["stocks"] = {"top1": round(float(top1.iloc[-1]), 1), "bottom50": round(float(bot50.iloc[-1]), 1),
                     "top1_1990": round(float(top1["1990"].mean()), 1),
                     "bottom50_1990": round(float(bot50["1990"].mean()), 1),
                     "as_of": top1.index[-1].strftime("%Y-%m-%d")}

    # --- real pay growth by pay level (BLS, via FRED)
    for sid in ("LEU0252911200Q", "LEU0252881500Q", "LEU0252911500Q"):
        fetch(sid, refresh)
    fetch("CPIAUCSL", refresh)
    pay = {k: real_earnings_growth(sid) for k, sid in
           (("p10", "LEU0252911200Q"), ("median", "LEU0252881500Q"), ("p90", "LEU0252911500Q"))}
    last = {k: v.dropna() for k, v in pay.items()}
    out["pay"] = {k: round(float(v.iloc[-1]), 1) for k, v in last.items()}
    out["pay"]["as_of"] = last["median"].index[-1].strftime("%Y-%m-%d")

    # --- sentiment vs spending: how far mood has fallen relative to what people actually spend
    sent = fetch("UMCSENT", refresh).resample("MS").last()
    spend = fetch("PCEC96", refresh).resample("MS").last()
    spend_yoy = (spend / spend.shift(12) - 1) * 100
    both = pd.concat({"sent": sent, "spend": spend_yoy}, axis=1).dropna()
    both = both[both.index >= "1990-01-01"]
    sent_pct = both["sent"].rank(pct=True) * 100
    spend_pct = both["spend"].rank(pct=True) * 100
    gap = spend_pct - sent_pct        # >0: people spending more than their mood would suggest
    gap12 = gap.rolling(3).mean()
    out["mood_gap"] = {"sentiment": round(float(both["sent"].iloc[-1]), 1),
                       "spending_yoy": round(float(both["spend"].iloc[-1]), 1),
                       "sentiment_pct": round(float(sent_pct.iloc[-1])),
                       "spending_pct": round(float(spend_pct.iloc[-1])),
                       "gap": round(float(gap12.iloc[-1])),
                       "gap_pct": round(pct_of_history(gap12, gap12.iloc[-1])),
                       "as_of": both.index[-1].strftime("%Y-%m-%d")}

    # --- card delinquency (lower-arm strain, hard data)
    cc = fetch("DRCCLACBS", refresh)
    out["card_delinquency"] = {"value": round(float(cc.iloc[-1]), 2), "median": round(float(cc.median()), 2),
                               "change_1y": round(float(cc.iloc[-1] - cc.iloc[-5]), 2),
                               "as_of": cc.index[-1].strftime("%Y-%m-%d")}

    # --- NY Fed SCE by income
    try:
        miss = sce_sheet("Delinquency expectations Demo", refresh)
        spend_exp = sce_sheet("HH Spending Change Demo", refresh)
        inc_exp = sce_sheet("HH Income Change Demo", refresh)
        m3 = miss.rolling(3).mean().dropna()
        gap_m = (m3["under50k"] - m3["over100k"])
        out["sce"] = {
            "as_of": miss.index[-1].strftime("%Y-%m-%d"),
            "miss_payment": {k: round(float(m3[k].iloc[-1]), 1) for k in INCOME_COLS.values()},
            "miss_payment_low_pct": round(pct_of_history(m3["under50k"], m3["under50k"].iloc[-1])),
            "miss_payment_low_avg": round(float(m3["under50k"].mean()), 1),
            "miss_gap": round(float(gap_m.iloc[-1]), 1),
            "miss_gap_pct": round(pct_of_history(gap_m, gap_m.iloc[-1])),
            "miss_gap_avg": round(float(gap_m.mean()), 1),
            "spending_growth": {k: round(float(spend_exp[k].rolling(3).mean().iloc[-1]), 1) for k in INCOME_COLS.values()},
            "income_growth": {k: round(float(inc_exp[k].rolling(3).mean().iloc[-1]), 1) for k in INCOME_COLS.values()},
            "history": [[d.strftime("%Y-%m-%d"), round(float(r["under50k"]), 1), round(float(r["over100k"]), 1)]
                        for d, r in m3.iterrows()],
        }
        out["sources"].append("Survey of Consumer Expectations, New York Fed")
        out["attribution"] = SCE_ATTRIBUTION
    except Exception as e:  # keep the dashboard working if the NY Fed file is unreachable or changes shape
        out["sce"] = None
        out["notes"].append(f"NY Fed survey data unavailable this refresh ({type(e).__name__}).")

    # --- plain-language levels
    stress_parts = [pct_of_history(cc[cc.index >= "1991"], cc.iloc[-1])]
    if out["sce"]:
        stress_parts.append(out["sce"]["miss_payment_low_pct"])
    p10 = pay["p10"].dropna()
    stress_parts.append(100 - pct_of_history(p10[p10.index >= "1990"], p10.iloc[-1]))   # weak pay growth = stress
    stress = float(np.mean(stress_parts))
    lvl = ("High", "critical") if stress >= 75 else ("Elevated", "serious") if stress >= 55 else \
          ("Normal", "good") if stress >= 30 else ("Low", "good")
    gap_parts = [out["mood_gap"]["gap_pct"]]
    if out["sce"]:
        gap_parts.append(out["sce"]["miss_gap_pct"])
    split = float(np.mean(gap_parts))
    glvl = ("Very wide", "critical") if split >= 80 else ("Wide", "serious") if split >= 60 else \
           ("Typical", "good") if split >= 30 else ("Narrow", "good")
    out["signal"] = {"stress": round(stress), "stress_level": lvl[0], "stress_tone": lvl[1],
                     "split": round(split), "split_level": glvl[0], "split_tone": glvl[1],
                     "text": summary(out, lvl[0], glvl[0])}
    return out


def summary(k, stress_level, split_level):
    """A few plain sentences built from the numbers."""
    parts = []
    sce, pay, cc, mg, st = k["sce"], k["pay"], k["card_delinquency"], k["mood_gap"], k["stocks"]
    if sce:
        lo, avg = sce["miss_payment"]["under50k"], sce["miss_payment_low_avg"]
        rel = "higher than usual" if lo > avg + 1 else "lower than usual" if lo < avg - 1 else "close to usual"
        parts.append(f"Households earning under $50k put their odds of missing a debt payment at {lo:.1f}%, "
                     f"{rel} (average {avg:.1f}%), versus {sce['miss_payment']['over100k']:.1f}% for those over $100k.")
    cc_rel = "below" if cc["value"] < cc["median"] - 0.2 else "above" if cc["value"] > cc["median"] + 0.2 else "near"
    parts.append(f"Actual card delinquencies are {cc_rel} normal ({cc['value']:.1f}% vs {cc['median']:.1f}%).")
    w = lambda v: f"up {v:.1f}%" if v > 0.3 else f"down {abs(v):.1f}%" if v < -0.3 else "flat"
    parts.append(f"After inflation, pay is {w(pay['p10'])} for lower-paid workers, {w(pay['median'])} in the middle "
                 f"and {w(pay['p90'])} for the top 10%.")
    if mg["sentiment_pct"] <= 20 and mg["spending_pct"] >= 40:
        parts.append("People feel much worse than they spend: sentiment is near record lows while spending is still growing.")
    if split_level in ("Typical", "Narrow"):
        parts.append("The gap between income groups isn't unusually wide on these measures; the clearest split is in "
                     f"who owns the stock market (top 1%: {st['top1']:.0f}% of stocks; bottom half: {st['bottom50']:.1f}%).")
    else:
        parts.append(f"The gap between income groups is {split_level.lower()} by historical standards, and stock "
                     f"ownership is concentrated (top 1%: {st['top1']:.0f}%; bottom half: {st['bottom50']:.1f}%).")
    return " ".join(parts)
