"""Stable object names and explicit, single-device migration."""
from homeassistant.helpers import entity_registry as er

# Independent of the display name, so that a new name never changes entity IDs.
ID_PREFIX = "powerfox_lan"

NAMES = {
    "grid_power": "netzleistung",
    "import_energy": "netzbezug",
    "export_energy": "einspeisung",
    "tariff_1": "netzbezug_tarif_1",
    "tariff_2": "netzbezug_tarif_2",
    "signal": "wlan_signal",
    "last_reading": "letzte_messung",
    "quality": "datenqualitat",
}


def migrate_defaults(hass, entry):
    """Only exact generated legacy IDs. Never touch custom names or statistics."""
    registry = er.async_get(hass)
    plan = []
    for key, suffix in NAMES.items():
        old = f"sensor.poweropti_lan_{suffix}"
        row = registry.async_get(old)
        if (row and row.platform == entry.domain and row.config_entry_id == entry.entry_id
                and row.unique_id == f"{entry.entry_id}_{key}"):
            new = f"sensor.{ID_PREFIX}_{suffix}"
            if registry.async_get(new) or hass.states.get(new):
                return "target_taken"
            plan.append((old, new))
    changed = []
    try:
        for old, new in plan:
            registry.async_update_entity(old, new_entity_id=new)
            changed.append((old, new))
    except ValueError:
        for old, new in reversed(changed):
            registry.async_update_entity(new, new_entity_id=old)
        return "target_taken"
    return None
