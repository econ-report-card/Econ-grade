"""Stress test: tripwires for the shocks most likely to tip this economy into recession.

The economy is held up by two things: low layoffs, and spending by higher-income households whose
wealth rides on the stock market. Each "straw" below is a way one of those supports could give way,
or a way a downturn would be made worse. Each has a watch level and a tripped level.

Stage:  Holding   - nothing tripped
        Strained  - one straw tripped
        Breaking  - a market or credit shock AND layoffs tripped together, or three or more straws tripped
Context only: not part of the grade or the forecasts.
"""
import numpy as np
import pandas as pd

from score import fetch

GRID = "W-FRI"


def weekly(s):
    return s.resample(GRID).last().ffill()


def series(refresh=False):
    """Weekly history of every tripwire measure."""
    nq = weekly(fetch("NASDAQCOM", refresh))
    vix = fetch("VIXCLS", refresh).rolling(5, min_periods=3).mean()
    claims = weekly(fetch("ICSA", refresh)).rolling(4).mean()
    sahm = weekly(fetch("SAHMREALTIME", refresh))
    baa = weekly(fetch("BAA10Y", refresh))
    pce = fetch("PCEPILFE", refresh)
    pce = pce.resample("MS").last().interpolate(limit=2)
    yoy = (pce / pce.shift(12) - 1) * 100
    ann3 = ((pce / pce.shift(3)) ** 4 - 1) * 100
    # monthly data counts from its release, roughly a month after the reference month
    lag = lambda s: weekly(s.shift(1, freq="MS").shift(30, freq="D"))
    return pd.DataFrame({
        "drawdown": (1 - nq / nq.rolling(52, min_periods=20).max()) * 100,
        "vix": weekly(vix),
        "claims_rise": (claims / claims.rolling(52, min_periods=26).min() - 1) * 100,
        "claims": claims / 1000,
        "sahm": sahm,
        "spread_rise": baa - baa.rolling(26, min_periods=13).min(),
        "spread": baa,
        "core_yoy": lag(yoy),
        "core_3m": lag(ann3),
    }).ffill(limit=8)


# (key, straw, label, column, watch, tripped, unit, plain-language note)
WIRES = [
    ("stocks", "market", "Nasdaq drop from its 1-year high", "drawdown", 10, 20, "%",
     "A 20% fall is a bear market. It hits spending by the households that own most stocks."),
    ("vix", "market", "Market fear gauge (VIX, 5-day avg)", "vix", 25, 30, "",
     "Above 30 means investors are bracing for big losses."),
    ("claims", "layoffs", "Jobless claims, rise from 1-year low", "claims_rise", 15, 25, "%",
     "Layoffs spreading. With hiring this low, laid-off workers have nowhere to land."),
    ("sahm", "layoffs", "Sahm recession indicator", "sahm", 0.3, 0.5, "",
     "0.5 has been reached at the start of every recession since 1970."),
    ("spread", "credit", "Corporate credit spread, rise in 6 months", "spread_rise", 0.4, 0.75, " pts",
     "Lenders suddenly demanding more to lend: stress spreading through the financial system."),
    ("inflation", "inflation", "Core inflation (PCE), 3-month pace", "core_3m", 3.0, 3.5, "%",
     "Tripped when both the 3-month pace and the yearly rate are above 3.5%: the Fed can't cut rates to cushion a downturn."),
]
STRAWS = {
    "market": "Stock-market drop",
    "layoffs": "Layoffs start",
    "credit": "Credit shock",
    "inflation": "Inflation stuck high",
}


def wire_status(key, col, watch, trip, row):
    v = row[col]
    if pd.isna(v):
        return None
    if key == "inflation":   # needs the yearly rate to agree, so one hot month doesn't trip it
        y = row["core_yoy"]
        if v >= trip and y >= trip:
            return "tripped"
        return "watch" if v >= watch or y >= watch else "ok"
    return "tripped" if v >= trip else "watch" if v >= watch else "ok"


def stage_of(statuses):
    """statuses: {straw: 'tripped'|'watch'|'ok'}."""
    tripped = [k for k, v in statuses.items() if v == "tripped"]
    if ("layoffs" in tripped and ({"market", "credit"} & set(tripped))) or len(tripped) >= 3:
        return "Breaking"
    if tripped:
        return "Strained"
    return "Holding"


def evaluate(row):
    wires, straws = [], {}
    order = {"ok": 0, "watch": 1, "tripped": 2}
    for key, straw, label, col, watch, trip, unit, why in WIRES:
        st = wire_status(key, col, watch, trip, row)
        wires.append((key, straw, label, col, watch, trip, unit, why, st))
        if st:
            straws[straw] = max(straws.get(straw, "ok"), st, key=order.get)
    return wires, straws, stage_of(straws)


def history_stats(df, rec):
    """How each stage has lined up with recessions since 1990 (weekly)."""
    df = df[df.index >= "1990-01-01"]
    stages = pd.Series({d: evaluate(r)[2] for d, r in df.iterrows()})
    starts = [s for s, _ in rec if pd.Timestamp(s) >= pd.Timestamp("1990-01-01")]
    fwd = pd.Series(False, index=stages.index)
    for s in starts:
        s = pd.Timestamp(s)
        fwd[(fwd.index >= s - pd.DateOffset(months=12)) & (fwd.index < s)] = True
    inrec = pd.Series(False, index=stages.index)
    for a, b in rec:
        inrec[(inrec.index >= pd.Timestamp(a)) & (inrec.index <= pd.Timestamp(b))] = True
    out = {}
    for st in ("Holding", "Strained", "Breaking"):
        m = (stages == st) & ~inrec
        out[st] = {"share": round(float((stages == st).mean() * 100)),
                   "rec_12m": round(float(fwd[m].mean() * 100)) if m.any() else None}
    # when did "Breaking" first appear before / during each recession
    first = {}
    brk = stages[stages == "Breaking"]
    for a, b in rec:
        a, b = pd.Timestamp(a), pd.Timestamp(b)
        if a < pd.Timestamp("1990-06-01"):
            continue
        hit = brk[(brk.index >= a - pd.DateOffset(months=12)) & (brk.index <= b)]
        first[a.strftime("%Y-%m")] = hit.index[0].strftime("%Y-%m-%d") if len(hit) else None
    out["first_breaking"] = first
    eps, b = [], (stages == "Breaking")
    grp = (b != b.shift()).cumsum()
    for _, seg in b[b].groupby(grp[b]):
        a, z = seg.index[0], seg.index[-1]
        near = any(a <= pd.Timestamp(e) + pd.DateOffset(months=6) and z >= pd.Timestamp(s0) - pd.DateOffset(months=12)
                   for s0, e in rec)
        eps.append({"start": a.strftime("%Y-%m-%d"), "end": z.strftime("%Y-%m-%d"), "weeks": len(seg),
                    "false_alarm": not near})
    out["breaking_episodes"] = eps
    return stages, out


def build(rec, refresh=False):
    df = series(refresh)
    last = df.dropna(how="all").iloc[-1]
    row = df.ffill().iloc[-1]
    wires, straws, stage = evaluate(row)
    stages, stats = history_stats(df, rec)
    tone = {"Holding": "good", "Strained": "serious", "Breaking": "critical"}[stage]
    watching = [STRAWS[k] for k, v in straws.items() if v == "watch"]
    tripped = [STRAWS[k] for k, v in straws.items() if v == "tripped"]
    if stage == "Holding":
        text = ("None of the shocks most likely to tip the economy are under way."
                + (f" On watch: {', '.join(w.lower() for w in watching)}." if watching else ""))
    elif stage == "Strained":
        text = (f"{tripped[0]} is under way. On its own this has often passed without a recession; "
                "the danger is if layoffs follow (or, for layoffs, if markets or credit crack too).")
    else:
        text = (f"Shocks are reinforcing each other: {', '.join(t.lower() for t in tripped)}. "
                "This combination has usually meant a recession was starting or under way.")
    return {
        "stage": stage, "tone": tone, "text": text,
        "as_of": df.index[-1].strftime("%Y-%m-%d"),
        "straws": [{"key": k, "name": STRAWS[k], "status": straws.get(k, "ok")} for k in STRAWS],
        "wires": [{"key": key, "straw": straw, "label": label, "value": None if st is None else round(float(row[col]), 1 if unit in ("%", "") and key != "sahm" else 2),
                   "watch": watch, "trip": trip, "unit": unit, "why": why, "status": st or "ok",
                   **({"yoy": round(float(row["core_yoy"]), 2)} if key == "inflation" else {})}
                  for key, straw, label, col, watch, trip, unit, why, st in wires],
        "history": stats,
        "timeline": [[d.strftime("%Y-%m-%d"), int(v)] for d, v in
                     stages.map({"Holding": 0, "Strained": 1, "Breaking": 2}).resample("MS").max().items()],
    }


if __name__ == "__main__":
    import json
    from score import fetch as f
    usrec = f("USREC", False)
    # spans
    r, spans, start = usrec, [], None
    for d, v in r.items():
        if v == 1 and start is None:
            start = d
        if v == 0 and start is not None:
            spans.append([start.strftime("%Y-%m-%d"), (d - pd.DateOffset(days=1)).strftime("%Y-%m-%d")])
            start = None
    out = build(spans, refresh=True)
    out.pop("timeline")
    print(json.dumps(out, indent=1))
