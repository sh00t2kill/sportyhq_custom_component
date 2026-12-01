"""SportyHQ calendar: draws for the selected teams and tournaments."""
from __future__ import annotations

from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from .const import DOMAIN


class SportyHQCalendar(CoordinatorEntity, CalendarEntity):
    """One calendar containing every selected team/tournament match."""

    _attr_name = "SportyHQ Calendar"
    _attr_icon = "mdi:racquetball"

    def __init__(self, coordinator, config_entry_id: str) -> None:
        super().__init__(coordinator)
        self._config_entry_id = config_entry_id
        self._attr_unique_id = f"{config_entry_id}_calendar"

    @property
    def device_info(self):
        return {
            "identifiers": {(DOMAIN, self._config_entry_id)},
            "name": "SportyHQ",
            "manufacturer": "SportyHQ",
            "model": "SportyHQ Integration",
            "entry_type": "service",
        }

    def _events(self) -> list[CalendarEvent]:
        """Convert scraped (naive, local-time) events to CalendarEvents."""
        tz = dt_util.get_default_time_zone()
        events = []
        for raw in (self.coordinator.data or {}).get("events", []):
            start = raw["start"].replace(tzinfo=tz)
            events.append(
                CalendarEvent(
                    start=start,
                    end=start + timedelta(minutes=raw["duration_minutes"]),
                    summary=raw["summary"],
                    location=raw["location"] or None,
                    description=raw["description"] or None,
                    uid=raw["uid"],
                )
            )
        return events

    @property
    def event(self) -> CalendarEvent | None:
        """The current or next upcoming event."""
        now = dt_util.now()
        upcoming = [e for e in self._events() if e.end > now]
        return min(upcoming, key=lambda e: e.start, default=None)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Events overlapping [start_date, end_date)."""
        return [
            e for e in self._events() if e.end > start_date and e.start < end_date
        ]


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Set up the SportyHQ calendar."""
    coordinator = hass.data[DOMAIN][config_entry.entry_id]
    async_add_entities([SportyHQCalendar(coordinator, config_entry.entry_id)])
