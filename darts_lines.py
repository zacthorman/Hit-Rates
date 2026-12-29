"""
Darts main lines: the few bets worth looking at on each match, and the price
needed on each. Built from the 27 Dec 2026 audit (Darts Main Lines Audit).

What the audit found, and so what this file does:

* The exchange's winner price beat the model's on 101 priced matches, and
  backing the model's "value" lost. So the winner chance here is the exchange
  alone, and a match with no exchange price gets no pick.
* Sets matches finish more one-sided than even legs would make them: players
  have good and bad nights. NIGHT_SD spreads the leg gap over a match. It was
  fitted on 201 sets matches before December 2026 and improved the set
  handicap on 51 later ones. It made legs matches worse, so they do not use it.
* Where the exchange has a two-way price on a line, that is the chance used.
  Otherwise it is ours, and the page says so.

Nothing here is a proven edge. "take" is the price to ask for: fair plus
MARGIN, a cushion set by hand. The best line is the favourite at a usable
price, chosen so there is one clear place to look, not because it has been
shown to make money.
"""
from __future__ import annotations

import functools
import json
import math
import time
from collections import Counter
from pathlib import Path

import darts_legs as dl
import darts_market as mk
import darts_model as dm

NIGHT_SD = 0.35        # sets matches only
SIZE_180 = 50.0        # negative binomial size, as darts_legs
MARGIN = 0.03
WIN_MAX = 0.70         # a favourite above this is too short: use the handicap
HCP_BAND = (0.45, 0.70)
SPREAD_MAX = 0.25      # lay over back wider than this is not a price


def load_events(path: Path | None = None, now: float | None = None):
    """(events by fixture id, when read), or ({}, None) if missing or stale."""
    try:
        data = json.loads((path or mk.MARKET_PRICES).read_text())
    except (OSError, ValueError):
        return {}, None
    fetched = data.get("fetched") or 0
    if (time.time() if now is None else now) - fetched > mk.FALLBACK_HOURS * 3600:
        return {}, None
    return {str(k): e for k, e in (data.get("events") or {}).items()
            if isinstance(e, dict) and e.get("sport") == "darts"}, fetched


@functools.lru_cache(maxsize=512)
def distribution(win: float, fmt: tuple) -> dict:
    """{(score a, score b, legs a, legs b): chance} with a winning `win`."""
    win = min(max(win, 0.02), 0.98)
    if fmt[0] != "sets":
        return dl.node_distribution(round(dm.gap_for_win(win, fmt), 4), fmt, dm.THROW)
    nodes = [(NIGHT_SD * z, w) for z, w in dl._gh()]
    lo, hi = -5.0, 5.0
    for _ in range(28):
        mid = (lo + hi) / 2
        if sum(w * dm.match_win(mid + d, fmt) for d, w in nodes) < win:
            lo = mid
        else:
            hi = mid
    out: Counter = Counter()
    for d, w in nodes:
        for k, p in dl.node_distribution(round(lo + d, 4), fmt, dm.THROW).items():
            out[k] += w * p
    return dict(out)


def _negbin(mean: float, n: int = 45) -> list[float]:
    q = SIZE_180 / (SIZE_180 + mean)
    out = [q ** SIZE_180]
    for i in range(1, n):
        out.append(out[-1] * (i - 1 + SIZE_180) / i * (1 - q))
    return out


def one80s(dist: dict, ra: float, rb: float):
    """(chances of each match total, [a most, tie, b most])."""
    legs: Counter = Counter()
    for (_, _, la, lb), p in dist.items():
        legs[la + lb] += p
    total: Counter = Counter()
    most = [0.0, 0.0, 0.0]
    for n, p in legs.items():
        A, B = _negbin(ra * n), _negbin(rb * n)
        for i, x in enumerate(A):
            for j, y in enumerate(B):
                total[i + j] += p * x * y
                most[0 if i > j else 2 if j > i else 1] += p * x * y
    return total, most


def _two_way(runner: dict):
    """The exchange's chance for a runner if it is a real two-way price."""
    b, l = runner.get("back"), runner.get("lay")
    if not runner.get("p") or runner.get("est") or not b or not l or l / b - 1 > SPREAD_MAX:
        return None
    return runner["p"]


def main_lines(home: str, away: str, fmt, event: dict | None, model_win: float,
               r180: tuple[float, float] | None) -> dict:
    fmt = tuple(fmt)
    unit = "sets" if fmt[0] == "sets" else "legs"
    names = [home, away]
    sn = [mk.surname(home), mk.surname(away)]
    mkts = (event or {}).get("markets") or []

    def side(name):
        s = mk.surname(name)
        return sn.index(s) if s in sn else None

    win, win_row = None, {}
    for m in mkts:
        rs = m.get("runners") or []
        over = m.get("overround")
        if m.get("type") == "MATCH_ODDS" and len(rs) == 2 and over \
                and mk.OVERROUND_OK[0] <= over <= mk.OVERROUND_OK[1]:
            for r in rs:
                if r.get("p") and side(r["name"]) is not None:
                    win_row[side(r["name"])] = r
            if 0 in win_row and 1 in win_row:
                win = win_row[0]["p"]
    priced = win is not None
    w = win if priced else model_win
    dist = distribution(round(w, 4), fmt)
    fav = 0 if w >= 0.5 else 1
    out = []

    def add(kind, label, ours, exch=None, back=None, line=0):
        p = exch if exch is not None else ours
        out.append({"kind": kind, "label": label, "p": round(p, 4), "ours": round(ours, 4),
                    "exch": None if exch is None else round(exch, 4),
                    "fair": round(1 / p, 2), "take": math.ceil((1 + MARGIN) / p * 100) / 100, "back": back,
                    "side": fav, "line": line})

    favp = w if fav == 0 else 1 - w
    row = win_row.get(fav) or {}
    add("winner", f"{names[fav]} to win", favp, favp if priced else None, row.get("back"))

    margin: Counter = Counter()
    totals: Counter = Counter()
    scores: Counter = Counter()
    for (a, b, _, _), p in dist.items():
        margin[a - b if fav == 0 else b - a] += p
        totals[a + b] += p
        scores[(a, b)] += p
    cover = lambda h: sum(p for d, p in margin.items() if d > h)            # noqa: E731
    over_n = lambda c, line: sum(p for t, p in c.items() if t > line)      # noqa: E731

    # The favourite's handicap: the exchange's own line if it has one, else
    # the line nearest evens on our numbers.
    quoted = []
    for m in mkts:
        if m.get("type") != "HANDICAP":
            continue
        for r in m.get("runners") or []:
            h = r.get("handicap") or 0
            if h <= -1 and h % 1 and side(r["name"]) == fav and _two_way(r):
                quoted.append((abs(r["p"] - 0.5), -h, r))
    if quoted:
        _, h, r = min(quoted, key=lambda q: q[0])
        add("handicap", f"{names[fav]} -{h:g} {unit}", cover(h), r["p"], r.get("back"), line=h)
    else:
        h = min((x + 0.5 for x in range(1, fmt[1])), key=lambda x: abs(cover(x) - 0.5))
        add("handicap", f"{names[fav]} -{h:g} {unit}", cover(h), line=h)

    def total_line(kind, word, counts, wanted):
        rows = []
        for m in mkts:
            if m.get("type") != "COMBINED_TOTAL" or wanted not in (m.get("name") or "").lower():
                continue
            for r in m.get("runners") or []:
                if _two_way(r) and r.get("handicap"):
                    rows.append(r)
        if rows:
            line = min(rows, key=lambda r: abs(r["p"] - 0.5))["handicap"]
            r = max((x for x in rows if x["handicap"] == line), key=lambda x: x["p"])
            over = r["name"].lower().startswith("over")
            o = over_n(counts, line)
            add(kind, f"{'Over' if over else 'Under'} {line:g} {word}", o if over else 1 - o, r["p"], r.get("back"))
        else:
            line = min((t + 0.5 for t in range(0, max(counts))), key=lambda x: abs(over_n(counts, x) - 0.5))
            o = over_n(counts, line)
            add(kind, f"{'Over' if o >= 0.5 else 'Under'} {line:g} {word}", max(o, 1 - o))

    total_line("total", unit, totals, unit[:-1])
    if r180:
        t180, most = one80s(dist, *r180)
        total_line("total180", "180s", t180, "180")
        i = 0 if most[0] >= most[2] else 1
        ex = None
        for m in mkts:
            if m.get("type") == "MOST_180S":
                for r in m.get("runners") or []:
                    if side(r["name"]) == i and _two_way(r):
                        ex = r
        add("most180", f"{names[i]} most 180s", most[0 if i == 0 else 2],
            ex["p"] if ex else None, ex.get("back") if ex else None)

    pick, why = None, ""
    if not priced:
        why = "No exchange price, so no pick. The model alone is not good enough to bet from."
    elif favp <= WIN_MAX:
        pick = "winner"
    else:
        hcp = next(x for x in out if x["kind"] == "handicap")
        if hcp["exch"] is not None and HCP_BAND[0] <= hcp["p"] <= HCP_BAND[1]:
            pick = "handicap"
        else:
            why = "Favourite too short to back, and no exchange handicap near even money."
    for x in out:
        x["pick"] = x["kind"] == pick
    top = [[a, b, round(p, 4)] for (a, b), p in scores.most_common(3)]
    return {"priced": priced, "lines": out, "pick": pick, "why": why, "scores": top, "unit": unit}


class Rates:
    """180s a leg per player, shrunk to the tour (darts_legs.StatBook)."""

    def __init__(self, cache_dir: Path = dm.CACHE):
        self.book = dl.StatBook(dl.load_matches(cache_dir))

    def pair(self, a, b, ts):
        tour = self.book.tour_rates(ts)
        return self.book.player(a, ts, tour)["r180"], self.book.player(b, ts, tour)["r180"]
