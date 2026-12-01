"""SportyHQ custom integration."""
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from datetime import date, timedelta
import logging
import yarl
from aiohttp import ClientSession, CookieJar
from bs4 import BeautifulSoup

from .calendar_data import async_fetch_events, find_new, flatten_events
from .const import (
    BASE_URL,
    CONF_KNOWN_TEAMS,
    CONF_KNOWN_TOURNAMENTS,
    CONF_SESSION_COOKIE,
    CONF_TEAMS,
    CONF_TOURNAMENTS,
    DOMAIN,
    PLATFORMS,
    SESSION_COOKIE_NAME,
    USER_AGENT,
)
from .schedule_parser import parse_player_name, parse_quick_links
from .stats_parser import parse_stats
_LOGGER = logging.getLogger(__name__)


def get_session_cookies(entry: ConfigEntry) -> list[tuple[str, str]]:
    """Candidate (source, cookie) pairs in the order to try them.

    A cookie saved through the options flow wins; the one entered at setup is
    the fallback in case the options one has gone stale.
    """
    candidates = []
    for source, cookie in (
        ("options", entry.options.get(CONF_SESSION_COOKIE)),
        ("setup", entry.data.get(CONF_SESSION_COOKIE)),
    ):
        if cookie and cookie not in (c for _, c in candidates):
            candidates.append((source, cookie))
    return candidates


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up SportyHQ from a config entry."""
    hass.data.setdefault(DOMAIN, {})

    # Per-entry caches that survive between refreshes.
    draw_paths: dict[str, str] = {}
    events_by_source: dict[str, list[dict]] = {}
    dormant_teams: dict[str, date] = {}
    tournament_events: dict[str, tuple[date, list[str]]] = {}

    async def async_collect(session, stats_page_content: str, final_url: str) -> dict:
        """Build the coordinator data from a logged-in /my_stats page."""
        data = parse_stats(stats_page_content)

        # Teams/tournaments listed in the sidebar of the logged-in page,
        # offered as choices in the options flow.
        discovered = parse_quick_links(stats_page_content)
        data["available_teams"] = discovered["teams"]
        data["available_tournaments"] = discovered["tournaments"]
        data["new_teams"] = find_new(
            discovered["teams"],
            entry.options.get(CONF_TEAMS, []),
            entry.options.get(CONF_KNOWN_TEAMS, []),
        )
        data["new_tournaments"] = find_new(
            discovered["tournaments"],
            entry.options.get(CONF_TOURNAMENTS, []),
            entry.options.get(CONF_KNOWN_TOURNAMENTS, []),
            is_tournaments=True,
        )

        # Calendar events for the user's selection (opt-in; empty by default).
        nonlocal events_by_source
        events_by_source = await async_fetch_events(
            session,
            list(entry.options.get(CONF_TEAMS, [])),
            list(entry.options.get(CONF_TOURNAMENTS, [])),
            discovered["teams"],
            discovered["tournaments"],
            parse_player_name(stats_page_content),
            draw_paths,
            events_by_source,
            dormant=dormant_teams,
            tournament_events=tournament_events,
        )
        data["events"] = flatten_events(events_by_source)

        if not data.get("sportyhq_rating"):
            soup = BeautifulSoup(stats_page_content, "html.parser")
            title = soup.title.get_text(strip=True) if soup.title else "<no title>"
            _LOGGER.warning(
                "SportyHQ: loaded %s (title: %r) but could not find any stats. "
                "The page layout may have changed or a bot-check page was returned. "
                "Enable debug logging to see the page content.",
                final_url,
                title,
            )
            _LOGGER.debug(
                "SportyHQ page content (first 3000 chars): %s",
                stats_page_content[:3000],
            )

        _LOGGER.debug("Fetched data from SportyHQ: %s", data)
        return data

    async def async_fetch_data():
        """Fetch data from SportyHQ, trying each stored session cookie."""
        my_stats_url = f"{BASE_URL}/my_stats"
        headers = {"User-Agent": USER_AGENT}
        candidates = get_session_cookies(entry)

        for index, (source, cookie) in enumerate(candidates):
            # Use an unsafe cookie jar so the bare domain cookie is accepted
            jar = CookieJar(unsafe=True)
            async with ClientSession(cookie_jar=jar) as session:
                session.cookie_jar.update_cookies(
                    {SESSION_COOKIE_NAME: cookie},
                    response_url=yarl.URL(BASE_URL),
                )
                async with session.get(
                    my_stats_url, headers=headers, allow_redirects=True
                ) as stats_response:
                    final_url = str(stats_response.url)
                    if "my_stats" not in final_url:
                        _LOGGER.warning(
                            "SportyHQ: the session cookie from %s was rejected "
                            "(redirected to %s)",
                            source,
                            final_url,
                        )
                        continue
                    stats_page_content = await stats_response.text()

                if index > 0:
                    _LOGGER.warning(
                        "SportyHQ: using the session cookie from %s because the "
                        "newer one was rejected. Update it via Configure.",
                        source,
                    )
                return await async_collect(session, stats_page_content, final_url)

        # Every stored cookie was rejected: ask the user for a new one.
        raise ConfigEntryAuthFailed(
            "SportyHQ session cookie is expired or invalid"
        )

    coordinator = DataUpdateCoordinator(
        hass,
        _LOGGER,
        name="sportyhq",
        update_method=async_fetch_data,
        update_interval=timedelta(minutes=60),
        config_entry=entry,
    )

    await coordinator.async_config_entry_first_refresh()

    # Log the initial data fetched by the coordinator
    _LOGGER.debug("Initial data from coordinator: %s", coordinator.data)

    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    # Reload when options (cookie, selected teams/tournaments) change
    entry.async_on_unload(
        entry.add_update_listener(async_update_entry)
    )
    return True

async def async_update_entry(hass: HomeAssistant, entry: ConfigEntry):
    """Handle updates to the config entry."""
    await hass.config_entries.async_reload(entry.entry_id)

async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        hass.data[DOMAIN].pop(entry.entry_id)
    return unload_ok
