"""Binary sensor that turns on when SportyHQ lists a new team or tournament."""
from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .calendar_data import team_label, tournament_label
from .const import DOMAIN


class SportyHQNewItemsBinarySensor(CoordinatorEntity, BinarySensorEntity):
    """On while there are teams/tournaments you haven't ticked or dismissed.

    Open Configure and press Submit to mark everything currently listed as
    seen (tick the ones you want in the calendar first).
    """

    _attr_name = "SportyHQ New Teams or Tournaments"

    def __init__(self, coordinator, config_entry_id: str) -> None:
        super().__init__(coordinator)
        self._config_entry_id = config_entry_id
        self._attr_unique_id = f"{config_entry_id}_new_items"

    @property
    def _data(self) -> dict:
        return self.coordinator.data or {}

    @property
    def is_on(self) -> bool:
        return bool(self._data.get("new_teams") or self._data.get("new_tournaments"))

    @property
    def icon(self) -> str:
        return "mdi:bell-badge" if self.is_on else "mdi:bell-outline"

    @property
    def extra_state_attributes(self) -> dict:
        teams = [team_label(t) for t in self._data.get("new_teams", {}).values()]
        tournaments = [
            tournament_label(t) for t in self._data.get("new_tournaments", {}).values()
        ]
        return {
            "count": len(teams) + len(tournaments),
            "new_teams": teams,
            "new_tournaments": tournaments,
        }

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._config_entry_id)},
            "name": "SportyHQ",
            "manufacturer": "SportyHQ",
            "model": "SportyHQ Integration",
            "entry_type": "service",
        }


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up the SportyHQ binary sensor."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities([SportyHQNewItemsBinarySensor(coordinator, config_entry.entry_id)])
