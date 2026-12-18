#!/usr/bin/env python3
"""Every Paddy Power player line, our chance at it, and how it landed.

    python pplog.py snapshot    # record lines for games not yet started (publish.sh)
    python pplog.py settle      # results for anything finished (publish.sh)
    python pplog.py report      # print the scoreboard
    python pplog.py page        # write pp-results.html

Stage 1 of tuning the system: nothing about a new factor can be judged until
there is a record of what the site said, what the bookmaker offered and what
happened. This keeps that record for Paddy Power, the book Zac bets with.

What is recorded, per line (player, stat, line, over or under):
  * Paddy Power's price and our chance at first sighting, and again at the
    last sighting before kick-off. First is what the site showed; last is the
    closest to the closing price, so the move between them is closing line
    value: a price that shortened after we flagged it means the market came
    round to us, the best early sign of real value.
  * the last-5 and last-10 records behind it, and the player's injury status.
  * the result, settled from SofaScore exactly as besttrack and linelog
    settle player legs. A player who did not play voids the line, as Paddy
    Power voids the bet. Lines Paddy Power's Super Sub covers (supersub.py:
    shots, shots on target, fouls, fouled, goals, assists and cards, on the
    competitions it runs on) are priced and settled with it: a starter taken
    off counts his own total plus his replacements'. Each football row keeps
    the game page's own answer as "ss_ok" (True, False or None).

Our chance here is model.price_player on the player's last ten appearances,
the Python mirror of the page's pricePlayer, times the same opponent
adjustment the page uses. Unders are one minus the over. It is the number the
Players tab shows, not a new model.

One JSON-lines file a month in pplog/, gitignored with cache/ and linelog/.
Records are appended, updated only before kick-off, then settled; never
rewritten after.
"""
from __future__ import annotations

import argparse
import collections
import html
import json
import math
import re
import time
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DIR = ROOT / "pplog"
PAGE = ROOT / "pp-results.html"
PP = ROOT / "reports" / "paddypower.json"
# Which bookmaker this log is. b365log.py points DIR, PP and PAGE at Bet365's
# files and sets these, so the same code logs and settles Bet365 (2 Nov 2026).
BOOK = "pp"
BOOK_NAME = "Paddy Power"

# Value, for the scoreboard: what the site would have flagged.
VALUE_EDGE = 0.05
VALUE_MIN_P = 0.50
VALUE_MIN_N = 5       # games behind it; three is not a record
# Logged but never called value until the record says how far off they are.
# Football to-score came out at 23% on average across 207 lines on 20 Oct
# against Paddy Power's 17% implied, which still includes their margin.
UNCALIBRATED = {("football", "Goals"), ("football", "Card")}
BANDS = ((0, .4), (.4, .5), (.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01))

# Paddy Power market name -> the site's stat. Mirrors PP_STAT in report.py.
PP_STAT = {
    "Receiving Yds": "Receiving yards", "Alt Receiving Yds": "Receiving yards",
    "Rushing Yds": "Rushing yards", "Alt Rushing Yds": "Rushing yards",
    "Passing Yds": "Passing yards", "Alt Passing Yds": "Passing yards",
    "Total Receptions": "Receiving receptions", "Alt Receptions": "Receiving receptions",
    "Rushing + Receiving Yds": "Rushing and receiving yards",
    "Alt Rushing + Receiving Yds": "Rushing and receiving yards",
    "Passing + Rushing Yds": "Passing and rushing yards",
    "Alt Passing + Rushing Yds": "Passing and rushing yards",
    "Passing TDs": "Passing touchdowns", "Alt Passing TDs": "Passing touchdowns",
    "Any Time Touchdown Scorer": "Anytime touchdown",
    "Player To Score": "Goals", "Anytime Goalscorer": "Goals",
    # Basketball: paddypower_prices.py names them; side and line are set.
    "Points": "Points", "Rebounds": "Rebounds", "Assists": "Assists",
    "Made Threes": "Three pointers made", "Blocks": "Blocks", "Steals": "Steals",
    "Pts + Reb + Ast": "Points rebounds and assists", "Pts + Reb": "Points and rebounds",
    "Pts + Ast": "Points and assists", "Reb + Ast": "Rebounds and assists",
}
YES_MARKETS = {"Anytime touchdown", "Goals"}

# Football markets are one per line, every player a runner: "Player To Have
# 2 Or More Shots". Mirrors PP_PATTERNS in report.py.
PP_PATTERNS = [
    (re.compile(r"^Player To Have (\d+) Or More Shots$"), "Shots"),
    (re.compile(r"^Player To Commit (\d+) Or More Fouls$"), "Fouls"),
    (re.compile(r"^Player To Be Fouled (\d+) Or More Times$"), "Fouled"),
    # Added 23 Oct 2026 so they can be checked against Betfair (sharp.py).
    (re.compile(r"^Player To Have (\d+) Or More Shots On Target$"), "Shots on target"),
    (re.compile(r"^Player Shots on Target (\d+) or More$"), "Shots on target"),
    # Bet365's names through Oddschecker (bet365_prices.py), 2 Nov 2026.
    (re.compile(r"^Player To Have (\d+) Or More Assists$"), "Assists"),
    (re.compile(r"^Player To Make (\d+) Or More Tackles$"), "Tackles"),
]
PP_YES = {"Player Shown a Card": "Card", "Shown a Card": "Card", "Player Assists": "Assists"}


# ------------------------------------------------------------------ storage

def _month_file(ts: float) -> Path:
    return DIR / f"{time.strftime('%Y-%m', time.gmtime(ts))}.jsonl"


_OWN = re.compile(r"^\d{4}-\d{2}\.jsonl$")


def _files() -> list[Path]:
    # Only this log's own month files (YYYY-MM.jsonl). Other tools share the
    # folder: teamlog.py writes team-YYYY-MM.jsonl (crashed every snapshot from
    # 21 October, KeyError 'player') and pinnacle_props.py writes
    # pinnacle-YYYY-MM.jsonl (crashed everything reading this log from 02:37 on
    # 3 November, KeyError 'event_id'). Whitelisting the name stops the next one.
    return sorted(p for p in DIR.glob("*.jsonl") if _OWN.match(p.name)) if DIR.exists() else []


def _read(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]


def _write(path: Path, rows: list[dict]) -> None:
    DIR.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


def all_rows() -> list[dict]:
    return [r for f in _files() for r in _read(f)]


def _key(r: dict) -> str:
    return f"{r['event_id']}|{r['player']}|{r['stat']}|{r['line']}|{int(r['over'])}"


def _norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s or "")
    return " ".join("".join(c for c in s if c.isascii() and (c.isalpha() or c == " ")).lower().split())


# ------------------------------------------------------------------ reading a line

def read_line(l: dict):
    """(stat, line, over, label) for one Paddy Power selection, or None."""
    market = l.get("market") or ""
    for rx, st in PP_PATTERNS:
        m = rx.match(market)
        if m:
            return st, int(m.group(1)) - 0.5, True, f"{m.group(1)}+"
    if market in PP_YES:
        st = PP_YES[market]
        return st, 0.5, True, "to be booked" if st == "Card" else "1+"
    stat = PP_STAT.get(market)
    if not stat:
        return None
    if stat in YES_MARKETS:
        return stat, 0.5, True, "to score" if stat == "Goals" else "anytime TD"
    side = l.get("side")
    if side in ("OVER", "UNDER") and l.get("line") is not None:
        return stat, float(l["line"]), side == "OVER", f"{'Over' if side == 'OVER' else 'Under'} {l['line']}"
    m = re.match(r"\s*(\d+(?:\.\d+)?)\+", l.get("selection") or "")
    if m:
        n = float(m.group(1))
        return stat, n - 0.5, True, f"{m.group(1)}+"
    return None


def _adjustment(entry: dict, t: int, stat: str) -> float:
    """The page's playerAdjustment: projected team stat over its usual."""
    import model
    team_stat = {**model.FOOTBALL_STAT_TO_TEAM, **model.GRIDIRON_STAT_TO_TEAM}.get(stat)
    if not team_stat:
        return 1.0
    proj = ((entry.get("projection") or {}).get("ALL") or {}).get(team_stat)
    if not proj or len(proj) <= t or proj[t] is None:
        return 1.0
    vals = [((r.get("stats") or {}).get("ALL") or {}).get(team_stat)
            for r in (entry.get("records") or [[], []])[t]]
    vals = [v for v in vals if v is not None]
    if len(vals) < 3:
        return 1.0
    mean = sum(vals) / len(vals)
    if mean <= 0:
        return 1.0
    return min(2.5, max(0.2, proj[t] / mean))


def _score_chance(played: list[dict], adj: float, mins: int) -> float | None:
    """Football to-score, as the page's scoreCase: 60% xG and 40% goals per
    90 over expected minutes, half last ten and half every match on file,
    Poisson for at least one. A goals record alone is far too noisy: four in
    five read as 52% for a 5.50 shot."""
    def lam(games):
        g = [x for x in games if (x.get("minutes") or 0) >= mins]
        if len(g) < 3:
            return None
        m = sum(x["minutes"] for x in g)
        if m <= 0:
            return None
        goals = sum((x.get("stats") or {}).get("Goals", 0) or 0 for x in g) / m * 90
        has_xg = any("xG" in (x.get("stats") or {}) for x in g)
        xg = sum((x.get("stats") or {}).get("xG", 0) or 0 for x in g) / m * 90 if has_xg else None
        rate = 0.6 * xg + 0.4 * goals if xg is not None else goals
        ms = sorted(x["minutes"] for x in g)
        return rate * min(90, ms[len(ms) // 2]) / 90 * adj
    a, b = lam(played[-10:]), lam(played)
    if a is None or b is None:
        return None
    return 1 - math.exp(-(a + b) / 2)


def _card_chance(played: list[dict], entry: dict, t: int, mins: int) -> float | None:
    """The page's To be booked: fouls per 90 times the side's cards per foul,
    over expected minutes, times the side's projected fouls against its
    usual; half last ten, half every match. Heuristic: logged, not value."""
    recs = [r for r in (entry.get("records") or [[], []])[t]]
    F = sum(((r.get("stats") or {}).get("ALL") or {}).get("Fouls", 0) or 0 for r in recs)
    Y = sum(((r.get("stats") or {}).get("ALL") or {}).get("Yellow cards", 0) or 0 for r in recs)
    per_foul = Y / F if F >= 30 else 0.13
    adj = _adjustment(entry, t, "Fouls")

    def lam(games):
        g = [x for x in games if (x.get("minutes") or 0) >= mins]
        if len(g) < 3:
            return None
        m = sum(x["minutes"] for x in g)
        if m <= 0:
            return None
        f90 = sum((x.get("stats") or {}).get("Fouls", 0) or 0 for x in g) / m * 90
        ms = sorted(x["minutes"] for x in g)
        return f90 * min(90, ms[len(ms) // 2]) / 90 * per_foul * adj
    a, b = lam(played[-10:]), lam(played)
    if a is None or b is None:
        return None
    return 1 - math.exp(-(a + b) / 2)


def _form(apps: list[dict]):
    """His played-game means over the last 3, 10 and 20 and the spread of the
    last 10, at logging time, for ruletrack's nba_under_reversion (2 Nov 2026:
    Paddy's NBA lines weight the last 3 games about twice as heavily as the
    long history says they should)."""
    vals = [a["value"] for a in apps]
    if len(vals) < 5:
        return None
    m = lambda xs: sum(xs) / len(xs)
    last10 = vals[-10:]
    mu = m(last10)
    sd = (sum((v - mu) ** 2 for v in last10) / max(1, len(last10) - 1)) ** 0.5
    return {"m3": round(m(vals[-3:]), 2), "m10": round(mu, 2), "m20": round(m(vals[-20:]), 2),
            "sd10": round(sd, 2), "n": len(vals[-20:])}


def _game_sharp(sport: str, fid, meta: dict, t: int):
    """Pinnacle's game line from side t's point of view: {"margin": expected
    winning margin (minus the spread), "total", "p_win"} or None. NBA / NFL
    only (pinnacle_props.py, 2 Nov 2026): the market's forecast of game
    script and pace, the thing proj_margin approximates from our own form."""
    if sport not in ("basketball", "american-football"):
        return None
    try:
        import pinnacle_props
        g = pinnacle_props.game_for(sport, fid, meta.get("home", ""), meta.get("kickoff") or 0)
    except Exception:  # noqa: BLE001
        return None
    if not g:
        return None
    # Pinnacle's home side may not be ours (a neutral venue, a reversed listing).
    same = _norm(g.get("home") or "").split()[-1:] == _norm(meta.get("home") or "").split()[-1:]
    side = t if same else 1 - t
    out = {"total": g.get("total")}
    if g.get("spread") is not None:
        out["margin"] = -g["spread"] if side == 0 else g["spread"]
    if g.get("p_home") is not None:
        out["p_win"] = g["p_home"] if side == 0 else round(1 - g["p_home"], 4)
    return out


def _proj_margin(entry: dict, t: int):
    """The report's pre-game projected margin for side t (points; NFL from
    touchdowns and field goals), or None. Logged from 2 Nov 2026 so game
    script can be backtested before kick-off: the backtest found NFL rushing
    overs lost 57% for sides beaten by 8+, but only the final score was known."""
    try:
        pj = (entry.get("projection") or {}).get("ALL") or {}
        if "Points" in pj:
            a, b = pj["Points"]
        elif "Touchdowns" in pj:
            fg = pj.get("Field goals") or [0, 0]
            a, b = 7 * pj["Touchdowns"][0] + 3 * fg[0], 7 * pj["Touchdowns"][1] + 3 * fg[1]
        else:
            return None
        return round((a - b) if t == 0 else (b - a), 1)
    except (TypeError, ValueError, IndexError, KeyError):
        return None


def _injury(entry: dict, t: int, name: str):
    side = (entry.get("injuries") or {}).get("home" if t == 0 else "away") or []
    for r in side:
        if _norm(r[0]) == _norm(name):
            return r[2]
    return None


def _match_player(pp_key: str, squads: list[dict]):
    """(team index, our name) for a Paddy Power player name."""
    for t, by in enumerate(squads):
        for name in by:
            if _norm(name) == pp_key:
                return t, name
    # Surname plus first initial, only if it picks out exactly one player.
    parts = pp_key.split()
    if len(parts) >= 2:
        hits = [(t, n) for t, by in enumerate(squads) for n in by
                if _norm(n).split()[-1:] == parts[-1:] and _norm(n)[:1] == pp_key[:1]]
        if len(hits) == 1:
            return hits[0]
    return None


# ------------------------------------------------------------------ snapshot

def _fresh(entry: dict, t: int, name: str, rows: list[dict], mins: int, kickoff) -> float | None:
    """Share of his last ten appearances since his last long break, as the page works it out
    (freshness.py, report.py freshnessOf). None for a national side."""
    import freshness
    if (entry.get("fixture") or {}).get("national"):
        return None
    pb = (entry.get("playerBreaks") or [{}, {}])[t] or {}
    brk = pb[name] if name in pb else freshness.break_date([r.get("date") for r in rows], kickoff)
    gated = rows if not any((r.get("minutes") or 0) > 0 for r in rows) else \
        [r for r in rows if (r.get("minutes") or 0) >= mins]
    share = freshness.window([r.get("date") for r in gated[-10:]], brk)["share"]
    return None if share is None else round(share, 3)


def _fmodel() -> dict:
    """reports/fmodel.json (fmodel_live.py): event id -> {normalised name: player}."""
    try:
        j = json.loads((ROOT / "reports" / "fmodel.json").read_text())
    except (OSError, ValueError, NameError):
        try:
            j = json.loads((Path(__file__).parent / "reports" / "fmodel.json").read_text())
        except (OSError, ValueError):
            return {}
    out = {}
    for eid, ev in (j.get("events") or {}).items():
        out[eid] = {"confirmed": bool(ev.get("confirmed")),
                    "players": {_norm(n): pl for n, pl in (ev.get("players") or {}).items()}}
    return out


def _fmodel_p(fm: dict, fid: str, name: str, stat: str, line: float):
    """The backtested model's chance of over `line`, or None."""
    ev = fm.get(fid)
    pl = ev and ev["players"].get(_norm(name))
    k = line + 0.5
    if not pl or abs(k - round(k)) > 1e-9:
        return None
    return ((pl.get("lines") or {}).get(stat) or {}).get(str(int(round(k))))


def _usmodel() -> dict:
    """reports/usmodel.json (usmodel_live.py): the backtested NBA and NFL
    player models, as the page shows them: the model's chance blended with
    the site's own with the weights in its "blend" (report.py does the same).
    Added 23 Oct 2026: before this pplog logged only the old last-10 chance
    for NBA and NFL, so its record said nothing about these models."""
    try:
        return json.loads((ROOT / "reports" / "usmodel.json").read_text())
    except (OSError, ValueError):
        return {}


def _usmodel_p(um: dict, sport: str, fid: str, name: str, stat: str, line: float, site_over: float):
    """(blended chance of over, the model's own) at `line`, or None."""
    ev = (um.get("events") or {}).get(fid) or {}
    pl = next((v for k, v in (ev.get("players") or {}).items() if _norm(k) == _norm(name)), None)
    k = line + 0.5
    if not pl or abs(k - round(k)) > 1e-9:
        return None
    m = ((pl.get("lines") or {}).get(stat) or {}).get(str(int(round(k))))
    if m is None:
        return None
    bl = ((um.get("blend") or {}).get(sport) or {}).get(stat)
    if not bl:
        return m, m
    lg = lambda q: math.log(min(1 - 1e-4, max(1e-4, q)) / (1 - min(1 - 1e-4, max(1e-4, q))))
    sg = lambda z: 1 / (1 + math.exp(-z))
    sf = sg(bl["site_cal"][0] + bl["site_cal"][1] * lg(site_over))
    return sg(bl["blend"][0] + bl["blend"][1] * lg(m) + bl["blend"][2] * lg(sf)), m


def snapshot(args=None) -> int:
    import markets
    import model
    import playerlines
    import supersub
    ss_fit = supersub.load_fit()
    ss_rates = supersub.load_rates()
    try:
        pp = json.loads(PP.read_text())
    except (OSError, ValueError):
        print(f"pp log: no {BOOK_NAME} prices held")
        return 0
    now = time.time()
    fixtures = {str(m["id"]): (e, m) for e, m in playerlines.upcoming(48)}
    existing = {}
    for path in _files():
        for r in _read(path):
            existing[_key(r)] = (path, r)
    new_rows, touched = [], set()
    fm = _fmodel()
    trails: dict = {}
    um = _usmodel()
    for fid, ev in (pp.get("events") or {}).items():
        if fid not in fixtures:
            continue
        entry, meta = fixtures[fid]
        if meta["kickoff"] <= now:
            continue
        sport = (entry.get("fixture") or {}).get("sport") or "football"
        fill = markets.ZERO_FILL_BY_SPORT.get(sport) or frozenset()
        mins = model.min_minutes_for(sport)
        squads = []
        for t in (0, 1):
            by = collections.defaultdict(list)
            for r in (entry.get("players") or [[], []])[t]:
                by[r["player"]].append(r)
            for name in by:
                by[name].sort(key=lambda r: r.get("date") or "")
            squads.append(by)
        for l in ev.get("lines", []):
            read = read_line(l)
            if not read:
                continue
            stat, line, over, label = read
            who = _match_player(l.get("key") or _norm(l.get("player", "")), squads)
            if not who:
                continue
            t, name = who
            apps = model.appearances(squads[t][name], "Fouls" if stat == "Card" else stat, fill, mins)
            recent = apps[-10:]
            if len(recent) < 3:
                continue
            adj = _adjustment(entry, t, stat)
            fresh = _fresh(entry, t, name, squads[t][name], mins, meta["kickoff"])
            if sport == "football" and stat == "Goals":
                p_over = _score_chance(squads[t][name], adj, mins)
                if p_over is None:
                    continue
            elif stat == "Card":
                p_over = _card_chance(squads[t][name], entry, t, mins)
                if p_over is None:
                    continue
            else:
                p_over = model.price_player(recent, line, True, adj, None, sport)["p"]
            site_over = p_over
            m_over = _fmodel_p(fm, fid, name, stat, line) if sport == "football" else None
            if m_over is not None:
                p_over = m_over
            us = _usmodel_p(um, sport, fid, name, stat, line, site_over) \
                if sport in ("basketball", "american-football") else None
            if us is not None:
                p_over = us[0]
            # Paddy Power's Super Sub: the bet moves to his replacement if
            # he is taken off, so every line it covers is worth more there
            # than his own chance (2 Nov 2026: all its markets, not just
            # to-score). supersub.py has the measured figures. Overs only:
            # it never applies to an under.
            ss_extra = 0.0
            ss_ok = ev.get("superSub") if sport == "football" else None
            if over and supersub.eligible(sport, stat, line, True, ss_ok, meta.get("competition"), BOOK):
                p_over, ss_extra = supersub.extra_for(p_over, stat, int(round(line + 0.5)),
                                                      squads[t][name], ss_rates, ss_fit)
            p = p_over if over else 1 - p_over
            vals = [a["value"] for a in recent]
            hit = (lambda v: v > line) if over else (lambda v: v <= line)
            k10 = sum(1 for v in vals if hit(v))
            k5 = sum(1 for v in vals[-5:] if hit(v))
            if stat == "Card":
                # No card record in the box scores (cards_backfill.py will
                # bring one); the fouls behind the estimate are not it.
                k10 = k5 = None
            row = {
                "event_id": int(fid), "pp_event": ev.get("ppEvent"),
                "fixture": f"{meta['home']} v {meta['away']}", "competition": meta.get("competition"),
                "kickoff": meta["kickoff"], "sport": sport,
                "team": (entry.get("teams") or [{}, {}])[t].get("name"), "player": name,
                "pp_player": l.get("player"), "stat": stat, "line": line, "over": over,
                "label": label, "market": l.get("market"),
            }
            key = _key(row)
            snap = {"t": round(now), "price": l["price"], "chance": round(p, 4),
                    "edge": round(p * l["price"] - 1, 4)}
            # When Bet365's price was read (17 Dec 2026). "t" is when the line was logged, and a
            # game more than a day away is refetched only every 12 hours, so a price can be up to
            # 12 hours older than "t" says. Kept beside it so a rule can be scored on fresh prices.
            if BOOK == "b365" and ev.get("fetchedAt"):
                snap["fetched"] = round(ev["fetchedAt"])
            # Pinnacle's margin-free chance for the same side (pinnacle_props.py,
            # 2 Nov 2026), the sharp benchmark ruletrack's props_beat_pinnacle uses.
            if sport in ("basketball", "american-football"):
                try:
                    import pinnacle_props
                    sh = pinnacle_props.sharp_for(sport, name, stat, line, over, meta["kickoff"], fid)
                    if sh:
                        snap["sharp"] = sh
                except Exception:  # noqa: BLE001 - never cost the log
                    pass
            # Today's role from the line-up's formation and his slot in it, his
            # usual one over his last ten starts, and his record on this line in
            # starts at today's role (role.py, 8 Nov 2026). Logged only: on the
            # Oct to Nov lines the model already priced role changes about
            # right, so nothing acts on it until the results say it should.
            if sport == "football":
                try:
                    import role
                    rl = role.line_role(fid, squads[t][name], "Fouls" if stat == "Card" else stat,
                                        line, over, fill, mins)
                    if rl:
                        if stat == "Card":
                            rl["k"] = rl["n"] = None
                        snap["role"] = rl
                except Exception:  # noqa: BLE001 - never cost the log
                    pass
            if m_over is not None:
                # The model's chance is the one logged; the old one is kept
                # beside it so the two can be compared on results.
                snap["source"] = "fmodel"
                snap["site_chance"] = round(site_over if over else 1 - site_over, 4)
                snap["confirmed_xi"] = fm[fid]["confirmed"]
            # learn.py (26 Oct): the corrected chance as it stood at this
            # snapshot, so the learned_value rule is scored on what it said
            # then, never on a later, better-informed fit.
            if (us is not None or m_over is not None) and sport in ("basketball", "american-football", "football"):
                try:
                    import learn
                    pm_side = (us[1] if us is not None else m_over)
                    pm_side = pm_side if over else 1 - pm_side
                    lc, lsrc = learn.adjust(sport, stat, over, pm_side, l["price"])
                    if lsrc != "model":
                        snap["learned_chance"] = round(lc, 4)
                        snap["learned_src"] = lsrc
                except Exception:  # noqa: BLE001
                    pass
            if us is not None:
                snap["source"] = "usmodel"
                snap["site_chance"] = round(site_over if over else 1 - site_over, 4)
                snap["model_chance"] = round(us[1] if over else 1 - us[1], 4)
            if ss_extra:
                snap["supersub"] = round(ss_extra, 4)
            # The paper trail (trail_live.py, 2 Nov 2026): the direct
            # opponent's habit as a multiplier on his count. Logged beside
            # the chance, not in it, so the record can say whether it helps.
            tm = _trail_mult(trails, entry, fid, t, name, stat) if sport == "football" and over else None
            if tm is not None:
                snap["trail_mult"] = round(tm, 4)
                try:
                    import trail_live
                    snap["trail_chance"] = round(trail_live.adjust(p, stat, int(round(line + 0.5)), tm), 4)
                except Exception:  # noqa: BLE001
                    pass
            # "Over 2.5" and "3+" are one bet: keep the better price.
            if key in touched:
                prev = next((x for x in new_rows if _key(x) == key), None) \
                    or (existing[key][1] if key in existing else None)
                cur = (prev or {}).get("last") or {}
                if prev is not None and l["price"] > cur.get("price", 0):
                    prev["last"] = snap
                    if prev in new_rows:
                        prev["first"] = snap
                continue
            touched.add(key)
            if key in existing:
                path, old = existing[key]
                if old.get("result") is None and old["kickoff"] > now:
                    old["last"] = snap
            else:
                row.update({"logged_at": round(now), "first": snap, "last": snap,
                            "k5": k5, "n5": min(5, len(vals)), "k10": k10, "n10": len(vals),
                            "fresh": fresh,
                            "adj": round(adj, 3), "injury": _injury(entry, t, name),
                            "proj_margin": _proj_margin(entry, t),
                            "game_sharp": _game_sharp(sport, fid, meta, t),
                            "form": _form(apps) if sport == "basketball" else None,
                            "ss_ok": ss_ok,
                            **({"book": BOOK} if BOOK != "pp" else {}),
                            **({"untested": True} if _untested(sport, stat, line) else {}),
                            "result": None, "value": None})
                new_rows.append(row)
    # Rewrite the files that had rows updated, then append the new ones.
    changed = collections.defaultdict(list)
    for key, (path, r) in existing.items():
        changed[path].append(r)
    for path in {p for k, (p, r) in existing.items() if k in touched}:
        _write(path, _read_merge(path, changed[path]))
    if new_rows:
        by_file = collections.defaultdict(list)
        for r in new_rows:
            by_file[_month_file(r["kickoff"])].append(r)
        for path, rows in by_file.items():
            _write(path, (_read(path) if path.exists() else []) + rows)
    print(f"pp log: {len(new_rows)} new line(s), {len(touched) - len(new_rows)} re-priced")
    return len(new_rows)


def _read_merge(path: Path, updated: list[dict]) -> list[dict]:
    by = {_key(r): r for r in updated}
    return [by.get(_key(r), r) for r in _read(path)]


# ------------------------------------------------------------------ settle

def settle(args=None) -> int:
    import besttrack
    import sofascore_api as api
    import supersub
    now = time.time()
    done = 0
    status_of = {}
    incidents = {}

    def incidents_for(eid):
        if eid not in incidents:
            data = api.get_json(f"event/{eid}/incidents", max_age_hours=6, verbose=False)
            incidents[eid] = (data or {}).get("incidents")
        return incidents[eid]

    def lineups_for(eid):
        # besttrack._player_value has just refreshed this copy after the
        # match, so the cached one is the final one.
        return api.get_json(f"event/{eid}/lineups", max_age_hours=None, verbose=False)
    for path in _files():
        rows = _read(path)
        changed = False
        for r in rows:
            if r["result"] is not None or r["kickoff"] > now - 3 * 3600:
                continue
            eid = r["event_id"]
            if eid not in status_of:
                ev = api.get_json(f"event/{eid}", max_age_hours=1, verbose=False) or {}
                status_of[eid] = ((ev.get("event", ev).get("status") or {}).get("type"))
            st = status_of[eid]
            if st in ("canceled", "postponed"):
                r["result"] = "void"
                changed = True
                continue
            if st != "finished":
                continue
            v = _card_value(r) if r["stat"] == "Card" else besttrack._player_value(r, r["sport"])
            if v is None:
                continue
            if v == "dnp":
                r["result"] = "void"
            else:
                r["value"] = v
                won = v > r["line"] if r["over"] else v < r["line"]
                r["result"] = "win" if won else "lose"
                supersub.settle_row(r, incidents_for, lineups_for)
            done += 1
            changed = True
        if changed:
            _write(path, rows)
    print(f"pp log: settled {done} line(s)")
    return done


def backfill_started(args=None) -> int:
    """Add started / minutes to settled player rows from line-ups already in
    cache/ (no requests). For rows settled before 31 Oct 2026, when settle()
    began recording them. Paddy prices football props as if every squad
    player starts, so without this a backtest mixes in bench players, whose
    bets stand after one minute and almost always lose."""
    done = 0
    cache_dir = ROOT / "cache"
    seen: dict = {}
    for path in _files():
        rows = _read(path)
        changed = False
        for r in rows:
            if r.get("result") not in ("win", "lose") or "started" in r:
                continue
            eid = r["event_id"]
            if eid not in seen:
                try:
                    seen[eid] = json.loads((cache_dir / f"event_{eid}_lineups.json").read_text())
                except (OSError, ValueError):
                    seen[eid] = None
            data = seen[eid]
            if not data:
                continue
            for side in ("home", "away"):
                for p in (data.get(side) or {}).get("players", []) or []:
                    if (p.get("player") or {}).get("name") == r["player"]:
                        st = p.get("statistics") or {}
                        r["started"] = not p.get("substitute", False)
                        if r.get("sport") == "basketball":
                            r["minutes"] = round((st.get("secondsPlayed") or 0) / 60, 1)
                        else:
                            r["minutes"] = st.get("minutesPlayed") or 0
                        changed = True
                        done += 1
        if changed:
            _write(path, rows)
    print(f"pp log: started/minutes added to {done} row(s)")
    return done


def _card_value(r: dict):
    """1 if booked, 0 if played and not, 'dnp' if he did not play.
    Cards are not in the box score, so the match's incidents decide it."""
    import besttrack
    import sofascore_api as api
    played = besttrack._player_value(dict(r, stat="Minutes"), r["sport"])
    if played == "dnp" or played is None:
        return played
    data = api.get_json(f"event/{r['event_id']}/incidents", max_age_hours=6, verbose=False)
    if not data:
        return None
    for inc in data.get("incidents") or []:
        if inc.get("incidentType") == "card" and _norm((inc.get("player") or {}).get("name", "")) == _norm(r["player"]):
            return 1.0
    return 0.0


# ------------------------------------------------------------------ scoring

def _trail_mult(cache: dict, entry: dict, fid, t: int, name: str, stat: str):
    """His matchup multiplier for this stat, or None. One pairing per game."""
    try:
        import trail_live
        if stat not in trail_live.STAT_FIT:
            return None
        if fid not in cache:
            cache[fid] = trail_live.matchups(entry)
        side = ((entry.get("teams") or [{}, {}])[t] or {}).get("side") or ("home", "away")[t]
        for m in (cache[fid] or {}).get(side) or []:
            if _norm(m["player"]) == _norm(name):
                return m["effects"][stat]["mult"]
    except Exception:  # noqa: BLE001  never cost the snapshot
        return None
    return None


def _untested(sport: str, stat: str, line) -> bool:
    """A football line no Paddy Power record has ever tested: a stat Paddy
    Power does not offer (tackles) or a line above its top one (Bet365 goes to
    11+ shots, 8+ fouls). Logged and settled, never called value, until its own
    record says otherwise. 2 Nov 2026: above the model's lines the site's
    fallback made Kane 41% for 7+ shots off 1 in his last 10, Osimhen 43% for
    9+ at 17.0."""
    if BOOK == "pp" or sport != "football":
        return False
    import supersub
    top = supersub.MAX_LINE.get(stat)
    return top is None or line is None or float(line) + 0.5 > top


def is_value(r: dict, snap: str = "first") -> bool:
    import freshness
    s = r.get(snap) or {}
    return (not r.get("untested")
            and s.get("chance", 0) >= VALUE_MIN_P and s.get("edge", -1) >= VALUE_EDGE
            and (r.get("n10") or 0) >= VALUE_MIN_N
            # A record mostly from before his last long break is never value
            # (PLAYER-STALE.md); rows logged before 24 Oct 2026 carry no share.
            and not freshness.is_stale(r.get("fresh"))
            and ((r.get("sport"), r.get("stat")) not in UNCALIBRATED
                 or (s.get("source") == "fmodel" and r.get("stat") != "Card")))


def _profit(r: dict, snap: str = "first") -> float:
    return (r[snap]["price"] - 1) if r["result"] == "win" else -1.0


def _clv(r: dict):
    """How far the price moved our way between first and last sighting.
    Positive: Paddy Power shortened it, the market came round to us."""
    a, b = r["first"]["price"], r["last"]["price"]
    return a / b - 1 if b else None


def cap_value(rows: list[dict], snap: str = "first") -> list[dict]:
    """Value bets with no more than value_cap.MAX_PER_PLAYER per player per
    game, his biggest edges kept: eight lines on one player are one bet."""
    import value_cap
    rows = sorted(rows, key=lambda r: -(r.get(snap) or {}).get("edge", 0))
    return value_cap.cap_per_player(rows, key=lambda r: (r.get("event_id"), r.get("player")))


def summary() -> dict:
    rows = all_rows()
    done = [r for r in rows if r["result"] in ("win", "lose")]
    val = cap_value([r for r in done if is_value(r)])
    strong = [r for r in done if r["first"]["chance"] >= 0.7]

    def block(sel):
        n = len(sel)
        won = sum(1 for r in sel if r["result"] == "win")
        prof = sum(_profit(r) for r in sel)
        said = sum(r["first"]["chance"] for r in sel) / n if n else 0
        return {"n": n, "won": won, "hit": won / n if n else 0, "said": said,
                "profit": prof, "roi": prof / n if n else 0}

    def group(sel, keyf):
        g = collections.defaultdict(list)
        for r in sel:
            g[keyf(r)].append(r)
        return {k: block(v) for k, v in sorted(g.items(), key=lambda x: -len(x[1]))}

    def band(r):
        for lo, hi in BANDS:
            if lo <= r["first"]["chance"] < hi:
                return f"{int(lo*100)}-{min(int(hi*100), 100)}%"

    open_val = cap_value([r for r in rows if r["result"] is None and is_value(r, "last")], "last")
    moved = [c for r in rows if is_value(r) and r["first"]["t"] != r["last"]["t"]
             for c in [_clv(r)] if c is not None]
    return {
        "logged": len(rows), "settled": len(done),
        "open": sum(1 for r in rows if r["result"] is None),
        "void": sum(1 for r in rows if r["result"] == "void"),
        "all": block(done), "value": block(val), "strong": block(strong),
        "value_by_market": group(val, lambda r: f"{r['sport']} · {r['stat']} {'over' if r['over'] else 'under'}"),
        "all_by_market": group(done, lambda r: f"{r['sport']} · {r['stat']}"),
        "by_band": group(done, band),
        "clv": {"n": len(moved), "avg": sum(moved) / len(moved) if moved else 0,
                "beat": sum(1 for c in moved if c > 0), "lost": sum(1 for c in moved if c < 0)},
        "recent_value": sorted(val, key=lambda r: -r["kickoff"])[:40],
        "open_value": sorted(open_val, key=lambda r: (r["kickoff"], -r["last"]["edge"]))[:40],
    }


def report(args=None) -> None:
    s = summary()
    print(f"{s['logged']} {BOOK_NAME} lines logged, {s['settled']} settled, "
          f"{s['open']} open, {s['void']} void\n")
    for name, b in (("Every line", s["all"]), ("Value bets (edge 5%+, ours 50%+)", s["value"]),
                    ("Strong lines (ours 70%+)", s["strong"])):
        print(f"{name:36} {b['n']:>5} bets  hit {b['hit']:.0%} (said {b['said']:.0%})  "
              f"profit {b['profit']:+.1f}u  ROI {b['roi']:+.1%}")
    c = s["clv"]
    print(f"\nPrice moves on value bets: {c['beat']} shortened, {c['lost']} drifted, "
          f"average {c['avg']:+.1%}")
    print("\nValue bets by market")
    for k, b in s["value_by_market"].items():
        print(f"   {k:44} n={b['n']:<4} hit {b['hit']:.0%} said {b['said']:.0%}  ROI {b['roi']:+.1%}")
    print("\nCalibration (every line)")
    for k, b in s["by_band"].items():
        print(f"   said {k:8} n={b['n']:<5} landed {b['hit']:.0%}")


# ------------------------------------------------------------------ page

def _pct(x, sign=False):
    return f"{x:+.0%}" if sign else f"{x:.0%}"


def _cls(x):
    return "pos" if x > 0.0001 else "neg" if x < -0.0001 else ""


def _u(x):
    """Units: '-31,544u', '+4.2u'. A decimal on a five-figure total is noise."""
    return f"{x:+,.0f}u" if abs(x) >= 100 else f"{x:+.1f}u"


def page(args=None) -> Path:
    s = summary()
    e = html.escape

    def card(title, b, note):
        return f"""<div class="card"><h3>{e(title)}</h3>
          <div class="big {_cls(b['profit'])}">{_u(b['profit'])}</div>
          <div class="sub">{b['n']:,} bets &middot; {b['won']:,} won &middot; hit {_pct(b['hit'])}
            (said {_pct(b['said'])}) &middot; ROI <b class="{_cls(b['roi'])}">{_pct(b['roi'], True)}</b></div>
          <p>{note}</p></div>"""

    def table(rows, cols):
        head = "".join(f"<th>{c}</th>" for c in cols)
        return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(rows)}</tbody></table>"

    def bet_row(r, snap):
        s_ = r[snap]
        res = r["result"] or "open"
        val = "" if r.get("value") is None else f"{r['value']:g}"
        when = time.strftime("%a %d %b %H:%M", time.localtime(r["kickoff"]))
        inj = f' <span class="tag">{e(r["injury"])}</span>' if r.get("injury") else ""
        rec = ("&ndash;" if r.get("k5") is None
               else f"{r['k5']}/{r['n5']} &middot; {r['k10']}/{r['n10']}")
        return (f"<tr><td>{when}</td><td><b>{e(r['player'])}</b>{inj}<br><small>{e(r['fixture'])}</small></td>"
                f"<td>{e(r['stat'])} {e(r['label'])}</td><td>{rec}</td>"
                f"<td>{_pct(s_['chance'])}</td><td>{s_['price']:.2f}</td>"
                f"<td class='{_cls(s_['edge'])}'>{_pct(s_['edge'], True)}</td>"
                f"<td class='res {res}'>{res}{(' (' + val + ')') if val else ''}</td></tr>")

    mk = [f"<tr><td>{e(k)}</td><td>{b['n']}</td><td>{_pct(b['hit'])}</td><td>{_pct(b['said'])}</td>"
          f"<td class='{_cls(b['profit'])}'>{_u(b['profit'])}</td><td class='{_cls(b['roi'])}'>{_pct(b['roi'], True)}</td></tr>"
          for k, b in s["value_by_market"].items()]
    now = time.time()
    open_value = [r for r in s["open_value"] if (r.get("kickoff") or 0) > now]
    bands = [f"<tr><td>{e(k)}</td><td>{b['n']}</td><td>{_pct(b['hit'])}</td></tr>" for k, b in s["by_band"].items()]
    c = s["clv"]
    body = f"""
<h1>Paddy Power log</h1>
<p class="lede">Every Paddy Power player line the site has seen, what we gave it, and how it landed.
{s['settled']:,} settled &middot; updated {time.strftime('%a %d %b %H:%M')}.</p>
<details class="lede"><summary>How this is counted</summary>
Value bets are lines where our chance was 50%+ and beat Paddy Power's price by 5%+, at the price first seen, 1 unit each,
and only each player's biggest gap in a game (lines on one player land together).
{s['logged']:,} logged &middot; {s['open']:,} open &middot; {s['void']:,} void (did not play).</details>
<div class="cards">
{card('Value bets', s['value'], 'The number that matters: would backing what the site flagged have made money?')}
{card('Strong lines (ours 70%+)', s['strong'], 'Hit rate on the lines the site rates most likely, value or not.')}
{card('Every line', s['all'], 'Backing everything Paddy Power offers at their price. Should lose about their margin.')}
</div>
<h2>Open value bets</h2>
{table([bet_row(r, 'last') for r in open_value], ['Kick-off', 'Player', 'Line', 'Last 5 · 10', 'Our chance', 'Paddy Power', 'Gap', ''])
  if open_value else '<p class="muted">None right now.</p>'}
<h2>Value bets by market</h2>
{table(mk, ['Market', 'Bets', 'Hit', 'Said', 'Profit', 'ROI']) if mk else '<p class="muted">Nothing settled yet.</p>'}
<h2>Is the model honest? Every line</h2>
{table(bands, ['Ours said', 'Lines', 'Actually hit']) if bands else '<p class="muted">Nothing settled yet.</p>'}
<h2>Recent value bets</h2>
{table([bet_row(r, 'first') for r in s['recent_value']], ['Kick-off', 'Player', 'Line', 'Last 5 · 10', 'Our chance', 'Paddy Power', 'Gap', 'Result'])
  if s['recent_value'] else '<p class="muted">Nothing settled yet.</p>'}
"""
    import sitenav
    PAGE.write_text(sitenav.wrap(f"""<!doctype html><html lang="en-GB"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Paddy Power log · Hit Rates</title>
<style>
:root {{ --bg:#f9f9f7; --card:#fff; --tx:#0b0b0b; --mu:#6b6a66; --bd:rgba(0,0,0,.1); --pos:#0a8f3c; --neg:#c43a3a; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#0d0d0d; --card:#1a1a19; --tx:#fff; --mu:#a5a49d; --bd:rgba(255,255,255,.1); --pos:#3ccf73; --neg:#ff6b6b; }} }}
body {{ margin:0; background:var(--bg); color:var(--tx); font:15px/1.45 -apple-system,system-ui,sans-serif; }}
main {{ max-width:1100px; margin:0 auto; padding:24px 16px 60px; }}
a {{ color:inherit; }} h1 {{ font-size:28px; margin:8px 0; }} h2 {{ font-size:18px; margin:28px 0 10px; }}
.lede, .muted, small {{ color:var(--mu); }}
.cards {{ display:grid; gap:12px; grid-template-columns:repeat(auto-fit,minmax(230px,1fr)); }}
.card {{ background:var(--card); border:1px solid var(--bd); border-radius:12px; padding:14px; }}
.card h3 {{ margin:0 0 6px; font-size:13px; text-transform:uppercase; letter-spacing:.06em; color:var(--mu); }}
.card p {{ font-size:13px; color:var(--mu); margin:8px 0 0; }}
.big {{ font-size:30px; font-weight:750; }} .sub {{ font-size:13px; }}
.pos {{ color:var(--pos); }} .neg {{ color:var(--neg); }}
table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--bd); border-radius:12px; overflow:hidden; font-size:13.5px; }}
th {{ text-align:left; font-size:11px; text-transform:uppercase; letter-spacing:.06em; color:var(--mu); padding:9px 10px; border-bottom:1px solid var(--bd); }}
td {{ padding:8px 10px; border-bottom:1px solid var(--bd); vertical-align:top; }}
.res.win {{ color:var(--pos); font-weight:700; }} .res.lose {{ color:var(--neg); font-weight:700; }} .res.open {{ color:var(--mu); }}
.tag {{ font-size:11px; border:1px solid var(--neg); color:var(--neg); border-radius:999px; padding:0 6px; }}
@media (max-width:700px) {{ table {{ display:block; overflow-x:auto; }} }}
</style></head><body><main>{body}</main></body></html>""", "pp"),
                    encoding="utf-8")
    return PAGE


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["snapshot", "settle", "report", "page", "backfill-started"])
    args = ap.parse_args()
    {"snapshot": snapshot, "settle": settle, "report": report, "backfill-started": backfill_started,
     "page": lambda a=None: print("wrote", page())}[args.cmd]()


if __name__ == "__main__":
    main()
