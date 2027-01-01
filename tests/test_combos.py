"""combos.py, u21_lineups.py and the first-half cards (31 Dec 2026)."""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import combos  # noqa: E402
import lineups_auto  # noqa: E402
import matchup_notes  # noqa: E402
import paddypower_prices  # noqa: E402
import u21_lineups  # noqa: E402


def prices(best=2.0, books=6, ko="20990101T1500"):
    rows = []
    for b in range(books):
        yes = best if b == 0 else 1.8
        for s, o in (("yes", yes), ("no", 2.0)):
            rows.append(dict(match_id=f"ENG_{ko}_boreham-wood_vs_woking", event_id="E1", bookmaker=f"B{b}",
                             market="both_teams_to_score", scope="full_time", line="", selection=s, odds=o))
    return pd.DataFrame(rows)


class Settlement(unittest.TestCase):
    def test_quarter_lines_split_the_stake(self):
        self.assertEqual(combos.outcome("asian_handicap", "home", -0.25, 1, 1), (0.0, 0.5))
        self.assertEqual(combos.outcome("asian_handicap", "away", 0.25, 1, 1), (0.5, 0.5))
        self.assertEqual(combos.outcome("asian_handicap", "home", -0.75, 2, 1), (0.5, 0.5))
        self.assertEqual(combos.outcome("over_under", "under", 2.25, 1, 1), (0.5, 0.5))
        self.assertEqual(combos.outcome("over_under", "over", 3.0, 2, 1), (0.0, 1.0))

    def test_combinations(self):
        self.assertEqual(combos.outcome("btts_no_draw", "yes", 0, 2, 2)[0], 0)
        self.assertEqual(combos.outcome("btts_no_draw", "no", 0, 2, 2)[0], 1)
        self.assertEqual(combos.outcome("win_to_nil", "away", 0, 0, 1)[0], 1)
        self.assertEqual(combos.outcome("win_to_nil", "home", 0, 2, 1)[0], 0)


class Pricing(unittest.TestCase):
    def test_power_method_adds_to_one(self):
        q = 1 / np.array([1.5, 4.0, 6.0, 1.9, 1.9])
        g = np.array([0, 0, 0, 1, 1])
        self.assertTrue(np.allclose(np.bincount(g, combos.power_fair(q, g)), 1, atol=1e-6))

    def test_best_book_is_not_in_its_own_fair_price(self):
        a = combos.value_table(prices(1.9)).set_index("selection").loc["yes"]
        b = combos.value_table(prices(2.0)).set_index("selection").loc["yes"]
        self.assertAlmostEqual(a["p"], b["p"], places=9)
        self.assertGreater(b["ev"], a["ev"])

    def test_too_few_books_gives_nothing(self):
        self.assertTrue(combos.value_table(prices(books=4)).empty)

    def test_combination_is_not_the_legs_multiplied(self):
        f = combos.combo_fair(0.45, 0.28, 2.5, 0.52)
        self.assertAlmostEqual(f["btts", "yes"] + f["btts", "no"], 1)
        home_and_both = 0.45 - f["win_to_nil", "home"]
        self.assertLess(home_and_both, 0.45 * f["btts", "yes"])


class EarlyLog(unittest.TestCase):
    def test_first_run_seeds_then_each_game_is_taken_once(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            f = t / "data__ENG_5_national-league__odds_markets_2627.csv"
            with mock.patch.object(combos, "FEED", t), mock.patch.object(combos, "SEEN", t / "c" / "seen.json"):
                log = {}
                prices(2.0).to_csv(f, index=False)
                self.assertEqual(combos.log_early(log, time.time()), 0)
                p = prices(2.0)
                p["event_id"] = "E2"
                p.to_csv(f, index=False)
                self.assertGreater(combos.log_early(log, time.time()), 0)
                r = next(r for r in log.values() if r["kind"] == "early")
                self.assertEqual((r["group"], r["book"], r["price"]), ("National League", "B0", 2.0))
                self.assertEqual(combos.log_early(log, time.time()), 0)

    def test_started_games_are_never_logged(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "seen.json").write_text("{}")
            prices(2.0, ko="20200101T1500").to_csv(t / "data__ENG_5_national-league__odds_markets_2627.csv", index=False)
            with mock.patch.object(combos, "FEED", t), mock.patch.object(combos, "SEEN", t / "seen.json"):
                self.assertEqual(combos.log_early({}, time.time()), 0)


class Paddy(unittest.TestCase):
    def test_combo_markets_are_read(self):
        def m(kind, runners):
            return {"marketType": kind, "runners": [
                {"runnerName": n, "runnerStatus": "ACTIVE",
                 "winRunnerOdds": {"trueOdds": {"decimalOdds": {"decimalOdds": p}}}} for n, p in runners]}
        page = {"attachments": {"events": {"1": {"name": "Chelsea v Man Utd"}}, "markets": {
            "a": m("BOTH_TEAMS_TO_SCORE", [("Yes", 1.5), ("No", 2.4)]),
            "b": m("TO_WIN_TO_NIL", [("Chelsea", 3.6), ("Man Utd", 8)]), "c": m("MATCH_ODDS", [("Chelsea", 1.8)])}}}
        got = {(x["kind"], x["pick"]): x["price"] for x in paddypower_prices.combo_lines(page)}
        self.assertEqual(got, {("btts", "yes"): 1.5, ("btts", "no"): 2.4,
                               ("win_to_nil", "home"): 3.6, ("win_to_nil", "away"): 8})


class Under21(unittest.TestCase):
    def test_fixtures_come_by_season_and_no_answer_is_not_no_games(self):
        def get(path, **k):
            if path.endswith("/seasons"):
                return {"seasons": [{"id": 5}, {"id": 4}]}
            return {"events": [{"id": int(path[-1]), "startTimestamp": 100 - int(path[-1])}], "hasNextPage": path[-1] == "0"} \
                if "season/5/events/next/" in path else None
        self.assertEqual([e["id"] for e in u21_lineups.upcoming(get)], [1, 0])
        self.assertIsNone(u21_lineups.upcoming(lambda *a, **k: None))

    def test_first_teamers_count_only_recent_first_team_minutes(self):
        ko, day = 1_800_000_000, 86400
        block = {"players": [{"player": {"id": 1, "name": "Regular"}}, {"player": {"id": 2, "name": "Old"}},
                             {"player": {"id": 3, "name": "Cameo"}}, {"player": {"id": 4, "name": "Bench"}, "substitute": True}]}
        mins = {"1": [[ko - 5 * day, 90, 9]], "2": [[ko - 70 * day, 90, 8]], "3": [[ko - 5 * day, 12, 9]],
                "4": [[ko - 5 * day, 90, 9]]}
        s = u21_lineups.read_side(block, mins, ko)
        self.assertEqual((s["starters"], s["first_teamers"], s["minutes"]), (3, 1, 102))


class Under21Schedule(unittest.TestCase):
    """lineups_auto starts the under-21 check only when there is something to read."""

    def setUp(self):
        self.t = Path(tempfile.mkdtemp())
        for d in ("cache", "u21"):
            (self.t / d).mkdir()
        (self.t / "u21_lineups.py").write_text("")
        self.p = [mock.patch.object(lineups_auto, "ROOT", self.t), mock.patch.object(lineups_auto, "say", lambda m: None)]
        for x in self.p:
            x.start()
            self.addCleanup(x.stop)

    def games(self, minutes, done=False):
        (self.t / "u21" / "today.json").write_text(json.dumps({"date": time.strftime("%Y-%m-%d"), "games": [
            {"id": 1, "kickoff": time.time() + minutes * 60, "done": done}]}))

    def test_window(self):
        for minutes, done, want in ((60, False, True), (60, True, False), (200, False, False), (-5, False, False)):
            self.games(minutes, done)
            self.assertEqual(lineups_auto.u21_due(), want, (minutes, done))

    def test_not_again_inside_ten_minutes_and_off_switch(self):
        self.games(60)
        (self.t / "cache" / ".u21_check").touch()
        self.assertFalse(lineups_auto.u21_due())
        os.utime(self.t / "cache" / ".u21_check", (0, time.time() - 660))
        self.assertTrue(lineups_auto.u21_due())
        (self.t / ".u21_off").touch()
        self.assertFalse(lineups_auto.u21_due())

    def test_a_failure_to_start_never_stops_the_line_ups(self):
        self.games(60)
        with mock.patch.object(lineups_auto.subprocess, "Popen", side_effect=OSError("no python")):
            lineups_auto.u21_check()


class Under21Run(unittest.TestCase):
    def test_a_confirmed_line_up_is_logged_once(self):
        with tempfile.TemporaryDirectory() as d:
            t, now = Path(d), time.time()
            ev = {"id": 7, "startTimestamp": int(now + 1200), "homeTeam": {"name": "Leeds United U21"},
                  "awayTeam": {"name": "Everton U21"},
                  "tournament": {"uniqueTournament": {"name": "Premier League 2", "category": {"name": "England"}}}}
            xi = {"players": [{"player": {"id": i, "name": f"P{i}"}} for i in range(11)]}
            asked = []

            def get(path, **k):
                asked.append(path)
                if path.endswith("/seasons"):
                    return {"seasons": [{"id": 5}]}
                return {"events": [ev]} if "events/next" in path else {"confirmed": True, "home": xi, "away": xi}
            u = u21_lineups
            with mock.patch.multiple(u, CACHE=t, INDEX=t / "i.json", LOG=t / "u" / "l.jsonl", REPORT=t / "U.md",
                                     TODAY=t / "u" / "today.json", LOCK=t / "k", morning_price=lambda *a: None), \
                    mock.patch("sofascore_api.get_json", get):
                u.main([])
                u.main([])
                self.assertEqual(sum("lineups" in p for p in asked), 1)
                self.assertTrue(json.loads((t / "u" / "today.json").read_text())["games"][0]["done"])
                r = json.loads((t / "u" / "l.jsonl").read_text())
                self.assertTrue(r["before"] and r["home_xi"]["starters"] == 11)


class FirstHalfCards(unittest.TestCase):
    def test_half_stats_come_from_the_first_half(self):
        periods = {"ALL": {"Corner kicks": 9}, "1ST": {"Corner kicks": 4}}
        self.assertEqual(matchup_notes._stat(periods, "Corner kicks"), 9)
        self.assertEqual(matchup_notes._stat(periods, "Corner kicks 1H"), 4)
        self.assertIsNone(matchup_notes._stat({"ALL": {"Corner kicks": 9}}, "Corner kicks 1H"))


if __name__ == "__main__":
    unittest.main()
