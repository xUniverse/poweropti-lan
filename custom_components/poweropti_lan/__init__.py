"""Set up a PowerOpti on the local network."""

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import PowerOptiCoordinator, PowerOptiEntry

_PLATFORMS = (Platform.SENSOR,)


async def async_setup_entry(hass: HomeAssistant, entry: PowerOptiEntry) -> bool:
    """Set up one entry, retrying automatically if the device is unavailable."""
    coordinator = PowerOptiCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: PowerOptiEntry) -> bool:
    """Unload the sensors and release the coordinator listeners."""
    return await hass.config_entries.async_unload_platforms(entry, _PLATFORMS)
