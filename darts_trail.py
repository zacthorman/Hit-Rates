"""The darts paper trail (28 Dec 2026): every chosen line, logged before the
match at the Betfair price then, and settled from the result.

    python darts_trail.py                     # print the record
    python darts_trail.py --result 123 4-2    # settle one by hand (first-listed player first)

The rule is darts_lines.main_lines()'s pick and is frozen as of FROZEN: the
favourite to win at 70% or less, else his handicap where the exchange has it at
45% to 70%, else no bet. Each match is logged once, inside WINDOW_HOURS of the
start, and never changed afterwards, so the record cannot be tidied up later.
Returns are one unit a bet at Betfair's back price less 2% commission.
Judge at 300 bets, by the range. Written by report.py on every darts build.
"""
from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOG = ROOT / "darts_trail" / "log.jsonl"
FROZEN = "2026-12-28"
WINDOW_HOURS = 36
COMMISSION = 0.02
JUDGE_AT = 300


def load(path: Path = LOG) -> list[dict]:
    try:
        return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    except OSError:
        return []


def save(rows: list[dict], path: Path = LOG) -> None:
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    tmp.replace(path)


def won(row: dict, sa: int, sb: int) -> bool:
    diff = (sa - sb) if row["side"] == 0 else (sb - sa)
    return diff > (row.get("line") or 0)


def profit(row: dict) -> float | None:
    if row.get("result") not in ("won", "lost") or not row.get("price"):
        return None
    return (row["price"] - 1) * (1 - COMMISSION) if row["result"] == "won" else -1.0


def add(rows: list[dict], fixtures: list[dict], now: float) -> int:
    """Log the pick on each match about to start that is not in the log yet."""
    held = {r["id"] for r in rows if r.get("src") != "extra"}
    n = 0
    for f in fixtures:
        fx, d, T = f.get("fixture") or {}, f.get("dartsLines") or {}, f.get("teams") or []
        ko = fx.get("kickoff") or 0
        if fx.get("id") in held or len(T) != 2 or not now < ko < now + WINDOW_HOURS * 3600:
            continue
        x = next((q for q in d.get("lines") or [] if q.get("pick")), None)
        if not x or not x.get("back"):
            continue
        rows.append({"id": fx["id"], "logged": round(now), "kickoff": ko, "match": f"{T[0]['name']} v {T[1]['name']}",
                     "label": x["label"], "kind": x["kind"], "side": x["side"], "line": x.get("line") or 0,
                     "p": x["p"], "fair": x["fair"], "take": x["take"], "price": x["back"], "src": "rule"})
        n += 1
    return n


def settle(rows: list[dict], matches: list[dict]) -> int:
    done = {m["id"]: m for m in matches if m.get("status") == "finished"
            and isinstance(m.get("sa"), int) and isinstance(m.get("sb"), int)}
    n = 0
    for r in rows:
        m = done.get(r["id"])
        if r.get("result") or not m or r.get("side") is None:
            continue
        r["score"] = f"{m['sa']}-{m['sb']}"
        r["result"] = "won" if won(r, m["sa"], m["sb"]) else "lost"
        n += 1
    return n


def summary(rows: list[dict]) -> dict:
    rule = [r for r in rows if r.get("src") != "extra"]
    pl = [p for p in map(profit, rule) if p is not None]
    out = {"frozen": FROZEN, "judge": JUDGE_AT, "bets": len(pl), "won": sum(p > 0 for p in pl),
           "open": sum(1 for r in rule if not r.get("result")), "units": round(sum(pl), 2),
           "roi": round(sum(pl) / len(pl), 4) if pl else None, "range": None}
    if len(pl) >= 20:                   # a range off a handful of bets means nothing
        rng = random.Random(1)
        s = sorted(sum(rng.choices(pl, k=len(pl))) / len(pl) for _ in range(2000))
        out["range"] = [round(s[100], 3), round(s[1899], 3)]
    out["rows"] = [dict({k: r.get(k) for k in ("kickoff", "match", "label", "price", "score", "result", "src")},
                        profit=None if profit(r) is None else round(profit(r), 2))
                   for r in sorted(rows, key=lambda r: -r["kickoff"])[:60]]
    return out


def update(fixtures: list[dict], matches: list[dict], path: Path = LOG, now: float | None = None) -> dict:
    rows = load(path)
    if add(rows, fixtures, time.time() if now is None else now) + settle(rows, matches):
        save(rows, path)
    return summary(rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--result", nargs=2, metavar=("ID", "SCORE"))
    args = ap.parse_args()
    rows = load()
    if args.result:
        sa, sb = map(int, args.result[1].split("-"))
        settle(rows, [{"id": int(args.result[0]), "status": "finished", "sa": sa, "sb": sb}])
        save(rows)
    s = summary(rows)
    print(f"{s['bets']} settled, {s['won']} won, {s['units']:+.2f} units, {s['open']} open")
    for r in s["rows"]:
        print(f"  {r['match']:45} {r['label']:32} {r['price'] or '-'} {r['score'] or ''} {r['result'] or 'open'}")


if __name__ == "__main__":
    main()
