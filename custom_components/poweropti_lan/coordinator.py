"""One coordinator per meter, shared by every platform entity."""

from __future__ import annotations

import logging
import time
from dataclasses import replace
from datetime import timedelta
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import InvalidTime, MeterError, PowerOptiClient, Reading, Unreachable
from .const import DEFAULT_SECONDS, DOMAIN, INTERVAL

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
type PowerOptiEntry = ConfigEntry[PowerOptiCoordinator]


class PowerOptiCoordinator(DataUpdateCoordinator[Reading]):
    """Keep energy history isolated by reader, even after address changes."""

    def __init__(self, hass: HomeAssistant, entry: PowerOptiEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=entry.title,
            config_entry=entry,
            update_interval=timedelta(
                seconds=entry.options.get(INTERVAL, DEFAULT_SECONDS)
            ),
        )
        self.client = PowerOptiClient(
            async_get_clientsession(hass), entry.data[CONF_HOST]
        )
        self.entry = entry
        self.signal: int | None = None
        self.status = "offline"
        self._next_check = 0.0
        self._counters: dict[str, int] = {}

    async def _async_update_data(self) -> Reading:
        check = time.monotonic() >= self._next_check or not self.last_update_success
        box = None
        try:
            if check:
                box = await self.client.async_box_id()
                if self.entry.unique_id and box != self.entry.unique_id:
                    self.status = "identity"
                    raise UpdateFailed("PowerOpti identity could not be verified")
                self.signal = await self.client.async_signal()
            reading = await self.client.async_read()
        except MeterError as err:
            if isinstance(err, InvalidTime):
                self.status = "stale"
            elif isinstance(err, Unreachable):
                self.status = "offline"
            else:
                self.status = "invalid"
            raise UpdateFailed(str(err)) from err
        counters = {"import": reading.imported_wh, "export": reading.exported_wh}
        if any(value < self._counters.get(key, 0) for key, value in counters.items()):
            self.status = "decreased"
            raise UpdateFailed(
                "Energy counter decreased. Check the meter and its IP address."
            )
        if check:
            if box and not self.entry.unique_id:
                # Bind 1.0 entries on the first valid reading without renaming them.
                if self.hass.config_entries.async_entry_for_domain_unique_id(
                    DOMAIN, box
                ):
                    self.status = "identity"
                    raise UpdateFailed("PowerOpti already in use")
                self.hass.config_entries.async_update_entry(self.entry, unique_id=box)
            self._next_check = time.monotonic() + 60
        # A compact response can contain zero placeholders for optional tariffs.
        # Never pass a false reset to statistics or suppress valid grid totals.
        self.status = reading.source
        for key in ("t1_wh", "t2_wh"):
            value = getattr(reading, key)
            if value is None:
                continue
            if value < self._counters.get(key, 0):
                reading = replace(reading, **{key: None})
                self.status = "tariff"
            else:
                counters[key] = value
        self._counters.update(counters)
        return reading
