"""Grid measurements, optional tariffs and diagnostics."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfEnergy,
    UnitOfPower,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .identity import NAMES
from .const import DOMAIN, NAME
from .coordinator import PowerOptiCoordinator, PowerOptiEntry

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class MeterSensorDescription(SensorEntityDescription):
    """Map one physical register to an entity."""

    read: Callable[[PowerOptiCoordinator], int | float | datetime | str | None]


SENSORS = (
    MeterSensorDescription(
        key="grid_power",
        translation_key="grid_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        read=lambda c: c.data.watts,
    ),
    MeterSensorDescription(
        key="import_energy",
        translation_key="import_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        read=lambda c: c.data.imported_kwh,
    ),
    MeterSensorDescription(
        key="export_energy",
        translation_key="export_energy",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=3,
        read=lambda c: c.data.exported_kwh,
    ),
    *(
        MeterSensorDescription(
            key=key,
            translation_key=key,
            device_class=SensorDeviceClass.ENERGY,
            state_class=SensorStateClass.TOTAL_INCREASING,
            native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
            suggested_display_precision=3,
            entity_registry_enabled_default=False,
            read=reader,
        )
        for key, reader in (
            (
                "tariff_1",
                lambda c: None if c.data.t1_wh is None else c.data.t1_wh / 1000,
            ),
            (
                "tariff_2",
                lambda c: None if c.data.t2_wh is None else c.data.t2_wh / 1000,
            ),
        )
    ),
    MeterSensorDescription(
        key="last_reading",
        translation_key="last_reading",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=False,
        read=lambda c: datetime.fromtimestamp(c.data.timestamp, UTC),
    ),
    MeterSensorDescription(
        key="signal",
        translation_key="signal",
        device_class=SensorDeviceClass.SIGNAL_STRENGTH,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
        entity_category=EntityCategory.DIAGNOSTIC,
        read=lambda c: c.signal,
    ),
    MeterSensorDescription(
        key="quality",
        translation_key="quality",
        device_class=SensorDeviceClass.ENUM,
        entity_category=EntityCategory.DIAGNOSTIC,
        options=[
            "obis",
            "compact",
            "stale",
            "offline",
            "invalid",
            "decreased",
            "identity",
            "tariff",
        ],
        read=lambda c: c.status,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: PowerOptiEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create the sensors under one device."""
    async_add_entities(MeterSensor(entry, description) for description in SENSORS)


class MeterSensor(CoordinatorEntity[PowerOptiCoordinator], SensorEntity):
    """A read-only register with a stable identity across IP changes."""

    _attr_has_entity_name = True

    @property
    def suggested_object_id(self) -> str:
        """Keep the same suffix independently of display language."""
        return NAMES[self.entity_description.key]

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
    def available(self) -> bool:
        """Show the cause during an outage without exposing old readings as live."""
        if self.entity_description.key == "quality":
            return True
        return super().available and self.native_value is not None

    @property
    def native_value(self) -> int | float | datetime | str | None:
        """Read the shared snapshot without any additional requests."""
        return self.entity_description.read(self.coordinator)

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
