"""Why a number was different: the in-game drivers behind each team stat (3 Dec 2026).

When a team's corners, shots or fouls swing away from its own average, something else
in that game usually moved with it: more crosses, the opponent clearing more, more
time in the box. For each team stat this fits the swing (game value minus the team's
last-10 average) on the swings in a fixed list of drivers from the same game, using
the earlier 60% of dates, and scores the share of the swing it explains on the later
40%. The match page's chart uses it on hover: for each past game it names the drivers
that moved most and says how much of the swing such drivers explain. A stat whose
drivers explain less than 10% of the swing on unseen games gets no explanation.

This is after the fact: it explains a result, it does not predict one. The tested
pre-match drivers are in matchup_notes.py and corner_trail.py.

    python game_drivers.py     # writes reports/drivers.json and DRIVERS.md
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
OUT = ROOT / "reports" / "drivers.json"
REPORT = ROOT / "DRIVERS.md"
MIN_R2, MIN_TEST = 0.10, 150

# Drivers fixed in advance. "a_" is the opponent's figure in the same game.
SPEC = {
    "football": {
        "Corner kicks": ["f_Crosses", "a_Clearances", "f_Touches in penalty area", "f_Ball possession"],
        "Total shots": ["f_Touches in penalty area", "f_Final third entries", "f_Ball possession"],
        "Shots on target": ["f_Touches in penalty area", "f_Big chances"],
        "Goals": ["f_Expected goals", "f_Big chances", "a_Errors lead to a shot"],
        "Fouls": ["f_Duels", "a_Dribbles", "f_Ball possession"],
        "Yellow cards": ["f_Fouls", "a_Fouled in final third"],
        "Tackles": ["a_Dribbles", "f_Duels", "f_Ball possession"],
    },
    # Parts of the stat itself (threes and free throws for points, steals for
    # turnovers, made shots for assists) are left out: they would "explain" it by
    # definition (3 Dec 2026 audit).
    "basketball": {
        "Points": ["a_Turnovers", "f_Offensive rebounds", "a_Fouls", "f_Steals"],
        "Rebounds": ["a_Field goals", "a_3 pointers", "f_Blocks"],
    },
    "american-football": {
        "Points": ["f_Total yards", "a_Turnovers"],
        "Touchdowns": ["f_Total yards", "a_Turnovers"],
        "Net yards passing": ["a_Points", "f_Interceptions thrown"],
        "Rushing yards": ["f_Rushing attempts", "a_Points"],
        "Rushing attempts": ["a_Points", "f_Points"],
    },
}
LABEL = {"f_Crosses": "accurate crosses", "a_Clearances": "opponent clearances", "f_Touches in penalty area": "touches in the box",
         "f_Ball possession": "possession %", "f_Final third entries": "final third entries", "f_Big chances": "big chances",
         "f_Expected goals": "xG", "a_Errors lead to a shot": "opponent errors", "f_Duels": "duels won %",
         "a_Dribbles": "opponent successful dribbles", "a_Fouls": "opponent fouls", "f_Steals": "steals", "f_Fouls": "fouls", "a_Fouled in final third": "opponent fouled in final third",
         "f_3 pointers": "threes made", "f_Free throws": "free throws made", "a_Turnovers": "opponent turnovers",
         "f_Offensive rebounds": "offensive rebounds", "a_Field goals": "opponent field goals made",
         "a_3 pointers": "opponent threes made", "f_Blocks": "blocks", "f_Field goals": "field goals made",
         "a_Steals": "opponent steals", "f_Assists": "assists", "a_Blocks": "opponent blocks",
         "f_Total yards": "total yards", "f_Red zone efficiency": "red zone efficiency", "f_First downs": "first downs",
         "a_Points": "points conceded", "f_First downs by passing": "passing first downs",
         "f_Interceptions thrown": "interceptions thrown", "f_Rushing attempts": "rushing attempts",
         "f_First downs by rushing": "rushing first downs", "f_Points": "points scored"}


def _num(v):
    if isinstance(v, (int, float)):
        return float(v)
    try:
        return float(str(v).split("/")[0].rstrip("%"))
    except ValueError:
        return None


def _rows(entries, sport: str) -> pd.DataFrame:
    keys = {k[2:] for st in SPEC[sport] for k in [f"f_{st}"] + SPEC[sport][st]}
    rows = []
    for entry, _m in entries:
        for team, recs in zip(entry.get("teams") or [], entry.get("records") or []):
            for r in recs or []:
                st, ag = (r.get("stats") or {}).get("ALL") or {}, (r.get("against") or {}).get("ALL") or {}
                row = {"tid": team.get("id"), "mid": r.get("id"), "date": r.get("date")}
                st = dict(st, Points=r.get("goals_for")) if sport != "football" else st
                ag = dict(ag, Points=r.get("goals_against")) if sport != "football" else ag
                for k in keys:
                    row["f_" + k], row["a_" + k] = _num(st.get(k)), _num(ag.get(k))
                rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).drop_duplicates(["tid", "mid"])
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def _cache(sport: str) -> pd.DataFrame:
    """NBA and NFL games from the SofaScore cache, every team statistic, so the fit has
    more than the reports' 20 games a team."""
    tourn = {"basketball": "NBA", "american-football": "NFL"}.get(sport)
    if not tourn:
        return pd.DataFrame()
    cache, events = ROOT / "cache", {}
    for path in cache.glob("team_*_events_last_*.json"):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for e in data.get("events") or []:
            t = (e.get("tournament") or {}).get("uniqueTournament") or {}
            if t.get("name") == tourn and (e.get("status") or {}).get("type") == "finished":
                events[e["id"]] = (e.get("startTimestamp"), e["homeTeam"]["id"], e["awayTeam"]["id"],
                                   (e.get("homeScore") or {}).get("current"), (e.get("awayScore") or {}).get("current"))
    keys = {k[2:] for st in SPEC[sport] for k in [f"f_{st}"] + SPEC[sport][st]}
    rows = []
    for eid, (ts, hid, aid, hs, as_) in events.items():
        stats = {}
        try:
            js = json.loads((cache / f"event_{eid}_statistics.json").read_text(encoding="utf-8"))
            for per in js.get("statistics") or []:
                if per.get("period") == "ALL":
                    for g in per.get("groups") or []:
                        for it in g.get("statisticsItems") or []:
                            stats[it.get("name")] = (it.get("homeValue"), it.get("awayValue"))
        except (OSError, ValueError):
            continue
        stats["Points"] = (hs, as_)
        for i, tid in enumerate((hid, aid)):
            row = {"tid": tid, "mid": eid, "date": pd.to_datetime(ts, unit="s")}
            for k in keys:
                v = stats.get(k)
                row["f_" + k], row["a_" + k] = (_num(v[i]), _num(v[1 - i])) if v else (None, None)
            rows.append(row)
    return pd.DataFrame(rows)


def _fit(df: pd.DataFrame, stat: str, drivers: list[str]):
    cols = ["f_" + stat] + drivers
    if not set(cols) <= set(df.columns):
        return None
    d = df.dropna(subset=cols).copy()
    for c in cols:
        d[c + "_avg"] = d.groupby("tid")[c].transform(lambda x: x.shift(1).rolling(10, min_periods=6).mean())
    d = d.dropna(subset=[c + "_avg" for c in cols])
    if len(d) < 3 * MIN_TEST:
        return None
    y = (d["f_" + stat] - d["f_" + stat + "_avg"]).to_numpy()
    X = np.column_stack([(d[c] - d[c + "_avg"]).to_numpy() for c in drivers] + [np.ones(len(d))])
    tr = (d["date"] < d["date"].quantile(0.6)).to_numpy()
    if (~tr).sum() < MIN_TEST:
        return None
    b = np.linalg.lstsq(X[tr], y[tr], rcond=None)[0]
    yt, pr = y[~tr], X[~tr] @ b
    r2 = 1 - ((yt - pr) ** 2).sum() / ((yt - yt.mean()) ** 2).sum()
    b_all = np.linalg.lstsq(X, y, rcond=None)[0]          # all games, for the page
    return float(r2), int((~tr).sum()), dict(zip(drivers, b_all[:-1])), float(np.std(y[tr]))


def main() -> int:
    import make_index
    by = {s: [] for s in SPEC}
    for path in sorted((ROOT / "reports").glob("*.html")):
        if path.name.startswith("pick-"):
            continue
        for e, m in make_index.read_entries(path):
            sp = (e.get("fixture") or {}).get("sport") or "football"
            if sp in by:
                by[sp].append((e, m))
    out, lines = {}, ["# Why a number was different: in-game drivers", "",
                      f"Regenerated by `game_drivers.py`, {time.strftime('%d %b %Y %H:%M')}. Share of a team's swing from "
                      "its own last-10 average explained by the same game's drivers, fitted on the earlier 60% of "
                      f"dates and scored on the later 40%. Shown on the page only at {MIN_R2:.0%}+.", "",
                      "| Sport | Stat | Explained, unseen games | Games | Drivers (effect per unit of swing) | Shown |",
                      "|---|---|---|---|---|---|"]
    for sport, entries in by.items():
        df = _rows(entries, sport)
        extra = _cache(sport)
        if not extra.empty:
            df = pd.concat([df, extra], ignore_index=True) if not df.empty else extra
            df["date"] = pd.to_datetime(df["date"])
            df = df.drop_duplicates(["tid", "mid"]).sort_values("date").reset_index(drop=True)
        if df.empty:
            continue
        for stat, drivers in SPEC[sport].items():
            res = _fit(df, stat, drivers)
            if not res:
                continue
            r2, n, coef, sd = res
            ok = r2 >= MIN_R2
            if ok:
                out.setdefault(sport, {})[stat] = {"r2": round(r2, 3), "n": n, "sd": round(sd, 3), "drivers": [
                    {"key": k, "side": k[0], "stat": k[2:], "label": LABEL.get(k, k[2:]), "coef": round(float(v), 4)}
                    for k, v in coef.items()]}
            lines.append(f"| {sport} | {stat} | {r2:.0%} | {n} | "
                         + ", ".join(f"{LABEL.get(k, k)} {v:+.3f}" for k, v in coef.items()) + f" | {'yes' if ok else 'no'} |")
    OUT.write_text(json.dumps({"generated": time.time(), "sports": out}), encoding="utf-8")
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  drivers.json: {sum(len(v) for v in out.values())} stat(s) explained")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
