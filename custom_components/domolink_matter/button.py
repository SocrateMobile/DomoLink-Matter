"""Button platform for DomoLink Matter."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DomoLinkMatterCoordinator


class DomoLinkMatterRefreshButton(CoordinatorEntity[DomoLinkMatterCoordinator], ButtonEntity):
    """Manual refresh button for DomoLink Matter."""

    _attr_has_entity_name = True
    _attr_name = "Actualiser le réseau Matter"
    _attr_icon = "mdi:refresh"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DomoLinkMatterCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_refresh"
        self._attr_device_info = coordinator.device_info

    async def async_press(self) -> None:
        await self.coordinator.async_request_refresh()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coord: DomoLinkMatterCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([DomoLinkMatterRefreshButton(coord)])
