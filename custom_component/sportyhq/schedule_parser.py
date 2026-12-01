"""HTML parsing for SportyHQ schedules (no Home Assistant imports).

Handles three kinds of page:
  * any logged-in page's "Quick Links" sidebar (to discover teams/tournaments)
  * a league division draw (/league/view/draw/<round>/<division>)
  * a tournament's all-grades schedule (/tournament/live_schedule/<id>)
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from bs4 import BeautifulSoup

_TEAM_HREF = re.compile(r"/league/view/team/(\d+)")
_DIVISION_HREF = re.compile(r"/league/view/division/\d+")
_DRAW_HREF = re.compile(r"/league/view/draw/\d+/\d+")
_TOURNAMENT_HREF = re.compile(r"/tournament/view/")

_WEEK_HEADER = re.compile(
    r"Week Starting\s+([A-Za-z]+),?\s+(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+)", re.I
)
_DAY_MONTH = re.compile(r"(\d{1,2})\s+([A-Za-z]+)")
_TIME_12H = re.compile(r"(\d{1,2}):(\d{2})\s*([ap])\.?m", re.I)
_STATE_SUFFIX = re.compile(r"\s*\([A-Za-z]{2,3}\)\s*$")
_TOURNAMENT_WHEN = re.compile(r"(\d{4})-(\d{2})-(\d{2})\s+(\d{1,2}):(\d{2})\s*([ap])m", re.I)

_MONTHS = {
    m: i
    for i, m in enumerate(
        ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"],
        start=1,
    )
}
_WEEKDAYS = {
    d: i
    for i, d in enumerate(["mon", "tue", "wed", "thu", "fri", "sat", "sun"])
}


def _text(el) -> str:
    return re.sub(r"\s+", " ", el.get_text(" ", strip=True)).strip() if el else ""


def _month(name: str) -> int | None:
    return _MONTHS.get(name[:3].lower())


def _path(href: str) -> str:
    """Strip scheme/host and query string, leaving a site-relative path."""
    href = re.sub(r"^https?://[^/]+", "", href)
    return href.split("?", 1)[0]


# ── Quick links / identity ───────────────────────────────────────────────────


def parse_quick_links(html: str) -> dict:
    """Return {"teams": {id: {...}}, "tournaments": {id: {...}}} from the sidebar."""
    soup = BeautifulSoup(html, "html.parser")
    teams: dict[str, dict] = {}
    tournaments: dict[str, dict] = {}

    quick = soup.select_one("li.quick-links")
    for li in quick.find_next_siblings("li") if quick else []:
        top = li.find("a", recursive=False)
        for a in li.find_all("a", href=_TEAM_HREF):
            team_id = _TEAM_HREF.search(a["href"]).group(1)
            if team_id in teams:
                continue
            division = li.find("a", href=_DIVISION_HREF)
            teams[team_id] = {
                "id": team_id,
                "name": _text(a),
                "league": _text(top),
                "division": _text(division),
            }
        for a in li.find_all("a", href=_TOURNAMENT_HREF):
            tournament_id = a.get("id", "")
            if not tournament_id.isdigit() or tournament_id in tournaments:
                continue
            tournaments[tournament_id] = {
                "id": tournament_id,
                "name": a.get("title") or a.get("aria-label") or _text(a),
                "path": _path(a["href"]),
                "dates": _text(a.find("small")),
            }
    return {"teams": teams, "tournaments": tournaments}


_FULL_DATE = re.compile(r"(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{4})")
_MONTH_YEAR = re.compile(r"([A-Za-z]{3,9})\s+(\d{4})")


def parse_end_date(dates: str) -> date | None:
    """End date from text like '30 Nov to 5 Dec 2026' or 'Oct 2015 to Dec 2015'.

    Returns None if it can't be worked out (callers should then assume the
    item is still live).
    """
    for match in reversed(list(_FULL_DATE.finditer(dates))):
        month = _month(match.group(2))
        if month:
            try:
                return date(int(match.group(3)), month, int(match.group(1)))
            except ValueError:
                return None
    for match in reversed(list(_MONTH_YEAR.finditer(dates))):
        month = _month(match.group(1))
        if month:  # month only: assume the last day
            year = int(match.group(2))
            next_month = date(year + month // 12, month % 12 + 1, 1)
            return next_month - timedelta(days=1)
    return None


def parse_player_name(html: str) -> str | None:
    """The logged-in player's name, e.g. 'Dan Wheaton' (from /my_stats)."""
    soup = BeautifulSoup(html, "html.parser")
    if soup.title:
        match = re.match(r"(.+?)\s+-\s+SportyHQ\s*$", soup.title.get_text(strip=True))
        if match:
            return match.group(1).strip()
    strong = soup.select_one(".ui-identity-text strong")
    return _text(strong) or None


def parse_draw_link(team_page_html: str) -> str | None:
    """Site-relative path of the division draw linked from a team page."""
    soup = BeautifulSoup(team_page_html, "html.parser")
    link = soup.find("a", href=_DRAW_HREF)
    return _path(link["href"]) if link else None


# ── League draw ──────────────────────────────────────────────────────────────


def _week_start(header: str, today: date) -> date | None:
    """Resolve 'Week Starting Monday, 23rd November' to a full date.

    The page omits the year, but the weekday pins it down.
    """
    match = _WEEK_HEADER.search(header)
    if not match:
        return None
    weekday = _WEEKDAYS.get(match.group(1)[:3].lower())
    month = _month(match.group(3))
    if month is None:
        return None
    day = int(match.group(2))
    candidates = []
    for year in (today.year - 1, today.year, today.year + 1):
        try:
            candidate = date(year, month, day)
        except ValueError:
            continue
        if weekday is None or candidate.weekday() == weekday:
            candidates.append(candidate)
    if not candidates:
        return None
    return min(candidates, key=lambda c: abs((c - today).days))


def parse_league_draw(
    html: str,
    team_id: str,
    league: str = "",
    division: str = "",
    today: date | None = None,
) -> list[dict]:
    """Matches involving ``team_id`` from a division draw page (all rounds)."""
    today = today or date.today()
    soup = BeautifulSoup(html, "html.parser")
    matches: list[dict] = []

    for card in soup.select("div.shq-card"):
        table = card.find("table")
        if table is None or "home team" not in _text(table.find("thead")).lower():
            continue
        week = _week_start(_text(card.select_one(".shq-card-title")), today)
        if week is None:
            continue

        for row in table.select("tbody tr"):
            cells = row.find_all("td")
            if len(cells) < 4:
                continue
            home_a = cells[0].find("a", href=_TEAM_HREF)
            away_a = cells[1].find("a", href=_TEAM_HREF)
            if not home_a or not away_a:
                continue  # e.g. a bye
            home_id = _TEAM_HREF.search(home_a["href"]).group(1)
            away_id = _TEAM_HREF.search(away_a["href"]).group(1)
            if team_id not in (home_id, away_id):
                continue

            when = _text(cells[3])
            day_month = _DAY_MONTH.search(when)
            clock = _TIME_12H.search(when)
            if not day_month or not clock:
                continue
            month = _month(day_month.group(2))
            if month is None:
                continue

            hour = int(clock.group(1)) % 12 + (12 if clock.group(3).lower() == "p" else 0)
            year = week.year
            try:
                start = datetime(year, month, int(day_month.group(1)), hour, int(clock.group(2)))
            except ValueError:
                continue
            if start.date() < week - timedelta(days=31):
                start = start.replace(year=year + 1)  # week in Dec, match in Jan

            matches.append(
                {
                    "kind": "league",
                    "uid": f"sportyhq-league-{home_id}-{away_id}-{start:%Y%m%d%H%M}",
                    "start": start,
                    "home": _text(home_a),
                    "away": _text(away_a),
                    "location": _text(cells[2]),
                    "league": league,
                    "division": division,
                    "team_id": team_id,
                }
            )
    return matches


# ── Tournament schedule ──────────────────────────────────────────────────────


def parse_tournament_events(html: str, tournament_id: str) -> dict[str, str]:
    """{event_id: name} for each grade/draw linked from a tournament page."""
    soup = BeautifulSoup(html, "html.parser")
    pattern = re.compile(rf"^/tournament/schedule/{re.escape(tournament_id)}/(\d+)$")
    events: dict[str, str] = {}
    for a in soup.find_all("a", href=True):
        match = pattern.match(_path(a["href"]))
        if match and match.group(1) not in events:
            events[match.group(1)] = _text(a)
    return events


def _clean_player(name: str) -> str:
    """'Robert Willows [1]' -> 'Robert Willows' (drop seed / state suffixes)."""
    name = re.sub(r"\s*\[[^\]]*\]\s*", " ", name)
    return _STATE_SUFFIX.sub("", name).strip()


def parse_tournament_event(
    html: str,
    player_name: str,
    tournament_id: str = "",
    event_id: str = "",
    tournament_name: str = "",
) -> tuple[bool, list[dict]]:
    """Parse one grade's "Schedule & Results" table.

    Returns (is_entered, matches): whether ``player_name`` appears anywhere in
    the draw, and that player's matches that have a start time (played or
    upcoming). A blank opponent means the opponent isn't decided yet.
    """
    soup = BeautifulSoup(html, "html.parser")
    table = soup.select_one("#times table")
    if table is None:
        return False, []
    grade = soup.title.get_text(strip=True).split("|")[0].strip() if soup.title else ""
    name_re = re.compile(r"(?<!\w)" + re.escape(player_name.strip()) + r"(?!\w)", re.I)

    entered = False
    matches: list[dict] = []
    for row in table.select("tbody tr"):
        cells = [_text(c) for c in row.find_all("td")]
        if len(cells) < 5:
            continue
        when, position, court, side_a, side_b = cells[:5]
        result = cells[5] if len(cells) > 5 else ""
        player_a, player_b = _clean_player(side_a), _clean_player(side_b)
        if name_re.search(player_a):
            opponent = player_b
        elif name_re.search(player_b):
            opponent = player_a
        else:
            continue
        entered = True

        stamp = _TOURNAMENT_WHEN.search(when)
        if not stamp:
            continue  # not scheduled yet ("TBD")
        year, month, day, hour, minute, meridiem = stamp.groups()
        start = datetime(
            int(year),
            int(month),
            int(day),
            int(hour) % 12 + (12 if meridiem.lower() == "p" else 0),
            int(minute),
        )
        matches.append(
            {
                "kind": "tournament",
                "uid": f"sportyhq-tournament-{tournament_id}-{event_id}-{position}",
                "start": start,
                "player": player_a if name_re.search(player_a) else player_b,
                "opponent": opponent,
                "court": "" if court.strip() in ("", "-") else court.strip(),
                "grade": grade,
                "position": position,
                "result": result,
                "tournament": tournament_name,
            }
        )
    return entered, matches
