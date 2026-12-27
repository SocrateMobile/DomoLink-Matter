"""Binary sensor platform for DomoLink Matter."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DomoLinkMatterCoordinator


class DomoLinkMatterProblemSensor(CoordinatorEntity[DomoLinkMatterCoordinator], BinarySensorEntity):
    """Alert binary sensor when critical Matter/Thread issues or ghost nodes exist."""

    _attr_has_entity_name = True
    _attr_name = "Anomalie Réseau Matter"
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:hubspot"

    def __init__(self, coordinator: DomoLinkMatterCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_matter_problem"
        self._attr_device_info = coordinator.device_info

    @property
    def is_on(self) -> bool:
        if self.coordinator.data is None:
            return False
        return any(i.severity == "critical" for i in self.coordinator.data.audit_issues)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: DomoLinkMatterCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DomoLinkMatterProblemSensor(coord)])
