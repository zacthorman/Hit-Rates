"""Main lines for darts (darts_lines.py) and the loader fix that goes with it.
No network and no cache: everything is built in the test."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import darts_lines as L      # noqa: E402
import darts_model as dm     # noqa: E402

SETS = ("sets", 4, 3)


def _r(name, p, h=0.0, spread=1.03):
    return {"name": name, "p": p, "handicap": h, "back": round(1 / p, 3), "lay": round(spread / p, 3)}


def _event(pa, hcp=None):
    ms = [{"type": "MATCH_ODDS", "name": "Match Odds", "overround": 1.0,
           "runners": [_r("Ann Able", pa), _r("Bob Baker", 1 - pa)]}]
    if hcp:
        ms.append({"type": "HANDICAP", "name": "Set Handicap", "runners": [hcp]})
    return {"sport": "darts", "markets": ms}


def _lines(event, model=0.5, fmt=SETS):
    return L.main_lines("Ann Able", "Bob Baker", fmt, event, model, (0.3, 0.2))


class MainLines(unittest.TestCase):
    def test_distribution_keeps_the_win_chance(self):
        for fmt in (SETS, ("legs", 6)):
            for win in (0.3, 0.6, 0.9):
                d = L.distribution(win, fmt)
                self.assertAlmostEqual(sum(d.values()), 1, places=4)
                self.assertAlmostEqual(sum(p for k, p in d.items() if k[0] == fmt[1]), win, places=3)

    def test_night_form_makes_sets_more_one_sided(self):
        spread = sum(p for k, p in L.distribution(0.6, SETS).items() if abs(k[0] - k[1]) == 4)
        even = dm.score_distribution(dm.gap_for_win(0.6, SETS), SETS)
        self.assertGreater(spread, even[(4, 0)] + even[(0, 4)])

    def test_exchange_beats_the_model(self):
        got = _lines(_event(0.6), model=0.2)
        self.assertEqual(got["pick"], "winner")
        self.assertEqual(got["lines"][0]["label"], "Ann Able to win")
        self.assertAlmostEqual(got["lines"][0]["p"], 0.6)
        self.assertGreater(got["lines"][0]["take"], got["lines"][0]["fair"])

    def test_no_exchange_price_no_pick(self):
        got = _lines(None, model=0.7)
        self.assertIsNone(got["pick"])
        self.assertTrue(got["why"])

    def test_short_favourite_moves_to_the_handicap(self):
        got = _lines(_event(0.2, _r("Bob Baker", 0.55, -1.5)))
        self.assertEqual(got["pick"], "handicap")
        self.assertEqual([x["label"] for x in got["lines"] if x["pick"]], ["Bob Baker -1.5 sets"])

    def test_wide_handicap_is_not_a_price(self):
        got = _lines(_event(0.2, _r("Bob Baker", 0.55, -1.5, spread=1.6)))
        self.assertIsNone(got["pick"])

    def test_most_180s_adds_up(self):
        total, most = L.one80s(L.distribution(0.5, SETS), 0.3, 0.2)
        self.assertAlmostEqual(sum(total.values()), 1, places=3)
        self.assertAlmostEqual(sum(most), 1, places=3)
        self.assertGreater(most[0], most[2])


class FinishedStaysFinished(unittest.TestCase):
    def test_old_next_file_does_not_wipe_a_result(self):
        team = lambda i: {"id": i, "name": f"P{i}", "sport": {"slug": "darts"}}   # noqa: E731
        ev = {"id": 9, "startTimestamp": 1, "homeTeam": team(1), "awayTeam": team(2), "bestOfLegs": 11}
        with tempfile.TemporaryDirectory() as d:
            done = dict(ev, status={"type": "finished"}, homeScore={"current": 6}, awayScore={"current": 2})
            (Path(d) / "team_1_events_last_0.json").write_text(json.dumps({"events": [done]}))
            (Path(d) / "team_2_events_next_0.json").write_text(json.dumps({"events": [dict(ev, status={"type": "notstarted"})]}))
            got = dm.load_matches(Path(d))
        self.assertEqual([(m["status"], m["sa"], m["sb"]) for m in got], [("finished", 6, 2)])


if __name__ == "__main__":
    unittest.main()
