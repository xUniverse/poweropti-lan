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

from .client import (
    ImplausibleReply,
    InvalidTime,
    MeterError,
    PowerOptiClient,
    Reading,
    Unreachable,
    UnsupportedReply,
)
from .const import (
    DEFAULT_SECONDS,
    DOMAIN,
    INTERVAL,
    JUMP_TOLERANCE_WH,
    MAX_HELD_POLLS,
    MAX_PLAUSIBLE_WATTS,
)

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
type PowerOptiEntry = ConfigEntry[PowerOptiCoordinator]


class _ShortOutage(UpdateFailed):
    """No answer, no identity or nothing readable. Faulty data is never bridged."""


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
        self._failures = 0
        # Last accepted energy in Wh and its meter time.
        self._counters: dict[str, tuple[int, int]] = {}

    async def _async_update_data(self) -> Reading:
        """Bridge short outages with the last verified reading."""
        try:
            reading = await self._read_meter()
        except _ShortOutage as err:
            self._failures += 1
            # Never revive values that were already reported as unavailable.
            if (
                self.data is None
                or not self.last_update_success
                or self._failures > MAX_HELD_POLLS
            ):
                raise
            _LOGGER.debug("Keeping the last reading: %s", err)
            return self.data
        self._failures = 0
        return reading

    async def _read_meter(self) -> Reading:
        check = (
            time.monotonic() >= self._next_check
            or self._failures > 0
            or not self.last_update_success
        )
        box = None
        try:
            if check:
                box = await self.client.async_box_id()
                if self.entry.unique_id and box != self.entry.unique_id:
                    self.status = "identity"
                    if box is None:
                        raise _ShortOutage("PowerOpti did not return its identity")
                    raise UpdateFailed("PowerOpti identity could not be verified")
                self.signal = await self.client.async_signal()
            reading = await self.client.async_read()
        except Unreachable as err:
            self.status = "offline"
            raise _ShortOutage(str(err)) from err
        except MeterError as err:
            self.status = "stale" if isinstance(err, InvalidTime) else "invalid"
            if isinstance(err, UnsupportedReply) and not isinstance(
                err, ImplausibleReply
            ):
                # A reader that is just coming back may first send garbage.
                raise _ShortOutage(str(err)) from err
            raise UpdateFailed(str(err)) from err
        counters = {"import": reading.imported_wh, "export": reading.exported_wh}
        if any(self._decreased(key, value) for key, value in counters.items()):
            self.status = "decreased"
            raise UpdateFailed(
                "Energy counter decreased. Check the meter and its IP address."
            )
        if any(
            self._jumped(key, value, reading.timestamp)
            for key, value in counters.items()
        ):
            self.status = "invalid"
            raise UpdateFailed("Energy counter increased implausibly fast.")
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
        # Never pass a false tariff reset to statistics or suppress valid grid totals.
        self.status = reading.source
        for key in ("t1_wh", "t2_wh"):
            value = getattr(reading, key)
            if value is None:
                continue
            if self._decreased(key, value) or self._jumped(
                key, value, reading.timestamp
            ):
                reading = replace(reading, **{key: None})
                self.status = "tariff"
            else:
                counters[key] = value
        self._counters.update(
            {key: (value, reading.timestamp) for key, value in counters.items()}
        )
        return reading

    def _decreased(self, key: str, value: int) -> bool:
        return key in self._counters and value < self._counters[key][0]

    def _jumped(self, key: str, value: int, timestamp: int) -> bool:
        """Compare with the energy that could have flowed since the last reading."""
        if key not in self._counters:
            return False
        previous, since = self._counters[key]
        seconds = max(0, timestamp - since)
        limit = JUMP_TOLERANCE_WH + MAX_PLAUSIBLE_WATTS * seconds / 3600
        return value - previous > limit
