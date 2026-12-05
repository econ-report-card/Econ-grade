"""AI and the middle class: signals that companies are doing more with fewer people.

Each signal compares what businesses do (output, hours, pay, profits, hiring, job postings, investment),
not what they say: companies' stated reasons for cuts are unreliable in both directions.
"Fits" means the reading is consistent with AI-driven restructuring; it does not prove AI is the cause.
Used by the morning brew (brew_fetch.py). Not part of the grade.
"""
import io
import urllib.request

import pandas as pd

from score import fetch

INDEED = "https://raw.githubusercontent.com/hiring-lab/job_postings_tracker/master/US/job_postings_by_sector_US.csv"
EXPOSED = ["Software Development", "Media & Communications", "Marketing", "Data & Analytics", "Accounting",
           "Administrative Assistance", "Customer Service"]


def yoy(s, n):
    s = s.dropna()
    return float((s.iloc[-1] / s.iloc[-1 - n] - 1) * 100)


def asof(s):
    return s.dropna().index[-1].strftime("%Y-%m-%d")


def sig(key, name, fits, reading, note, as_of):
    return {"key": key, "name": name, "fits": bool(fits), "reading": reading, "note": note, "as_of": as_of}


def postings():
    req = urllib.request.Request(INDEED, headers={"User-Agent": "econ-grade/1.0"})
    d = pd.read_csv(io.BytesIO(urllib.request.urlopen(req, timeout=60).read()))
    d = d[d["variable"] == "total postings"]
    d["date"] = pd.to_datetime(d["date"])
    p = d.pivot(index="date", columns="display_name", values="indeed_job_postings_index")
    exp, rest = p[EXPOSED].mean(axis=1), p.drop(columns=EXPOSED).mean(axis=1)
    year_ago = p.index[-1] - pd.Timedelta(days=365)
    i0 = p.index[p.index <= year_ago][-1]
    return {"exposed": float(exp.iloc[-1]), "rest": float(rest.iloc[-1]),
            "exposed_yoy": float((exp.iloc[-1] / exp[i0] - 1) * 100), "rest_yoy": float((rest.iloc[-1] / rest[i0] - 1) * 100),
            "as_of": p.index[-1].strftime("%Y-%m-%d")}


def build(refresh=True):
    out = []
    f = lambda sid: fetch(sid, refresh)

    prod, hours = f("OPHNFB"), f("HOANBS")
    p_y, h_y = yoy(prod, 4), yoy(hours, 4)
    g = (prod / prod.shift(4) - 1) * 100
    base = float(g["2010":"2019"].mean())
    out.append(sig("output_hours", "Output rising without more work hours",
                   p_y > base + 0.3 and h_y < 0.5,
                   f"Output per hour {p_y:+.1f}% in a year (2010s average {base:+.1f}%); hours worked {h_y:+.1f}%",
                   "Businesses producing more without adding labor is the core signature.", asof(prod)))

    share = f("PRS85006173")
    s1, s5 = float(share.iloc[-1] - share.iloc[-5]), float(share.iloc[-1] - share.iloc[-21])
    out.append(sig("labor_share", "Workers' share of business income falling", s1 < 0,
                   f"Labor share index {share.iloc[-1]:.1f}: {s1:+.1f} in a year, {s5:+.1f} in five years",
                   "If gains go to owners rather than pay, this keeps falling.", asof(share)))

    prof, wages = f("CPATAX"), f("A576RC1")
    pr_y, w_y = yoy(prof, 4), yoy(wages, 12)
    out.append(sig("profits_pay", "Profits growing much faster than pay", pr_y > w_y + 3,
                   f"After-tax profits {pr_y:+.1f}% in a year; total wages and salaries {w_y:+.1f}%",
                   "A wide, lasting gap means productivity gains aren't reaching paychecks.", asof(prof)))

    info, csd, total = f("USINFO"), f("CES6054150001"), f("PAYEMS")
    ex = info + csd.reindex(info.index)
    e_y, t_y = yoy(ex.dropna(), 12), yoy(total, 12)
    out.append(sig("exposed_jobs", "Jobs in exposed white-collar fields shrinking", e_y < t_y - 1,
                   f"Information + computer-design jobs {e_y:+.1f}% in a year vs all jobs {t_y:+.1f}%",
                   "Fields most exposed to AI losing ground while total jobs grow.", asof(info)))

    try:
        po = postings()
        out.append(sig("postings", "Fewer job postings for AI-exposed roles",
                       po["exposed"] < po["rest"] - 10 and po["exposed_yoy"] <= po["rest_yoy"] + 5,
                       f"Indeed postings for exposed roles at {po['exposed']:.0f}% of pre-pandemic vs {po['rest']:.0f}% for other roles; "
                       f"{po['exposed_yoy']:+.0f}% vs {po['rest_yoy']:+.0f}% in a year",
                       "Software, design/media, marketing, data, accounting, admin and customer-service postings. "
                       "Companies not posting seats is the non-backfill pattern.", po["as_of"]))
    except Exception as e:
        print("Indeed postings unavailable:", type(e).__name__)

    yg, ur = f("CGBD2024"), f("UNRATE")
    gap = (yg.rolling(3).mean() - ur.rolling(3).mean()).dropna()
    gbase = float(gap["2000":"2019"].mean())
    out.append(sig("young_grads", "Young college graduates struggling more than everyone else", gap.iloc[-1] > gbase + 1,
                   f"Unemployment for college grads aged 20–24 {yg.iloc[-1]:.1f}% vs {ur.iloc[-1]:.1f}% overall "
                   f"(gap {gap.iloc[-1]:+.1f} pts, typical {gbase:+.1f})",
                   "Entry-level work is what AI does best, and non-backfilling hits new grads first.", asof(yg)))

    sw, inv = f("B985RC1Q027SBEA"), f("PNFI")
    sw_y, inv_y = yoy(sw, 4), yoy(inv, 4)
    out.append(sig("software_capex", "Money shifting from people to software", sw_y > inv_y + 3 and sw_y > w_y,
                   f"Business software investment {sw_y:+.1f}% in a year vs all business investment {inv_y:+.1f}% "
                   f"and wages {w_y:+.1f}%",
                   "Budgets moving to tools faster than to payroll.", asof(sw)))

    hire, claims = f("JTSHIR"), f("ICSA").rolling(4).mean()
    hbase = float(hire["2015":"2019"].mean())
    rise = float((claims.iloc[-1] / claims.iloc[-52:].min() - 1) * 100)
    low_hire = hire.iloc[-1] < hbase - 0.2
    trigger = low_hire and rise >= 25
    out.append(sig("hire_fire", "Low hiring, and layoffs starting to rise" if trigger else "Low hiring, low layoffs",
                   low_hire,
                   f"Hiring rate {hire.iloc[-1]:.1f}% (2015–19 average {hbase:.1f}%); jobless claims {rise:+.0f}% above their 1-year low",
                   ("TRIGGER: the jobless-recovery pattern: layoffs rising with nowhere to land." if trigger else
                    "Companies not replacing people. The danger sign is layoffs rising while hiring stays this low."),
                   asof(hire)))
    for s in out:
        s["trigger"] = s["key"] == "hire_fire" and trigger
    n = sum(s["fits"] for s in out)
    return {"fits": n, "total": len(out), "trigger": trigger, "signals": out,
            "summary": f"{n} of {len(out)} signals are consistent with AI-driven restructuring"
                       + (" — and the layoff trigger has tripped." if trigger else ".")}


if __name__ == "__main__":
    import json
    print(json.dumps(build(False), indent=1))
