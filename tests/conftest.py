"""Minimal Home Assistant module stubs for offline pytest execution."""
from __future__ import annotations

import sys
import types
from unittest.mock import MagicMock


def _ensure_mod(name: str) -> types.ModuleType:
    if name in sys.modules:
        return sys.modules[name]
    mod = types.ModuleType(name)
    sys.modules[name] = mod
    if "." in name:
        parent, attr = name.rsplit(".", 1)
        setattr(_ensure_mod(parent), attr, mod)
    return mod


for mod_name in (
    "homeassistant",
    "homeassistant.components",
    "homeassistant.components.frontend",
    "homeassistant.components.http",
    "homeassistant.components.websocket_api",
    "homeassistant.components.sensor",
    "homeassistant.components.binary_sensor",
    "homeassistant.components.button",
    "homeassistant.config_entries",
    "homeassistant.const",
    "homeassistant.core",
    "homeassistant.helpers",
    "homeassistant.helpers.aiohttp_client",
    "homeassistant.helpers.device_registry",
    "homeassistant.helpers.area_registry",
    "homeassistant.helpers.entity_registry",
    "homeassistant.helpers.label_registry",
    "homeassistant.helpers.storage",
    "homeassistant.helpers.entity_platform",
    "homeassistant.helpers.update_coordinator",
):
    _ensure_mod(mod_name)

sys.modules["homeassistant.components.http"].StaticPathConfig = MagicMock
sys.modules["homeassistant.config_entries"].ConfigEntry = MagicMock
sys.modules["homeassistant.config_entries"].ConfigFlow = type(
    "ConfigFlow", (), {"__init_subclass__": classmethod(lambda cls, **kw: None)}
)
sys.modules["homeassistant.config_entries"].OptionsFlow = type("OptionsFlow", (), {})
sys.modules["homeassistant.core"].HomeAssistant = MagicMock
sys.modules["homeassistant.core"].callback = lambda fn: fn
sys.modules["homeassistant.const"].EntityCategory = MagicMock()
sys.modules["homeassistant.helpers.aiohttp_client"].async_get_clientsession = MagicMock()
sys.modules["homeassistant.helpers.device_registry"].DeviceInfo = dict
sys.modules["homeassistant.helpers.storage"].Store = None
sys.modules["homeassistant.helpers.entity_platform"].AddEntitiesCallback = MagicMock
sys.modules["homeassistant.helpers.update_coordinator"].DataUpdateCoordinator = type(
    "DataUpdateCoordinator", (), {"__class_getitem__": classmethod(lambda cls, item: cls)}
)
sys.modules["homeassistant.helpers.update_coordinator"].CoordinatorEntity = type(
    "CoordinatorEntity", (), {"__class_getitem__": classmethod(lambda cls, item: cls)}
)
sys.modules["homeassistant.helpers.update_coordinator"].UpdateFailed = Exception
