#!/usr/bin/env python3
"""Who has first-team players in tonight's under-21s? (31 Dec 2026)

    python u21_lineups.py                # today's games: read line-ups, log, settle, write U21.md
    python u21_lineups.py --find         # list the next Premier League 2 games

lineups_auto.py starts this in its own process: once in the morning for the day's
games, then every 10 minutes from 80 minutes before a kick-off until its line-up is
confirmed. `touch .u21_off` stops that.

Zac's idea: an under-21 price is set on the league table, but the team changes
every week. A side with three first-teamers playing for fitness is a different
side, and the line-up only lands about an hour before kick-off.

For every starter this counts the first-team minutes he has played in the last
60 days, read from the first-team line-ups already in cache/ (no extra requests).
A starter with 90 or more is a "first-teamer". Each game is logged with both
counts, so the question can be answered: does the side with more of them beat
its price?

What is not known until this has run on the Mac: whether SofaScore publishes
under-21 line-ups before kick-off. "confirmed" in the log records it. The price
feed is refreshed once a day, so the price logged is the morning price. Whether a
bookmaker still offers that price after the line-up lands has to be looked at by
hand, and it decides whether this is worth anything.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import time
from pathlib import Path

ROOT = Path(__file__).parent
CACHE = ROOT / "cache"
INDEX = CACHE / "first_team_minutes.json"
LOG = ROOT / "u21" / "log.jsonl"
REPORT = ROOT / "U21.md"
TODAY = ROOT / "u21" / "today.json"     # the day's games, so lineups_auto.py can tell when to look
LOCK = CACHE / "u21.lock"
WINDOW = (-30 * 60, 80 * 60)            # seconds to kick-off when a line-up is asked for

PL2 = 1129       # Premier League 2 on SofaScore, from its page address, 31 Dec 2026
FIRST_TEAM = {17, 18, 24, 25, 19, 21, 7, 679, 17015}   # Premier League to League Two, FA Cup, EFL Cup, Europe
DAYS, FIRST_TEAMER = 60, 90
FOLDERS = ("ENG_U21_premier-league-2", "ENG_U21_professional-development-league")


def upcoming(get) -> list[dict] | None:
    """The next Premier League 2 games, soonest first, or None if SofaScore did not
    answer. By season, the route the EFL Cup pages use: the by-date list is gone (404)."""
    seasons = (get(f"unique-tournament/{PL2}/seasons", max_age_hours=168, verbose=False) or {}).get("seasons")
    if not seasons:
        return None
    path = f"unique-tournament/{PL2}/season/{seasons[0]['id']}/events/next/"
    out = []
    for page in range(3):               # 30 games a page; a round is 13 or so
        got = get(path + str(page), max_age_hours=3, verbose=False)
        if got is None:                 # past the last page, or no answer at all
            return sorted(out, key=lambda e: e.get("startTimestamp", 0)) if page else None
        out += got.get("events") or []
        if not got.get("hasNextPage"):
            break
    return sorted(out, key=lambda e: e.get("startTimestamp", 0))


def on_day(events: list[dict], day: str) -> list[dict]:
    return [e for e in events if time.strftime("%Y-%m-%d", time.localtime(e.get("startTimestamp", 0))) == day]


def first_team_index(now: float) -> dict:
    """player id -> [[kickoff, minutes, match id], ...] from cached first-team line-ups.
    Rebuilt when a newer team event list or line-up is in the cache."""
    try:
        held = json.loads(INDEX.read_text())
    except (OSError, ValueError):
        held = {"done": [], "players": {}}
    done, players = set(held["done"]), held["players"]
    kick = {}
    for path in CACHE.glob("team_*_events_last_*.json"):
        if now - path.stat().st_mtime > 90 * 86400:
            continue
        try:
            data = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        for e in data.get("events") or []:
            tid = ((e.get("tournament") or {}).get("uniqueTournament") or {}).get("id")
            if tid in FIRST_TEAM and now - (DAYS + 30) * 86400 < e.get("startTimestamp", 0) < now:
                kick[e["id"]] = e["startTimestamp"]
    for eid, ko in kick.items():
        if eid in done:
            continue
        try:
            lu = json.loads((CACHE / f"event_{eid}_lineups.json").read_text())
        except (OSError, ValueError):
            continue
        got = False
        for side in ("home", "away"):
            for p in (lu.get(side) or {}).get("players") or []:
                mins = (p.get("statistics") or {}).get("minutesPlayed") or 0
                pid = (p.get("player") or {}).get("id")
                if pid and mins:
                    players.setdefault(str(pid), []).append([ko, mins, eid])
                    got = True
        if got:
            done.add(eid)
    old = now - (DAYS + 30) * 86400
    players = {k: [x for x in v if x[0] > old] for k, v in players.items()}
    INDEX.write_text(json.dumps({"done": sorted(done & set(kick)), "players": {k: v for k, v in players.items() if v}}))
    return players


def read_side(block: dict, players: dict, kickoff: float) -> dict:
    """The starters' first-team minutes in the 60 days before this game."""
    xi = [p for p in (block or {}).get("players") or [] if not p.get("substitute")]
    names, total = [], 0
    for p in xi:
        who = p.get("player") or {}
        m = sum(x[1] for x in players.get(str(who.get("id")), []) if kickoff - DAYS * 86400 < x[0] < kickoff)
        total += m
        if m >= FIRST_TEAMER:
            names.append([who.get("name"), m])
    return {"starters": len(xi), "first_teamers": len(names), "minutes": total,
            "names": sorted(names, key=lambda x: -x[1])}


def morning_price(home: str, away: str, kickoff: float) -> dict | None:
    """Best and middle price for each result from the day's feed, if it has the game."""
    import combos
    import pandas as pd
    for folder, f in combos._files("odds_markets"):
        if folder not in FOLDERS:
            continue
        d = pd.read_csv(f, dtype={"line": str}, low_memory=False)
        d = d[(d["market"] == "home_draw_away") & (d["scope"] == "full_time")]
        for eid, g in d.groupby("event_id"):
            m = combos._split(g["match_id"].iloc[0])
            if m and abs(m[0] - kickoff) < 86400 and min(combos.sim(combos.norm(home), combos.norm(m[1])),
                                                         combos.sim(combos.norm(away), combos.norm(m[2]))) >= 0.6:
                q = g.groupby("selection")["odds"].agg(["max", "median"])
                return {s: [float(q.loc[s, "max"]), float(q.loc[s, "median"])] for s in q.index}
    return None


def settle(log: dict, now: float) -> None:
    import combos
    res = None
    for r in log.values():
        if r.get("score") or r["kickoff"] > now - 2.5 * 3600:
            continue
        res = combos.results() if res is None else res
        for folder in FOLDERS:
            hit = combos.find_result(res, folder, r["home"], r["away"], r["kickoff"])
            if hit is not None and hit.ft_home == hit.ft_home:
                r["score"] = [int(hit.ft_home), int(hit.ft_away)]
                break


def write_report(log: dict) -> None:
    rows = sorted(log.values(), key=lambda r: r["kickoff"])
    done = [r for r in rows if r.get("score") and r.get("confirmed") and r["home_xi"]["starters"] == 11 and r["away_xi"]["starters"] == 11]
    before = sum(bool(r.get("before")) for r in rows)
    out = ["# Under-21s: first-teamers in the line-up", "",
           f"Regenerated by `u21_lineups.py`, {time.strftime('%d %b %Y %H:%M')}. {len(rows)} game(s) logged, "
           f"{before} with a confirmed line-up before kick-off. A first-teamer is a starter with {FIRST_TEAMER}+ first-team "
           f"minutes in the last {DAYS} days. No verdict before 150 games with an edge of two or more.", "",
           "| First-teamers more than the opponent | Games | Won | Goal difference | Return at the morning price |", "|---|---|---|---|---|"]
    for lab, lo, hi in (("1", 1, 1), ("2", 2, 2), ("3 or more", 3, 11)):
        won, gd, pay, n = 0, 0, [], 0
        for r in done:
            edge = r["home_xi"]["first_teamers"] - r["away_xi"]["first_teamers"]
            if not lo <= abs(edge) <= hi:
                continue
            diff = (r["score"][0] - r["score"][1]) * (1 if edge > 0 else -1)
            n, gd, won = n + 1, gd + diff, won + (diff > 0)
            price = (r.get("price") or {}).get("home" if edge > 0 else "away")
            if price and r.get("before"):
                pay.append(price[1] - 1 if diff > 0 else -1)
        out.append(f"| {lab} | {n} | {won} | {f'{gd / n:+.2f}' if n else ''} | "
                   f"{f'{sum(pay) / len(pay):+.0%} on {len(pay)}' if pay else ''} |")
    out += ["", "| Date | Game | First-teamers | Who | Score |", "|---|---|---|---|---|"]
    for r in rows[-40:][::-1]:
        who = ", ".join(f"{n} ({m})" for s in ("home_xi", "away_xi") for n, m in r[s]["names"][:4])
        out.append(f"| {time.strftime('%d %b', time.gmtime(r['kickoff']))} | {r['home']} v {r['away']} | "
                   f"{r['home_xi']['first_teamers']} v {r['away_xi']['first_teamers']} | {who} | "
                   f"{'-'.join(map(str, r['score'])) if r.get('score') else ''} |")
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--find", action="store_true")
    a = ap.parse_args(argv)
    LOCK.parent.mkdir(exist_ok=True)
    with open(LOCK, "a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            print("  u21: another run is going, skipping")
            return 0
        return run(a)


def run(a) -> int:
    import sofascore_api as api
    now = time.time()
    coming = upcoming(api.get_json)
    if coming is None:
        print("  u21: SofaScore's Premier League 2 fixtures did not come back; nothing done")
        return 1
    if a.find:
        for e in coming:
            when = time.strftime("%a %d %b %H:%M", time.localtime(e.get("startTimestamp", 0)))
            print(f"  {when}  {e['homeTeam']['name']} v {e['awayTeam']['name']}")
        print(f"  {len(coming)} game(s) to come")
        return 0
    today = time.strftime("%Y-%m-%d")
    events = on_day(coming, today)
    log = {}
    if LOG.exists():
        for ln in LOG.read_text(encoding="utf-8").splitlines():
            r = json.loads(ln)
            log[str(r["event"])] = r
    players = first_team_index(now) if events else {}
    for e in events:
        ko, key = e.get("startTimestamp", 0), str(e["id"])
        if (log.get(key) or {}).get("confirmed") or not WINDOW[0] < ko - now < WINDOW[1]:
            continue                    # already read, or not close enough to kick-off
        lu = api.get_json(f"event/{e['id']}/lineups", max_age_hours=0.05, verbose=False) or {}
        if not (lu.get("home") or {}).get("players"):
            continue
        home, away = e["homeTeam"]["name"], e["awayTeam"]["name"]
        log[key] = {"event": e["id"], "home": home, "away": away, "kickoff": ko, "read": int(now),
                    "confirmed": bool(lu.get("confirmed")), "before": bool(lu.get("confirmed")) and now < ko,
                    "home_xi": read_side(lu.get("home"), players, ko), "away_xi": read_side(lu.get("away"), players, ko),
                    "price": morning_price(home, away, ko)}
        h, w = log[key]["home_xi"], log[key]["away_xi"]
        print(f"  {home} {h['first_teamers']} v {w['first_teamers']} {away}"
              f"{'' if log[key]['confirmed'] else ' (not confirmed)'}")
    settle(log, now)
    LOG.parent.mkdir(exist_ok=True)
    LOG.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in log.values()), encoding="utf-8")
    write_report(log)
    TODAY.write_text(json.dumps({"date": today, "games": [
        {"id": e["id"], "kickoff": e.get("startTimestamp", 0),
         "done": bool((log.get(str(e["id"])) or {}).get("confirmed"))} for e in events]}))
    nxt = next((e for e in coming if e.get("startTimestamp", 0) > now), None)
    print(f"  u21: {len(events)} game(s) today, {len(log)} logged"
          + (f"; next is {nxt['homeTeam']['name']} v {nxt['awayTeam']['name']}, "
             + time.strftime("%a %d %b %H:%M", time.localtime(nxt["startTimestamp"])) if nxt else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
