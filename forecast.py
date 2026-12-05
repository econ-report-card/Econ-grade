"""Forward-looking models for the economy report card.

Three models, each back-tested out-of-sample (train on data before year Y, predict year Y):
  1. Grade forecast: overall + area scores 13 weeks ahead (ridge regression on the score's
     own level/momentum plus leading indicators). Benchmark: "no change".
  2. Recession odds: probability a recession is under way within the next 6 months
     (logistic regression on yield curve, financial conditions, claims trend, Sahm rule).
     Benchmark: historical base rate.
  3. Key numbers ~3 months out: unemployment rate, CPI inflation, core PCE inflation.
     Inflation uses the known year-ago "base effects" plus a run-rate + gas-price model.
Intervals are 80% ranges taken from each model's own out-of-sample errors.
"""
import numpy as np
import pandas as pd

from score import fetch, letter, AREAS, BASELINE_START

H = 13                      # forecast horizon, weeks (~one quarter)
BACKTEST_FROM = 2003
GRADE_ORDER = ["labor", "growth", "inflation", "financial", "consumer"]
# The 2020 pandemic shock was not foreseeable from economic data and its extreme swings
# dominate any error measure, so it is left out of training and scoring (except recession labels).
COVID = (pd.Timestamp("2020-03-01"), pd.Timestamp("2021-12-31"))


def covid(idx, gap=pd.Timedelta(0)):
    """Rows whose forecast window [t, t+gap] touches the pandemic shock."""
    return (idx + gap >= COVID[0]) & (idx <= COVID[1])


# ---------------------------------------------------------------- helpers
def on_grid(s, grid):
    return s.reindex(s.index.union(grid)).ffill().reindex(grid)


def monthly(s):
    """Month-start series with gaps (e.g. the Oct-2025 shutdown) filled geometrically."""
    m = s.resample("MS").mean()
    return np.exp(np.log(m).interpolate()) if (m.dropna() > 0).all() else m.interpolate()


def ridge(X, y, alpha=3.0):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z = (X - mu) / sd
    Z1 = np.c_[np.ones(len(Z)), Z]
    P = np.eye(Z1.shape[1]) * alpha
    P[0, 0] = 0
    b = np.linalg.solve(Z1.T @ Z1 + P, Z1.T @ (y - 0))
    return lambda Xn: np.c_[np.ones(len(Xn)), (Xn - mu) / sd] @ b


def logit(X, y, alpha=1.0, iters=50):
    mu, sd = X.mean(0), X.std(0) + 1e-9
    Z1 = np.c_[np.ones(len(X)), (X - mu) / sd]
    b = np.zeros(Z1.shape[1])
    P = np.eye(len(b)) * alpha
    P[0, 0] = 0
    for _ in range(iters):
        p = 1 / (1 + np.exp(-Z1 @ b))
        W = p * (1 - p) + 1e-9
        g = Z1.T @ (y - p) - P @ b
        Hs = (Z1 * W[:, None]).T @ Z1 + P
        b += np.linalg.solve(Hs, g)
    return lambda Xn: 1 / (1 + np.exp(-np.c_[np.ones(len(Xn)), (Xn - mu) / sd] @ b))


def backtest(df, feats, target, fit, predict_rows_after, gap, skip_covid=True):
    """Expanding-window, year-by-year out-of-sample predictions.
    `gap` = horizon length, so training targets never peek into the test year."""
    preds = pd.Series(np.nan, index=df.index)
    if skip_covid:
        df = df[~covid(df.index, gap)]
    for yr in range(BACKTEST_FROM, df.index[-1].year + 1):
        start = pd.Timestamp(f"{yr}-01-01")
        train = df[(df.index < start - gap)].dropna(subset=feats + [target])
        test = df[(df.index >= start) & (df.index < pd.Timestamp(f"{yr + 1}-01-01"))].dropna(subset=feats)
        if len(train) < 60 or test.empty:
            continue
        m = fit(train[feats].values, train[target].values)
        preds.loc[test.index] = predict_rows_after(m, test[feats].values)
    return preds


def ci(errors, lo=0.1, hi=0.9):
    e = errors.dropna()
    return float(e.quantile(lo)), float(e.quantile(hi))


def rmse(e):
    e = e.dropna()
    return float(np.sqrt((e ** 2).mean()))


# ------------------------------------------------- shared leading indicators
def leading(grid, refresh):
    claims = fetch("ICSA", refresh).rolling(4).mean()
    return pd.DataFrame({
        "curve": on_grid(fetch("T10Y3M", refresh), grid),                 # 10y-3m yield curve
        "nfci": on_grid(fetch("NFCI", refresh), grid),                    # financial conditions
        "claims_chg": on_grid(np.log(claims).diff(26) * 100, grid),       # 6-mo % change in claims
        "credit_chg": on_grid(fetch("BAA10Y", refresh), grid).diff(H),    # credit spread, 13-wk change
        "stocks": on_grid(np.log(fetch("NASDAQCOM", refresh)), grid).diff(H) * 100,
        "sahm": on_grid(fetch("SAHMREALTIME", refresh), grid),
    })


# --------------------------------------------------------- 1. grade forecast
def grade_forecast(overall, areas, lead):
    out, skill, bt = {}, {}, None
    series = {"overall": overall, **{a: areas[a] for a in GRADE_ORDER}}
    for name, s in series.items():
        df = lead.copy()
        df["score"] = s
        df["mom"] = s.diff(H)
        df["overall_now"] = overall
        df["target"] = s.shift(-H) - s                       # change over next 13 weeks
        df = df[df.index >= "1986-01-01"]
        feats = ["score", "mom", "overall_now", "curve", "nfci", "claims_chg", "credit_chg", "stocks"]
        fit = lambda X, y: ridge(X, y, alpha=10.0)
        pr = backtest(df, feats, "target", fit, lambda m, X: m(X), pd.Timedelta(weeks=H))
        err = (df["target"] - pr)
        naive_err = df["target"].where(pr.notna())
        train = df[~covid(df.index, pd.Timedelta(weeks=H))].dropna(subset=feats + ["target"])
        model = fit(train[feats].values, train["target"].values)
        now = df[feats].dropna().iloc[[-1]]
        edge = rmse(err) < rmse(naive_err)
        chg = float(model(now.values)[0]) if edge else 0.0
        lo, hi = ci(err if edge else naive_err)
        cur = float(s.dropna().iloc[-1])
        f = float(np.clip(cur + chg, 0, 100))
        out[name] = {
            "now": round(cur, 1), "forecast": round(f, 1), "change": round(f - cur, 1),
            "lo": round(float(np.clip(cur + chg + lo, 0, 100)), 1),
            "hi": round(float(np.clip(cur + chg + hi, 0, 100)), 1),
            "grade_now": letter(cur), "grade_forecast": letter(f), "model_edge": bool(edge),
        }
        if name == "overall":   # back-tested forecasts, re-indexed to the date they were aimed at
            e_lo, e_hi = ci(err)
            b = pd.DataFrame({"pred": (s + pr), "lo": (s + pr + e_lo), "hi": (s + pr + e_hi)}).clip(0, 100)
            b.index = b.index + pd.Timedelta(weeks=H)
            b["actual"] = overall.reindex(b.index)
            bt = b.dropna()
        big = pr.notna() & (df["target"].abs() > 10)
        hit = float((np.sign(pr[big]) == np.sign(df["target"][big])).mean())
        skill[name] = {"rmse_model": round(rmse(err), 1), "rmse_naive": round(rmse(naive_err), 1),
                       "direction_hit_big_moves": round(hit * 100)}
    return out, skill, bt


# -------------------------------------------------------- 2. recession odds
def recession_model(grid, lead, refresh, horizon_m=6):
    rec = fetch("USREC", refresh)
    m = lead.resample("MS").last()
    m = m[m.index >= "1982-01-01"]
    pay = fetch("PAYEMS", refresh).resample("MS").last().diff().rolling(3).mean()
    m["pay3"] = pay.reindex(m.index).ffill(limit=2)   # job growth, 3-mo avg (k/mo)
    usrec = rec.reindex(m.index)
    # target: recession in any of the next `horizon_m` months
    fwd = pd.concat([usrec.shift(-k) for k in range(1, horizon_m + 1)], axis=1).max(axis=1, skipna=False)
    # NBER dates arrive with a long lag: treat the last 12 months of "no recession" as unknown
    known_until = rec.index[-1] - pd.DateOffset(months=12)
    m["target"] = fwd.where(m.index + pd.DateOffset(months=horizon_m) <= known_until)
    feats = ["curve", "nfci", "claims_chg", "sahm", "pay3"]
    fit = lambda X, y: logit(X, y, alpha=2.0)
    pr = backtest(m, feats, "target", fit, lambda mod, X: mod(X), pd.DateOffset(months=horizon_m), skip_covid=False)
    tested = m["target"].notna() & pr.notna()
    base = m.loc[m.index < f"{BACKTEST_FROM}-01-01", "target"].mean()
    brier_model = float(((pr[tested] - m["target"][tested]) ** 2).mean())
    brier_base = float(((base - m["target"][tested]) ** 2).mean())
    train = m.dropna(subset=feats + ["target"])
    model = fit(train[feats].values, train["target"].values)
    now = m[feats].dropna().iloc[[-1]]
    p = float(model(now.values)[0])
    # chart history: out-of-sample where available
    hist = pr.dropna()
    hist = pd.concat([hist, pd.Series([p], index=[lead.index[-1]])])
    hist = hist[~hist.index.duplicated(keep="last")]
    return {
        "prob": round(p * 100, 1),
        "horizon_months": horizon_m,
        "history": [[d.strftime("%Y-%m-%d"), round(float(v) * 100, 1)] for d, v in hist.items()],
        "skill": {"brier_model": round(brier_model, 3), "brier_base_rate": round(brier_base, 3),
                  "caught": _caught(pr, usrec)},
    }


def _caught(pr, usrec):
    """For each recession since BACKTEST_FROM: max out-of-sample odds in the 6 months before it began."""
    out = []
    starts = usrec[(usrec == 1) & (usrec.shift(1) == 0)].index
    for s in starts[starts.year >= BACKTEST_FROM]:
        w = pr[(pr.index >= s - pd.DateOffset(months=6)) & (pr.index < s)]
        if len(w):
            out.append([s.strftime("%Y-%m"), round(float(w.max()) * 100)])
    return out


# ------------------------------------------------------- 3. key numbers
def direct(df, level, target, feats, gap, label, unit, digits, now_fmt="%Y-%m", alpha=3.0):
    """Generic direct forecast: predict `target` (future value minus `level`), back-tested."""
    df = df.copy()
    df["target"] = target - df[level]
    fit = lambda X, y: ridge(X, y, alpha=alpha)
    pr = backtest(df, feats, "target", fit, lambda m, X: m(X), gap)
    err = df["target"] - pr
    lo, hi = ci(err)
    train = df[~covid(df.index, gap)].dropna(subset=feats + ["target"])
    model = fit(train[feats].values, train["target"].values)
    last = df.dropna(subset=[level] + feats).iloc[-1]
    cur, d = float(last[level]), float(model(last[feats].values[None, :])[0])
    r = lambda x: round(x, digits)
    return {"label": label, "unit": unit, "now": r(cur), "now_month": last.name.strftime(now_fmt),
            "forecast": r(cur + d), "lo": r(cur + d + lo), "hi": r(cur + d + hi),
            "month": (last.name + gap).strftime(now_fmt),
            "skill": {"rmse_model": round(rmse(err), 2), "rmse_naive": round(rmse(df["target"].where(pr.notna())), 2)}}


def unemployment(lead, refresh, h=3):
    u = fetch("UNRATE", refresh).resample("MS").last()
    pay = fetch("PAYEMS", refresh).resample("MS").last()
    L = lead.resample("MS").last()
    df = pd.DataFrame({"u": u, "u_chg3": u.diff(3), "pay3": pay.diff(3) / 3,
                       "claims_chg": L["claims_chg"], "curve": L["curve"], "sahm": L["sahm"]})
    df = df[df.index >= "1982-01-01"]
    return direct(df, "u", df["u"].shift(-h), ["u_chg3", "pay3", "claims_chg", "curve", "sahm"],
                  pd.DateOffset(months=h), "Unemployment rate", "%", 1)


def payrolls(lead, refresh, h=3):
    """Average monthly job gain over the next 3 months vs the last 3 (thousands)."""
    pay = fetch("PAYEMS", refresh).resample("MS").last()
    u = fetch("UNRATE", refresh).resample("MS").last()
    L = lead.resample("MS").last()
    chg = pay.diff()
    df = pd.DataFrame({"pay3": chg.rolling(3).mean(), "pay12": chg.rolling(12).mean(),
                       "u_chg3": u.diff(3), "claims_chg": L["claims_chg"], "curve": L["curve"],
                       "nfci": L["nfci"], "sahm": L["sahm"]})
    df = df[df.index >= "1982-01-01"]
    fut = chg.rolling(3).mean().shift(-h).reindex(df.index)
    out = direct(df, "pay3", fut, ["pay3", "pay12", "u_chg3", "claims_chg", "curve", "nfci", "sahm"],
                 pd.DateOffset(months=h), "Job growth (3-mo avg)", "k/mo", 0, alpha=5.0)
    return out


def mortgage(lead, refresh, h=H):
    """30-year mortgage rate 13 weeks ahead (weekly)."""
    grid = lead.index
    m = on_grid(fetch("MORTGAGE30US", refresh), grid)
    t10 = on_grid(fetch("DGS10", refresh), grid)
    ff = on_grid(fetch("DFF", refresh), grid)
    df = pd.DataFrame({"m": m, "spread": m - t10, "t10_chg": t10.diff(H), "ff_chg": ff.diff(26),
                       "ff_gap": t10 - ff, "nfci": lead["nfci"]})
    df = df[df.index >= "1986-01-01"]
    return direct(df, "m", df["m"].shift(-h), ["spread", "t10_chg", "ff_chg", "ff_gap", "nfci"],
                  pd.Timedelta(weeks=h), "30-yr mortgage rate", "%", 2, now_fmt="%Y-%m-%d", alpha=5.0)


def inflation(sid, label, refresh, h=3, use_gas=True):
    """yoy(t+h) = known base effects + forecast of the next h monthly changes.
    Monthly change model: run-rate of core inflation (+ gas-price pass-through for headline)."""
    px = monthly(fetch(sid, refresh))
    mm = np.log(px).diff() * 100
    core = monthly(fetch("CPILFESL" if sid == "CPIAUCSL" else sid, refresh))
    core_mm = np.log(core).diff() * 100
    gas = monthly(fetch("GASREGW", refresh))
    gas_mm = np.log(gas).diff() * 100
    df = pd.DataFrame({"mm": mm, "run6": core_mm.rolling(6).mean(), "run12": core_mm.rolling(12).mean(),
                       "gas_mm": gas_mm})
    feats = ["run6", "run12"] + (["gas_mm"] if use_gas else [])
    df = df[df.index >= "1991-01-01"]

    def fc_path(train, t, gas_path):
        """Forecast monthly changes for months t+1..t+h, given the info at month t."""
        tr = train[~covid(train.index)].dropna(subset=feats + ["mm"])
        X = tr[feats].shift(1).copy()           # run-rates known before the month
        if use_gas:
            X["gas_mm"] = tr["gas_mm"]          # same-month gas move (we feed a gas path below)
        ok = X.notna().all(1)
        model = ridge(X[ok].values, tr["mm"][ok].values, alpha=1.0)
        r6, r12 = float(df.loc[t, "run6"]), float(df.loc[t, "run12"])
        path = []
        for k in range(h):
            row = [r6, r12] + ([gas_path[k]] if use_gas else [])
            path.append(float(model(np.array([row]))[0]))
        return path

    def yoy_after(t, path):
        lvl = np.log(px.loc[t]) * 100 + np.sum(path)
        tgt = t + pd.DateOffset(months=h)
        return lvl - np.log(px.loc[tgt - pd.DateOffset(months=12)]) * 100

    # back-test: at month t we know gas for month t+1 (it's mostly in by the time CPI(t) is out); flat after
    errs, naive = [], []
    for t in df.index:
        if t.year < BACKTEST_FROM or t + pd.DateOffset(months=h) > px.index[-1] or covid(pd.Index([t]), pd.DateOffset(months=h))[0]:
            continue
        train = df[df.index <= t]
        g1 = float(gas_mm.get(t + pd.DateOffset(months=1), 0.0))
        path = fc_path(train, t, [g1] + [0.0] * (h - 1))
        tgt = t + pd.DateOffset(months=h)
        actual = (np.log(px.loc[tgt]) - np.log(px.loc[tgt - pd.DateOffset(months=12)])) * 100
        now_yoy = (np.log(px.loc[t]) - np.log(px.loc[t - pd.DateOffset(months=12)])) * 100
        errs.append(actual - yoy_after(t, path))
        naive.append(actual - now_yoy)
    errs, naive = pd.Series(errs), pd.Series(naive)
    lo, hi = ci(errs)

    t = px.index[-1]
    if use_gas:   # live gas path: next month from latest weekly prices vs month t avg, then flat
        g_latest = fetch("GASREGW", refresh).iloc[-1]
        g1 = float(np.log(gas.get(t + pd.DateOffset(months=1), g_latest) / gas.loc[t]) * 100)
        g2 = float(np.log(g_latest / gas.get(t + pd.DateOffset(months=1), g_latest)) * 100)
        gas_path = [g1, g2] + [0.0] * (h - 2)
    else:
        gas_path = [0.0] * h
    path = fc_path(df, t, gas_path)
    pct = lambda x: (np.exp(x / 100) - 1) * 100       # log-points -> percent
    f = pct(yoy_after(t, path))
    lo, hi = pct(lo + yoy_after(t, path)) - f, pct(hi + yoy_after(t, path)) - f
    now_yoy = float(pct((np.log(px.loc[t]) - np.log(px.loc[t - pd.DateOffset(months=12)])) * 100))
    return {"label": label, "unit": "%", "now": round(now_yoy, 1), "now_month": t.strftime("%Y-%m"),
            "forecast": round(f, 1), "lo": round(f + lo, 1), "hi": round(f + hi, 1),
            "month": (t + pd.DateOffset(months=h)).strftime("%Y-%m"),
            "skill": {"rmse_model": round(rmse(errs), 2), "rmse_naive": round(rmse(naive), 2)}}


# ------------------------------------------------------------- watch list
def watch_list(lead, refresh):
    claims = fetch("ICSA", refresh).rolling(4).mean().iloc[-1] / 1000
    items = [
        ("Jobless claims (4-wk avg)", claims, 230, "above", "k", "Layoffs picking up"),
        ("Sahm recession indicator", lead["sahm"].dropna().iloc[-1], 0.3, "above", "", "0.5 has marked every recession since 1970"),
        ("Yield curve (10y-3m)", lead["curve"].dropna().iloc[-1], 0.0, "below", "%", "Inversion has preceded recent recessions"),
        ("Financial conditions (NFCI)", lead["nfci"].dropna().iloc[-1], 0.0, "above", "", "Above 0 = tighter than average"),
        ("Corporate credit spread", fetch("BAA10Y", refresh).iloc[-1], 2.5, "above", "%", "Lenders demanding more risk premium"),
    ]
    out = []
    for name, v, thr, side, unit, why in items:
        trip = v > thr if side == "above" else v < thr
        dist = abs(v - thr) / (abs(thr) if thr else 1)
        near = not trip and dist < 0.15 if thr else not trip and abs(v - thr) < 0.25
        out.append({"label": name, "value": round(float(v), 2), "threshold": thr, "side": side, "unit": unit,
                    "status": "tripped" if trip else ("near" if near else "ok"), "why": why})
    return out


# ------------------------------------------------------------- summary text
def summarize(fc, areas_meta):
    o = fc["grade"]["overall"]
    verb = "improve" if o["change"] >= 3 else "slip" if o["change"] <= -3 else "hold roughly steady"
    s = [f"The model expects the grade to {verb}: {o['grade_now']} ({o['now']:.0f}) now, "
         f"{o['grade_forecast']} ({o['forecast']:.0f}) in 13 weeks "
         f"(80% range {o['lo']:.0f}–{o['hi']:.0f})."]
    moves = sorted(((a, fc["grade"][a]["change"]) for a in GRADE_ORDER), key=lambda x: x[1])
    up = [areas_meta[a]["name"].lower() for a, c in moves[::-1] if c >= 3][:2]
    dn = [areas_meta[a]["name"].lower() for a, c in moves if c <= -3][:2]
    if up:
        s.append(f"Most likely to improve: {' and '.join(up)}.")
    if dn:
        s.append(f"Most likely to weaken: {' and '.join(dn)}.")
    r = fc["recession"]["prob"]
    lvl = "low" if r < 15 else "moderate" if r < 35 else "elevated" if r < 60 else "high"
    s.append(f"Recession odds over the next 6 months: {r:.0f}% ({lvl}).")
    n = {k["label"]: k for k in fc["numbers"]}
    u, c, p = n["Unemployment rate"], n["CPI inflation"], n["Core PCE inflation"]
    mon = lambda n: pd.Timestamp(n["month"] + "-01").strftime("%b")
    s.append(f"Expected readings: unemployment {u['forecast']:.1f}% in {mon(u)} (now {u['now']:.1f}%), "
             f"CPI inflation {c['forecast']:.1f}% in {mon(c)} (now {c['now']:.1f}%), "
             f"core PCE {p['forecast']:.1f}% in {mon(p)} (now {p['now']:.1f}%).")
    tripped = [w["label"].lower() for w in fc["watch"] if w["status"] == "tripped"]
    near = [w["label"].lower() for w in fc["watch"] if w["status"] == "near"]
    if tripped:
        s.append(f"Warning signs flashing: {', '.join(tripped)}.")
    elif near:
        s.append(f"No warning signs tripped; closest: {', '.join(near)}.")
    else:
        s.append("No recession warning signs are flashing.")
    return " ".join(s)


def _band(x):
    return "FDCBA".index(letter(x)[0])


def build(out, overall, areas, refresh=False):
    grid = overall.index
    lead = leading(grid, refresh)
    g, gskill, bt = grade_forecast(overall, areas, lead)
    fc = {
        "as_of": out["week_of"],
        "target_date": (grid[-1] + pd.Timedelta(weeks=H)).strftime("%Y-%m-%d"),
        "grade": g,
        "recession": recession_model(grid, lead, refresh),
        "numbers": [unemployment(lead, refresh),
                    payrolls(lead, refresh),
                    mortgage(lead, refresh),
                    inflation("CPIAUCSL", "CPI inflation", refresh, use_gas=True),
                    inflation("PCEPILFE", "Core PCE inflation", refresh, use_gas=False)],
        "watch": watch_list(lead, refresh),
        "skill": {"grade": gskill},
    }
    for n in fc["numbers"]:
        n["model_edge"] = n["skill"]["rmse_model"] < n["skill"]["rmse_naive"]
        if not n["model_edge"]:   # no tested edge -> fall back to "no change"
            n["lo"], n["hi"] = round(n["now"] + n["lo"] - n["forecast"], 1), round(n["now"] + n["hi"] - n["forecast"], 1)
            n["forecast"] = n["now"]
        n["month_label"] = pd.Timestamp(n["month"] + "-01").strftime("%b %Y")
    fc["summary"] = summarize(fc, out["areas"])
    recent = bt[bt.index >= bt.index[-1] - pd.DateOffset(years=4)]
    recent = recent.groupby(recent.index.to_period("M")).tail(1)   # one point a month, real dates
    inside = ((bt["actual"] >= bt["lo"]) & (bt["actual"] <= bt["hi"])).mean()
    fc["backtest"] = {
        "series": [[d.strftime("%Y-%m-%d"), round(r.pred, 1), round(r.actual, 1), round(r.lo, 1), round(r.hi, 1)]
                   for d, r in recent.iterrows()],
        "in_range_pct": round(float(inside) * 100),
        "letter_exact_pct": round(float((bt["pred"].map(letter).str[0] == bt["actual"].map(letter).str[0]).mean()) * 100),
        "letter_within_one_pct": round(float((abs(bt["pred"].map(_band) - bt["actual"].map(_band)) <= 1).mean()) * 100),
    }
    return fc
