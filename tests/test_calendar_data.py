"""Tests for calendar_data orchestration with a fake HTTP session.

Needs aiohttp + bs4 only (no Home Assistant). Run: python -m unittest discover tests
"""
import asyncio
import importlib.util
import os
import sys
import types
import unittest
from datetime import date, datetime

from aiohttp import ClientError

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(HERE, "..", "custom_component", "sportyhq")

# Load the package modules without importing __init__.py (which needs Home Assistant).
pkg = types.ModuleType("sportyhq")
pkg.__path__ = [PKG_DIR]
sys.modules["sportyhq"] = pkg
for name in ("const", "schedule_parser", "calendar_data"):
    spec = importlib.util.spec_from_file_location(f"sportyhq.{name}", os.path.join(PKG_DIR, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"sportyhq.{name}"] = module
    spec.loader.exec_module(module)

cd = sys.modules["sportyhq.calendar_data"]
sys.path.insert(0, HERE)
from test_schedule_parser import (  # noqa: E402
    EVENT_C_GRADE, EVENT_OPEN, LEAGUE_DRAW, TOURNAMENT_VIEW,
)

TEAM_PAGE = '<a href="/league/view/draw/5127/15368">Division Schedule</a>'


class FakeResponse:
    def __init__(self, body):
        self.body = body

    async def __aenter__(self):
        if isinstance(self.body, Exception):
            raise self.body
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    async def text(self):
        return self.body


class FakeSession:
    def __init__(self, pages):
        self.pages = pages
        self.requests = []

    def get(self, url, **kwargs):
        path = url.replace("https://www.sportyhq.com", "")
        self.requests.append(path)
        return FakeResponse(self.pages[path])


PAGES = {
    "/league/view/team/95018": TEAM_PAGE,
    "/league/view/team/95014": TEAM_PAGE,
    "/league/view/team/79778": "<html>box league, no draw</html>",
    "/league/view/draw/5127/15368": LEAGUE_DRAW,
    "/tournament/view/28137": TOURNAMENT_VIEW,
    "/tournament/schedule/28137/139315": EVENT_OPEN,
    "/tournament/schedule/28137/139321": EVENT_C_GRADE,
}
TEAMS = {"95018": {"league": "2026 Sydney Pennant", "division": "East Division 6"}}
TOURNAMENTS = {"28137": {"name": "2026 Champs"}}


def run(coro):
    return asyncio.run(coro)


class FetchEvents(unittest.TestCase):
    def fetch(self, session, teams, tournaments, previous=None, paths=None):
        return run(
            cd.async_fetch_events(
                session, teams, tournaments, TEAMS, TOURNAMENTS, "Dan Wheaton",
                paths if paths is not None else {}, previous or {}, date(2026, 12, 1),
            )
        )

    def test_teams_and_tournament_events(self):
        result = self.fetch(FakeSession(PAGES), ["95018", "79778"], ["28137"])
        events = cd.flatten_events(result)
        self.assertEqual(result["team:79778"], [])  # box league: no draw, no crash
        league = [e for e in events if e["uid"].startswith("sportyhq-league")]
        self.assertEqual(league[1]["summary"], "Bondi 08 vs Bondi 09")
        self.assertEqual(league[1]["duration_minutes"], 120)
        self.assertEqual(league[1]["description"], "2026 Sydney Pennant – East Division 6")
        played, upcoming = [e for e in events if e["uid"].startswith("sportyhq-tournament")]
        self.assertEqual(played["summary"], "Dan Wheaton vs Robert Willows (Men's C Grade, BWSC - Court 3)")
        self.assertEqual(played["start"], datetime(2026, 11, 30, 20, 0))
        self.assertEqual(played["duration_minutes"], 30)
        self.assertEqual(played["location"], "BWSC - Court 3")
        self.assertEqual(
            played["description"],
            "2026 Champs – Men's C Grade\nResult: 8-11, 11-4, 11-9, 10-12, 3-11",
        )
        # Round 3 is scheduled but the opponent isn't known yet
        self.assertEqual(upcoming["summary"], "Dan Wheaton vs TBD (Men's C Grade, BWSC - Court 2)")
        self.assertEqual(upcoming["start"], datetime(2026, 12, 4, 18, 0))
        self.assertEqual([e["start"] for e in events], sorted(e["start"] for e in events))

    def test_nothing_selected_fetches_nothing(self):
        session = FakeSession(PAGES)
        self.assertEqual(self.fetch(session, [], []), {})
        self.assertEqual(session.requests, [])

    def test_shared_draw_fetched_once_and_deduped(self):
        session = FakeSession(PAGES)
        # Bondi 08 vs Bondi 09 is one match seen from both teams
        result = self.fetch(session, ["95018", "95014"], [])
        self.assertEqual(session.requests.count("/league/view/draw/5127/15368"), 1)
        uids = [e["uid"] for e in cd.flatten_events(result)]
        self.assertEqual(len(uids), len(set(uids)))

    def test_draw_path_cached(self):
        session = FakeSession(PAGES)
        paths = {"95018": "/league/view/draw/5127/15368"}
        self.fetch(session, ["95018"], [], paths=paths)
        self.assertNotIn("/league/view/team/95018", session.requests)

    def fetch_with(self, session, teams, tournaments, today, dormant, previous=None,
                   tournament_meta=None, tournament_events=None):
        return run(
            cd.async_fetch_events(
                session, teams, tournaments, TEAMS, tournament_meta or TOURNAMENTS, "Dan Wheaton",
                {}, previous or {}, today, dormant, tournament_events,
            )
        )

    def test_ended_tournament_not_fetched(self):
        meta = {"28137": {"name": "Old", "dates": "1 Jan to 5 Jan 2026"}}
        session = FakeSession(PAGES)
        result = self.fetch_with(session, [], ["28137"], date(2026, 12, 1), {}, tournament_meta=meta)
        self.assertEqual(result, {"tournament:28137": []})
        self.assertEqual(session.requests, [])

    def test_recent_or_undated_tournament_still_fetched(self):
        for dates in ("30 Nov to 5 Dec 2026", "20 Nov to 25 Nov 2026", "No date(s) given", ""):
            session = FakeSession(PAGES)
            self.fetch_with(
                session, [], ["28137"], date(2026, 12, 1), {},
                tournament_meta={"28137": {"name": "T", "dates": dates}},
            )
            self.assertEqual(session.requests[0], "/tournament/view/28137", dates)

    def test_finished_team_goes_dormant_then_rechecked_daily(self):
        dormant = {}
        today = date(2027, 6, 1)  # newest match (1 Jan 2027) is >60 days old
        first = FakeSession(PAGES)
        result = self.fetch_with(first, ["95018"], [], today, dormant)
        self.assertEqual(dormant, {"95018": today})
        events = result["team:95018"]
        self.assertEqual(len(events), 3)  # events are still shown

        same_day = FakeSession(PAGES)
        result = self.fetch_with(same_day, ["95018"], [], today, dormant, previous=result)
        self.assertEqual(same_day.requests, [])  # not polled
        self.assertEqual(result["team:95018"], events)  # but events retained

        next_day = FakeSession(PAGES)
        self.fetch_with(next_day, ["95018"], [], date(2027, 6, 2), dormant)
        self.assertIn("/league/view/draw/5127/15368", next_day.requests)  # re-checked

    def test_active_team_never_dormant(self):
        dormant = {"95018": date(2026, 11, 1)}  # stale marker
        self.fetch_with(FakeSession(PAGES), ["95018"], [], date(2026, 12, 1), dormant)
        self.assertEqual(dormant, {})

    def test_team_without_draw_goes_dormant(self):
        dormant = {}
        today = date(2026, 12, 1)
        self.fetch_with(FakeSession(PAGES), ["79778"], [], today, dormant)
        self.assertEqual(dormant, {"79778": today})
        again = FakeSession(PAGES)
        self.fetch_with(again, ["79778"], [], today, dormant)
        self.assertEqual(again.requests, [])

    def test_first_scan_finds_grade_then_only_that_grade_is_polled(self):
        cache = {}
        first = FakeSession(PAGES)
        self.fetch_with(first, [], ["28137"], date(2026, 12, 1), {}, tournament_events=cache)
        self.assertEqual(
            first.requests,
            ["/tournament/view/28137", "/tournament/schedule/28137/139315",
             "/tournament/schedule/28137/139321"],
        )
        self.assertEqual(cache, {"28137": (date(2026, 12, 1), ["139321"])})

        later = FakeSession(PAGES)
        result = self.fetch_with(later, [], ["28137"], date(2026, 12, 1), {}, tournament_events=cache)
        self.assertEqual(later.requests, ["/tournament/schedule/28137/139321"])
        self.assertEqual(len(result["tournament:28137"]), 2)

    def test_uses_tournament_path_from_quick_links(self):
        meta = {"28137": {"name": "T", "path": "/tournament/view/2026-Bondi-Squash-Club-Champs"}}
        session = FakeSession({**PAGES, "/tournament/view/2026-Bondi-Squash-Club-Champs": TOURNAMENT_VIEW})
        self.fetch_with(session, [], ["28137"], date(2026, 12, 1), {}, tournament_meta=meta)
        self.assertEqual(session.requests[0], "/tournament/view/2026-Bondi-Squash-Club-Champs")

    def test_not_entered_anywhere_rescans_daily(self):
        pages = {**PAGES, "/tournament/schedule/28137/139321": EVENT_OPEN}  # I'm in no grade
        cache = {}
        today = date(2026, 12, 1)
        self.fetch_with(FakeSession(pages), [], ["28137"], today, {}, tournament_events=cache)
        self.assertEqual(cache, {"28137": (today, [])})

        same_day = FakeSession(pages)
        result = self.fetch_with(same_day, [], ["28137"], today, {}, tournament_events=cache)
        self.assertEqual(same_day.requests, [])
        self.assertEqual(result["tournament:28137"], [])

        next_day = FakeSession(pages)
        self.fetch_with(next_day, [], ["28137"], date(2026, 12, 2), {}, tournament_events=cache)
        self.assertEqual(next_day.requests[0], "/tournament/view/28137")

    def test_failure_keeps_previous_events(self):
        previous = {"tournament:28137": [{"uid": "old", "start": datetime(2026, 12, 2)}]}
        pages = {**PAGES, "/tournament/view/28137": ClientError("boom")}
        result = self.fetch(FakeSession(pages), [], ["28137"], previous)
        self.assertEqual(result["tournament:28137"], previous["tournament:28137"])


class FindNew(unittest.TestCase):
    TEAMS = {"1": {"name": "A"}, "2": {"name": "B"}, "3": {"name": "C"}}

    def test_new_is_unselected_and_unseen(self):
        self.assertEqual(set(cd.find_new(self.TEAMS, ["1"], ["2"])), {"3"})

    def test_nothing_known_flags_every_unselected_item(self):
        self.assertEqual(set(cd.find_new(self.TEAMS, ["1"], [])), {"2", "3"})

    def test_all_seen_or_selected(self):
        self.assertEqual(cd.find_new(self.TEAMS, ["1"], ["2", "3"]), {})

    def test_long_finished_tournaments_are_not_new(self):
        tournaments = {
            "old": {"dates": "1 Jan to 5 Jan 2026"},
            "current": {"dates": "30 Nov to 5 Dec 2026"},
            "undated": {"dates": ""},
        }
        found = cd.find_new(tournaments, [], [], date(2026, 12, 1), is_tournaments=True)
        self.assertEqual(set(found), {"current", "undated"})

    def test_labels(self):
        self.assertEqual(
            cd.team_label({"league": "L", "division": "D", "name": "T"}), "L – D – T"
        )
        self.assertEqual(cd.team_label({"name": "T"}), "T")
        self.assertEqual(cd.tournament_label({"name": "N", "dates": "1 Jan 2026"}), "N – 1 Jan 2026")


if __name__ == "__main__":
    unittest.main()
