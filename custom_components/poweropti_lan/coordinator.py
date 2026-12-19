"""One coordinator per meter, shared by every platform entity."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .client import MeterError, PowerOptiClient, Reading
from .const import POLL_INTERVAL

if TYPE_CHECKING:
    from homeassistant.core import HomeAssistant

_LOGGER = logging.getLogger(__name__)
type PowerOptiEntry = ConfigEntry[PowerOptiCoordinator]


class PowerOptiCoordinator(DataUpdateCoordinator[Reading]):
    """Reject stale data and backwards jumps instead of recording a false reset."""

    def __init__(self, hass: HomeAssistant, entry: PowerOptiEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=entry.title,
            config_entry=entry,
            update_interval=POLL_INTERVAL,
            always_update=False,
        )
        self.client = PowerOptiClient(
            async_get_clientsession(hass), entry.data[CONF_HOST]
        )

    async def _async_update_data(self) -> Reading:
        try:
            reading = await self.client.async_read()
        except MeterError as err:
            raise UpdateFailed(str(err)) from err
        previous = self.data
        if previous is not None and (
            reading.imported_wh < previous.imported_wh
            or reading.exported_wh < previous.exported_wh
        ):
            raise UpdateFailed(
                "Energy counter decreased. Check the meter and its IP address."
            )
        return reading
