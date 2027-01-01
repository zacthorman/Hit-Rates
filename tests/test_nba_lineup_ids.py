"""NBA player rows must reach the page with SofaScore ids (29 Dec 2026).

From 6 Nov to 29 Dec 2026 they did not. The team-news fetch saves SofaScore's
line-ups answer before an NBA game: who is out, and no players. nba_api then
took that empty answer as its whole table of names and ids, saved every row
of the box score with "id": null, and hitrates.py, which keeps a player only
when his id is in the current squad, dropped the lot. tests/test_nba_api.py
did not catch it because its saved line-ups are SofaScore's full, final ones,
the one case that worked. Everything here starts from the copy that is really
there before a game.
"""
import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import nba_api as na  # noqa: E402
import sofascore_api as api  # noqa: E402

TIP = 1793840400  # 5 Nov 2026 01:00 UTC
SUNS, JAZZ = 10, 20
EVENT = {"id": 99, "startTimestamp": TIP, "status": {"type": "finished"},
         "tournament": {"uniqueTournament": {"name": "NBA"}},
         "homeTeam": {"id": SUNS, "name": "Phoenix Suns"}, "awayTeam": {"id": JAZZ, "name": "Utah Jazz"}}
BEFORE_THE_GAME = {"confirmed": False, "statisticalVersion": None,
                   "home": {"players": [], "missingPlayers": [{"player": {"name": "Grayson Allen"}, "type": "missing"}]},
                   "away": {"players": [], "missingPlayers": []}}


def box():
    def p(name, mins="PT30M00.00S", **st):
        st["minutes"] = mins
        return {"personId": abs(hash(name)) % 100000, "name": name, "starter": "1",
                "played": "0" if mins == "PT00M00.00S" else "1", "statistics": st}
    return {"game": {"gameId": "0022600123", "gameStatus": 3,
                     "homeTeam": {"teamName": "Suns", "statistics": {},
                                  "players": [p("Devin Booker", points=30, assists=7),
                                              p("Ronald Holland II", points=9),      # SofaScore: Ron Holland
                                              p("Jalen Green", points=22),           # has since left Phoenix
                                              p("Jaden Smith", points=4),            # left before Jalen Smith came
                                              p("Jalen Williams", points=11),
                                              p("Jay Williams", points=2)]},         # left; a namesake plays tonight
                     "awayTeam": {"teamName": "Jazz", "statistics": {},
                                  "players": [p("Josh Green", points=12), p("Lauri Markkanen", points=25)]}}}


def squad(*players, moves=()):
    return {"players": [{"player": {"name": n, "id": i}} for n, i in players],
            "playerPreviousTeam": [{"player": {"name": n, "id": i}, "transferDate": d} for n, i, d in moves]}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._saved = (na.CACHE_DIR, na.SOFA_CACHE, api.CACHE_DIR, api.ATTEMPTS)
        na.SOFA_CACHE, na.CACHE_DIR, api.CACHE_DIR = self.tmp, self.tmp / "nba", self.tmp
        api.ATTEMPTS = 0                      # anything that reaches for SofaScore comes back None, at once
        na.CACHE_DIR.mkdir()
        na._memo.clear()
        na._events.clear()
        api._held_events.clear()
        na._state.update(stopped="no network in tests", last=0.0)
        self.save("event_99.json", {"event": EVENT})
        self.save("team_10_players.json", squad(
            ("Devin Booker", 1), ("Ron Holland", 2), ("Jalen Smith", 5), ("Jalen Williams", 6),
            moves=[("Jalen Smith", 5, "2026-12-01T00:00:00+00:00"),       # after the game
                   ("Ron Holland", 2, "2026-07-01T00:00:00+00:00")]))     # before it
        self.save("team_20_players.json", squad(("Josh Green", 3), ("Lauri Markkanen", 4)))
        (na.CACHE_DIR / na._cache_file(na.SCHEDULE).name).write_text(json.dumps({"leagueSchedule": {"gameDates": [
            {"games": [{"gameId": "0022600123", "gameDateTimeUTC": "2026-11-05T01:00:00Z",
                        "homeTeam": {"teamName": "Suns"}, "awayTeam": {"teamName": "Jazz"}}]}]}}))
        (na.CACHE_DIR / na._cache_file(na.BOX.format(gid="0022600123")).name).write_text(json.dumps(box()))

    def tearDown(self):
        na.CACHE_DIR, na.SOFA_CACHE, api.CACHE_DIR, api.ATTEMPTS = self._saved
        na._memo.clear()
        na._events.clear()
        api._held_events.clear()
        na._state.update(stopped=None, last=0.0)

    def save(self, name, data, when=None):
        f = self.tmp / name
        f.write_text(json.dumps(data))
        if when is not None:
            os.utime(f, (when, when))
        return f

    @staticmethod
    def ids(lineups, side):
        return {p["player"]["name"]: p["player"].get("id") for p in lineups[side]["players"]}


class IdsFromTheSquads(Base):
    """nba_api.event_lineups, with the copies that are really on disk."""

    def test_copy_saved_before_the_game_does_not_blank_the_ids(self):
        self.save("event_99_lineups.json", BEFORE_THE_GAME)
        lu = na.event_lineups(99)
        self.assertEqual(self.ids(lu, "home")["Devin Booker"], 1)
        self.assertEqual(self.ids(lu, "away"), {"Josh Green": 3, "Lauri Markkanen": 4})
        self.assertEqual(lu["idsFrom"], "squads")

    def test_no_saved_copy_at_all(self):
        self.assertEqual(self.ids(na.event_lineups(99), "home")["Devin Booker"], 1)

    def test_earlier_copy_without_ids_is_no_help_and_no_harm(self):
        old = {"confirmed": True, "source": "nba.com", "home": {"players": [
            {"player": {"name": "Devin Booker", "id": None, "nbaPersonId": 7}, "statistics": {"points": 30}}]},
            "away": {"players": []}}
        self.save("event_99_lineups.json", old)
        self.assertEqual(self.ids(na.event_lineups(99), "home")["Devin Booker"], 1)

    def test_sofascore_lineups_for_the_game_still_come_first(self):
        self.save("event_99_lineups.json", {"home": {"players": [
            {"player": {"name": "Devin Booker", "id": 111}, "teamId": SUNS, "statistics": {"points": 30}}]},
            "away": {"players": []}})
        lu = na.event_lineups(99)
        self.assertEqual(self.ids(lu, "home")["Devin Booker"], 111)
        self.assertEqual(self.ids(lu, "away")["Josh Green"], 3)       # not in that copy: from the squad

    def test_a_shortened_first_name_is_still_found(self):
        self.assertEqual(self.ids(na.event_lineups(99), "home")["Ron Holland"], 2)

    def test_a_player_who_left_is_not_given_an_opponents_id(self):
        # Jalen Green is in neither squad now. With one table for the game,
        # "J Green" fitted Josh Green of Utah and nobody else.
        lu = na.event_lineups(99)
        self.assertIsNone(self.ids(lu, "home")["Jalen Green"])
        self.assertEqual(self.ids(lu, "away")["Josh Green"], 3)

    def test_a_namesake_who_joined_after_the_game_is_not_him(self):
        self.assertIsNone(self.ids(na.event_lineups(99), "home")["Jaden Smith"])

    def test_a_namesake_playing_in_the_same_game_is_not_him(self):
        got = self.ids(na.event_lineups(99), "home")
        self.assertEqual(got["Jalen Williams"], 6)
        self.assertIsNone(got["Jay Williams"])

    def test_no_id_is_used_twice_on_a_side(self):
        for side in ("home", "away"):
            got = [i for i in self.ids(na.event_lineups(99), side).values() if i is not None]
            self.assertEqual(len(got), len(set(got)))

    def test_the_fixture_the_build_holds_does_when_no_event_file_was_saved(self):
        (self.tmp / "event_99.json").unlink()
        self.assertIsNone(na.event_lineups(99))
        na.remember_event(EVENT)
        self.assertEqual(self.ids(na.event_lineups(99), "home")["Devin Booker"], 1)


class FinalBoxScoreForTheBuild(Base):
    """sofascore_api.event_lineups(id, event): what hitrates.py now calls."""

    def copy(self):
        return json.loads((self.tmp / "event_99_lineups.json").read_text())

    def test_copy_from_before_the_game_is_replaced(self):
        self.save("event_99_lineups.json", BEFORE_THE_GAME, when=TIP - 3600)
        self.assertEqual(api.event_lineups(99), BEFORE_THE_GAME)       # the old call: it stood for good
        lu = api.event_lineups(99, EVENT)
        self.assertEqual(lu["source"], "nba.com")
        self.assertEqual(self.ids(lu, "home")["Devin Booker"], 1)
        self.assertEqual(self.copy(), lu)                              # and it is what is saved now

    def test_copy_made_without_ids_is_made_again(self):
        old = {"confirmed": True, "source": "nba.com", "nbaGameId": "0022600123", "home": {"players": [
            {"player": {"name": "Devin Booker", "id": None, "nbaPersonId": 7}, "statistics": {"points": 30}}]},
            "away": {"players": []}}
        self.save("event_99_lineups.json", old)                        # saved just now: not stale by its age
        lu = api.event_lineups(99, EVENT)
        self.assertEqual(self.ids(lu, "home")["Devin Booker"], 1)
        self.assertEqual(self.copy()["idsFrom"], "squads")

    def test_a_good_copy_is_left_alone(self):
        self.save("event_99_lineups.json", BEFORE_THE_GAME, when=TIP - 3600)
        api.event_lineups(99, EVENT)
        f = self.tmp / "event_99_lineups.json"
        os.utime(f, (TIP + 6 * 3600, TIP + 6 * 3600))
        api.event_lineups(99, EVENT)
        self.assertEqual(f.stat().st_mtime, TIP + 6 * 3600)

    def test_no_event_file_saved(self):
        (self.tmp / "event_99.json").unlink()
        self.save("event_99_lineups.json", BEFORE_THE_GAME, when=TIP - 3600)
        self.assertEqual(self.ids(api.event_lineups(99, EVENT), "home")["Devin Booker"], 1)

    def test_event_file_left_from_before_the_game(self):
        self.save("event_99.json", {"event": {**EVENT, "status": {"type": "notstarted"}}})
        self.save("event_99_lineups.json", BEFORE_THE_GAME, when=TIP - 3600)
        self.assertEqual(self.ids(api.event_lineups(99, EVENT), "home")["Devin Booker"], 1)

    def test_other_sports_are_read_as_before(self):
        football = {**EVENT, "id": 7, "tournament": {"uniqueTournament": {"name": "Premier League"}}}
        f = self.save("event_7_lineups.json", {"confirmed": True, "home": {"players": []}, "away": {"players": []}},
                      when=TIP - 3600)
        self.assertEqual(api.event_lineups(7, football), {"confirmed": True, "home": {"players": []},
                                                          "away": {"players": []}})
        self.assertEqual(f.stat().st_mtime, TIP - 3600)

    def test_a_game_not_finished_is_read_as_before(self):
        self.save("event_99_lineups.json", BEFORE_THE_GAME, when=TIP - 3600)
        live = {**EVENT, "status": {"type": "inprogress"}}
        self.assertEqual(api.event_lineups(99, live), BEFORE_THE_GAME)

    def test_the_page_gets_its_players(self):
        import hitrates
        import markets
        self.save("event_99_lineups.json", BEFORE_THE_GAME, when=TIP - 3600)
        fill = markets.ZERO_FILL_BY_SPORT.get("basketball", hitrates.PLAYER_ZERO_FILL) or hitrates.PLAYER_ZERO_FILL
        squad_ids = api.squad_player_ids(SUNS)
        self.assertEqual(squad_ids, {1, 2, 5, 6})
        rows = hitrates._player_records_for([EVENT], SUNS, squad_ids, fill, verbose=False)
        self.assertEqual({r["player"]: r["player_id"] for r in rows},
                         {"Devin Booker": 1, "Ron Holland": 2, "Jalen Williams": 6})
        self.assertEqual([r["stats"]["Points"] for r in rows if r["player"] == "Devin Booker"], [30.0])


if __name__ == "__main__":
    unittest.main()
