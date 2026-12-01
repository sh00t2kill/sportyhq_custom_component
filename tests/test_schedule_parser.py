"""Offline tests for schedule_parser. Run: python -m unittest discover tests

Fixtures mirror the structure of the real SportyHQ pages (observed 2026-12).
"""
import os
import sys
import unittest
from datetime import date, datetime

sys.path.insert(
    0,
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_component", "sportyhq"),
)
import schedule_parser as sp  # noqa: E402

SIDEBAR = """
<html><head><title>Dan Wheaton - SportyHQ</title></head><body>
<ul>
 <li class="nav-title quick-links"><h5>Quick Links</h5><a href="/profile/quick_links?x=1">Manage</a></li>
 <li class="submenu dcjq-parent-li">
   <a class="text-black dcjq-parent" href="/league/view/1823"><svg><rect/></svg><span>2026 Sydney Pennant</span><span class="dcjq-icon"></span></a>
   <ul class="sub-menu">
     <li><a href="https://www.sportyhq.com/league/view/2026-Sydney-Pennant">League Home</a></li>
     <li><a href="/league/view/division/15368">East Division 6</a></li>
     <li><a href="/league/view/team/95018">Bondi 08</a></li>
   </ul></li>
 <li class="submenu dcjq-parent-li">
   <a class="text-black dcjq-parent" href="/league/view/614"><span>Box Internal Competition</span></a>
   <ul class="sub-menu">
     <li><a href="/league/view/division/12984">Box 09</a></li>
     <li><a href="/league/view/team/79778">Dan Wheaton</a></li>
   </ul></li>
 <li class="submenu dcjq-parent-li">
   <a href="https://www.sportyhq.com/tournament/view/2026-Bondi-Squash-Club-Champs"
      aria-label="2026 Bondi Squash Club Champs" title="2026 Bondi Squash Club Champs" id="28137">
     <svg></svg><span>2026 Bondi Squash Club Ch…<div><small>30 Nov to 5 Dec 2026</small></div></span></a></li>
</ul></body></html>
"""

LEAGUE_DRAW = """
<div class="container-fluid">
 <div class="past_round d-none">
  <div class="card shq-card"><div class="card-header"><strong class="shq-card-title">Week Starting Monday, 10th August</strong></div>
   <div class="card-body"><div class="table-responsive shq-table-region"><table class="shq-table">
    <thead><tr><th>Home Team</th><th>Away Team</th><th>Location</th><th>Time</th><th>Result</th></tr></thead>
    <tbody>
     <tr><td><a href="/league/view/team/95016">Mutch Park 05</a></td><td><a href="/league/view/team/95018">Bondi 08</a></td>
         <td><a href="https://www.sportyhq.com/club/view/Mutch-Park-Squash-Club">Mutch Park Squash &amp; Tennis Centre</a></td>
         <td><span class="badge badge-warning">13 August</span> 7:00pm</td><td><a href="/result/league/1">Update</a></td></tr>
     <tr><td><a href="/league/view/team/95017">Sydney Uni 04</a></td><td><a href="/league/view/team/95015">Hiscoes 05</a></td>
         <td><a href="#">Sydney University Squash Club</a></td><td><span class="badge">13 August</span> 6:30pm</td><td></td></tr>
    </tbody></table></div></div></div>
 </div>
 <div class="card shq-card"><div class="card-header"><strong class="shq-card-title">Week Starting Monday, 23rd November</strong></div>
  <div class="card-body"><div class="table-responsive shq-table-region"><table class="shq-table">
   <thead><tr><th>Home Team</th><th>Away Team</th><th>Location</th><th>Time</th><th>Result</th></tr></thead>
   <tbody>
    <tr><td><a href="/league/view/team/95018">Bondi 08</a></td><td><a href="/league/view/team/95014">Bondi 09</a></td>
        <td><a href="#">Bondi Waverley Squash Club</a></td><td><span class="badge">24 November</span> 7:30pm</td><td><a>Update</a></td></tr>
    <tr><td><a href="/league/view/team/95017">Sydney Uni 04</a></td><td><a href="/league/view/team/95016">Mutch Park 05</a></td>
        <td><a href="#">Sydney University Squash Club</a></td><td><span class="badge">26 November</span> 6:30pm</td><td></td></tr>
   </tbody></table></div></div></div>
 <div class="card shq-card"><div class="card-header"><strong class="shq-card-title">Week Starting Monday, 28th December</strong></div>
  <div class="card-body"><table class="shq-table">
   <thead><tr><th>Home Team</th><th>Away Team</th><th>Location</th><th>Time</th><th>Result</th></tr></thead>
   <tbody>
    <tr><td><a href="/league/view/team/95014">Bondi 09</a></td><td><a href="/league/view/team/95018">Bondi 08</a></td>
        <td><a href="#">Bondi Waverley Squash Club</a></td><td><span class="badge">1 January</span> 12:05am</td><td></td></tr>
   </tbody></table></div></div>
</div>
"""

TOURNAMENT_VIEW = """
<html><head><title>2026 Bondi Squash Club Champs | Tournaments - SportyHQ</title></head><body>
 <a href="/tournament/schedule/28137/139315?e=abc&t=1&teu=2">Men's Open</a>
 <a href="/tournament/schedule/28137/139321?e=abc&t=1&teu=2">Men's C Grade</a>
 <a href="/tournament/schedule/28137/139321?e=abc&t=1&teu=2">Men's C Grade</a>
 <a href="/tournament/schedule/99999/1">Some other tournament</a>
 <a href="/tournament/view/28137">not an event</a>
</body></html>
"""


def _event_page(title, rows):
    body = "".join(
        f"<tr><td>{w}</td><td>{pos}</td><td>{court}</td><td>{p1}</td><td>{p2}</td><td>{res}</td></tr>"
        for w, pos, court, p1, p2, res in rows
    )
    return f"""<html><head><title>{title} | 2026 Bondi Squash Club Champs | Tournaments - SportyHQ</title></head><body>
 <div class="tab-pane active" id="draws">bracket</div>
 <div class="tab-pane" id="times"><table class="table table-sm shq-table"><thead><tr>
  <th>Date / Time</th><th>Position ID</th><th>Location</th><th>Player 1</th><th>Player 2</th><th>Result</th></tr></thead>
  <tbody>{body}</tbody></table></div></body></html>"""


# Rows taken from the real Men's C Grade page (unscheduled rows show "9999999999999999 TBD").
EVENT_C_GRADE = _event_page("Men's C Grade", [
    ("9999999999999999 TBD", "A1", "-", "Robert Willows [1]", "", ""),
    ("9999999999999999 TBD", "A2", "-", "", "Dan Wheaton", ""),
    ("1796151600 2026-12-01 7:00pm", "A3", "BWSC - Court 4", "Nigel Robinson", "Ben Young", ""),
    ("1796068800 2026-11-30 8:00pm", "A17", "BWSC - Court 3", "Robert Willows [1]", "Dan Wheaton", "8-11, 11-4, 11-9, 10-12, 3-11"),
    ("1796407200 2026-12-04 6:00pm", "A25", "BWSC - Court 2", "Dan Wheaton", "", ""),
    ("1796065200 2026-11-30 7:00pm", "A14", "BWSC - Court 2", "Jake Rampton", "Daryl Fisher", "11-9, 12-10, 11-9"),
    ("1796500000 2026-12-05 12:30pm", "A26", "BWSC - Court 1", "Daniel Wheatonson", "Someone Else", ""),
])
EVENT_OPEN = _event_page("Men's Open", [
    ("1796146200 2026-12-01 5:30pm", "A1", "BWSC - Court 4", "Mark Page", "James Spalding", ""),
])


class QuickLinks(unittest.TestCase):
    def test_teams_and_tournaments(self):
        data = sp.parse_quick_links(SIDEBAR)
        self.assertEqual(set(data["teams"]), {"95018", "79778"})
        self.assertEqual(
            data["teams"]["95018"],
            {"id": "95018", "name": "Bondi 08", "league": "2026 Sydney Pennant", "division": "East Division 6"},
        )
        self.assertEqual(data["teams"]["79778"]["league"], "Box Internal Competition")
        self.assertEqual(
            data["tournaments"],
            {"28137": {"id": "28137", "name": "2026 Bondi Squash Club Champs",
                       "path": "/tournament/view/2026-Bondi-Squash-Club-Champs", "dates": "30 Nov to 5 Dec 2026"}},
        )

    def test_empty(self):
        self.assertEqual(sp.parse_quick_links("<html></html>"), {"teams": {}, "tournaments": {}})

    def test_player_name_and_draw_link(self):
        self.assertEqual(sp.parse_player_name(SIDEBAR), "Dan Wheaton")
        page = '<a href="/league/view/draw/5127/15368?x=1">Division Schedule</a>'
        self.assertEqual(sp.parse_draw_link(page), "/league/view/draw/5127/15368")
        self.assertIsNone(sp.parse_draw_link("<html></html>"))


class EndDate(unittest.TestCase):
    def test_formats(self):
        cases = {
            "30 Nov to 5 Dec 2026": date(2026, 12, 5),
            "5 Dec 2026": date(2026, 12, 5),
            "28 Dec 2026 to 3 Jan 2027": date(2027, 1, 3),
            "Oct 2015 to Dec 2015": date(2015, 12, 31),
            "Nov 2026": date(2026, 11, 30),
            "No date(s) given": None,
            "": None,
        }
        for text, expected in cases.items():
            self.assertEqual(sp.parse_end_date(text), expected, text)


class LeagueDraw(unittest.TestCase):
    def setUp(self):
        self.matches = sp.parse_league_draw(
            LEAGUE_DRAW, "95018", "2026 Sydney Pennant", "East Division 6", today=date(2026, 12, 1)
        )

    def test_only_my_team_across_all_rounds(self):
        self.assertEqual(
            [(m["home"], m["away"]) for m in self.matches],
            [("Mutch Park 05", "Bondi 08"), ("Bondi 08", "Bondi 09"), ("Bondi 09", "Bondi 08")],
        )

    def test_dates_times_and_year_inference(self):
        self.assertEqual(self.matches[0]["start"], datetime(2026, 8, 13, 19, 0))
        self.assertEqual(self.matches[1]["start"], datetime(2026, 11, 24, 19, 30))
        # Week starting 28 Dec 2026, match on 1 Jan -> rolls into 2027; 12:05am -> 00:05
        self.assertEqual(self.matches[2]["start"], datetime(2027, 1, 1, 0, 5))

    def test_fields(self):
        m = self.matches[1]
        self.assertEqual(m["location"], "Bondi Waverley Squash Club")
        self.assertEqual(m["division"], "East Division 6")
        self.assertEqual(m["uid"], "sportyhq-league-95018-95014-202611241930")

    def test_other_team(self):
        other = sp.parse_league_draw(LEAGUE_DRAW, "95015", today=date(2026, 12, 1))
        self.assertEqual(len(other), 1)


class TournamentEvents(unittest.TestCase):
    def test_event_links(self):
        self.assertEqual(
            sp.parse_tournament_events(TOURNAMENT_VIEW, "28137"),
            {"139315": "Men's Open", "139321": "Men's C Grade"},
        )


class TournamentEvent(unittest.TestCase):
    def parse(self, html=EVENT_C_GRADE, name="Dan Wheaton"):
        return sp.parse_tournament_event(html, name, "28137", "139321", "2026 Champs")

    def test_played_and_upcoming_matches(self):
        entered, matches = self.parse()
        self.assertTrue(entered)
        self.assertEqual([m["start"] for m in matches],
                         [datetime(2026, 11, 30, 20, 0), datetime(2026, 12, 4, 18, 0)])

        played, upcoming = matches
        self.assertEqual((played["player"], played["opponent"]), ("Dan Wheaton", "Robert Willows"))
        self.assertEqual(played["result"], "8-11, 11-4, 11-9, 10-12, 3-11")
        self.assertEqual(played["court"], "BWSC - Court 3")
        self.assertEqual(played["grade"], "Men's C Grade")

        # Round 3: scheduled, but opponent not decided yet
        self.assertEqual(upcoming["opponent"], "")
        self.assertEqual(upcoming["court"], "BWSC - Court 2")
        self.assertEqual(upcoming["uid"], "sportyhq-tournament-28137-139321-A25")

    def test_unscheduled_match_means_entered_but_no_event(self):
        html = _event_page("Men's C Grade", [("9999999999999999 TBD", "A2", "-", "", "Dan Wheaton", "")])
        self.assertEqual(self.parse(html), (True, []))

    def test_not_entered(self):
        self.assertEqual(self.parse(EVENT_OPEN), (False, []))

    def test_name_matching(self):
        # case-insensitive, whole words only ("Daniel Wheatonson" must not match "Dan Wheaton")
        entered, matches = self.parse(name="dan WHEATON")
        self.assertEqual(len(matches), 2)
        self.assertEqual(self.parse(name="Wheaton")[1][0]["opponent"], "Robert Willows")  # surname alone is a whole word
        self.assertEqual(len(self.parse(name="Daniel Wheatonson")[1]), 1)

    def test_pm_conversion_noon_and_midnight(self):
        html = _event_page("X", [
            ("1 2026-12-05 12:30pm", "A1", "C1", "Dan Wheaton", "B", ""),
            ("1 2026-12-05 12:05am", "A2", "C1", "Dan Wheaton", "B", ""),
        ])
        starts = [m["start"] for m in self.parse(html)[1]]
        self.assertEqual(starts, [datetime(2026, 12, 5, 12, 30), datetime(2026, 12, 5, 0, 5)])

    def test_page_without_schedule_table(self):
        self.assertEqual(self.parse("<html></html>"), (False, []))


if __name__ == "__main__":
    unittest.main()
