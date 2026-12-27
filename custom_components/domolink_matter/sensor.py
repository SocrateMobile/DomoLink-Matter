"""Sensor platform for DomoLink Matter (network health KPIs)."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DomoLinkMatterCoordinator
from .models import MatterSnapshot


@dataclass(frozen=True, kw_only=True)
class DomoLinkMatterSensorDescription(SensorEntityDescription):
    value_fn: Callable[[MatterSnapshot], Any]


SENSOR_DESCRIPTIONS: tuple[DomoLinkMatterSensorDescription, ...] = (
    DomoLinkMatterSensorDescription(
        key="health_score",
        name="Score Santé Matter / Thread",
        icon="mdi:shield-check",
        native_unit_of_measurement="/100",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.audit_score,
    ),
    DomoLinkMatterSensorDescription(
        key="nodes_online",
        name="Nœuds Matter en ligne",
        icon="mdi:check-network",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.online_count,
    ),
    DomoLinkMatterSensorDescription(
        key="nodes_offline",
        name="Nœuds Matter hors ligne",
        icon="mdi:close-network",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: s.offline_count,
    ),
    DomoLinkMatterSensorDescription(
        key="nodes_thread",
        name="Appareils Thread",
        icon="mdi:access-point-network",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.thread_count,
    ),
    DomoLinkMatterSensorDescription(
        key="ghost_nodes",
        name="Nœuds fantômes détectés",
        icon="mdi:ghost",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda s: s.ghost_count,
    ),
    DomoLinkMatterSensorDescription(
        key="audit_issues",
        name="Alertes Santé Matter",
        icon="mdi:alert-circle-outline",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda s: len(s.audit_issues),
    ),
)


class DomoLinkMatterSensor(CoordinatorEntity[DomoLinkMatterCoordinator], SensorEntity):
    _attr_has_entity_name = True
    entity_description: DomoLinkMatterSensorDescription

    def __init__(
        self,
        coordinator: DomoLinkMatterCoordinator,
        description: DomoLinkMatterSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = coordinator.device_info

    @property
    def native_value(self) -> Any:
        if self.coordinator.data is None:
            return None
        return self.entity_description.value_fn(self.coordinator.data)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: DomoLinkMatterCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(DomoLinkMatterSensor(coord, desc) for desc in SENSOR_DESCRIPTIONS)
