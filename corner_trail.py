"""The corner paper trail (3 Dec 2026): a team's corners from where its play goes.

Research (Claude outputs/Hit Rates Paper Trail - 2026-12-03.md): adding a team's
touches in the opposition box, its dribbles, the opponent's box touches allowed and
the opponent's clearances to the usual corner averages improved corner forecasts on
1,400 unseen games (+17 log-likelihood per 1,000, 90% range +3.9 to +30.1). Crosses
on their own added nothing. On 6,770 priced team corner lines, bets the averages-only
model rated 5%+ value lost 10.8%; the same with the trail made +3.8% (range -7% to
+15%): better, not proven.

This file does three things on every publish:

  1. fits both models (averages only, and averages plus the trail) on every past
     league game in the reports,
  2. writes reports/corner_trail.json: each upcoming game's expected corners from
     both, with the drivers and how they rank in the league, for the match page,
  3. runs a frozen live trial (rules fixed 3 Dec 2026): every Paddy Power or bet365
     team corner line the trail model rates 5%+ value at 4.0 or shorter is logged
     once, at the price then, as is every line the averages-only model rates the
     same (the control). Results settle from the team log; CORNER_TRAIL.md has the
     record. Judge at 300 live bets, by the range, not the middle.

    python corner_trail.py
"""
from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
OUT = ROOT / "reports" / "corner_trail.json"
LOG = ROOT / "corner_trail" / "log.jsonl"
REPORT = ROOT / "CORNER_TRAIL.md"
FROZEN = "2026-12-03"

LEAGUES = {"Premier League", "Championship", "LaLiga", "Serie A", "Bundesliga", "Ligue 1"}
WINDOW, MIN_GAMES = 10, 6
EV_MIN, PRICE_MAX = 0.05, 4.0
BASE = ["own_corners", "opp_conceded"]
TRAIL = ["own_box", "own_dribbles", "opp_box_allowed", "opp_clearances"]
LABEL = {"own_box": "touches in the opposition box", "own_dribbles": "successful dribbles",
         "opp_box_allowed": "box touches the opponent allows", "opp_clearances": "clearances by the opponent"}
NEED = ["Corner kicks", "Touches in penalty area", "Dribbles", "Clearances"]


def _rows(entries) -> pd.DataFrame:
    rows = []
    for entry, _m in entries:
        for team, recs in zip(entry.get("teams") or [], entry.get("records") or []):
            for r in recs or []:
                if r.get("competition") not in LEAGUES:
                    continue
                st, ag = (r.get("stats") or {}).get("ALL") or {}, (r.get("against") or {}).get("ALL") or {}
                row = {"comp": r["competition"], "tid": team.get("id"), "oid": r.get("opponent_id"),
                       "mid": r.get("id"), "date": r.get("date"), "home": 1.0 if r.get("venue") == "home" else 0.0}
                for k in NEED:
                    row["f_" + k], row["a_" + k] = st.get(k), ag.get(k)
                rows.append(row)
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows).drop_duplicates(["tid", "mid"])
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values("date").reset_index(drop=True)


def _features(df: pd.DataFrame) -> pd.DataFrame:
    """Each row's pre-game averages (shifted, so nothing from the game itself)."""
    def roll(col):
        return df.groupby("tid")[col].transform(lambda x: x.shift(1).rolling(WINDOW, min_periods=MIN_GAMES).mean())
    df = df.copy()
    df["own_corners"], df["own_box"] = roll("f_Corner kicks"), roll("f_Touches in penalty area")
    df["own_dribbles"] = roll("f_Dribbles")
    df["_conc"], df["_box_allowed"], df["_clear"] = roll("a_Corner kicks"), roll("a_Touches in penalty area"), roll("f_Clearances")
    opp = df[["tid", "mid", "_conc", "_box_allowed", "_clear"]].rename(
        columns={"tid": "oid", "_conc": "opp_conceded", "_box_allowed": "opp_box_allowed", "_clear": "opp_clearances"})
    return df.merge(opp, on=["oid", "mid"], how="left")


def _latest(df: pd.DataFrame, tid) -> dict:
    """A team's averages going into its next game: its last WINDOW league games."""
    d = df[df["tid"] == tid].tail(WINDOW)
    if len(d) < MIN_GAMES:
        return {}
    return {"corners": d["f_Corner kicks"].mean(), "box": d["f_Touches in penalty area"].mean(),
            "dribbles": d["f_Dribbles"].mean(), "conceded": d["a_Corner kicks"].mean(),
            "box_allowed": d["a_Touches in penalty area"].mean(), "clearances": d["f_Clearances"].mean()}


def _design(d: pd.DataFrame, cols: list[str], comps: list[str]) -> np.ndarray:
    X = [np.ones(len(d)), d["home"].to_numpy(float)]
    X += [np.log(np.clip(d[c].to_numpy(float), 0.1, None)) for c in cols]
    X += [(d["comp"] == c).to_numpy(float) for c in comps[1:]]
    return np.column_stack(X)


def _poisson(X: np.ndarray, y: np.ndarray, ridge: float = 1e-6) -> np.ndarray:
    """Poisson regression by iteratively reweighted least squares."""
    b = np.zeros(X.shape[1])
    b[0] = math.log(max(y.mean(), 0.1))
    for _ in range(60):
        eta = np.clip(X @ b, -10, 10)
        mu = np.exp(eta)
        z = eta + (y - mu) / mu
        A = X.T @ (X * mu[:, None]) + ridge * np.eye(X.shape[1])
        nb = np.linalg.solve(A, X.T @ (mu * z))
        if np.max(np.abs(nb - b)) < 1e-8:
            return nb
        b = nb
    return b


def _fit(df: pd.DataFrame, cols: list[str], comps: list[str]):
    d = df.dropna(subset=["f_Corner kicks"] + cols)
    X, y = _design(d, cols, comps), d["f_Corner kicks"].to_numpy(float)
    b = _poisson(X, y)
    mu = np.exp(X @ b)
    alpha = max(1e-3, float((((y - mu) ** 2 - mu) / mu ** 2).mean()))
    return b, alpha


def _live_test(df: pd.DataFrame, comps: list[str]) -> dict:
    """Re-run the test on every publish: fit both models on the earlier 60% of dates,
    score the later 40%. The page shows the result and hides the card if the trail
    stops beating the averages (lower end of the 90% range at or below zero)."""
    d = df.dropna(subset=["f_Corner kicks"] + BASE + TRAIL)
    cut = d["date"].quantile(0.6)
    tr, te = d[d["date"] < cut], d[d["date"] >= cut]
    if len(tr) < 300 or len(te) < 200:
        return {}
    ll = {}
    for name, cols in (("avg", BASE), ("trail", BASE + TRAIL)):
        b = _poisson(_design(tr, cols, comps), tr["f_Corner kicks"].to_numpy(float))
        mu = np.exp(_design(te, cols, comps) @ b)
        y = te["f_Corner kicks"].to_numpy(float)
        ll[name] = y * np.log(mu) - mu
    gain = ll["trail"] - ll["avg"]
    g = pd.Series(gain, index=te["mid"].to_numpy()).groupby(level=0).sum().to_numpy()
    idx = np.random.default_rng(0).integers(0, len(g), (2000, len(g)))
    bs = g[idx].sum(1) / len(te) * 1000
    return {"n": int(len(te)), "matches": int(te["mid"].nunique()), "gain": round(float(gain.mean() * 1000), 1),
            "lo": round(float(np.percentile(bs, 5)), 1), "hi": round(float(np.percentile(bs, 95)), 1)}


def _p_over(mu: float, line: float, alpha: float) -> float:
    """Chance of more than `line` corners: negative binomial with mean mu and dispersion alpha."""
    n = 1 / alpha
    q = n / (n + mu)
    cdf = sum(math.exp(math.lgamma(k + n) - math.lgamma(n) - math.lgamma(k + 1) + n * math.log(q) + k * math.log(1 - q))
              for k in range(int(math.floor(line)) + 1))
    return float(max(0.0, 1 - cdf))


def _pct(values: pd.Series, v: float) -> float:
    s = np.sort(values.dropna().to_numpy())
    return float(np.searchsorted(s, v) / len(s)) if len(s) else 0.5


def _team_lines(event_ids: set) -> list[dict]:
    """Corner lines from the team log (pplog/team-*.jsonl) for these events, latest row per line."""
    out = {}
    for path in sorted((ROOT / "pplog").glob("team-*.jsonl")):
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("stat") != "Corner kicks" or r.get("scope") not in ("home", "away"):
                    continue
                if event_ids and r.get("event_id") not in event_ids:
                    continue
                key = (r["event_id"], r["scope"], r.get("line"), bool(r.get("over")), r.get("book") or "PP")
                out[key] = r
    return list(out.values())


def _boot(rows: list[dict]) -> tuple[float, float]:
    by = {}
    for r in rows:
        g = by.setdefault(r["event_id"], [0.0, 0])
        g[0] += r["pnl"]
        g[1] += 1
    if not by:
        return float("nan"), float("nan")
    P, N = np.array([v[0] for v in by.values()]), np.array([v[1] for v in by.values()])
    idx = np.random.default_rng(0).integers(0, len(P), (2000, len(P)))
    r = P[idx].sum(1) / N[idx].sum(1)
    return float(np.percentile(r, 5)), float(np.percentile(r, 95))


def main() -> int:
    import make_index
    now = time.time()
    entries = []
    for path in sorted((ROOT / "reports").glob("*.html")):
        if path.name.startswith("pick-"):
            continue
        for e, m in make_index.read_entries(path):
            if ((e.get("fixture") or {}).get("sport") or "football") == "football":
                entries.append((e, m))
    df = _rows(entries)
    if df.empty:
        print("  corner_trail.json not written: no league records")
        return 1
    df = _features(df)
    comps = sorted(df["comp"].unique())
    b0, a0 = _fit(df, BASE, comps)
    b1, a1 = _fit(df, BASE + TRAIL, comps)

    events, seen = {}, set()
    for e, m in entries:
        if m["id"] in seen or m["competition"] not in LEAGUES or m["kickoff"] < now - 3 * 3600:
            continue
        seen.add(m["id"])
        teams = e.get("teams") or []
        if len(teams) < 2:
            continue
        L = [_latest(df, t.get("id")) for t in teams[:2]]
        if not all(L):
            continue
        sides = []
        for i in (0, 1):
            me, op = L[i], L[1 - i]
            row = pd.DataFrame([{"comp": m["competition"], "home": 1.0 if i == 0 else 0.0,
                                 "own_corners": me["corners"], "opp_conceded": op["conceded"],
                                 "own_box": me["box"], "own_dribbles": me["dribbles"],
                                 "opp_box_allowed": op["box_allowed"], "opp_clearances": op["clearances"]}])
            mu0 = float(np.exp(_design(row, BASE, comps) @ b0)[0])
            mu1 = float(np.exp(_design(row, BASE + TRAIL, comps) @ b1)[0])
            lg = df[df["comp"] == m["competition"]]
            drivers = [
                {"key": "own_box", "team": i, "value": round(me["box"], 1), "pct": round(_pct(lg["own_box"], me["box"]), 3)},
                {"key": "own_dribbles", "team": i, "value": round(me["dribbles"], 1), "pct": round(_pct(lg["own_dribbles"], me["dribbles"]), 3)},
                {"key": "opp_box_allowed", "team": 1 - i, "value": round(op["box_allowed"], 1), "pct": round(_pct(lg["opp_box_allowed"], op["box_allowed"]), 3)},
                {"key": "opp_clearances", "team": 1 - i, "value": round(op["clearances"], 1), "pct": round(_pct(lg["opp_clearances"], op["clearances"]), 3)},
            ]
            for dv in drivers:
                dv["label"] = LABEL[dv["key"]]
                # What this driver does to the trail model's number against a league-typical value.
                coef = b1[2 + len(BASE) + TRAIL.index(dv["key"])]
                typical = float(np.exp(np.log(np.clip(lg[dv["key"]].dropna(), 0.1, None)).mean()))
                dv["effect"] = round(float(np.exp(coef * (math.log(max(dv["value"], 0.1)) - math.log(typical))) - 1), 3)
            sides.append({"team": teams[i].get("name"), "mu_trail": round(mu1, 2), "mu_avg": round(mu0, 2),
                          "drivers": drivers})
        events[str(m["id"])] = sides
    test = _live_test(df, comps)
    OUT.write_text(json.dumps({"generated": now, "alpha": round(a1, 4), "test": test, "events": events}, ensure_ascii=False),
                   encoding="utf-8")

    # ---------------------------------------------------------------- live trial
    LOG.parent.mkdir(exist_ok=True)
    logged = {}
    if LOG.exists():
        for ln in LOG.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
                logged[r["key"]] = r
            except (ValueError, KeyError):
                continue
    upcoming = {int(k) for k in events}
    lines = _team_lines(set(upcoming) | {r["event_id"] for r in logged.values() if r.get("result") is None})
    kick = {m["id"]: m["kickoff"] for _e, m in entries}
    # Settle what is logged, then take at most one new bet per team, model and game:
    # the line with the most value, so one game cannot fill the trial with near copies.
    for r in lines:
        if r.get("result") not in ("win", "lose", "void"):
            continue
        key_base = f"{r['event_id']}|{r['scope']}|{r.get('line')}|{'o' if r.get('over') else 'u'}|{r.get('book') or 'PP'}"
        for kind in ("trail", "control"):
            old = logged.get(key_base + "|" + kind)
            if old and old.get("result") is None:
                old["result"] = r["result"]
    taken = {(v["event_id"], v["side"], v["kind"]) for v in logged.values() if "side" in v}
    best = {}
    for r in lines:
        eid, side = r["event_id"], (0 if r["scope"] == "home" else 1)
        price = (r.get("last") or {}).get("price") or (r.get("first") or {}).get("price")
        ev = events.get(str(eid))
        if not ev or not price or price > PRICE_MAX or kick.get(eid, 0) <= now or r.get("result"):
            continue
        for kind, mu_key, alpha in (("trail", "mu_trail", a1), ("control", "mu_avg", a0)):
            if (eid, side, kind) in taken:
                continue
            po = _p_over(ev[side][mu_key], r["line"], alpha)
            p = po if r.get("over") else 1 - po
            value = p * price - 1
            if value < EV_MIN:
                continue
            k = (eid, side, kind)
            if k not in best or value > best[k][0]:
                best[k] = (value, r, p, price, ev[side][mu_key])
    new = 0
    for (eid, side, kind), (value, r, p, price, mu) in best.items():
        key = f"{eid}|{r['scope']}|{r.get('line')}|{'o' if r.get('over') else 'u'}|{r.get('book') or 'PP'}|{kind}"
        logged[key] = {"key": key, "kind": kind, "event_id": eid, "side": side, "team": events[str(eid)][side]["team"],
                       "line": r["line"], "over": bool(r.get("over")), "book": r.get("book") or "PP", "price": price,
                       "p": round(p, 4), "value": round(value, 4), "mu": mu, "t": now, "kickoff": kick.get(eid),
                       "result": None}
        new += 1
    LOG.write_text("".join(json.dumps(v, ensure_ascii=False) + "\n" for v in logged.values()), encoding="utf-8")

    out = [f"# Corner paper trail: live trial", "",
           f"Regenerated by `corner_trail.py`, {time.strftime('%d %b %Y %H:%M')}. Rules frozen {FROZEN}: "
           f"a team corner line the model rates {EV_MIN:.0%}+ value at {PRICE_MAX} or shorter, logged once at the "
           "price then. Trail = averages plus box touches, dribbles, box touches allowed and the opponent's "
           "clearances; control = averages only (it lost 10.8% in the backtest). Judge at 300 bets, by the range.", "",
           "| Model | Bets | Games | Won | ROI | 90% range | Open |", "|---|---|---|---|---|---|---|"]
    for kind in ("trail", "control"):
        rows = [r for r in logged.values() if r["kind"] == kind]
        done = [dict(r, pnl=(r["price"] - 1 if r["result"] == "win" else -1.0))
                for r in rows if r["result"] in ("win", "lose")]
        open_n = sum(1 for r in rows if r["result"] is None)
        if done:
            lo, hi = _boot(done)
            roi = sum(r["pnl"] for r in done) / len(done)
            out.append(f"| {kind} | {len(done)} | {len({r['event_id'] for r in done})} | "
                       f"{sum(r['result'] == 'win' for r in done)} | {roi:+.1%} | {lo:+.0%} to {hi:+.0%} | {open_n} |")
        else:
            out.append(f"| {kind} | 0 | | | | | {open_n} |")
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"  corner_trail.json: {len(events)} game(s); trial: {new} new bet(s), {len(logged)} logged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
