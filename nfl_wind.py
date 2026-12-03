"""NFL wind and the total: a frozen live trial (3 Dec 2026).

Backtest (Claude outputs/Hit Rates Paper Trail - 2026-12-03.md, nflverse results and
closing totals, outdoor and open-roof regular-season games): with game-time wind of
10 mph or more, the under landed 53.1% in 2000-2016 (1,262 games) and 58.7% in
2017-2025 (520 games, +/-3.6), against 52.4% needed at -110. Each mph of wind took
0.18 points off the result against the closing total. Cold on its own did nothing.

The live version has to use a forecast, not the reading at kick-off, so this is the
real test. On every publish, for each NFL game in the next 48 hours at an open-air
stadium, it fetches the hourly forecast for kick-off from Open-Meteo (free, no key)
and the latest Pinnacle total from pplog/pinnacle-*.jsonl, and logs the game once:
"rule" when the forecast wind is 10 mph or more, "calm" otherwise (the comparison).
Results settle from the reports. NFL_WIND.md has the record: unders against the
52.4% a -110 price needs, and the return at Pinnacle's margin-free under price.

    python nfl_wind.py
"""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).parent
LOG = ROOT / "nfl_wind" / "log.jsonl"
WEATHER = ROOT / "reports" / "nfl_weather.json"   # read by the NFL match pages (matchdash.py)
REPORT = ROOT / "NFL_WIND.md"
FROZEN = "2026-12-03"
WIND_MIN = 10.0
HORIZON = 48 * 3600

# Home stadiums: latitude, longitude, open air. Domes and fixed or retractable
# roofs are left out (a retractable roof is usually shut in bad weather).
# Games at neutral sites (London, Germany, Mexico and so on) are not detected.
STADIUMS = {
    "Arizona Cardinals": (33.5276, -112.2626, False), "Atlanta Falcons": (33.7554, -84.4008, False),
    "Baltimore Ravens": (39.2780, -76.6227, True), "Buffalo Bills": (42.7738, -78.7870, True),
    "Carolina Panthers": (35.2258, -80.8528, True), "Chicago Bears": (41.8623, -87.6167, True),
    "Cincinnati Bengals": (39.0955, -84.5161, True), "Cleveland Browns": (41.5061, -81.6995, True),
    "Dallas Cowboys": (32.7473, -97.0945, False), "Denver Broncos": (39.7439, -105.0201, True),
    "Detroit Lions": (42.3400, -83.0456, False), "Green Bay Packers": (44.5013, -88.0622, True),
    "Houston Texans": (29.6847, -95.4107, False), "Indianapolis Colts": (39.7601, -86.1639, False),
    "Jacksonville Jaguars": (30.3239, -81.6373, True), "Kansas City Chiefs": (39.0489, -94.4839, True),
    "Las Vegas Raiders": (36.0909, -115.1833, False), "Los Angeles Chargers": (33.9535, -118.3392, False),
    "Los Angeles Rams": (33.9535, -118.3392, False), "Miami Dolphins": (25.9580, -80.2389, True),
    "Minnesota Vikings": (44.9737, -93.2581, False), "New England Patriots": (42.0909, -71.2643, True),
    "New Orleans Saints": (29.9511, -90.0812, False), "New York Giants": (40.8135, -74.0745, True),
    "New York Jets": (40.8135, -74.0745, True), "Philadelphia Eagles": (39.9008, -75.1675, True),
    "Pittsburgh Steelers": (40.4468, -80.0158, True), "San Francisco 49ers": (37.4030, -121.9700, True),
    "Seattle Seahawks": (47.5952, -122.3316, True), "Tampa Bay Buccaneers": (27.9759, -82.5033, True),
    "Tennessee Titans": (36.1665, -86.7713, True), "Washington Commanders": (38.9078, -76.8645, True),
}


def _forecast(lat: float, lon: float, kickoff: float) -> dict | None:
    """Wind, gusts and temperature forecast for the kick-off hour, or None."""
    try:
        import requests
        r = requests.get("https://api.open-meteo.com/v1/forecast", timeout=20, params={
            "latitude": lat, "longitude": lon, "hourly": "wind_speed_10m,wind_gusts_10m,temperature_2m",
            "wind_speed_unit": "mph", "temperature_unit": "fahrenheit", "timezone": "UTC", "forecast_days": 7})
        r.raise_for_status()
        h = r.json().get("hourly") or {}
    except Exception as exc:  # noqa: BLE001
        print(f"  nfl_wind: no forecast ({type(exc).__name__})")
        return None
    want = datetime.fromtimestamp(round(kickoff / 3600) * 3600, tz=timezone.utc).strftime("%Y-%m-%dT%H:00")
    times = h.get("time") or []
    if want not in times:
        return None
    i = times.index(want)
    pick = lambda k: (h.get(k) or [None] * len(times))[i]  # noqa: E731
    return {"wind": pick("wind_speed_10m"), "gust": pick("wind_gusts_10m"), "temp": pick("temperature_2m")}


def _pinnacle_totals() -> dict:
    """Latest Pinnacle game snapshot per fixture id: total and margin-free chance of the over."""
    out = {}
    for path in sorted((ROOT / "pplog").glob("pinnacle-*.jsonl")):
        with open(path, encoding="utf-8") as f:
            for ln in f:
                try:
                    r = json.loads(ln)
                except ValueError:
                    continue
                if r.get("kind") != "game" or r.get("sport") != "american-football" or r.get("total") is None:
                    continue
                key = str(r.get("fid"))
                if key not in out or r.get("t", 0) >= out[key].get("t", 0):
                    out[key] = r
    return out


def main() -> int:
    import make_index
    now = time.time()
    entries, finals = [], {}
    for path in sorted((ROOT / "reports").glob("*.html")):
        if path.name.startswith("pick-"):
            continue
        for e, m in make_index.read_entries(path):
            if ((e.get("fixture") or {}).get("sport") or "") != "american-football":
                continue
            entries.append((e, m))
            for recs in e.get("records") or []:
                for r in recs or []:
                    if r.get("goals_for") is not None and r.get("goals_against") is not None:
                        finals[str(r.get("id"))] = r["goals_for"] + r["goals_against"]
    LOG.parent.mkdir(exist_ok=True)
    logged = {}
    if LOG.exists():
        for ln in LOG.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(ln)
                logged[r["id"]] = r
            except (ValueError, KeyError):
                continue
    for r in logged.values():        # settle
        if r.get("result") is None and r["id"] in finals:
            tot = finals[r["id"]]
            r["final"] = tot
            r["result"] = "push" if tot == r["total"] else ("win" if tot < r["total"] else "lose")
    pins, new, weather, done = _pinnacle_totals(), 0, {}, set()
    for _e, m in entries:
        fid = str(m["id"])
        st = STADIUMS.get(m["home"])
        if fid in done or not st or not (now < m["kickoff"] <= now + 7 * 86400):
            continue
        done.add(fid)
        if not st[2]:
            weather[fid] = {"open": False}
            continue
        fc = _forecast(st[0], st[1], m["kickoff"])
        if not fc or fc["wind"] is None:
            continue
        weather[fid] = dict(fc, open=True, hours=round((m["kickoff"] - now) / 3600))
        pin = pins.get(fid)
        if fid in logged or not pin or m["kickoff"] > now + HORIZON:
            continue
        logged[fid] = {"id": fid, "game": f"{m['away']} at {m['home']}", "kickoff": m["kickoff"], "t": now,
                       "kind": "rule" if fc["wind"] >= WIND_MIN else "calm", "wind": fc["wind"], "gust": fc["gust"],
                       "temp": fc["temp"], "total": pin["total"], "p_over": pin.get("p_over"), "result": None}
        new += 1
    LOG.write_text("".join(json.dumps(v) + "\n" for v in logged.values()), encoding="utf-8")
    WEATHER.write_text(json.dumps({"generated": now, "events": weather}), encoding="utf-8")
    out = ["# NFL wind and the total: live trial", "",
           f"Regenerated by `nfl_wind.py`, {time.strftime('%d %b %Y %H:%M')}. Rules frozen {FROZEN}: open-air "
           f"games, forecast wind at kick-off {WIND_MIN:.0f} mph or more, back the under at Pinnacle's total. "
           "Calm games are logged as the comparison. A -110 price needs 52.4% of unders; the return is at "
           "Pinnacle's margin-free under price. Backtest with actual game-time wind (not forecasts): 53.1% of "
           "1,262 games in 2000-16, 58.7% of 520 in 2017-25, 54.8% pooled; only 49% of 104 in 2024-25.", "",
           "| Group | Games | Unders | Under % | Return at Pinnacle's fair price | Pushes | Open |", "|---|---|---|---|---|---|---|"]
    for kind in ("rule", "calm"):
        rows = [r for r in logged.values() if r["kind"] == kind]
        done = [r for r in rows if r["result"] in ("win", "lose")]
        wins = sum(r["result"] == "win" for r in done)
        pnl = [((1 / (1 - r["p_over"])) - 1 if r["result"] == "win" else -1.0) for r in done if r.get("p_over")]
        roi = f"{sum(pnl) / len(pnl):+.1%}" if pnl else ""
        pct = f"{wins / len(done):.1%}" if done else ""
        out.append(f"| {kind} | {len(done)} | {wins} | {pct} | {roi} | "
                   f"{sum(r['result'] == 'push' for r in rows)} | {sum(r['result'] is None for r in rows)} |")
    REPORT.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"  nfl_wind: {new} new game(s), {len(logged)} logged")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
