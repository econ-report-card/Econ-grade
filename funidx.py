"""Just-for-fun recession indexes built from what people do with spare money.

Stay-In Index   Are people swapping going out (restaurant meals and delivery, taxis and ride-hailing)
                for staying in (groceries, video streaming and rental)? 0-100, higher = more staying in.
Convenience     How fast real spending on going out (meals out + rides) is growing, ranked against
Index           history. 0-100, higher = spending freely.

Data: BEA personal consumption expenditures by type of product (monthly, nominal and price index,
1959+; video streaming and rental from 1982), from BEA's keyless bulk file. "Real" = nominal / price.
Each index is scored against recessions since 1960 with the same scorecard: months of warning,
misses and false alarms. Not part of the grade or the forecasts.
"""
import urllib.request

import numpy as np
import pandas as pd

from score import RAW, fetch

BEA_URL = "https://apps.bea.gov/national/Release/TXT/NipaDataM.txt"
BEA_FILE = RAW / "NipaDataM.txt"
PARTS = {   # BEA code: (label, side)
    "DPMB": ("Restaurant meals and delivery", "out"),
    "DTAX": ("Taxis and ride-hailing", "out"),
    "DFOF": ("Groceries", "in"),
    "DVID": ("Video streaming and rental", "in"),
}
WARN_PCT = 20          # an index in its worst 20% of history counts as a warning
MIN_RUN = 3            # months in a row for a warning to count


def bea(refresh):
    if refresh or not BEA_FILE.exists():
        req = urllib.request.Request(BEA_URL, headers={"User-Agent": "econ-grade/1.0"})
        BEA_FILE.parent.mkdir(parents=True, exist_ok=True)
        BEA_FILE.write_bytes(urllib.request.urlopen(req, timeout=300).read())
    want = {c + s for c in PARTS for s in ("RC", "RG")}
    rows = []
    with open(BEA_FILE) as f:
        next(f)
        for line in f:
            code, period, val = line.split(",", 2)
            if code in want:
                rows.append((code, period, float(val.strip().strip('"').replace(",", ""))))
    df = pd.DataFrame(rows, columns=["code", "period", "v"])
    df["date"] = pd.to_datetime(df["period"].str.replace("M", "-") + "-01")
    w = df.pivot(index="date", columns="code", values="v")
    return pd.DataFrame({c: w[c + "RC"] / w[c + "RG"] * 100 for c in PARTS})   # real spending


def growth(s):
    """Real growth over a year, 3-month average (smooths monthly noise)."""
    a = s.rolling(3).mean()
    return (a / a.shift(12) - 1) * 100


def pct_rank(s):
    return s.rank(pct=True) * 100


def scorecard(warn, usrec):
    """warn: boolean monthly series. Per recession: months of warning before it began, or how late."""
    warn = warn.copy()
    run = warn.groupby((warn != warn.shift()).cumsum()).transform("size")
    warn = warn & (run >= MIN_RUN)
    starts = [d for d, v in usrec.diff().items() if v == 1 and d >= warn.dropna().index[0] + pd.DateOffset(months=12)]
    ends = [d for d, v in usrec.diff().items() if v == -1]
    out = []
    for st in starts:
        end = next((e for e in ends if e > st), usrec.index[-1])
        before = warn[st - pd.DateOffset(months=12): st - pd.DateOffset(months=1)]
        during = warn[st: end]
        if before.any():
            first = before[before].index[0]
            lead = (st.year - first.year) * 12 + st.month - first.month
            out.append({"start": st.strftime("%Y-%m"), "result": "early", "months": int(lead)})
        elif during.any():
            first = during[during].index[0]
            lag = (first.year - st.year) * 12 + first.month - st.month
            out.append({"start": st.strftime("%Y-%m"), "result": "late", "months": int(lag)})
        else:
            out.append({"start": st.strftime("%Y-%m"), "result": "missed", "months": None})
    # false alarms: warning episodes nowhere near a recession (12 months before to 6 months after)
    near = pd.Series(False, index=warn.index)
    for st in starts:
        end = next((e for e in ends if e > st), usrec.index[-1])
        near[st - pd.DateOffset(months=12): end + pd.DateOffset(months=6)] = True
    ep = (warn != warn.shift()).cumsum()
    false, pending = [], None
    recent = warn.index[-1] - pd.DateOffset(months=12)
    for _, seg in warn[warn].groupby(ep[warn]):
        if near[seg.index].any():
            continue
        if seg.index[-1] >= recent:      # too soon to call: a recession could still follow
            pending = seg.index[0].strftime("%Y-%m")
        else:
            false.append(seg.index[0].strftime("%Y"))
    early = [r for r in out if r["result"] == "early"]
    verdict = (f"Warned early for {len(early)} of {len(out)} recessions"
               + (f" (median {int(np.median([r['months'] for r in early]))} months ahead)" if early else "")
               + f", with {len(false)} false alarm{'s' if len(false) != 1 else ''}.")
    return {"recessions": out, "false_alarms": false, "pending": pending, "verdict": verdict}


def build(refresh=False):
    real = bea(refresh)
    usrec = fetch("USREC", refresh).resample("MS").last()
    out_ = real["DPMB"] + real["DTAX"]
    in_ = real["DFOF"] + real["DVID"].fillna(0)
    g_out = growth(out_).dropna()
    ratio = growth(out_ / in_).dropna()
    stay = 100 - pct_rank(ratio)               # higher = shifting toward staying in
    conv = pct_rank(g_out)                     # higher = spending freely on going out
    cards = {"stayin": scorecard(stay >= 100 - WARN_PCT, usrec.reindex(stay.index).fillna(0)),
             "convenience": scorecard(conv <= WARN_PCT, usrec.reindex(conv.index).fillna(0))}
    parts = []
    for code, (label, side) in PARTS.items():
        g = growth(real[code]).dropna()
        parts.append({"label": label, "side": side, "growth": round(float(g.iloc[-1]), 1),
                      "typical": round(float(g.median()), 1), "since": str(real[code].dropna().index[0].year)})

    def word(x, hi, mid, lo):     # plain phrases: "Normal" told a new reader nothing
        return hi[0] if x >= 80 else hi[1] if x >= 60 else mid if x > 40 else lo[1] if x > 20 else lo[0]

    s_now, c_now = float(stay.iloc[-1]), float(conv.iloc[-1])
    return {
        "as_of": stay.index[-1].strftime("%Y-%m-%d"),
        "stayin": {"value": round(s_now), "word": word(s_now, ("Hunkering down", "Staying in more"), "Going out as usual", ("Out on the town", "Going out more")),
                   "ratio_growth": round(float(ratio.iloc[-1]), 1), "scorecard": cards["stayin"],
                   "history": [[d.strftime("%Y-%m-%d"), round(float(v), 1)] for d, v in stay.items()]},
        "convenience": {"value": round(c_now), "word": word(c_now, ("Splurging", "Spending more"), "Spending steady", ("Cutting back hard", "Cutting back")),
                        "growth": round(float(g_out.iloc[-1]), 1), "typical": round(float(g_out.median()), 1),
                        "scorecard": cards["convenience"],
                        "history": [[d.strftime("%Y-%m-%d"), round(float(v), 1)] for d, v in conv.items()]},
        "parts": parts,
    }


if __name__ == "__main__":
    import json
    r = build(refresh=False)
    for k in ("stayin", "convenience"):
        r[k].pop("history")
    print(json.dumps(r, indent=1))
