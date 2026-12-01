from homeassistant import config_entries
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)
import voluptuous as vol

from .calendar_data import team_label, tournament_label
from .const import (
    CONF_KNOWN_TEAMS,
    CONF_KNOWN_TOURNAMENTS,
    CONF_SESSION_COOKIE,
    CONF_TEAMS,
    CONF_TOURNAMENTS,
    DOMAIN,
)


def _current_cookie(config_entry) -> str:
    return config_entry.options.get(CONF_SESSION_COOKIE) or config_entry.data.get(
        CONF_SESSION_COOKIE, ""
    )


class SportyHQConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle a config flow for SportyHQ."""

    async def async_step_user(self, user_input=None):
        if user_input is not None:
            return self.async_create_entry(title="SportyHQ", data=user_input)

        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required("session_cookie"): str,
                }
            ),
        )

    async def async_step_import(self, user_input=None):
        """Handle import from configuration.yaml."""
        return await self.async_step_user(user_input)

    async def async_step_reconfigure(self, user_input=None):
        """Handle reconfiguration of the integration."""
        config_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )

        if user_input is not None:
            self.hass.config_entries.async_update_entry(
                config_entry, data={**config_entry.data, **user_input}
            )
            await self.hass.config_entries.async_reload(config_entry.entry_id)
            return self.async_abort(reason="reconfigure_successful")

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        "session_cookie",
                        default=config_entry.data.get("session_cookie"),
                    ): str,
                }
            ),
        )

    async def async_step_reauth(self, entry_data):
        """Start re-authentication after the session cookie was rejected."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        """Ask for a fresh session cookie."""
        config_entry = self.hass.config_entries.async_get_entry(
            self.context["entry_id"]
        )

        if user_input is not None:
            # Drop any cookie saved through the options flow so the new one is used.
            options = {
                k: v for k, v in config_entry.options.items() if k != CONF_SESSION_COOKIE
            }
            self.hass.config_entries.async_update_entry(
                config_entry,
                data={**config_entry.data, **user_input},
                options=options,
            )
            await self.hass.config_entries.async_reload(config_entry.entry_id)
            return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_SESSION_COOKIE): str}),
        )

    @staticmethod
    def async_get_options_flow(config_entry):
        return SportyHQOptionsFlowHandler(config_entry)


def _select(options: dict[str, str], selected: list[str]) -> SelectSelector:
    """Multi-select of {value: label}; keeps stale selections visible."""
    choices = [SelectOptionDict(value=v, label=label) for v, label in options.items()]
    choices += [
        SelectOptionDict(value=v, label=f"{v} (no longer in your quick links)")
        for v in selected
        if v not in options
    ]
    return SelectSelector(
        SelectSelectorConfig(
            options=choices, multiple=True, mode=SelectSelectorMode.LIST
        )
    )


class SportyHQOptionsFlowHandler(config_entries.OptionsFlowWithConfigEntry):
    """Handle options flow for SportyHQ."""

    def _available(self) -> dict:
        coordinator = self.hass.data.get(DOMAIN, {}).get(self.config_entry.entry_id)
        return (coordinator.data if coordinator else None) or {}

    async def async_step_init(self, user_input=None):
        data = self._available()

        if user_input is not None:
            # Everything on screen has now been seen, so it stops counting as
            # "new" (kept as a union so a failed refresh can't forget items).
            known_teams = set(self.options.get(CONF_KNOWN_TEAMS, [])) | set(
                data.get("available_teams", {})
            )
            known_tournaments = set(self.options.get(CONF_KNOWN_TOURNAMENTS, [])) | set(
                data.get("available_tournaments", {})
            )
            return self.async_create_entry(
                title="",
                data={
                    **user_input,
                    CONF_KNOWN_TEAMS: sorted(known_teams),
                    CONF_KNOWN_TOURNAMENTS: sorted(known_tournaments),
                },
            )

        teams = {tid: team_label(t) for tid, t in data.get("available_teams", {}).items()}
        tournaments = {
            tid: tournament_label(t)
            for tid, t in data.get("available_tournaments", {}).items()
        }
        sel_teams = list(self.options.get(CONF_TEAMS, []))
        sel_tournaments = list(self.options.get(CONF_TOURNAMENTS, []))

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SESSION_COOKIE,
                        default=_current_cookie(self.config_entry),
                    ): str,
                    vol.Optional(CONF_TEAMS, default=sel_teams): _select(teams, sel_teams),
                    vol.Optional(CONF_TOURNAMENTS, default=sel_tournaments): _select(
                        tournaments, sel_tournaments
                    ),
                }
            ),
        )
