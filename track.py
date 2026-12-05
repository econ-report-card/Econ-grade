"""Live forecast log: save each week's forecast, then score it once its target date arrives."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from score import fetch, letter
from forecast import monthly

LOG = Path(__file__).parent / "docs" / "forecast_log.json"


def _actuals(overall):
    """Functions that return the realised value for each forecast target, or None if not out yet."""
    def month_val(s):
        return lambda m: (None if pd.Timestamp(m + "-01") not in s.index or pd.isna(s.get(pd.Timestamp(m + "-01")))
                          else float(s[pd.Timestamp(m + "-01")]))

    def yoy(sid):
        px = monthly(fetch(sid, False))
        return ((px / px.shift(12) - 1) * 100).round(1)

    pay = fetch("PAYEMS", False).resample("MS").last().diff()
    pay = pay[pay.index <= fetch("PAYEMS", False).index[-1]].rolling(3).mean().round(0)
    mort = fetch("MORTGAGE30US", False)
    unr = fetch("UNRATE", False).resample("MS").last()
    unr = unr[unr.index <= fetch("UNRATE", False).index[-1]]
    cpi, pce = yoy("CPIAUCSL"), yoy("PCEPILFE")
    cpi = cpi[cpi.index <= fetch("CPIAUCSL", False).index[-1]]
    pce = pce[pce.index <= fetch("PCEPILFE", False).index[-1]]

    def mort_at(d):
        d = pd.Timestamp(d)
        return None if mort.index[-1] < d else float(mort[mort.index <= d].iloc[-1])

    return {
        "Unemployment rate": month_val(unr),
        "Job growth (3-mo avg)": month_val(pay),
        "CPI inflation": month_val(cpi),
        "Core PCE inflation": month_val(pce),
        "30-yr mortgage rate": mort_at,
        "overall": lambda d: (None if overall.index[-1] < pd.Timestamp(d)
                              else float(overall[overall.index <= pd.Timestamp(d)].iloc[-1])),
    }


def update(out, overall):
    fc = out["forecast"]
    log = json.loads(LOG.read_text()) if LOG.exists() else []
    entry = {
        "made": fc["as_of"],
        "target_date": fc["target_date"],
        "overall": {k: fc["grade"]["overall"][k] for k in ("now", "forecast", "lo", "hi", "grade_forecast")},
        "recession_prob": fc["recession"]["prob"],
        "numbers": [{k: n[k] for k in ("label", "unit", "now", "forecast", "lo", "hi", "month", "model_edge")}
                    for n in fc["numbers"]],
    }
    log = [e for e in log if e["made"] != entry["made"]] + [entry]
    log.sort(key=lambda e: e["made"])
    LOG.write_text(json.dumps(log, indent=1))

    act = _actuals(overall)
    scored, pending = [], []
    for e in reversed(log):
        o = e["overall"]
        a = act["overall"](e["target_date"])
        row = {"made": e["made"], "target_date": e["target_date"], "forecast": o["forecast"],
               "grade_forecast": o["grade_forecast"], "lo": o["lo"], "hi": o["hi"]}
        if a is None:
            pending.append(row)
        else:
            row.update(actual=round(a, 1), grade_actual=letter(a), in_range=o["lo"] <= a <= o["hi"])
            scored.append(row)
        nums = []
        for n in e["numbers"]:
            v = act[n["label"]](n["month"])
            nums.append({**n, "actual": None if v is None else round(v, 2),
                         "in_range": None if v is None else bool(n["lo"] <= v <= n["hi"])})
        row["numbers"] = nums
    hits = [r["in_range"] for r in scored]
    num_hits = [n["in_range"] for r in scored + pending for n in r["numbers"] if n["in_range"] is not None]
    out["track"] = {
        "started": log[0]["made"],
        "weeks_logged": len(log),
        "scored": scored[:12],
        "pending": pending[:3],
        "in_range_pct": round(100 * np.mean(hits)) if hits else None,
        "numbers_in_range_pct": round(100 * np.mean(num_hits)) if num_hits else None,
        "numbers_scored": len(num_hits),
        "latest_numbers": next((r["numbers"] for r in scored + pending if any(n["actual"] is not None for n in r["numbers"])), None),
    }
