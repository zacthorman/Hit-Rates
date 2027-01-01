#!/usr/bin/env python3
"""Pull confirmed line-ups about an hour before kick-off, then publish.

Run by launchd every 15 minutes (com.zacthorman.lineups.plist). Almost every
run does nothing: it only acts when a big-league fixture kicks off in the next
20 to 80 minutes and its confirmed XI is not in the report yet. Once a fixture
has its confirmed line-up it is never fetched again.

Big games only: the leagues in update.json plus the Nations League, the NFL
(inactives) and MLB (batting orders and starting pitchers). Darts has no
line-up to pull, so darts.html is skipped. It never publishes unless
something actually changed.

Line-ups run even while the nightly build is going (31 Oct 2026). They used
to wait for it, and on 31 Oct the build re-published Thursday's leftovers
for five hours and then rebuilt the leagues, so every 3pm Saturday XI was
skipped. While the build runs only the background price jobs are held back;
the line-ups themselves are fetched and published as usual (publish.sh
queues the publishes). If the build later rewrites a report before kick-off
without the XI, the next tick inside the window puts it back.
"""
from __future__ import annotations

import glob
import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
import pagedata

ROOT = Path(__file__).parent
LOG = ROOT / "lineups_auto.log"
SKIP = {"darts.html"}
WINDOW = (5 * 60, 80 * 60)
# NFL inactives are announced 90 minutes before kick-off.
NFL_WINDOW = (15 * 60, 95 * 60)
# MLB batting orders and the starting pitcher are posted anywhere from about
# four hours to one hour before first pitch, so the window opens early and
# the 15-minute retry catches it whenever it lands.
MLB_WINDOW = (15 * 60, 240 * 60)


def window(entry):
    sport = entry["fixture"].get("sport") or "football"
    if sport == "american-football":
        return NFL_WINDOW
    if sport == "baseball":
        return MLB_WINDOW
    return WINDOW


def say(msg: str) -> None:
    line = f"{datetime.now():%Y-%m-%d %H:%M:%S}  {msg}"
    print(line)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def due():
    """{report path: payload} for reports with a fixture needing its XI now."""
    now = time.time()
    out = {}
    for f in sorted(glob.glob(str(ROOT / "reports" / "*.html"))):
        name = Path(f).name
        if name.startswith("pick-") or name in SKIP:
            continue
        text = Path(f).read_text(encoding="utf-8")
        m = pagedata.search(text)
        if not m:
            continue
        payload = json.loads(m.group(1))
        for entry in payload.get("fixtures", []):
            ko = entry["fixture"].get("kickoff") or 0
            w = window(entry)
            if w[0] < ko - now < w[1] and not (entry.get("lineups") or {}).get("confirmed"):
                out[Path(f)] = payload
                break
    return out


# ------------------------------------------------------------ prices refresh
# 27 Oct 2026: Paddy Power's lines used to arrive only with the morning build,
# so the evening's NBA list meant running the price fetch by hand. Now, between
# PRICE_HOURS, every PRICE_EVERY hours, if Paddy has games to fetch (not
# locked out, cap not spent), this runs publish.sh: it fetches the next batch
# of games, logs every line, logs and settles the best selections, rebuilds
# tonight.html and pushes the site. Then a Mac notification lists the
# selections that are new since the last one.
PRICE_EVERY = 2.0 * 3600
PRICE_HOURS = (11, 23)          # local hours, start inclusive, end exclusive
PRICE_MARK = ROOT / "cache" / ".prices_refresh"
NOTIFIED = ROOT / "selections" / "notified.json"


def prices_due() -> bool:
    if not (PRICE_HOURS[0] <= datetime.now().hour < PRICE_HOURS[1]):
        return False
    if PRICE_MARK.exists() and time.time() - PRICE_MARK.stat().st_mtime < PRICE_EVERY:
        return False
    try:
        import paddypower_prices as pp
        st = pp.load_state()
        if pp.blocked(st):
            # Paddy paused: Betfair Sportsbook stands in (betfair_sb_prices.py).
            from pathlib import Path as _P
            bst = json.loads((_P(pp.ROOT) / "cache" / "betfair_sb_state.json").read_text()) \
                if (_P(pp.ROOT) / "cache" / "betfair_sb_state.json").exists() else {}
            if (_P(pp.ROOT) / ".betfair_sb_off").exists() or bst.get("lockoutUntil", 0) > time.time():
                # 28 Dec 2026: during a Paddy lockout (not the off switch) the job still
                # runs, so the exchange and Pinnacle prices, the game state and Tonight
                # keep moving. On 27 Dec a 24-hour lockout meant no publish at all until
                # one was run by hand the next afternoon.
                return st.get("lockoutUntil", 0) > time.time()
            return bool(pp.candidates(st))
        left = pp.MAX_PER_DAY - pp.count_today(st)
        todo = pp.candidates(st)
        far = [c for c in todo if c[0] - time.time() >= 3 * 3600]
        close = [c for c in todo if c[0] - time.time() < 3 * 3600]
        return bool(close and left > 0) or bool(far and left > pp.RESERVE_CLOSE)
    except Exception as exc:  # noqa: BLE001
        say(f"prices check failed ({type(exc).__name__}: {exc})")
        return False


# ------------------------------------------------------------ odds job
# 30 Oct 2026: Oddschecker (Bet365, Paddy, Sky) on its own schedule. Every
# ODDS_EVERY between ODDS_HOURS, if bet365_prices.work_due() says there is
# anything to do (a game never priced, prices gone stale, games found but not
# saved, a competition page due), run bet365_prices.py; if it fetched any game,
# publish straight away (SKIP_ODDS=1, so publish.sh does not fetch them again),
# so the site always carries the prices just grabbed.
ODDS_EVERY = 40 * 60
ODDS_HOURS = (8, 23)
ODDS_MARK = ROOT / "cache" / ".odds_refresh"


def odds_due() -> bool:
    if not (ODDS_HOURS[0] <= datetime.now().hour < ODDS_HOURS[1]):
        return False
    if ODDS_MARK.exists() and time.time() - ODDS_MARK.stat().st_mtime < ODDS_EVERY:
        return False
    try:
        import bet365_prices
        return bet365_prices.work_due() > 0
    except Exception as exc:  # noqa: BLE001
        say(f"odds check failed ({type(exc).__name__}: {exc})")
        return False


# 17 Dec 2026: on 10 Dec the prices job's publish hung and never returned. The job
# kept BG_LOCK, so no odds, prices or sharp job could start and Bet365's prices
# stopped for a week, with nothing in the log to say so. After PUBLISH_TIMEOUT a
# publish is taken to be stuck: it is stopped, the job ends and the lock is free.
#
# 28 Dec 2026: two hours, not 45 minutes. On 27 Dec a publish slowed by failing
# fetches (36 minutes in the price fetches alone) was stopped at 45 minutes,
# about a minute before its push, and nothing reached the site for another 20
# hours. The usual price publish takes about 17 minutes. The push has its own
# one-minute stall limit in publish.sh, so this only has to catch a real hang.
PUBLISH_TIMEOUT = 120 * 60


def run_publish(env: dict | None = None) -> tuple[int, str]:
    """./publish.sh with a time limit: (return code, the end of its stderr). 124 = stopped."""
    import os
    import signal
    p = subprocess.Popen(["./publish.sh"], cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                         text=True, env=env, start_new_session=True)
    try:
        _, err = p.communicate(timeout=PUBLISH_TIMEOUT)
        return p.returncode, (err or "")[-300:]
    except subprocess.TimeoutExpired:
        # Its own process group, so the step that hung goes with it. TERM first: publish.sh
        # clears its lock on the way out. Then KILL for anything that ignored that.
        for sig, wait in ((signal.SIGTERM, 20), (signal.SIGKILL, 20)):
            try:
                os.killpg(p.pid, sig)
                p.wait(timeout=wait)
            except (OSError, subprocess.TimeoutExpired):
                pass
        return 124, f"stopped after {PUBLISH_TIMEOUT // 60} minutes without finishing"


def refresh_odds() -> None:
    import os
    import re
    ODDS_MARK.parent.mkdir(exist_ok=True)
    ODDS_MARK.touch()
    r = subprocess.run([str(ROOT / ".venv" / "bin" / "python"), "bet365_prices.py"], cwd=ROOT,
                       capture_output=True, text=True, timeout=15 * 60)
    out = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"bet365: (\d+) game\(s\) fetched", out)
    got = int(m.group(1)) if m else 0
    say("odds job: " + " | ".join(l.strip() for l in out.splitlines() if "bet365:" in l)[-400:])
    if not got:
        return
    PRICE_MARK.parent.mkdir(exist_ok=True)
    PRICE_MARK.touch()
    code, err = run_publish(dict(os.environ, SKIP_ODDS="1"))
    say(f"odds job: {got} game(s) priced, published" if code == 0
        else f"odds job publish failed: {err}")
    notify_selections()


def notify_selections() -> None:
    """A Mac notification for best selections not announced before."""
    try:
        import selections
        picks = selections.tonight()
        seen = set(json.loads(NOTIFIED.read_text())) if NOTIFIED.exists() else set()
        new = [p for p in picks if selections._key(p) not in seen]
        if not new:
            return
        lines = [f"{p['player']} {p['label'].lower()} {p['stat'].lower()} @ {p['_price']:.2f}" for p in new[:4]]
        more = f" (+{len(new) - 4} more)" if len(new) > 4 else ""
        body = "; ".join(lines) + more
        title = f"{len(new)} new best selection{'s' if len(new) != 1 else ''}"
        subprocess.run(["osascript", "-e", f'display notification {json.dumps(body)} with title {json.dumps(title)} sound name "Glass"'],
                       capture_output=True, timeout=20)
        NOTIFIED.parent.mkdir(exist_ok=True)
        NOTIFIED.write_text(json.dumps(sorted(seen | {selections._key(p) for p in picks})))
        say(f"notified: {title}: {body}")
    except Exception as exc:  # noqa: BLE001
        say(f"selection notification failed ({type(exc).__name__}: {exc})")


def refresh_prices() -> None:
    PRICE_MARK.parent.mkdir(exist_ok=True)
    PRICE_MARK.touch()
    what = "fetching Paddy Power and publishing"
    try:
        import paddypower_prices as pp
        why = pp.blocked(pp.load_state())
        if why:
            what = f"Paddy Power {why}, publishing without it"
    except Exception:  # noqa: BLE001
        pass
    say(f"prices refresh: {what}")
    code, err = run_publish()
    say("prices refresh published" if code == 0 else f"prices refresh publish failed: {err}")
    notify_selections()


# ------------------------------------------------------------ background jobs
# 30 Oct 2026: the odds job (7 minutes of paced requests, then a 10 minute
# publish) ran inside this script, and launchd does not start a new run while
# one is going, so line-ups went unchecked for 20 minutes before a 6pm kick-off.
# Price jobs now run in a separate background process; every 5-minute tick
# stays free for line-ups, which always come first. One background job at a
# time (BG_LOCK); publish.sh serialises the publishes themselves.
BG_LOCK = ROOT / "cache" / "bgjob.lock"


def bg_running() -> bool:
    import fcntl
    BG_LOCK.parent.mkdir(exist_ok=True)
    with open(BG_LOCK, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(f, fcntl.LOCK_UN)
            return False
        except OSError:
            return True


def spawn(job: str, mark: Path) -> None:
    if bg_running():
        return
    mark.parent.mkdir(exist_ok=True)
    mark.touch()                    # so the next tick does not spawn it again
    subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), str(Path(__file__).resolve()), "--job", job],
                     cwd=ROOT, start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    say(f"{job} job started in the background")


def run_job(job: str) -> None:
    import fcntl
    BG_LOCK.parent.mkdir(exist_ok=True)
    with open(BG_LOCK, "a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return
        {"odds": refresh_odds, "sharp": refresh_sharp}.get(job, refresh_prices)()


# 2 Nov 2026: Pinnacle's price just before tip-off is the benchmark every
# NBA / NFL bet is judged against (closing-line value), so for games starting
# within the hour, pinnacle_props.py is run again and pplog takes a fresh
# snapshot (its "last" then carries Pinnacle's near-closing price). Two to
# twelve requests a run, inside pinnacle_props' own daily cap.
SHARP_MARK = ROOT / "cache" / ".sharp_close"
SHARP_EVERY = 40 * 60
SHARP_WINDOW = (15 * 60, 75 * 60)


def sharp_due() -> bool:
    if (ROOT / ".pinnacle_off").exists():
        return False
    if SHARP_MARK.exists() and time.time() - SHARP_MARK.stat().st_mtime < SHARP_EVERY:
        return False
    try:
        held = json.loads((ROOT / "reports" / "pinnacle_props.json").read_text()).get("events", {})
    except (OSError, ValueError):
        return False
    now = time.time()
    return any(SHARP_WINDOW[0] < (e.get("kickoff") or 0) - now < SHARP_WINDOW[1] for e in held.values())


def refresh_sharp() -> None:
    SHARP_MARK.parent.mkdir(exist_ok=True)
    SHARP_MARK.touch()
    py = str(ROOT / ".venv" / "bin" / "python")
    for cmd in ([py, "pinnacle_props.py"], [py, "pplog.py", "snapshot"]):
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        if r.returncode != 0:
            say(f"sharp close: {cmd[1]} failed: {r.stderr[-200:]}")
            return
    say("sharp close: Pinnacle props refreshed near tip-off, pp log snapshot taken")


def background_prices() -> None:
    if sharp_due():
        spawn("sharp", SHARP_MARK)
    elif odds_due():
        spawn("odds", ODDS_MARK)
    elif prices_due():
        spawn("prices", PRICE_MARK)


# ------------------------------------------------------------ under-21s
# 31 Dec 2026: how many first-teamers start in each under-21 game (u21_lineups.py).
# Its own process with its own lock, so it never holds up the line-ups here and is
# never held up by a price job. Once a day after 9 for the list of games (hourly
# until it gets one), then every 10 minutes while a game inside 80 minutes of
# kick-off has no confirmed line-up. Output goes to cache/u21.log.
U21_EVERY = 10 * 60
U21_LIST_EVERY = 60 * 60
U21_WINDOW = 80 * 60


def u21_due() -> bool:
    if (ROOT / ".u21_off").exists() or not (ROOT / "u21_lineups.py").exists():
        return False
    mark = ROOT / "cache" / ".u21_check"
    age = time.time() - mark.stat().st_mtime if mark.exists() else float("inf")
    try:
        held = json.loads((ROOT / "u21" / "today.json").read_text())
    except (OSError, ValueError):
        held = {}
    if held.get("date") != f"{datetime.now():%Y-%m-%d}":
        return datetime.now().hour >= 9 and age >= U21_LIST_EVERY
    now = time.time()
    return age >= U21_EVERY and any(not g.get("done") and 0 < g.get("kickoff", 0) - now < U21_WINDOW
                                    for g in held.get("games") or [])


def u21_check() -> None:
    """Never raises: whatever goes wrong here, the big games' line-ups still run."""
    try:
        if not u21_due():
            return
        (ROOT / "cache" / ".u21_check").touch()
        with open(ROOT / "cache" / "u21.log", "a") as out:
            subprocess.Popen([str(ROOT / ".venv" / "bin" / "python"), "u21_lineups.py"], cwd=ROOT,
                             start_new_session=True, stdout=out, stderr=out)
        say("under-21 line-ups checked in the background (cache/u21.log)")
    except Exception as exc:  # noqa: BLE001
        say(f"under-21 check failed ({type(exc).__name__}: {exc})")


def main() -> None:
    import sys
    if "--job" in sys.argv:
        run_job(sys.argv[sys.argv.index("--job") + 1])
        return
    u21_check()
    building = (ROOT / ".update.lock").exists()   # the nightly build is running
    todo = due()
    if not todo:
        if not building:            # price jobs wait for the build; line-ups never do
            background_prices()
            notify_selections()     # e.g. after the morning build published
        return
    import update                   # for the FlareSolverr health check
    update.say = say
    if not update.ensure_flaresolverr():
        say("FlareSolverr not healthy, line-ups skipped this time")
        return
    import lineup_data
    import report
    now = time.time()
    changed = 0
    for path, payload in todo.items():
        got = []
        for entry in payload["fixtures"]:
            ko = entry["fixture"].get("kickoff") or 0
            w = window(entry)
            if w[0] < ko - now < w[1] and not (entry.get("lineups") or {}).get("confirmed"):
                lineup_data.attach(entry, max_age_hours=0.05)
                if (entry["fixture"].get("sport") or "") == "american-football":
                    # Inactives can change who starts at QB; recompute.
                    try:
                        import nfl_injuries
                        nfl_injuries.attach(entry)
                    except Exception:
                        pass
                try:
                    import team_news   # who is out, from the line-up just fetched
                    team_news.attach(entry)
                except Exception:
                    pass
                if (entry.get("lineups") or {}).get("confirmed"):
                    got.append(f'{entry["fixture"]["home"]} v {entry["fixture"]["away"]}')
        if got:
            report.write_report(payload, path)
            changed += len(got)
            say(f"{path.name}: confirmed XI for {', '.join(got)}")
        else:
            say(f"{path.name}: not confirmed yet, will retry in 5 minutes")
    if changed:
        # In the background (30 Oct 2026): a 10-minute publish here held up the
        # next 5-minute check, so a second game at the same kick-off waited for
        # its XI. publish.sh queues behind any publish already running.
        with open(ROOT / "cache" / "lineups_publish.log", "a") as out:
            import os
            # QUICK=1: no price fetching or settling, so the XI is live in about 3 minutes.
            subprocess.Popen(["./publish.sh"], cwd=ROOT, start_new_session=True, stdout=out, stderr=out,
                             env=dict(os.environ, QUICK="1"))
        say("publishing in the background (cache/lineups_publish.log)"
            + (" while the nightly build runs" if building else ""))
    elif not building:
        background_prices()


if __name__ == "__main__":
    main()
