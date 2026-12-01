"""Fetch and assemble calendar events for the selected teams and tournaments."""
from __future__ import annotations

import asyncio
import logging
from datetime import date, timedelta

from aiohttp import ClientError, ClientSession

from .const import (
    BASE_URL,
    DEAD_TEAM_DAYS,
    DEAD_TOURNAMENT_DAYS,
    DORMANT_RECHECK_DAYS,
    LEAGUE_MATCH_MINUTES,
    TOURNAMENT_MATCH_MINUTES,
    USER_AGENT,
)
from .schedule_parser import (
    parse_draw_link,
    parse_end_date,
    parse_league_draw,
    parse_tournament_event,
    parse_tournament_events,
)

_LOGGER = logging.getLogger(__name__)


async def async_get_text(session: ClientSession, path: str) -> str:
    """GET a site-relative path (raises on HTTP errors)."""
    async with session.get(
        BASE_URL + path, headers={"User-Agent": USER_AGENT}, allow_redirects=True
    ) as response:
        response.raise_for_status()
        return await response.text()


def _league_event(match: dict) -> dict:
    description = " – ".join(p for p in (match["league"], match["division"]) if p)
    return {
        "uid": match["uid"],
        "start": match["start"],
        "duration_minutes": LEAGUE_MATCH_MINUTES,
        "summary": f"{match['home']} vs {match['away']}",
        "location": match["location"],
        "description": description,
    }


def _tournament_event(match: dict) -> dict:
    detail = ", ".join(p for p in (match["grade"], match["court"]) if p)
    description = " – ".join(p for p in (match["tournament"], match["grade"]) if p)
    if match["result"]:
        description += f"\nResult: {match['result']}"
    return {
        "uid": match["uid"],
        "start": match["start"],
        "duration_minutes": TOURNAMENT_MATCH_MINUTES,
        "summary": f"{match['player']} vs {match['opponent'] or 'TBD'} ({detail})",
        "location": match["court"],
        "description": description,
    }


async def async_fetch_events(
    session: ClientSession,
    team_ids: list[str],
    tournament_ids: list[str],
    teams: dict[str, dict],
    tournaments: dict[str, dict],
    player_name: str | None,
    draw_paths: dict[str, str],
    previous: dict[str, list[dict]],
    today: date | None = None,
    dormant: dict[str, date] | None = None,
    tournament_events: dict[str, tuple[date, list[str]]] | None = None,
) -> dict[str, list[dict]]:
    """Return events keyed by source ("team:<id>" / "tournament:<id>").

    If a source can't be fetched, its events from ``previous`` are kept so a
    transient SportyHQ error doesn't empty the calendar.

    A tournament has one schedule page per grade. The first time (and then
    daily while the player isn't found in any grade) every grade is scanned;
    afterwards only the grade(s) the player is entered in are fetched.
    ``tournament_events`` caches (date scanned, [event ids]) per tournament.

    "Dead" items are not polled:
      * tournaments that ended more than DEAD_TOURNAMENT_DAYS ago are skipped
        (events already loaded are kept until Home Assistant restarts);
      * teams with no draw, or whose newest match is older than DEAD_TEAM_DAYS,
        are recorded in ``dormant`` (team id -> date checked) and only
        re-checked every DORMANT_RECHECK_DAYS. Their last events are kept.
    """
    today = today or date.today()
    dormant = dormant if dormant is not None else {}
    tournament_events = tournament_events if tournament_events is not None else {}
    result: dict[str, list[dict]] = {}
    draw_html: dict[str, str] = {}

    for team_id in team_ids:
        key = f"team:{team_id}"
        meta = teams.get(team_id, {})
        checked = dormant.get(team_id)
        if checked and today - checked < timedelta(days=DORMANT_RECHECK_DAYS):
            result[key] = previous.get(key, [])
            continue
        try:
            path = draw_paths.get(team_id)
            if not path:
                path = parse_draw_link(await async_get_text(session, f"/league/view/team/{team_id}"))
                if path:
                    draw_paths[team_id] = path
            if not path:
                _LOGGER.debug("SportyHQ team %s has no division draw (box league?)", team_id)
                dormant[team_id] = today
                result[key] = []
                continue
            if path not in draw_html:
                draw_html[path] = await async_get_text(session, path)
            matches = parse_league_draw(
                draw_html[path],
                team_id,
                meta.get("league", ""),
                meta.get("division", ""),
                today,
            )
            result[key] = [_league_event(m) for m in matches]
            if matches and max(m["start"] for m in matches).date() < today - timedelta(
                days=DEAD_TEAM_DAYS
            ):
                _LOGGER.debug("SportyHQ team %s season is over; checking only daily", team_id)
                dormant[team_id] = today
            else:
                dormant.pop(team_id, None)
        except (ClientError, asyncio.TimeoutError) as err:
            _LOGGER.warning("SportyHQ: could not fetch draw for team %s: %s", team_id, err)
            result[key] = previous.get(key, [])

    for tournament_id in tournament_ids:
        key = f"tournament:{tournament_id}"
        ended = parse_end_date(tournaments.get(tournament_id, {}).get("dates", ""))
        if ended and ended < today - timedelta(days=DEAD_TOURNAMENT_DAYS):
            _LOGGER.debug("SportyHQ tournament %s ended %s; not fetching", tournament_id, ended)
            result[key] = previous.get(key, [])
            continue
        if not player_name:
            _LOGGER.warning("SportyHQ: could not determine your player name; skipping tournaments")
            break

        meta = tournaments.get(tournament_id, {})
        cached = tournament_events.get(tournament_id)
        if cached and cached[1]:
            event_ids = cached[1]
        elif cached and today - cached[0] < timedelta(days=DORMANT_RECHECK_DAYS):
            result[key] = []  # not entered in any grade; re-scan later
            continue
        else:
            event_ids = None  # scan every grade

        try:
            if event_ids is None:
                view_path = meta.get("path") or f"/tournament/view/{tournament_id}"
                event_ids = list(
                    parse_tournament_events(
                        await async_get_text(session, view_path), tournament_id
                    )
                )
            entered_in: list[str] = []
            matches: list[dict] = []
            for event_id in event_ids:
                html = await async_get_text(
                    session, f"/tournament/schedule/{tournament_id}/{event_id}"
                )
                entered, found = parse_tournament_event(
                    html, player_name, tournament_id, event_id, meta.get("name", "")
                )
                if entered:
                    entered_in.append(event_id)
                    matches.extend(found)
            tournament_events[tournament_id] = (today, entered_in)
            result[key] = [_tournament_event(m) for m in matches]
        except (ClientError, asyncio.TimeoutError) as err:
            _LOGGER.warning(
                "SportyHQ: could not fetch schedule for tournament %s: %s", tournament_id, err
            )
            result[key] = previous.get(key, [])

    return result


def team_label(team: dict) -> str:
    """'2026 Sydney Pennant – East Division 6 – Bondi 08'."""
    return " – ".join(p for p in (team.get("league"), team.get("division"), team.get("name")) if p)


def tournament_label(tournament: dict) -> str:
    """'2026 Bondi Squash Club Champs – 30 Nov to 5 Dec 2026'."""
    return " – ".join(p for p in (tournament.get("name"), tournament.get("dates")) if p)


def find_new(
    available: dict[str, dict],
    selected: list[str],
    known: list[str],
    today: date | None = None,
    is_tournaments: bool = False,
) -> dict[str, dict]:
    """Items offered by SportyHQ that aren't selected and weren't seen before.

    Tournaments that ended more than DEAD_TOURNAMENT_DAYS ago are ignored,
    since there would be nothing to add to the calendar.
    """
    today = today or date.today()
    new = {}
    for item_id, meta in available.items():
        if item_id in selected or item_id in known:
            continue
        if is_tournaments:
            ended = parse_end_date(meta.get("dates", ""))
            if ended and ended < today - timedelta(days=DEAD_TOURNAMENT_DAYS):
                continue
        new[item_id] = meta
    return new


def flatten_events(by_source: dict[str, list[dict]]) -> list[dict]:
    """De-duplicate (e.g. two selected teams in the same match) and sort."""
    unique = {e["uid"]: e for events in by_source.values() for e in events}
    return sorted(unique.values(), key=lambda e: e["start"])
