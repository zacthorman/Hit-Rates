"""What stands out in each football game, tested (3 Dec 2026).

The match page's "What stands out in this game" cards. For every bettable team
market (goals, shots, shots on target, corners, yellow cards, fouls) and match
total (goals, corners, cards), a fixture's matchup is the side's own average
over its last 10 league games joined with what the opponent usually allows.
A card is written only when:

  1. that matchup is in the top or bottom 10% of the league's matchups in the
     data's window (the earlier half of dates fixes the cut-offs), and
  2. on that earlier half, matchups in the same band went over the league's
     usual line at least 8 points more or less often than the league did, and
     the later half agrees in direction. The figure shown comes from the later
     half only, each game measured against its own league's rate.

First-half cards (31 Dec 2026) put corners, shots and shots on target before the
break, for each side and for the match, through the same test. A team's average
first half is worth a card; its habit of starting fast is not, because a team's
first-half share of its corners in one half of its games says nothing about the
other half (correlation 0.04 over 278 teams).

So a card says something about this game that most games do not, and the
number on it was earned out of sample. It describes the game; bookmakers price
matchups too, so a card is not a bet on its own.

    python matchup_notes.py            # writes reports/matchup_notes.json and MATCHUP_NOTES.md

Run by publish.sh after the reports are built. Reads the reports with
make_index.read_entries, so nothing else has to change shape.
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
OUT = ROOT / "reports" / "matchup_notes.json"
REPORT = ROOT / "MATCHUP_NOTES.md"

LEAGUES = {"Premier League", "Championship", "LaLiga", "Serie A", "Bundesliga", "Ligue 1",
           "MLS", "Eredivisie", "Liga Portugal Betclic", "Campeonato Brasileiro Série A"}
TEAM = {"Corner kicks": "corners", "Yellow cards": "yellow cards", "Goals": "goals",
        "Shots on target": "shots on target", "Total shots": "shots", "Fouls": "fouls",
        "Corner kicks 1H": "first-half corners", "Total shots 1H": "first-half shots",
        "Shots on target 1H": "first-half shots on target"}
MATCH = {"Match corners": ("Corner kicks", "match corners"),
         "Match cards": ("Yellow cards", "match cards"),
         "Match goals": ("Goals", "match goals"),
         "Match corners 1H": ("Corner kicks 1H", "first-half match corners"),
         "Match shots 1H": ("Total shots 1H", "first-half match shots"),
         "Match shots on target 1H": ("Shots on target 1H", "first-half match shots on target")}
HALF = " 1H"         # a stat ending in this is read from the first-half figures

# NBA and NFL (3 Dec 2026): the same test on their bettable team markets. A match
# total missing from the records is the two sides' figures added together.
SPORTS = {
    "football": {"leagues": LEAGUES, "team": TEAM, "match": MATCH},
    "basketball": {"leagues": {"NBA"},
                   "team": {"Points": "points", "3 pointers": "threes", "Rebounds": "rebounds",
                            "Assists": "assists"},
                   "match": {"Match points": ("Points", "total points")}},
    "american-football": {"leagues": {"NFL"},
                          "team": {"Points": "points", "Touchdowns": "touchdowns",
                                   "Net yards passing": "passing yards", "Rushing yards": "rushing yards"},
                          "match": {"Match points": ("Points", "total points")}},
}
WINDOW = 10          # games in each side's average
MIN_GAMES = 6        # fewer than this and a side has no average
EXTREME = 0.10       # top or bottom share of league matchups that can make a card
MIN_LIFT = 0.08      # out-of-sample gap to all games a card needs
MIN_TRAIN = 60       # league matchups needed before cut-offs mean anything
NEIGHBOURS = 80      # out-of-sample games behind each card's figure
MAX_CARDS = 4        # full-match cards
MAX_HALF_CARDS = 3   # first-half cards, on top of those
MIN_SCORED = 40      # out-of-sample games a card's figure must rest on (NFL samples are small)


def _stat(periods, key: str):
    """One stat from a record's {period: {stat: value}}; " 1H" keys read the first half."""
    periods = periods or {}
    if key.endswith(HALF):
        return (periods.get("1ST") or {}).get(key[:-len(HALF)])
    return (periods.get("ALL") or {}).get(key)


def _matches(entries, cfg=None) -> pd.DataFrame:
    """One row per team per league game, from every report's team records."""
    cfg = cfg or SPORTS["football"]
    leagues, keys = cfg["leagues"], set(cfg["team"]) | {k for k in cfg["match"]} | {b for b, _ in cfg["match"].values()}
    rows = []
    for entry, _meta in entries:
        for team, recs in zip(entry.get("teams") or [], entry.get("records") or []):
            for r in recs or []:
                if r.get("competition") not in leagues:
                    continue
                st, ag = r.get("stats"), r.get("against")
                row = {"comp": r["competition"], "tid": team.get("id"), "oid": r.get("opponent_id"),
                       "mid": r.get("id"), "date": r.get("date"), "venue": r.get("venue")}
                for k in keys:
                    f, a = _stat(st, k), _stat(ag, k)
                    if f is not None:
                        row["f_" + k] = f
                    if a is not None:
                        row["a_" + k] = a
                rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).drop_duplicates(["tid", "mid"])
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def _cache_rows(sport: str, cfg: dict) -> pd.DataFrame:
    """NBA and NFL history straight from the SofaScore cache (team event lists plus
    each game's statistics). The reports carry only 20 games a team for the teams on
    the slate, too few to rank matchups; the cache holds about 1,500 games a sport."""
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
            if t.get("name") != tourn or (e.get("status") or {}).get("type") != "finished":
                continue
            hs, as_ = (e.get("homeScore") or {}).get("current"), (e.get("awayScore") or {}).get("current")
            if hs is None or as_ is None:
                continue
            events[e["id"]] = (e.get("startTimestamp"), e["homeTeam"]["id"], e["awayTeam"]["id"], hs, as_)
    keys = [k for k in cfg["team"] if k != "Points"]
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
            pass
        date = pd.to_datetime(ts, unit="s")
        for i, (tid, oid, pf, pa, ven) in enumerate(((hid, aid, hs, as_, "home"), (aid, hid, as_, hs, "away"))):
            row = {"comp": tourn, "tid": tid, "oid": oid, "mid": eid, "date": date, "venue": ven,
                   "f_Points": pf, "a_Points": pa}
            for k in keys:
                v = stats.get(k)
                if v and v[i] is not None and v[1 - i] is not None:
                    row["f_" + k], row["a_" + k] = v[i], v[1 - i]
            rows.append(row)
    return pd.DataFrame(rows)


def _roll(d: pd.DataFrame, col: str) -> pd.Series:
    return d.groupby("tid")[col].transform(
        lambda x: x.shift(1).rolling(WINDOW, min_periods=MIN_GAMES).mean())


def _line(values: pd.Series) -> float:
    return math.floor(values.median()) + 0.5


def _history(df: pd.DataFrame, stat: str, cfg=None) -> pd.DataFrame | None:
    """Every past matchup for one market: its pre-game projection and whether it went over."""
    cfg = cfg or SPORTS["football"]
    if stat in cfg["team"]:
        cols = ["comp", "tid", "oid", "mid", "date", "f_" + stat, "a_" + stat]
        if not set(cols) <= set(df.columns):
            return None
        d = df[cols].dropna().copy()
        d["for_avg"], d["ag_avg"] = _roll(d, "f_" + stat), _roll(d, "a_" + stat)
        opp = d[["tid", "mid", "ag_avg"]].rename(columns={"tid": "oid", "ag_avg": "opp_conc"})
        d = d.merge(opp, on=["oid", "mid"], how="left")
        d["proj"] = (d["for_avg"] + d["opp_conc"]) / 2
        actual = "f_" + stat
    else:
        base = cfg["match"][stat][0]
        if "f_" + stat not in df and {"f_" + base, "a_" + base} <= set(df.columns):
            df = df.assign(**{"f_" + stat: df["f_" + base] + df["a_" + base]})
        cols = ["comp", "tid", "oid", "mid", "date", "venue", "f_" + base, "a_" + base, "f_" + stat]
        if not set(cols) <= set(df.columns):
            return None
        d = df[cols].dropna().copy()
        d["for_avg"], d["ag_avg"] = _roll(d, "f_" + base), _roll(d, "a_" + base)
        opp = d[["tid", "mid", "for_avg", "ag_avg"]].rename(
            columns={"tid": "oid", "for_avg": "o_for", "ag_avg": "o_ag"})
        d = d.merge(opp, on=["oid", "mid"], how="left")
        d = d[d["venue"] == "home"]
        d["proj"] = (d["for_avg"] + d["o_ag"]) / 2 + (d["o_for"] + d["ag_avg"]) / 2
        actual = "f_" + stat
    d = d.dropna(subset=["proj"])
    if d.empty:
        return None
    d["line"] = d.groupby("comp")[actual].transform(_line)
    d["over"] = (d[actual] > d["line"]).astype(float)
    return d


def _test(d: pd.DataFrame) -> dict:
    """Split each league's matchups by date. The earlier half fixes the cut-offs and
    decides which bands make a card; the later half supplies the figure shown, so
    the number on a card is out of sample (fixes from the 3 Dec 2026 audit)."""
    cut = d["date"].quantile(0.5)
    out = {"dist": {}, "line": {}, "base_tr": {}, "base_te": {}, "tr": [], "te": []}
    for comp, g in d.groupby("comp"):
        tr, te = g[g["date"] < cut], g[g["date"] >= cut]
        if len(tr) < MIN_TRAIN or te.empty:
            continue
        srt = np.sort(tr["proj"].to_numpy())
        out["dist"][comp] = srt
        out["line"][comp] = float(g["line"].iloc[0])
        out["base_tr"][comp], out["base_te"][comp] = float(tr["over"].mean()), float(te["over"].mean())
        out["tr"].append(tr.assign(pct=np.searchsorted(srt, tr["proj"].to_numpy()) / len(srt)))
        out["te"].append(te.assign(pct=np.searchsorted(srt, te["proj"].to_numpy()) / len(srt)))
    for k in ("tr", "te"):
        out[k] = pd.concat(out[k]) if out[k] else pd.DataFrame(columns=["comp", "pct", "over"])
    return out


def _lift(rows: pd.DataFrame, base: dict, pct: float) -> tuple[float, int]:
    """Average gap to each game's own league rate among matchups near this one, kept
    inside the same extreme band (pooled across leagues, but league against league)."""
    hi = pct >= 0.5
    band = rows[rows["pct"] >= 1 - EXTREME] if hi else rows[rows["pct"] <= EXTREME]
    if band.empty:
        return float("nan"), 0
    w = 0.04
    while True:
        x = band[(band["pct"] >= pct - w) & (band["pct"] <= pct + w)]
        if len(x) >= NEIGHBOURS or w >= EXTREME:
            break
        w += 0.02
    if x.empty:
        return float("nan"), 0
    gap = x["over"].to_numpy() - x["comp"].map(base).to_numpy(dtype=float)
    gap = gap[~np.isnan(gap)]
    return (float(gap.mean()) if len(gap) else float("nan")), int(len(gap))


def _judge(t: dict, comp: str, pct: float):
    """None, or (shown rate, league rate, games) when the earlier half made the band
    a card and the later half agrees in direction."""
    if EXTREME < pct < 1 - EXTREME:
        return None
    l_tr, n_tr = _lift(t["tr"], t["base_tr"], pct)
    if math.isnan(l_tr) or abs(l_tr) < MIN_LIFT or n_tr < MIN_SCORED:
        return None
    l_te, n_te = _lift(t["te"], t["base_te"], pct)
    if math.isnan(l_te) or n_te < MIN_SCORED or (l_te > 0) != (l_tr > 0):
        return None
    base = t["base_te"][comp]
    return min(0.98, max(0.02, base + l_te)), base, n_te


def _avg(df: pd.DataFrame, tid, col: str) -> float:
    x = df.loc[df["tid"] == tid, col].dropna().tail(WINDOW) if col in df else pd.Series(dtype=float)
    return float(x.mean()) if len(x) >= MIN_GAMES else float("nan")


def _card(**k) -> dict:
    k["score"] = round(abs(k["hit"] - k["base"]) * abs(k["pct"] - 0.5) * 2, 4)
    for f in ("pct", "hit", "base"):
        k[f] = round(k[f], 3)
    for f in ("proj", "a", "b"):
        k[f] = round(k[f], 2)
    return k


def notes_for(meta: dict, df: pd.DataFrame, tested: dict, cfg=None) -> list[dict]:
    cfg = cfg or SPORTS["football"]
    comp, hid, aid = meta["competition"], meta["hid"], meta["aid"]
    cards = []
    for stat, label in cfg["team"].items():
        if stat not in tested or comp not in tested[stat]["dist"]:
            continue
        t = tested[stat]
        dist, line = t["dist"][comp], t["line"][comp]
        for side, (tid, oid, tn, on) in enumerate(((hid, aid, meta["home"], meta["away"]),
                                                   (aid, hid, meta["away"], meta["home"]))):
            a, b = _avg(df, tid, "f_" + stat), _avg(df, oid, "a_" + stat)
            if math.isnan(a) or math.isnan(b):
                continue
            proj = (a + b) / 2
            pct = float(np.searchsorted(dist, proj) / len(dist))
            j = _judge(t, comp, pct)
            if not j:
                continue
            hit, base, n = j
            cards.append(_card(kind="team", team=tn, opp=on, side=side, stat=stat, label=label,
                               dir="high" if pct >= 0.5 else "low", pct=pct, proj=proj, a=a, b=b,
                               line=line, hit=hit, base=base, n=n))
    for stat, (base_stat, label) in cfg["match"].items():
        if stat not in tested or comp not in tested[stat]["dist"]:
            continue
        t = tested[stat]
        dist, line = t["dist"][comp], t["line"][comp]
        hf, ha = _avg(df, hid, "f_" + base_stat), _avg(df, hid, "a_" + base_stat)
        af, aa = _avg(df, aid, "f_" + base_stat), _avg(df, aid, "a_" + base_stat)
        if any(math.isnan(v) for v in (hf, ha, af, aa)):
            continue
        hp, ap = (hf + aa) / 2, (af + ha) / 2
        pct = float(np.searchsorted(dist, hp + ap) / len(dist))
        j = _judge(t, comp, pct)
        if not j:
            continue
        hit, base, n = j
        cards.append(_card(kind="match", team=None, opp=None, side=None, stat=stat, label=label,
                           dir="high" if pct >= 0.5 else "low", pct=pct, proj=hp + ap, a=hp, b=ap,
                           line=line, hit=hit, base=base, n=n))
    cards.sort(key=lambda c: -c["score"])
    half = [c for c in cards if c["stat"].endswith(HALF)]
    full = [c for c in cards if not c["stat"].endswith(HALF)]
    return full[:MAX_CARDS] + half[:MAX_HALF_CARDS]


def main() -> int:
    import make_index
    t0, now = time.time(), time.time()
    by_sport = {k: [] for k in SPORTS}
    for path in sorted((ROOT / "reports").glob("*.html")):
        if path.name.startswith("pick-"):
            continue
        for e, m in make_index.read_entries(path):
            sport = (e.get("fixture") or {}).get("sport") or "football"
            if sport in by_sport:
                by_sport[sport].append((e, m))
    events, summary, n_games = {}, [], 0
    for sport, entries in by_sport.items():
        cfg = SPORTS[sport]
        df = _matches(entries, cfg)
        extra = _cache_rows(sport, cfg)
        if not extra.empty:
            df = pd.concat([df, extra], ignore_index=True) if not df.empty else extra
            df["date"] = pd.to_datetime(df["date"])
            df = df.drop_duplicates(["tid", "mid"]).sort_values("date").reset_index(drop=True)
        if df.empty:
            continue
        n_games += len(df)
        tested = {}
        for stat in list(cfg["team"]) + list(cfg["match"]):
            d = _history(df, stat, cfg)
            if d is None:
                continue
            t = _test(d)
            te = t["te"]
            if te.empty:
                continue
            tested[stat] = t
            gap = te["over"] - te["comp"].map(t["base_te"])
            hi, lo = gap[te["pct"] >= 1 - EXTREME], gap[te["pct"] <= EXTREME]
            summary.append((sport, stat, len(te), te["over"].mean(), hi.mean(), len(hi), lo.mean(), len(lo)))
        seen = set()
        for e, m in entries:
            if m["id"] in seen or m["competition"] not in cfg["leagues"] or m["kickoff"] < now - 3 * 3600:
                continue
            seen.add(m["id"])
            teams = e.get("teams") or []
            if len(teams) < 2:
                continue
            meta = dict(m, hid=teams[0].get("id"), aid=teams[1].get("id"))
            events[str(m["id"])] = notes_for(meta, df, tested, cfg)
    if not events:
        print("  matchup_notes.json not written: no league records in the reports")
        return 1
    OUT.write_text(json.dumps({"generated": now, "events": events}, ensure_ascii=False), encoding="utf-8")
    lines = ["# What stands out: the test behind the cards", "",
             f"Generated {time.strftime('%d %b %Y %H:%M')} by `matchup_notes.py`. {n_games:,} team league games. "
             "League cut-offs fitted on the earlier half of dates, which also decides which bands can make a card; "
             "the figure on a card comes from the later half only, each game against its own league's rate. "
             "Over = above the league's usual line (its median, rounded to the half). "
             "NBA and NFL add the history in the SofaScore cache to the reports' own 20 games a team.", "",
             "| Sport | Market | Games scored | Over, all games | Top 10% matchups v own league | n | Bottom 10% v own league | n |",
             "|---|---|---|---|---|---|---|---|"]
    fmt = lambda v: "n/a" if v != v else f"{v * 100:+.0f} pts"  # noqa: E731
    lines += [f"| {sp} | {s_} | {n} | {b:.0%} | {fmt(h)} | {nh} | {fmt(l)} | {nl} |"
              for sp, s_, n, b, h, nh, l, nl in summary]
    lines += ["", f"A card needs its matchup in the top or bottom {EXTREME:.0%} and a gap of at least "
              f"{MIN_LIFT * 100:.0f} points to all games in the same band, measured on both halves "
              f"(at least {MIN_SCORED} games in each)."]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    n_cards = sum(len(v) for v in events.values())
    print(f"  matchup_notes.json: {len(events)} game(s), {n_cards} card(s), {n_games:,} team games "
          f"in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
