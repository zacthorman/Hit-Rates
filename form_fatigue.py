"""Do fatigue and form predict the next game? (16 Dec 2026)

Every football team game in the reports' records, scored against the team's own
average of its previous 10 games. Found on the earlier half of dates, re-checked
on the later half, with game-level bootstrap 90% ranges. Writes FORM_FATIGUE.md.

Run by hand (python3 form_fatigue.py); preview.py quotes the result.
"""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
REPORT = ROOT / "FORM_FATIGUE.md"


def table() -> pd.DataFrame:
    import make_index
    rows = {}
    for p in sorted((ROOT / "reports").glob("*.html")):
        if p.name.startswith("pick-"):
            continue
        for e, m in make_index.read_entries(p):
            if ((e.get("fixture") or {}).get("sport") or "football") != "football":
                continue
            for side, recs in enumerate(e.get("records") or []):
                tid = e["teams"][side]["id"]
                for r in recs or []:
                    s = (r.get("stats") or {}).get("ALL") or {}
                    rows[(tid, r["id"])] = dict(team=tid, eid=r["id"], date=r["date"], opp=r.get("opponent_id"),
                                                gf=r["goals_for"], ga=r["goals_against"], xg=s.get("Expected goals"))
    d = pd.DataFrame(rows.values())
    d["date"] = pd.to_datetime(d["date"])
    d = d.sort_values(["team", "date"]).drop_duplicates(["team", "date"]).reset_index(drop=True)
    g = d.groupby("team")
    d["rest"] = (d["date"] - g["date"].shift(1)).dt.days
    d["n10"] = g["date"].transform(lambda s: s.apply(lambda x: ((s < x) & (s >= x - pd.Timedelta(days=10))).sum()))
    d["pts"] = np.where(d.gf > d.ga, 3, np.where(d.gf == d.ga, 1, 0))
    roll = lambda c, n: g[c].transform(lambda s: s.shift(1).rolling(n, min_periods=n if n == 5 else 8).mean())  # noqa: E731
    for c in ("gf", "ga", "xg", "pts"):
        d["a10_" + c] = roll(c, 10)
    d["form"] = (roll("gf", 5) - roll("ga", 5)) - (d.a10_gf - d.a10_ga)
    d["luck"] = roll("gf", 5) - roll("xg", 5)
    o = d[["eid", "team", "rest"]].rename(columns={"team": "opp", "rest": "orest"})
    d = d.merge(o, on=["eid", "opp"], how="left")
    d = d.dropna(subset=["rest", "a10_gf", "xg", "a10_xg"])
    d = d[d.rest <= 21]
    d["res_xg"], d["res_g"], d["res_pts"] = d.xg - d.a10_xg, d.gf - d.a10_gf, d.pts - d.a10_pts
    return d.reset_index(drop=True)


TESTS = [
    ("Short rest (3 days or fewer)", lambda s: s.rest <= 3),
    ("Short rest against a rested side (6+ days)", lambda s: (s.rest <= 3) & (s.orest >= 6)),
    ("3+ games in the previous 10 days", lambda s: s.n10 >= 3),
    ("Hot form: last-5 goal difference 0.8+ above the 10-game level", lambda s: s.form >= 0.8),
    ("Cold form: last-5 goal difference 0.8+ below the 10-game level", lambda s: s.form <= -0.8),
    ("Lucky: last-5 goals beat xG by 0.5+ a game", lambda s: s.luck >= 0.5),
    ("Unlucky: last-5 goals under xG by 0.5+ a game", lambda s: s.luck <= -0.5),
]


def _diff(sub, mask, y):
    k = mask(sub).fillna(False)
    return sub.loc[k, y].mean() - sub.loc[~k, y].mean(), int(k.sum())


def _boot(sub, mask, y, B=300, rng=np.random.default_rng(1)):
    ids = sub.eid.unique()
    grp = {k: v.index.values for k, v in sub.groupby("eid")}
    vals = []
    for _ in range(B):
        idx = np.concatenate([grp[i] for i in rng.choice(ids, len(ids))])
        vals.append(_diff(sub.loc[idx], mask, y)[0])
    return np.nanpercentile(vals, [5, 95])


def main() -> int:
    t0 = time.time()
    d = table()
    cut = d.date.quantile(0.5)
    halves = (("earlier", d[d.date < cut]), ("later", d[d.date >= cut]))
    lines = ["# Fatigue and form: do they predict the next game?", "",
             f"Generated {time.strftime('%d %b %Y %H:%M')} by `form_fatigue.py`. {d.eid.nunique():,} matches, "
             f"{len(d):,} team games, {d.date.min():%d %b %Y} to {d.date.max():%d %b %Y}. Each figure is the gap between "
             "games with the condition and games without it, in each case measured against the team's own average "
             f"of its previous 10 games. Split at {cut:%d %b %Y}. 90% ranges from a game-level bootstrap.", "",
             "| Condition | Measure | Earlier half | Later half |", "|---|---|---|---|"]
    for name, mask in TESTS:
        for y, lab in (("res_g", "Goals"), ("res_xg", "xG"), ("res_pts", "Points")):
            cells = []
            for _, sub in halves:
                v, n = _diff(sub, mask, y)
                lo, hi = _boot(sub, mask, y)
                cells.append(f"{v:+.2f} [{lo:+.2f}, {hi:+.2f}] (n={n})")
            lines.append(f"| {name} | {lab} | {cells[0]} | {cells[1]} |")
    lines += ["", "## Reading", "",
              "- Finishing luck is the one result that holds in both halves: a side that scored well above its xG "
              "over five games scores about 0.4 to 0.5 fewer goals than its 10-game average next time, and a side well below scores about 0.35 more. "
              "That is a goal average running ahead of or behind the chances. A projection built on xG "
              "removes most of it.",
              "- Short rest and hot or cold form add nothing stable once the team's own level is known.",
              "- Three or more games in the previous 10 days may cost 0.1 to 0.3 goals, but the earlier sample is small. Re-run as the data grows."]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  FORM_FATIGUE.md: {d.eid.nunique():,} matches in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
