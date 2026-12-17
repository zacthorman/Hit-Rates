"""Full match reports, one page per upcoming football fixture (16 Dec 2026).

Writes reports/preview/<event id>.html for every football game in
reports/gamestate.json, from what the build already holds: the confirmed or
predicted line-ups, the game state summary, the tested matchup cards
(matchup_notes.py), the corner trail (corner_trail.py), Paddy Power team lines
against Pinnacle's fair price (pplog/team-*.jsonl), the matchup backs and the
form and finishing-luck backtest in FORM_FATIGUE.md.

Every claim on a page is one of three kinds, and the page says which:
  tested     found on the earlier half of dates and held on the later half
  priced     a bookmaker price against Pinnacle's margin-free probability
  untested   shown for context only, never used for the verdict on its own

Cup and European ties have no league of their own, so the matchup cards and the
corner trail fall back to the home side's league for them. That is computed
here only, so the frozen corner trial and the dashboard cards are unchanged.

Run by publish.sh after gamestate_live.py. Prunes pages for games that kicked
off more than two days ago.
"""
from __future__ import annotations

import collections
import html
import json
import math
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).parent
REP = ROOT / "reports"
OUT = REP / "preview"
LON = ZoneInfo("Europe/London")

# FORM_FATIGUE.md (form_fatigue.py, 16 Dec 2026): 2,608 matches, effect on the
# next game against the team's own 10-game average, earlier half / later half.
LUCK_EDGE = 0.5          # last-5 goals minus last-5 xG, per game
LUCK_UNLUCKY = (0.36, 0.37)   # goals more than the 10-game goal average
LUCK_LUCKY = (-0.48, -0.38)   # goals fewer
VALUE_MIN = 0.02         # a price must beat Pinnacle's fair line by 2% to count
LEAN_GAP = 0.08          # trail or tested card at least 8 points clear of the price
ROTATION = 3             # regular starters missing before the page warns

e_ = html.escape
MAP_TEAM = {"Corner kicks": "Corner kicks", "Yellow cards": "Yellow cards", "Goals": "Goals",
            "Shots on target": "Shots on target", "Total shots": "Total shots", "Fouls": "Fouls"}
MAP_MATCH = {"Match corners": "Corner kicks", "Match cards": "Yellow cards", "Match goals": "Goals"}
WORD = {"Corner kicks": "corners", "Yellow cards": "cards", "Goals": "goals",
        "Shots on target": "shots on target", "Total shots": "shots", "Fouls": "fouls"}


def _load(name):
    try:
        return json.loads((REP / name).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _short(n: str) -> str:
    for s in (" FC", " AFC", " CF"):
        if n.endswith(s):
            return n[: -len(s)]
    return n


def _pct(p) -> str:
    return f"{round(p * 100)}%"


def _nb_over(mu: float, alpha: float, line: float) -> float:
    r = 1 / max(alpha, 1e-4)
    p = r / (r + mu)
    s = 0.0
    for k in range(int(line) + 1):
        s += math.exp(math.lgamma(k + r) - math.lgamma(r) - math.lgamma(k + 1) + r * math.log(p) + k * math.log(1 - p))
    return 1 - s


def _team_lines() -> dict:
    """Latest Paddy Power team line per (event, scope, stat, line, over), with Pinnacle's fair p."""
    out = {}
    files = sorted((ROOT / "pplog").glob("team-*.jsonl"))[-2:]
    for f in files:
        for ln in f.open(encoding="utf-8"):
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            out[(r["event_id"], r["scope"], r["stat"], r["line"], r["over"])] = r
    by_ev = collections.defaultdict(list)
    for (eid, *_), r in out.items():
        by_ev[eid].append(r)
    return by_ev


def _price(r):
    return ((r.get("last") or r.get("first") or {}).get("price"))


def _sharp(r):
    s = r.get("sharp_last") or r.get("sharp_first") or {}
    return s.get("p")


def _say_line(r, names) -> str:
    who = "Match" if r["scope"] == "match" else _short(names[0 if r["scope"] == "home" else 1])
    return f"{who} {'over' if r['over'] else 'under'} {r['line']} {WORD.get(r['stat'], r['stat'].lower())}"


# ------------------------------------------------------------- cup fallbacks
class Fallback:
    """Matchup cards and corner trail for games outside a league, fitted lazily."""

    def __init__(self, all_entries):
        self.all = all_entries
        self.mn = self.ct = None

    def league(self, entry):
        import matchup_notes as MN
        c = collections.Counter()
        for i, recs in enumerate((entry.get("records") or [])[:2]):
            for r in recs or []:
                if r.get("competition") in MN.LEAGUES:
                    c[(i == 0, r["competition"])] += 1
        home = [k for k in c if k[0]]
        if home:
            return max(home, key=lambda k: c[k])[1]
        return max(c, key=lambda k: c[k])[1] if c else None

    def notes(self, entry, meta):
        import matchup_notes as MN
        if self.mn is None:
            cfg = MN.SPORTS["football"]
            df = MN._matches(self.all, cfg)
            tested = {}
            for stat in list(cfg["team"]) + list(cfg["match"]):
                d = MN._history(df, stat, cfg)
                if d is None:
                    continue
                t = MN._test(d)
                if not t["te"].empty:
                    tested[stat] = t
            self.mn = (df, tested, cfg)
        df, tested, cfg = self.mn
        lg = self.league(entry)
        if not lg:
            return None, None
        teams = entry["teams"]
        m = dict(meta, competition=lg, hid=teams[0]["id"], aid=teams[1]["id"])
        try:
            return MN.notes_for(m, df, tested, cfg), lg
        except Exception:  # noqa: BLE001
            return None, lg

    def trail(self, entry):
        import numpy as np
        import pandas as pd
        import corner_trail as CT
        if self.ct is None:
            df = CT._features(CT._rows(self.all))
            comps = sorted(df["comp"].unique())
            b0, _ = CT._fit(df, CT.BASE, comps)
            b1, a1 = CT._fit(df, CT.BASE + CT.TRAIL, comps)
            self.ct = (df, comps, b0, b1, a1)
        df, comps, b0, b1, a1 = self.ct
        lg = self.league(entry)
        if lg not in comps:
            return None
        L = [CT._latest(df, t.get("id")) for t in entry["teams"][:2]]
        if not all(L):
            return None
        sides = []
        for i in (0, 1):
            me, op = L[i], L[1 - i]
            row = pd.DataFrame([{"comp": lg, "home": 1.0 if i == 0 else 0.0, "own_corners": me["corners"],
                                 "opp_conceded": op["conceded"], "own_box": me["box"], "own_dribbles": me["dribbles"],
                                 "opp_box_allowed": op["box_allowed"], "opp_clearances": op["clearances"]}])
            sides.append({"team": entry["teams"][i]["name"],
                          "mu_avg": round(float(np.exp(CT._design(row, CT.BASE, comps) @ b0)[0]), 2),
                          "mu_trail": round(float(np.exp(CT._design(row, CT.BASE + CT.TRAIL, comps) @ b1)[0]), 2),
                          "box": round(me["box"], 1), "opp_clear": round(op["clearances"], 1)})
        return sides, a1


# ------------------------------------------------------------------ sections
def _form(recs):
    out = []
    for r in recs[-6:]:
        gf, ga = r.get("goals_for"), r.get("goals_against")
        if gf is None or ga is None:
            continue
        res = "W" if gf > ga else "D" if gf == ga else "L"
        out.append((res, f"{r.get('opponent')} ({(r.get('venue') or '?')[0]}) {gf}-{ga}, {r.get('competition')}"))
    return out


def _luck(recs):
    last = [r for r in recs[-5:] if isinstance(((r.get("stats") or {}).get("ALL") or {}).get("Expected goals"), (int, float))]
    if len(last) < 5:
        return None
    g = sum(r["goals_for"] for r in last) / 5
    xg = sum(r["stats"]["ALL"]["Expected goals"] for r in last) / 5
    return g, xg


def _schedule(recs, kick):
    days = []
    for r in recs:
        try:
            d = datetime.fromisoformat(r["date"]).replace(tzinfo=ZoneInfo("UTC")).timestamp()
        except (KeyError, ValueError):
            continue
        days.append(d)
    if not days:
        return None, 0
    rest = (kick - max(days)) / 86400
    n10 = sum(1 for d in days if kick - 10 * 86400 <= d < kick)
    return rest, n10


def _regulars_missing(entry, recs):
    import context
    out = []
    for t, side in ((0, "home"), (1, "away")):
        try:
            ab = context.absences(entry, t, side, recs[t])
        except Exception:  # noqa: BLE001
            ab = []
        out.append([a for a in ab if a.get("of") and a["starts"] >= 6])
    return out


def build(entry, meta, gs, mk, notes, trail, lines, fb) -> str:
    import context
    f = entry["fixture"]
    teams = entry["teams"][:2]
    names = [t["name"] for t in teams]
    H, A = _short(names[0]), _short(names[1])
    kick = f.get("kickoff") or meta.get("kickoff")
    recs = [context.records(entry, t, kick) for t in (0, 1)]
    when = datetime.fromtimestamp(kick, LON).strftime("%A %-d %B %Y, %H:%M") if kick else ""
    ref = (entry.get("referee") or {})
    col = ((entry.get("colours") or {}).get("light") or ["#1d4ed8", "#111827"])
    summ = (gs or {}).get("summary") or {}
    league_note = ""
    cross = meta.get("competition") not in __import__("matchup_notes").LEAGUES

    # ---- tested cards
    if notes is None and cross and fb:
        notes, lg = fb.notes(entry, meta)
        if notes is not None:
            league_note = f" This is a cup or European tie, so the matchups are ranked against {e_(lg)}."
    notes = notes or []
    tr_alpha = (trail or {}).get("alpha") or 0.1
    tr_sides = ((trail or {}).get("events") or {}).get(str(meta["id"]))
    tr_test = (trail or {}).get("test") or {}
    tr_hand = False
    if not tr_sides and cross and fb:
        got = fb.trail(entry)
        if got:
            tr_sides, tr_alpha = got
            tr_hand = True

    L = lines.get(meta["id"], [])
    idx = {(r["scope"], r["stat"], r["line"], r["over"]): r for r in L}

    # ---- prices against Pinnacle
    priced = []
    for r in L:
        p, pr = _sharp(r), _price(r)
        if p and pr:
            priced.append((pr * p - 1, r, pr, p))
    priced.sort(key=lambda x: -x[0])
    value = [x for x in priced if x[0] >= VALUE_MIN]

    # ---- leans
    leans = []
    note_rows = []
    for n in notes:
        hi = n["dir"] == "high"
        stat = MAP_MATCH.get(n["stat"]) if n["kind"] == "match" else MAP_TEAM.get(n["stat"], n["stat"])
        scope = "match" if n["kind"] == "match" else ("home" if n["side"] == 0 else "away")
        r = idx.get((scope, stat, n["line"], hi))
        rate = n["hit"] if hi else 1 - n["hit"]
        base = n["base"] if hi else 1 - n["base"]
        pr = _price(r) if r else None
        who = "Match" if n["kind"] == "match" else _short(n["team"])
        label = f"{who} {'over' if hi else 'under'} {n['line']} {n['label']}"
        if n["kind"] == "match":
            why = f"Projected {n['proj']:.1f}: {H} {n['a']:.1f}, {A} {n['b']:.1f}."
        else:
            verb = {"fouls": "draw", "shots": "allow", "shots on target": "allow"}.get(n["label"], "allow")
            why = f"{who} average {n['a']:.1f} and {_short(n['opp'])} {verb} {n['b']:.1f}, a projection of {n['proj']:.1f}."
        note_rows.append(dict(word=n["label"], label=label, rate=rate, base=base, n=n["n"], pr=pr, why=why,
                              colour=col[0] if scope == "home" else col[1] if scope == "away" else "var(--ink)"))
        if pr and rate - 1 / pr >= LEAN_GAP:
            leans.append((rate - 1 / pr, f"{label} at {pr} (tested stat pattern: lands {_pct(rate)}, price implies {_pct(1 / pr)}; never tested as a bet)"))

    corner_rows = []
    if tr_sides:
        for i, s in enumerate(tr_sides[:2]):
            scope = "home" if i == 0 else "away"
            cands = [r for r in L if r["scope"] == scope and r["stat"] == "Corner kicks" and r["over"] and _sharp(r)]
            r = min(cands, key=lambda r: abs(_sharp(r) - 0.5)) if cands else None
            pt = _nb_over(s["mu_trail"], tr_alpha, r["line"]) if r else None
            corner_rows.append(dict(team=_short(s["team"]), mu=s["mu_trail"], avg=s["mu_avg"], r=r, pt=pt, i=i))
            if r and pt - _sharp(r) >= LEAN_GAP:
                leans.append((pt - _sharp(r), f"{_short(s['team'])} over {r['line']} corners at {_price(r)} "
                                              f"(corner trail {_pct(pt)} against Pinnacle {_pct(_sharp(r))})"))
            elif r and _sharp(r) - pt >= LEAN_GAP:
                ur = idx.get((scope, "Corner kicks", r["line"], False))
                if ur and _price(ur):
                    leans.append((_sharp(r) - pt, f"{_short(s['team'])} under {r['line']} corners at {_price(ur)} "
                                                  f"(corner trail {_pct(1 - pt)} against Pinnacle {_pct(1 - _sharp(r))})"))
    leans.sort(key=lambda x: -x[0])

    # ---- rotation, form, luck, schedule
    miss = _regulars_missing(entry, recs)
    lineups = entry.get("lineups") or {}
    xi_src = "confirmed" if (lineups.get("confirmed") or {}).get("home") else "predicted"
    xi = lineups.get(xi_src) or {}
    rot = [sum(1 for a in m if not str(a.get("status", "")).startswith("Out")) for m in miss]
    rot_sides = [_short(names[t]) for t in (0, 1) if rot and rot[t] >= ROTATION]
    rotated = bool(rot_sides)
    lucks = [_luck(r) for r in recs]
    sched = [_schedule(r, kick) for r in recs]

    # ---- headline: the game first, then the betting position
    xgt = sum(summ.get("xg") or [0, 0])
    shape = "an open game" if xgt >= 3.0 else "a tight game" if xgt and xgt <= 2.3 else "a balanced game"
    wdl = summ.get("wdl") or []
    if wdl:
        fav = 0 if wdl[0] >= wdl[2] else 1
        game = (f"{shape}, {[H, A][fav]} {_pct(wdl[0 if fav == 0 else 2])} favourites"
                if abs(wdl[0] - wdl[2]) >= 0.12 else f"{shape} between evenly matched sides")
    else:
        game = shape
    if value:
        head = f"{len(value)} price{'s' if len(value) > 1 else ''} beat Pinnacle"
    elif leans:
        head = f"{game}, no value but {len(leans[:3])} lean{'s' if len(leans[:3]) > 1 else ''} to watch"
    elif priced:
        head = f"{game}, nothing beats Pinnacle"
    else:
        head = game + (f", {_stand(note_rows)} stand out" if note_rows else "")
    if rotated:
        head += ", with heavy rotation"

    # ---------------------------------------------------------------- html
    P = []
    w = [round(x * 100) for x in (summ.get("wdl") or [])]
    ex = (mk or {}).get("match") or {}
    hero_ink = "#fff" if _lum(col[0]) < 0.6 else "#111"
    P.append(f"""<header class="hero" style="background:{e_(col[0])};color:{hero_ink}"><main>
<p class="crumb"><a href="../../index.html" style="color:inherit">Today</a> · {e_(f.get('competition') or '')}</p>
<h1>{e_(H)} v {e_(A)}: {e_(head)}</h1>
<p class="meta">{e_(f.get('competition') or '')} · {e_(when)}{(' · Referee ' + e_(ref['name'])) if ref.get('name') else ''}</p>""")
    if w:
        P.append(f"""<div class="wdl"><div style="width:{w[0]}%;background:rgba(255,255,255,.92);color:#111">{e_(H)} {w[0]}%</div>
<div style="width:{w[1]}%;background:rgba(255,255,255,.5);color:#111">Draw {w[1]}%</div>
<div style="width:{w[2]}%;background:{e_(col[1])};color:{'#fff' if _lum(col[1]) < 0.6 else '#111'}">{e_(A)} {w[2]}%</div></div>
<div class="legend"><span>Hit Rates model, 90 minutes</span>""" + (
            f"<span>Exchange: {_pct(ex['home']['p'])} / {_pct(ex['draw']['p'])} / {_pct(ex['away']['p'])}</span>"
            if all(k in ex for k in ("home", "draw", "away")) else "") + "</div>")
        o25 = idx.get(("match", "Goals", 2.5, True))
        P.append(f"""<div class="figs"><div><b>{summ['xg'][0]:.2f} v {summ['xg'][1]:.2f}</b><span>Expected goals</span></div>
<div><b>{_pct(summ['o25'])}</b><span>Over 2.5 goals{(' (Pinnacle ' + _pct(_sharp(o25)) + ')') if o25 and _sharp(o25) else ''}</span></div>
<div><b>{_pct(summ['btts'])}</b><span>Both teams score</span></div>""" + (
            f"<div><b>{round(summ['poss'][0])}%</b><span>{e_(H)} possession</span></div>" if summ.get("poss") else "") + "</div>")
    P.append("</main></header><main>")

    # line-ups
    P.append(f"<section><h2>{('Line-ups: ' + (' and '.join(rot_sides)) + ' have rotated, so read the averages with care') if rotated else 'Line-ups'}</h2>")
    P.append(f"<p>The line-ups shown are {xi_src}. "
             + ("Every average on this page comes from recent matches mostly played by first-choice players. "
                "Tonight's sides are weaker than that, so trust the figures less." if rotated else
                "Regular starters (6 or more starts in the last 10) who are missing are listed under each side.") + "</p><div class='xi'>")
    for t in (0, 1):
        side = "home" if t == 0 else "away"
        x = xi.get(side) or {}
        chips = "".join(f"<span class='chip out'>{e_(a['name'])} ({e_(_status(a['status']))}, {a['starts']}/{a['of']})</span>" for a in miss[t])
        P.append(f"<div><h3><i class='sw' style='background:{e_(col[t])}'></i>{e_(_short(names[t]))}"
                 f"{(' (' + e_(x['formation']) + ')') if x.get('formation') else ''}</h3>"
                 f"<div>{chips or '<span class=mut>No regular starters missing.</span>'}</div>"
                 f"<p class='mut'>{e_(', '.join(p['name'] for p in (x.get('xi') or [])))}</p></div>")
    P.append("</div></section>")

    # type of game and form
    P.append(f"<section><h2>Type of game: {shape}</h2><p>")
    if summ:
        P.append(f"The model expects {xgt:.1f} combined expected goals, over 2.5 goals {_pct(summ['o25'])} and both teams to score {_pct(summ['btts'])}. ")
        if summ.get("poss"):
            big = 0 if summ["poss"][0] >= 50 else 1
            P.append(f"{e_([H, A][big])} should have more of the ball ({round(summ['poss'][big])}%). In the backtests, possession "
                     "lifts that side's shots, shots on target and corners and the other side's tackles and clearances; it barely moves fouls or cards. ")
    P.append("</p><div class='two'>")
    for t in (0, 1):
        fm = _form(recs[t])
        P.append(f"<div><b>{e_(_short(names[t]))}</b><div class='form'>" + "".join(
            f"<span class='{r}' title='{e_(tip)}'>{r}</span>" for r, tip in fm) + "</div><p class='mut'>"
                 + e_("; ".join(tip for _, tip in fm[-3:])) + "</p></div>")
    P.append("</div>")
    # luck and schedule
    lk = []
    for t in (0, 1):
        if lucks[t]:
            g, xg = lucks[t]
            d = g - xg
            nm = _short(names[t])
            if d <= -LUCK_EDGE:
                lk.append(f"<li><b>{e_(nm)} have been unlucky</b>: {g:.1f} goals a game from {xg:.2f} xG over the last five. "
                          f"Teams like this scored {LUCK_UNLUCKY[0]:.2f} to {LUCK_UNLUCKY[1]:.2f} goals more than their 10-game average next time (tested).</li>")
            elif d >= LUCK_EDGE:
                lk.append(f"<li><b>{e_(nm)} have been lucky</b>: {g:.1f} goals a game from {xg:.2f} xG over the last five. "
                          f"Teams like this scored {abs(LUCK_LUCKY[1]):.2f} to {abs(LUCK_LUCKY[0]):.2f} goals fewer than their 10-game average next time (tested).</li>")
            else:
                lk.append(f"<li>{e_(nm)}: {g:.1f} goals a game from {xg:.2f} xG over the last five, in line with chances, so no luck adjustment.</li>")
        rest, n10 = sched[t]
        if rest is not None:
            busy = (" Three or more games in the previous 10 days is the one fatigue signal that might be real (about 0.1 to 0.3 fewer goals), but the sample is still small."
                    if n10 >= 3 else "")
            lk.append(f"<li>{e_(_short(names[t]))}: {rest:.0f} days since the last game, {n10 + 1} games in 10 days including this one.{busy}</li>")
    if lk:
        P.append("<h3 class='sub'>Finishing luck and fatigue</h3><ul>" + "".join(lk) + "</ul>"
                 "<p class='mut'>Short rest and hot or cold results did not predict anything once the team's own level was known "
                 "(tested on 2,608 matches, see FORM_FATIGUE.md).</p>")
    P.append("</section>")

    # tested cards
    P.append(f"<section><h2>What stands out{': ' + _stand(note_rows) if note_rows else ''}</h2>")
    if note_rows:
        P.append("<p>These patterns passed the out-of-sample test: found in the first half of the data, held in the second. "
                 "The bar is how often the bet landed in similar matchups; the tick is how often it lands normally." + league_note + "</p>")
        for n in note_rows:
            c = "var(--up)" if n["rate"] >= .65 else "var(--amb)" if n["rate"] >= .5 else "#8a929b"
            px = (f"<b>{n['pr']}</b>implies {_pct(1 / n['pr'])}" if n["pr"] else "<b>n/a</b>no price")
            P.append(f"<div class='note'><div><h3><i class='sw' style='background:{e_(n['colour'])}'></i>{e_(n['label'])}</h3>"
                     f"<div class='bar'><i style='width:{n['rate'] * 100:.1f}%;background:{c}'></i><u style='left:{n['base'] * 100:.1f}%'></u></div>"
                     f"<div class='mut'>Landed {_pct(n['rate'])} in {n['n']} similar matchups, against {_pct(n['base'])} normally. {e_(n['why'])}</div></div>"
                     f"<div class='px'>{px}<br>fair {1 / n['rate']:.2f}</div></div>")
        P.append("<p class='mut'>These test whether the stat goes over or under, not whether the bet beat the bookmaker, so they are leans, never value on their own.</p>")
    else:
        P.append("<p>Nothing unusual: every bettable matchup in this game sits inside the normal range.</p>")
    P.append("</section>")

    # corners
    if corner_rows:
        P.append("<section><h2>Corners: what the box-touch trail says</h2><p>The corner trail adds penalty-box touches, dribbles and the "
                 "opponent's clearances to the corner averages. Out of sample it beat the averages "
                 + (f"on {tr_test.get('matches', tr_test.get('n'))} unseen matches (a better forecast, with the 90% range above zero). " if (tr_test.get("lo") or 0) > 0
   else "only on some unseen matches, with a 90% range that includes no gain, so read it loosely. ")
                 + ("For this cup tie it was worked out against the home side's league, so it is not on the dashboard. " if tr_hand else "")
                 + "Its live record is on the Record page; treat a gap to Pinnacle as a lean.</p><div class='cmp'>")
        top = max(max(c["mu"], c["avg"]) for c in corner_rows) * 1.1
        for c in corner_rows:
            P.append(f"<span>{e_(c['team'])} trail</span><i style='width:{c['mu'] / top * 100:.0f}%;background:{e_(col[c['i']])}'></i><b>{c['mu']:.1f}</b>"
                     f"<span>{e_(c['team'])} averages</span><i style='width:{c['avg'] / top * 100:.0f}%;background:#a7adb4'></i><b>{c['avg']:.1f}</b>")
        P.append("</div><ul>")
        for c in corner_rows:
            if c["r"]:
                P.append(f"<li>{e_(c['team'])} over {c['r']['line']}: trail {_pct(c['pt'])}, Pinnacle {_pct(_sharp(c['r']))}, Paddy Power {_price(c['r'])}.</li>")
        P.append("</ul></section>")

    # prices
    P.append("<section><h2>Prices against Pinnacle: " + (
        f"{len(value)} with value" if value else "nothing positive") + "</h2>")
    if priced:
        P.append("<p>Each Paddy Power price against Pinnacle's probability with its margin taken out. A positive return per £1 is value; "
                 f"the site counts it from +{VALUE_MIN * 100:.0f}%.</p><div class='scroll'><table class='stack'><thead><tr><th>Market</th>"
                 "<th>Price</th><th>Pinnacle fair</th><th>Return per £1</th></tr></thead><tbody>")
        for ev, r, pr, p in priced[:10]:
            P.append(f"<tr><td>{e_(_say_line(r, names))}</td><td>{pr}</td><td>{_pct(p)}</td>"
                     f"<td class='{'pos' if ev > 0 else 'neg'}'>{ev * 100:+.1f}%</td></tr>")
        P.append("</tbody></table></div><p class='mut'>The ten best of " + str(len(priced)) + " checked. Prices change, so check before you bet.</p>")
    else:
        P.append("<p>No Pinnacle line has been matched to a price for this game yet.</p>")
    P.append("</section>")

    # matchups
    backs = (gs or {}).get("backs") or []
    if backs:
        P.append("<section><h2>Player matchups that move a line</h2><div class='scroll'><table class='stack'><thead><tr><th>Line</th>"
                 "<th>Usual</th><th>With matchup</th><th>Price</th></tr></thead><tbody>")
        for b in backs:
            pp = b.get("pp")
            P.append(f"<tr><td>{e_(b['line'])} <span class='mut'>({e_(b.get('rec', ''))} recently)</span></td><td>{b['from']}%</td><td>{b['to']}%</td>"
                     f"<td>{pp if pp else 'n/a'}{(' implies ' + _pct(1 / pp)) if pp else ''}</td></tr>")
        P.append("</tbody></table></div><p class='mut'>Untested on their own: these show where a player's opponent changes his usual rate.</p></section>")

    # verdict
    P.append("<section><div class='end'><h2>Verdict: ")
    if value:
        P.append("value on the board</h2><ul>" + "".join(
            f"<li>{e_(_say_line(r, names))} at {pr}: Pinnacle has it at {_pct(p)}, {ev * 100:+.1f}% per £1.</li>" for ev, r, pr, p in value[:4]) + "</ul>")
    elif leans:
        P.append("pass, or small stakes on the leans</h2><p>Nothing beats Pinnacle, which is the site's rule for a bet. In order, the leans are:</p><ul>"
                 + "".join(f"<li>{e_(t)}</li>" for _, t in leans[:3]) + "</ul>")
    else:
        P.append("pass</h2><p>Nothing beats Pinnacle and no tested pattern is clear of the price.</p>")
    if rotated:
        P.append("<p>All of this assumes the rotated players perform like the first team, and that is the main risk.</p>" if (value or leans)
                 else "<p>Heavy rotation makes every average less reliable tonight.</p>")
    P.append(f"<p class='mut'>Built {datetime.now(LON).strftime('%-d %b %Y, %H:%M')} from the Hit Rates reports. Not betting advice. 18+, BeGambleAware.org.</p></div></section></main>")

    body = "\n".join(P)
    title = f"{H} v {A} match report"
    desc = f"{H} v {A}, {f.get('competition') or ''}: {head}."
    return PAGE.replace("{TITLE}", e_(title)).replace("{DESC}", e_(desc)).replace("{BODY}", body)


def _stand(rows) -> str:
    words = collections.Counter(r["word"] for r in rows)
    top = [w for w, _ in words.most_common(2)]
    return " and ".join(top)


def _status(s: str) -> str:
    s = str(s or "")
    return "bench" if s.startswith("Bench") else "not in squad" if s.startswith("Not") else "out"


def _lum(hexc: str) -> float:
    try:
        h = hexc.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
        return 0.2126 * r + 0.7152 * g + 0.0722 * b
    except (ValueError, AttributeError):
        return 0.0


PAGE = """<!DOCTYPE html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{TITLE}</title><meta name="description" content="{DESC}">
<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#0f1113);--ink:light-dark(#15181c,#eceef0);--mut:light-dark(#5d646d,#9aa2ab);--line:light-dark(#e4e7ea,#2a2f35);--up:#1f9d55;--amb:#c88a04;--neg:#c8102e;--card:light-dark(#f6f7f8,#171a1e)}
*{box-sizing:border-box;min-width:0}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.55 Inter,system-ui,-apple-system,sans-serif;overflow-x:clip}
h1,h2{line-height:1.08;margin:0;letter-spacing:-.01em}h1{font-size:clamp(28px,5vw,44px)}h2{font-size:22px;margin:0 0 12px}
main{max-width:1000px;margin:0 auto;padding:0 18px 40px}section{padding:26px 0;border-top:1px solid var(--line)}
p{max-width:70ch;margin:0 0 10px}.mut{color:var(--mut);font-size:14px}a{color:inherit}
table{border-collapse:collapse;width:100%;font-size:15px}th,td{padding:8px 6px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}th{font-weight:600;color:var(--mut);font-size:13px}
.scroll{overflow-x:auto}.pos{color:var(--up);font-weight:600}.neg{color:var(--neg);font-weight:600}
.hero main{padding-top:24px;padding-bottom:26px}.crumb{font-size:14px;opacity:.85;margin-bottom:8px}.meta{opacity:.85;font-size:15px;margin:8px 0 18px}
.wdl{display:flex;height:42px;border-radius:6px;overflow:hidden;font-weight:600;font-size:13px}.wdl div{display:flex;align-items:center;justify-content:center;white-space:nowrap;overflow:hidden}
.legend{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;font-size:13px;opacity:.85;margin-top:6px}
.figs{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:14px;margin-top:20px}.figs div{border-top:1px solid rgba(127,127,127,.45);padding-top:8px}
.figs b{display:block;font-size:26px;line-height:1.1}.figs span{font-size:13px;opacity:.85}
.xi,.two{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:22px}.xi h3{margin:0 0 6px;font-size:16px}
.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:7px;vertical-align:1px}
.chip{display:inline-block;font-size:13px;padding:2px 8px;border-radius:4px;margin:0 4px 6px 0}.chip.out{background:light-dark(#fde8eb,#3a1218);color:light-dark(#9b0d24,#ff9aa8)}
.form{display:flex;gap:6px;flex-wrap:wrap;margin:6px 0}.form span{width:32px;height:32px;display:grid;place-items:center;border-radius:5px;font-weight:700;font-size:14px;color:#fff}
.W{background:var(--up)}.D{background:#8a929b}.L{background:var(--neg)}.sub{font-size:17px;margin:18px 0 6px}ul{padding-left:20px;max-width:72ch}li{margin:4px 0}
.note{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:4px 18px;padding:14px 0;border-bottom:1px solid var(--line)}.note h3{margin:0;font-size:17px}
.bar{position:relative;height:10px;background:var(--card);border-radius:5px;margin:8px 0 4px;max-width:420px}.bar i{position:absolute;inset:0 auto 0 0;border-radius:5px}
.bar u{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--ink)}.px{text-align:right;font-size:14px;white-space:nowrap}.px b{display:block;font-size:22px}
.cmp{display:grid;grid-template-columns:10em minmax(0,1fr) 3em;gap:6px 10px;align-items:center;font-size:14px;max-width:600px;margin:10px 0 12px}.cmp i{display:block;height:14px;border-radius:3px}
.end{background:var(--card);border-radius:8px;padding:20px}
@media(max-width:600px){table{font-size:13px}.stack thead{display:none}.stack tr{display:grid;padding-block:10px}.stack td{display:flow-root;border:0;padding:3px 0;padding-inline-start:8em}.stack td::before{content:attr(data-l);float:inline-start;width:7.5em;margin-inline-start:-8em;color:var(--mut)}}
</style></head><body>
{BODY}
<script>for(const t of document.querySelectorAll('table.stack')){const h=[...t.rows[0].cells].map(c=>c.textContent);for(const r of [...t.rows].slice(1))[...r.cells].forEach((c,i)=>c.dataset.l=h[i]||'')}</script>
</body></html>"""


def main() -> int:
    import context
    import make_index
    t0, now = time.time(), time.time()
    gs = _load("gamestate.json").get("events") or {}
    mk = _load("markets.json").get("events") or {}
    nj = _load("matchup_notes.json").get("events") or {}
    trail = _load("corner_trail.json")
    lines = _team_lines()
    all_fb, todo, seen = [], [], set()
    for path in sorted(REP.glob("*.html")):
        if path.name.startswith("pick-"):
            continue
        for e, m in make_index.read_entries(path):
            if ((e.get("fixture") or {}).get("sport") or "football") != "football":
                continue
            all_fb.append((e, m))
            if str(m["id"]) in gs and m["id"] not in seen and len(e.get("teams") or []) >= 2:
                seen.add(m["id"])
                todo.append((e, m))
    try:
        context.set_entries(todo)
    except Exception:  # noqa: BLE001
        pass
    fb = Fallback(all_fb)
    OUT.mkdir(parents=True, exist_ok=True)
    try:
        import sitenav
    except Exception:  # noqa: BLE001
        sitenav = None
    n = bad = 0
    for e, m in todo:
        try:
            page = build(e, m, gs.get(str(m["id"])), mk.get(str(m["id"])), nj.get(str(m["id"])), trail, lines, fb)
        except Exception as ex:  # noqa: BLE001
            bad += 1
            print(f"  preview {m['id']} not built: {type(ex).__name__}: {ex}")
            continue
        if sitenav:
            page = sitenav.wrap(page, active="", prefix="../../", kind="preview")
        (OUT / f"{m['id']}.html").write_text(page, encoding="utf-8")
        n += 1
    for p in OUT.glob("*.html"):
        if p.stem not in gs and p.stat().st_mtime < now - 2 * 86400:
            p.unlink(missing_ok=True)
    print(f"  match reports: {n} built" + (f", {bad} failed" if bad else "") + f" in {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
