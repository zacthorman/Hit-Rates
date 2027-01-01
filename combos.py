#!/usr/bin/env python3
"""Two frozen price trials across the lower and overseas leagues (31 Dec 2026).

    python combos.py            # fetch today's prices, settle, log new bets, write COMBOS.md
    python combos.py report     # settle and rewrite the report only, no downloads

Research (Claude outputs/Hit Rates Floor Proof 2 - 2026-12-31.md): across 38
leagues and 12 unseen seasons the only bet that paid was a price one. Taking the
best of about 17 books whenever it beat a fair price made +3.2% on 30,569 bets,
and the same bets at bet365 alone lost 6.1%. On today's UK books, prices taken
the first day a game was listed made +2.0% (-8 to +12), which is unproven, and
the same rule near kick-off lost 3.1%. This logs the early version live.

EARLY. The first time a game is seen: for every market, each book's own margin is
taken out with the power method, the OTHER books (4 or more) are averaged into a
fair price, and the best price is logged when it is 3%+ over fair at 6.0 or
shorter. Control: the best price 5 to 10% under fair, one per game.

COMBO. Paddy Power's both teams to score, both score and no draw, and win to nil
(paddypower_prices.combo_lines), logged when 5%+ over a fair price worked out
from Pinnacle's result and goals lines. Control: 5%+ under.

Nothing here is staked. Judge EARLY at 1,950 bets and COMBO at 300, by the range.

Prices and results: github.com/oladeeayo/open-matchday, refreshed once a day,
free for personal and non-commercial use, not to be republished. So the files
stay in cache/ and only our own bets are written to the repo.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
import time
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
FEED = ROOT / "cache" / "openodds"
LOG = ROOT / "combos" / "log.jsonl"
SEEN = ROOT / "combos" / "seen.json"
REPORT = ROOT / "COMBOS.md"
REPO = "oladeeayo/open-matchday"
RAW = f"https://raw.githubusercontent.com/{REPO}/master/"
TREE = f"https://api.github.com/repos/{REPO}/git/trees/master?recursive=1"
FROZEN = "2026-12-31"

PICKS = {"home_draw_away": 3, "draw_no_bet": 2, "double_chance": 3, "both_teams_to_score": 2,
         "odd_or_even": 2, "over_under": 2, "asian_handicap": 2}     # selections in a whole market
SKIP_BOOKS = {"SpreadEX"}
MIN_BOOKS, EV_EARLY, EV_COMBO, PRICE_MAX = 5, 0.03, 0.05, 6.0
KEY = ["event_id", "market", "scope", "L", "selection"]


# ------------------------------------------------------------------ feed

def fetch() -> int:
    """Download the price and result files that changed. Returns how many."""
    import requests
    FEED.mkdir(parents=True, exist_ok=True)
    sf = FEED / "state.json"
    try:
        state = json.loads(sf.read_text())
    except (OSError, ValueError):
        state = {}
    r = requests.get(TREE, timeout=30)
    r.raise_for_status()
    want = {t["path"]: t["sha"] for t in r.json().get("tree", [])
            if re.fullmatch(r"data/[^/]+/(odds_markets|results)_\d{4}\.csv", t.get("path", ""))}
    # A league with nothing coming up loses its odds file: drop ours too, so an
    # old price is never read as today's.
    for p in [p for p in state if p not in want]:
        if "odds_markets" in p:
            (FEED / p.replace("/", "__")).write_text("")
        state.pop(p)
    n = 0
    for p, sha in want.items():
        if state.get(p) == sha:
            continue
        g = requests.get(RAW + p, timeout=60)
        if g.status_code != 200:
            continue
        (FEED / p.replace("/", "__")).write_bytes(g.content)
        state[p] = sha
        n += 1
        time.sleep(0.05)
    sf.write_text(json.dumps(state))
    return n


def _files(kind: str):
    for f in sorted(FEED.glob(f"data__*__{kind}_*.csv")):
        if f.stat().st_size:
            yield f.name.split("__")[1], f


def group(folder: str) -> str:
    p = folder.split("_")
    if "U21" in folder:
        return "Under-21"
    if folder.startswith("ENG_7"):
        return "Isthmian and Southern"
    if folder.startswith("ENG_6"):
        return "National League N and S"
    if folder.startswith("ENG_5"):
        return "National League"
    if p[0] in ("NOR", "FIN", "SWE", "DEN"):
        return "Nordic"
    if "_CUP_" in folder:
        return "Cups"
    if p[0] in ("NED", "SUI"):
        return "Dutch and Swiss"
    if folder.startswith("UEFA") or folder in ("ENG_1_premier-league", "ESP_1_la-liga", "ITA_1_serie-a",
                                               "GER_1_bundesliga", "FRA_1_ligue-1"):
        return "Top five and Europe"
    if p[0] in ("ENG", "SCO"):
        return "EFL and Scotland"
    return "Other lower tiers" if p[1][:1] in "23456" or p[0] == "WAL" else "Other top tiers"


# --------------------------------------------------------------- pricing

def power_fair(q: np.ndarray, gid: np.ndarray) -> np.ndarray:
    """Margin-free chances: raise each market's implied chances to the power that
    makes them add to 1. Unlike a flat cut, it takes more off the long shots."""
    n = int(gid.max()) + 1
    lo, hi = np.full(n, 0.9), np.full(n, 4.0)
    for _ in range(30):
        mid = (lo + hi) / 2
        s = np.bincount(gid, q ** mid[gid], minlength=n)
        lo, hi = np.where(s > 1, mid, lo), np.where(s > 1, hi, mid)
    return q ** ((lo + hi) / 2)[gid]


def value_table(d: pd.DataFrame) -> pd.DataFrame:
    """One row per selection: the best price, who has it, and the fair chance from
    the other books only."""
    d = d[d["market"].isin(PICKS) & d["scope"].isin(["full_time", "first_half"])
          & ~d["bookmaker"].isin(SKIP_BOOKS)].copy()
    d["odds"] = pd.to_numeric(d["odds"], errors="coerce")
    d["L"] = pd.to_numeric(d["line"], errors="coerce").fillna(0.0)
    d = d[d["odds"] > 1.01]
    if d.empty:
        return pd.DataFrame()
    d["HL"] = np.where((d["market"] == "asian_handicap") & (d["selection"] == "away"), -d["L"], d["L"])
    twice = np.where(d["market"] == "double_chance", 2.0, 1.0)      # its three picks add to 2
    d["q"] = 1 / d["odds"] / twice
    book = ["event_id", "bookmaker", "market", "scope", "HL"]
    d = d.join(d.groupby(book)["q"].agg(["sum", "size"]), on=book)
    d = d[(d["size"] == d["market"].map(PICKS)) & (d["sum"] >= 1) & (d["sum"] < 1.35)].copy()
    if d.empty:
        return pd.DataFrame()
    p = power_fair(d["q"].to_numpy(float), d.groupby(book).ngroup().to_numpy())
    p = np.clip(p * np.where(d["market"] == "double_chance", 2.0, 1.0), 0.003, 0.997)
    d["logit"] = np.log(p / (1 - p))
    a = d.groupby(KEY).agg(n=("logit", "size"), s=("logit", "sum"))
    b = d.sort_values("odds").drop_duplicates(KEY, keep="last").set_index(KEY)
    a = a.join(b[["logit", "odds", "bookmaker", "match_id"]])
    a = a[a["n"] >= MIN_BOOKS]
    a["p"] = 1 / (1 + np.exp(-(a["s"] - a["logit"]) / (a["n"] - 1)))
    a["ev"] = a["p"] * a["odds"] - 1
    return a.reset_index()


_K = np.arange(12)
_GRID = None


def _grid():
    """Goals model answers for every pair of scoring rates, once per run."""
    global _GRID
    if _GRID is None:
        from math import lgamma
        lam = np.arange(0.12, 4.61, 0.04)
        pm = np.exp(-lam[:, None] + _K * np.log(lam[:, None]) - np.array([lgamma(k + 1) for k in _K]))
        J = np.einsum("ai,bj->abij", pm, pm)
        rho, h, a = -0.05, lam[:, None], lam[None, :]
        J[:, :, 0, 0] *= 1 - h * a * rho
        J[:, :, 0, 1] *= 1 + h * rho
        J[:, :, 1, 0] *= 1 + a * rho
        J[:, :, 1, 1] *= 1 - rho
        _GRID = J / J.sum((2, 3), keepdims=True)
    return _GRID


def combo_fair(p_home: float, p_away: float, line: float, p_over: float) -> dict:
    """Fair chances for the combinations, from margin-free result and goals prices.
    The legs are never multiplied together: home win times both to score says
    22.7% in the National League and the truth is 19.8%."""
    J = _grid()
    i, j = np.indices((12, 12))
    miss = ((J[:, :, i > j].sum(-1) - p_home) ** 2 + (J[:, :, i < j].sum(-1) - p_away) ** 2
            + (J[:, :, i + j > line].sum(-1) - p_over) ** 2)
    Q = J[np.unravel_index(miss.argmin(), miss.shape)]
    both = (i > 0) & (j > 0)
    yes, nd = float(Q[both].sum()), float(Q[both & (i != j)].sum())
    return {("btts", "yes"): yes, ("btts", "no"): 1 - yes, ("btts_no_draw", "yes"): nd, ("btts_no_draw", "no"): 1 - nd,
            ("win_to_nil", "home"): float(Q[(i > j) & (j == 0)].sum()),
            ("win_to_nil", "away"): float(Q[(j > i) & (i == 0)].sum())}


# ------------------------------------------------------------ settlement

def outcome(market: str, sel: str, L: float, h: float, a: float) -> tuple[float, float]:
    """(share of the stake won, share refunded) for a score."""
    d, t = h - a, h + a
    if market == "home_draw_away":
        return float({"home": d > 0, "draw": d == 0, "away": d < 0}[sel]), 0.0
    if market == "draw_no_bet":
        return float(d > 0 if sel == "home" else d < 0), float(d == 0)
    if market == "double_chance":
        return float({"1X": d >= 0, "X2": d <= 0, "12": d != 0}[sel]), 0.0
    if market in ("both_teams_to_score", "btts"):
        return float((h > 0 and a > 0) == (sel == "yes")), 0.0
    if market == "btts_no_draw":
        return float((h > 0 and a > 0 and d != 0) == (sel == "yes")), 0.0
    if market == "win_to_nil":
        return float(d > 0 and a == 0 if sel == "home" else d < 0 and h == 0), 0.0
    if market == "odd_or_even":
        return float((t % 2 == 1) == (sel == "odd")), 0.0
    v = t if market == "over_under" else (d if sel == "home" else -d)
    parts = [L] if (L * 2) % 1 == 0 else [L - 0.25, L + 0.25]
    z = [(v - q if market == "over_under" else v + q) * (-1 if sel == "under" else 1) for q in parts]
    return sum(x > 0 for x in z) / len(z), sum(x == 0 for x in z) / len(z)


_DROP = re.compile(r"\b(fc|afc|cf|sc|cd|sk|fk|if|bk|ac|as|town|city|united|utd|u21|the|de|1|w)\b")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    return " ".join(_DROP.sub(" ", re.sub(r"[^a-z0-9 ]", " ", s)).split()) or s.strip()


def sim(x: str, y: str) -> float:
    return 1.0 if x == y else 0.95 if x and y and (x in y or y in x) else difflib.SequenceMatcher(None, x, y).ratio()


def results() -> pd.DataFrame:
    rows = []
    for folder, f in _files("results"):
        r = pd.read_csv(f, usecols=lambda c: c in ("date", "home", "away", "ft_home", "ft_away", "ht_home", "ht_away"))
        rows += r.assign(folder=folder).to_dict("records")
    if not rows:
        return pd.DataFrame()
    r = pd.DataFrame(rows)
    r["d"] = pd.to_datetime(r["date"], errors="coerce")
    return r


def find_result(res: pd.DataFrame, folder: str | None, home: str, away: str, kickoff: float):
    if res.empty:
        return None
    day = pd.Timestamp(kickoff, unit="s").normalize()
    c = res[(res["d"] - day).abs() <= pd.Timedelta(days=1)]
    if folder:
        c = c[c["folder"] == folder]
    h, a = norm(home), norm(away)
    best, hit = 0.0, None
    for r in c.itertuples():
        s = min(sim(h, norm(r.home)), sim(a, norm(r.away)))
        if s > best:
            best, hit = s, r
    return hit if best >= (0.6 if folder else 0.8) else None


def settle(log: dict, now: float) -> int:
    res, n = results(), 0
    for r in log.values():
        if r["result"] is not None or r["kickoff"] > now - 2.5 * 3600:
            continue
        hit = find_result(res, r.get("folder"), r["home"], r["away"], r["kickoff"])
        half = r.get("scope") == "first_half"
        if hit is not None:
            h, a = (hit.ht_home, hit.ht_away) if half else (hit.ft_home, hit.ft_away)
            if h == h and a == a:
                w, back = outcome(r["market"], r["selection"], r["line"], h, a)
                r["pnl"] = round(w * (r["price"] - 1) - (1 - w - back), 4)
                r["result"] = "win" if r["pnl"] > 0 else "push" if r["pnl"] == 0 else "lose"
                n += 1
                continue
        if r["kickoff"] < now - 14 * 86400:
            r["result"] = "void"        # no score after two weeks: postponed, or no half-time score kept
    return n


# --------------------------------------------------------------- logging

def _split(match_id: str):
    m = re.match(r"[A-Z]+_(\d{8}T\d{4})_(.*)_vs_(.*)$", str(match_id))
    if not m:
        return None
    ko = pd.Timestamp(m.group(1), tz="UTC").timestamp()
    return ko, m.group(2).replace("-", " "), m.group(3).replace("-", " ")


def log_early(log: dict, now: float) -> int:
    """Each game is looked at once, the first time it is listed. The very first run
    only notes what is already listed, since those prices are not first prices."""
    try:
        seen, seeding = json.loads(SEEN.read_text()), False
    except (OSError, ValueError):
        seen, seeding = {}, True
    new = 0
    for folder, f in _files("odds_markets"):
        try:
            d = pd.read_csv(f, dtype={"line": str}, low_memory=False)
        except (OSError, ValueError):
            continue
        meta = {e: _split(m) for e, m in d.drop_duplicates("event_id")[["event_id", "match_id"]].itertuples(index=False)}
        fresh = [e for e, m in meta.items() if e not in seen and m and m[0] > now]
        seen.update({e: int(now) for e in fresh})
        if seeding or not fresh:
            continue
        v = value_table(d[d["event_id"].isin(fresh)])
        if v.empty:
            continue
        v = v[v["odds"] <= PRICE_MAX]
        take = v[v["ev"] >= EV_EARLY].assign(kind="early")
        ctl = v[v["ev"].between(-0.10, -0.05)].copy()
        ctl["far"] = (ctl["ev"] + 0.075).abs()
        ctl = ctl.sort_values("far").drop_duplicates("event_id").assign(kind="early control")
        for r in pd.concat([take, ctl]).itertuples():
            ko, home, away = meta[r.event_id]
            k = f"{r.event_id}|{r.market}|{r.scope}|{r.L}|{r.selection}|{r.kind}"
            log[k] = {"key": k, "kind": r.kind, "event": r.event_id, "folder": folder, "group": group(folder),
                      "home": home, "away": away, "kickoff": ko, "market": r.market, "scope": r.scope,
                      "line": float(r.L), "selection": r.selection, "book": r.bookmaker, "price": float(r.odds),
                      "fair": round(1 / r.p, 3), "ev": round(r.ev, 4), "books": int(r.n), "t": int(now), "result": None}
            new += 1
    SEEN.parent.mkdir(exist_ok=True)
    SEEN.write_text(json.dumps({e: t for e, t in seen.items() if t > now - 120 * 86400}))
    if seeding:
        print(f"  combos: first run, {len(seen)} listed game(s) noted; bets start with the next new game")
    return new


def log_combo(log: dict, now: float) -> int:
    try:
        pp = json.loads((ROOT / "reports" / "paddypower.json").read_text()).get("events") or {}
        pin = json.loads((ROOT / "reports" / "pinnacle.json").read_text()).get("events") or {}
    except (OSError, ValueError):
        return 0
    new = 0
    for fid, e in pp.items():
        q = pin.get(fid)
        if not e.get("combo") or not q or e.get("kickoff", 0) <= now:
            continue
        if abs(e.get("fetchedAt", 0) - q.get("fetchedAt", 0)) > 6 * 3600:
            continue                    # the two prices must be from about the same time
        import market_prices
        split = market_prices._split_event(q.get("name", ""))
        pps = market_prices._split_event(e.get("name", ""))
        if not split or not pps or min(sim(norm(split[0]), norm(pps[0])), sim(norm(split[1]), norm(pps[1]))) < 0.6:
            continue                    # home and away must be the same way round
        L = q.get("lines") or []
        res = {x["over"]: x["p"] for x in L if x["stat"] == "Result"}
        tot = [(abs(x["line"] - 2.5), x["line"], x["p"]) for x in L
               if x["stat"] == "Goals" and x["scope"] == "match" and x["over"] is True]
        if "home" not in res or "away" not in res or not tot:
            continue
        _, line, over = min(tot)
        fair = combo_fair(res["home"], res["away"], line, over)
        for c in e["combo"]:
            p = fair.get((c["kind"], c["pick"]))
            if not p or c["price"] > PRICE_MAX:
                continue
            ev = p * c["price"] - 1
            kind = "combo" if ev >= EV_COMBO else "combo control" if ev <= -EV_COMBO else None
            k = f"{fid}|{c['kind']}|{c['pick']}"
            if not kind or any(k + "|" + z in log for z in ("combo", "combo control")):
                continue
            log[k + "|" + kind] = {"key": k + "|" + kind, "kind": kind, "event": fid, "folder": None,
                                   "group": q.get("league"), "home": split[0], "away": split[1],
                                   "kickoff": e["kickoff"], "market": c["kind"], "scope": "full_time", "line": 0.0,
                                   "selection": c["pick"], "book": "Paddy Power", "price": c["price"],
                                   "fair": round(1 / p, 3), "ev": round(ev, 4), "t": int(now), "result": None}
            new += 1
    return new


# ---------------------------------------------------------------- report

def _row(name: str, rows: list[dict]) -> str:
    done = [r for r in rows if r["result"] in ("win", "lose", "push")]
    open_n = sum(r["result"] is None for r in rows)
    if not done:
        return f"| {name} | 0 | | | | {open_n} |"
    by = {}
    for r in done:
        g = by.setdefault(r["event"], [0.0, 0])
        g[0] += r["pnl"]
        g[1] += 1
    P, N = np.array([v[0] for v in by.values()]), np.array([v[1] for v in by.values()])
    ix = np.random.default_rng(0).integers(0, len(P), (2000, len(P)))
    q = P[ix].sum(1) / N[ix].sum(1)
    rng = f"{np.percentile(q, 5):+.0%} to {np.percentile(q, 95):+.0%}" if len(P) >= 10 else "too few"
    return f"| {name} | {len(done)} | {len(P)} | {P.sum() / N.sum():+.1%} | {rng} | {open_n} |"


def write_report(log: dict) -> None:
    rows, head = list(log.values()), "| | Bets | Games | Return | 90% range | Open |"
    rule = "|---|---|---|---|---|---|"
    of = lambda k: [r for r in rows if r["kind"] == k]  # noqa: E731
    out = ["# Price trials: lower leagues and combinations", "",
           f"Regenerated by `combos.py`, {time.strftime('%d %b %Y %H:%M')}. Rules frozen {FROZEN}, nothing staked. "
           "Judge EARLY at 1,950 settled bets and COMBO at 300, by the range and not the middle. "
           "If a rule does no better than its control, it is dead.", "", head, rule,
           _row("EARLY: first listed price 3%+ over the other books", of("early")),
           _row("Control: best price 5 to 10% under", of("early control")),
           _row("COMBO: Paddy Power 5%+ over Pinnacle's goals model", of("combo")),
           _row("Control: 5%+ under", of("combo control")), "",
           "## EARLY by league group", "", head, rule]
    out += [_row(g, [r for r in of("early") if r["group"] == g]) for g in sorted({r["group"] for r in of("early")})]
    out += ["", "## EARLY by market", "", head, rule]
    out += [_row(m.replace("_", " "), [r for r in of("early") if r["market"] == m])
            for m in sorted({r["market"] for r in of("early")})]
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    now = time.time()
    log = {}
    if LOG.exists():
        for ln in LOG.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
                log[r["key"]] = r
            except (ValueError, KeyError):
                continue
    got = new = 0
    if "report" not in argv:
        try:
            got = fetch()
        except Exception as exc:  # noqa: BLE001 - settle on what is held, but log nothing off old files
            print(f"  combos: feed not fetched ({type(exc).__name__}); no new bets this run")
        else:
            new += log_early(log, now)
        new += log_combo(log, now)
    done = settle(log, now)
    LOG.parent.mkdir(exist_ok=True)
    LOG.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in log.values()), encoding="utf-8")
    write_report(log)
    print(f"  combos: {got} file(s) refreshed, {new} new bet(s), {done} settled, {len(log)} logged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
