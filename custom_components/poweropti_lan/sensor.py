"""Instantaneous grid power and two energy registers of one PowerOpti."""

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import Reading
from .const import DOMAIN, NAME
from .coordinator import PowerOptiCoordinator, PowerOptiEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MeterSensorDescription(SensorEntityDescription):
    """Map one physical register to an entity."""

    read: Callable[[Reading], int | float]


SENSORS = (
    MeterSensorDescription(
        key="grid_power",
        translation_key="grid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        read=lambda sample: sample.watts,
    ),
    MeterSensorDescription(
        key="import_energy",
        translation_key="import_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        read=lambda sample: sample.imported_kwh,
    ),
    MeterSensorDescription(
        key="export_energy",
        translation_key="export_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        read=lambda sample: sample.exported_kwh,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerOptiEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create all three sensors under one device."""
    async_add_entities(MeterSensor(entry, description) for description in SENSORS)


class MeterSensor(CoordinatorEntity[PowerOptiCoordinator], SensorEntity):
    """A read-only register with a stable identity across IP changes."""

    _attr_has_entity_name = True
    entity_description: MeterSensorDescription

    def __init__(
        self, entry: PowerOptiEntry, description: MeterSensorDescription
    ) -> None:
        super().__init__(entry.runtime_data)
        self.entity_description = description
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            manufacturer="powerfox",
            model="poweropti",
            name=NAME,
        )

    @property
    def native_value(self) -> int | float:
        """No additional request is made when Home Assistant reads a sensor."""
        return self.entity_description.read(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, float] | None:
        """Keep the original local power sensor's two energy attributes."""
        if self.entity_description.key != "grid_power" or not self.available:
            return None
        reading = self.coordinator.data
        return {
            "bezug_kwh": reading.imported_kwh,
            "einspeisung_kwh": reading.exported_kwh,
        }
