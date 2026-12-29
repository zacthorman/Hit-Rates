"""The darts paper trail (darts_trail.py). No network, no cache."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import darts_trail as T      # noqa: E402

NOW = 1_000_000.0


def _fix(i, side=0, line=1.5, price=2.0, ko=NOW + 3600, pick=True):
    return {"fixture": {"id": i, "kickoff": ko}, "teams": [{"name": "Ann"}, {"name": "Bob"}],
            "dartsLines": {"lines": [{"kind": "handicap", "label": "x", "pick": pick, "p": 0.5, "fair": 2.0,
                                      "take": 2.06, "back": price, "side": side, "line": line}]}}


def _done(i, sa, sb):
    return {"id": i, "status": "finished", "sa": sa, "sb": sb}


class Trail(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = Path(d.name) / "t" / "log.jsonl"
        self.path.parent.mkdir()

    def test_logged_once_and_never_changed(self):
        T.update([_fix(1, price=2.0)], [], self.path, NOW)
        T.update([_fix(1, price=9.0, side=1)], [], self.path, NOW + 60)
        rows = T.load(self.path)
        self.assertEqual([(r["price"], r["side"]) for r in rows], [(2.0, 0)])

    def test_only_picks_with_a_price_before_the_start(self):
        T.update([_fix(1, pick=False), _fix(2, price=None), _fix(3, ko=NOW - 5),
                  _fix(4, ko=NOW + 90 * 3600)], [], self.path, NOW)
        self.assertEqual(T.load(self.path), [])

    def test_settles_both_sides_of_a_handicap(self):
        T.update([_fix(1, side=0), _fix(2, side=1), _fix(3, side=1)], [], self.path, NOW)
        s = T.update([], [_done(1, 4, 3), _done(2, 1, 4), {"id": 3, "status": "notstarted", "sa": None, "sb": None}],
                     self.path, NOW)
        got = {r["id"]: r.get("result") for r in T.load(self.path)}
        self.assertEqual(got, {1: "lost", 2: "won", 3: None})
        self.assertEqual((s["bets"], s["won"], s["open"]), (2, 1, 1))
        self.assertAlmostEqual(s["units"], -0.02)

    def test_chat_picks_do_not_count(self):
        T.save([{"id": 1, "kickoff": 1, "match": "m", "label": "l", "price": 5.0, "result": "won", "src": "extra"}], self.path)
        self.assertEqual(T.summary(T.load(self.path))["bets"], 0)


if __name__ == "__main__":
    unittest.main()
