"""Tests for cookie fallback / re-auth in __init__.py using stubbed Home Assistant.

Run: python -m unittest discover tests
"""
import asyncio
import importlib.util
import os
import sys
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PKG_DIR = os.path.join(HERE, "..", "custom_component", "sportyhq")


# ── minimal Home Assistant stubs ─────────────────────────────────────────────
class ConfigEntryAuthFailed(Exception):
    pass


class FakeCoordinator:
    def __init__(self, hass, logger, name, update_method, update_interval, config_entry):
        self.update_method = update_method
        self.data = None

    async def async_config_entry_first_refresh(self):
        self.data = await self.update_method()


def _stub(name, **attrs):
    module = types.ModuleType(name)
    module.__dict__.update(attrs)
    sys.modules[name] = module
    return module


_stub("homeassistant")
_stub("homeassistant.config_entries", ConfigEntry=object)
_stub("homeassistant.core", HomeAssistant=object)
_stub("homeassistant.exceptions", ConfigEntryAuthFailed=ConfigEntryAuthFailed)
_stub("homeassistant.helpers")
_stub("homeassistant.helpers.update_coordinator", DataUpdateCoordinator=FakeCoordinator)

pkg = types.ModuleType("sportyhq")
pkg.__path__ = [PKG_DIR]
sys.modules["sportyhq"] = pkg
sys.path.insert(0, HERE)
from test_schedule_parser import SIDEBAR  # noqa: E402

for name in ("const", "schedule_parser", "stats_parser", "calendar_data", "__init__"):
    mod_name = "sportyhq" if name == "__init__" else f"sportyhq.{name}"
    spec = importlib.util.spec_from_file_location(
        mod_name, os.path.join(PKG_DIR, f"{name}.py"),
        submodule_search_locations=[PKG_DIR] if name == "__init__" else None,
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = module
    spec.loader.exec_module(module)

integration = sys.modules["sportyhq"]

LOGGED_IN = "<html><head><title>Dan Wheaton - SportyHQ</title></head><body></body></html>"
GOOD, STALE = "good-cookie", "stale-cookie"


# ── fake aiohttp session: only GOOD is accepted ──────────────────────────────
class FakeResponse:
    def __init__(self, url, body):
        self.url, self._body = url, body

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        pass

    async def text(self):
        return self._body


class FakeJar:
    def __init__(self):
        self.cookies = {}

    def update_cookies(self, cookies, response_url=None):
        self.cookies.update(cookies)


class FakeClientSession:
    attempts = []
    page = LOGGED_IN

    def __init__(self, cookie_jar=None):
        self.cookie_jar = cookie_jar or FakeJar()

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def get(self, url, **kwargs):
        cookie = self.cookie_jar.cookies.get("sportyhq_v10")
        FakeClientSession.attempts.append(cookie)
        if cookie == GOOD:
            return FakeResponse(url, FakeClientSession.page)
        return FakeResponse("https://www.sportyhq.com/", "<html>home</html>")


class FakeEntry:
    entry_id = "abc"

    def __init__(self, data=None, options=None):
        self.data = data or {}
        self.options = options or {}

    def async_on_unload(self, cb):
        pass

    def add_update_listener(self, cb):
        return cb


class FakeConfigEntries:
    async def async_forward_entry_setups(self, entry, platforms):
        pass


class FakeHass:
    def __init__(self):
        self.data = {}
        self.config_entries = FakeConfigEntries()


def setup(entry, page=LOGGED_IN):
    FakeClientSession.attempts = []
    FakeClientSession.page = page
    integration.ClientSession = FakeClientSession
    integration.CookieJar = lambda unsafe=False: FakeJar()
    hass = FakeHass()
    return asyncio.run(integration.async_setup_entry(hass, entry)), hass


class CookieCandidates(unittest.TestCase):
    def test_order_and_dedupe(self):
        entry = FakeEntry({"session_cookie": "A"}, {"session_cookie": "B"})
        self.assertEqual(integration.get_session_cookies(entry), [("options", "B"), ("setup", "A")])
        same = FakeEntry({"session_cookie": "A"}, {"session_cookie": "A"})
        self.assertEqual(integration.get_session_cookies(same), [("options", "A")])
        self.assertEqual(integration.get_session_cookies(FakeEntry({"session_cookie": "A"})), [("setup", "A")])


class Fallback(unittest.TestCase):
    def test_good_cookie_single_attempt(self):
        ok, hass = setup(FakeEntry({"session_cookie": GOOD}))
        self.assertTrue(ok)
        self.assertEqual(FakeClientSession.attempts[:1], [GOOD])

    def test_stale_options_cookie_falls_back_to_setup_cookie(self):
        entry = FakeEntry({"session_cookie": GOOD}, {"session_cookie": STALE})
        with self.assertLogs("sportyhq", level="WARNING") as logs:
            ok, hass = setup(entry)
        self.assertTrue(ok)
        self.assertEqual(FakeClientSession.attempts[:2], [STALE, GOOD])
        self.assertIn("using the session cookie from setup", "\n".join(logs.output))
        self.assertIn("available_teams", hass.data["sportyhq"]["abc"].data)

    def test_good_options_cookie_wins(self):
        entry = FakeEntry({"session_cookie": STALE}, {"session_cookie": GOOD})
        setup(entry)
        self.assertEqual(FakeClientSession.attempts[:1], [GOOD])

    def test_all_cookies_rejected_raises_auth_failed(self):
        entry = FakeEntry({"session_cookie": STALE}, {"session_cookie": "also-stale"})
        with self.assertRaises(ConfigEntryAuthFailed):
            setup(entry)
        self.assertEqual(FakeClientSession.attempts, ["also-stale", STALE])


class NewItems(unittest.TestCase):
    """coordinator.data["new_teams"/"new_tournaments"] drive the binary sensor."""

    def data(self, options):
        _, hass = setup(FakeEntry({"session_cookie": GOOD}, options), page=SIDEBAR)
        return hass.data["sportyhq"]["abc"].data

    def test_nothing_selected_or_seen_flags_everything(self):
        data = self.data({})
        self.assertEqual(set(data["new_teams"]), {"95018", "79778"})
        self.assertEqual(set(data["new_tournaments"]), {"28137"})

    def test_selected_items_are_not_new(self):
        data = self.data({"teams": ["95018"], "tournaments": ["28137"]})
        self.assertEqual(set(data["new_teams"]), {"79778"})
        self.assertEqual(data["new_tournaments"], {})

    def test_acknowledged_items_are_not_new_until_something_else_appears(self):
        data = self.data({"teams": ["95018"], "known_teams": ["95018"], "known_tournaments": ["28137"]})
        self.assertEqual(set(data["new_teams"]), {"79778"})  # appeared after the last Configure
        data = self.data({"known_teams": ["95018", "79778"], "known_tournaments": ["28137"]})
        self.assertEqual((data["new_teams"], data["new_tournaments"]), ({}, {}))


if __name__ == "__main__":
    unittest.main()
