"""DomoLink Matter v2.0 integration setup, sidebar panel, and WebSocket API."""
from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    FRONTEND_URL_PATH,
    PANEL_ICON,
    PANEL_MODULE_URL,
    PANEL_NAME,
    PANEL_TITLE,
    PANEL_URL_PATH,
    PLATFORMS,
    VERSION,
    WS_CALL_ENTITY_ACTION,
    WS_CHECK_OTA,
    WS_GET_DASHBOARD,
    WS_GET_DIAGNOSTIC,
    WS_GET_NODE_DETAILS,
    WS_IDENTIFY_NODE,
    WS_INTERVIEW_NODE,
    WS_OPEN_COMMISSIONING,
    WS_PING_NODE,
    WS_REFRESH,
    WS_REMOVE_FABRIC,
    WS_REMOVE_NODE,
    WS_SET_NODE_ON_OFF,
    WS_SET_PRODUCT_IMAGE,
    WS_START_OTA_KEEP_ALIVE,
    WS_STOP_OTA_KEEP_ALIVE,
    WS_UPDATE_OTA,
)
from .coordinator import DomoLinkMatterCoordinator
from .matter_client import MatterClientError

_LOGGER = logging.getLogger(__name__)

_ALLOWED_ENTITY_DOMAINS = {
    "switch",
    "light",
    "fan",
    "lock",
    "cover",
    "climate",
    "vacuum",
    "button",
    "number",
    "select",
}


def _get_coordinator(hass: HomeAssistant, entry_id: str | None = None) -> DomoLinkMatterCoordinator | None:
    domain_data = hass.data.get(DOMAIN) or {}
    if entry_id and isinstance(domain_data.get(entry_id), DomoLinkMatterCoordinator):
        return domain_data[entry_id]
    for val in domain_data.values():
        if isinstance(val, DomoLinkMatterCoordinator):
            return val
    return None


async def _async_register_frontend(hass: HomeAssistant, show_panel: bool) -> None:
    domain_data = hass.data.setdefault(DOMAIN, {})
    frontend_panels = hass.data.get("frontend_panels", {})

    if show_panel:
        if not domain_data.get("static_registered"):
            frontend_dir = Path(__file__).parent / "frontend"
            await hass.http.async_register_static_paths(
                [StaticPathConfig(FRONTEND_URL_PATH, str(frontend_dir), cache_headers=False)]
            )
            domain_data["static_registered"] = True

        if not domain_data.get("panel_registered") and PANEL_URL_PATH not in frontend_panels:
            frontend.async_register_built_in_panel(
                hass,
                component_name="custom",
                sidebar_title=PANEL_TITLE,
                sidebar_icon=PANEL_ICON,
                frontend_url_path=PANEL_URL_PATH,
                config={
                    "_panel_custom": {
                        "name": PANEL_NAME,
                        "module_url": PANEL_MODULE_URL,
                        "embed_iframe": False,
                        "trust_external": False,
                    }
                },
                require_admin=False,
            )
        domain_data["panel_registered"] = True
    else:
        if domain_data.get("panel_registered") or PANEL_URL_PATH in frontend_panels:
            try:
                frontend.async_remove_panel(hass, PANEL_URL_PATH)
            except KeyError:
                pass
        domain_data["panel_registered"] = False


def _register_ws_commands(hass: HomeAssistant) -> None:
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("ws_registered"):
        return

    @websocket_api.websocket_command(
        {vol.Required("type"): WS_GET_DASHBOARD, vol.Optional("entry_id"): str}
    )
    @websocket_api.async_response
    async def ws_get_dashboard(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None or coord.data is None:
            connection.send_error(msg["id"], "not_found", "DomoLink Matter not ready")
            return
        coord.sync_live_ha_states()
        payload = coord.data.to_dashboard_dict()
        payload["version"] = VERSION
        payload["entry_id"] = coord.entry.entry_id
        connection.send_result(msg["id"], payload)

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_GET_NODE_DETAILS,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.async_response
    async def ws_get_node_details(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        coord.sync_live_ha_states()
        details = coord.get_node_details(int(msg["node_id"]))
        if details is None:
            connection.send_error(msg["id"], "not_found", f"Node {msg['node_id']} not found")
            return
        connection.send_result(msg["id"], {"ok": True, **details})

    @websocket_api.websocket_command(
        {vol.Required("type"): WS_REFRESH, vol.Optional("entry_id"): str}
    )
    @websocket_api.async_response
    async def ws_refresh(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        await coord.async_request_refresh()
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_CALL_ENTITY_ACTION,
            vol.Optional("entry_id"): str,
            vol.Required("entity_id"): str,
            vol.Required("service"): str,
            vol.Optional("service_data", default={}): dict,
        }
    )
    @websocket_api.async_response
    async def ws_call_entity_action(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        entity_id = str(msg["entity_id"]).strip()
        service = str(msg["service"]).strip()
        if "." not in entity_id:
            connection.send_error(msg["id"], "invalid_entity", "Invalid entity_id")
            return
        domain = entity_id.split(".", 1)[0]
        if domain not in _ALLOWED_ENTITY_DOMAINS:
            connection.send_error(msg["id"], "forbidden_domain", f"Unsupported domain: {domain}")
            return
        data = dict(msg.get("service_data") or {})
        data["entity_id"] = entity_id
        try:
            await hass.services.async_call(domain, service, data, blocking=True)
            coord = _get_coordinator(hass, msg.get("entry_id"))
            if coord is not None:
                await asyncio.sleep(0.45)
                coord.sync_live_ha_states()

                async def _delayed_refresh() -> None:
                    await asyncio.sleep(2.0)
                    await coord.async_request_refresh()

                hass.async_create_task(_delayed_refresh())
        except Exception as err:
            connection.send_error(msg["id"], "service_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_SET_NODE_ON_OFF,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
            vol.Optional("endpoint_id", default=1): vol.Coerce(int),
            vol.Optional("action", default="Toggle"): vol.In(["On", "Off", "Toggle"]),
        }
    )
    @websocket_api.async_response
    async def ws_set_node_on_off(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            await coord.client.async_set_on_off(
                int(msg["node_id"]),
                int(msg.get("endpoint_id", 1)),
                str(msg.get("action", "Toggle")),
            )
            await asyncio.sleep(0.6)
            await coord.async_request_refresh()
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_IDENTIFY_NODE,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
            vol.Optional("endpoint_id", default=1): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_identify_node(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            await coord.client.async_identify_node(int(msg["node_id"]), int(msg.get("endpoint_id", 1)))
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_INTERVIEW_NODE,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_interview_node(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            await coord.client.async_interview_node(int(msg["node_id"]))
            await coord.async_request_refresh()
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_PING_NODE,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
            vol.Optional("attempts", default=1): vol.All(vol.Coerce(int), vol.Range(min=1, max=10)),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_ping_node(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            res = await coord.client.async_ping_node(
                int(msg["node_id"]), attempts=int(msg.get("attempts", 1))
            )
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True, "result": res})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_REMOVE_NODE,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_remove_node(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            await coord.client.async_remove_node(int(msg["node_id"]))
            await coord.async_request_refresh()
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_OPEN_COMMISSIONING,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
            vol.Optional("timeout", default=300): vol.All(vol.Coerce(int), vol.Range(min=180, max=900)),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_open_commissioning(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            res = await coord.client.async_open_commissioning_window(
                int(msg["node_id"]), timeout_s=int(msg.get("timeout", 300))
            )
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True, "commissioning": res})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_REMOVE_FABRIC,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
            vol.Required("fabric_index"): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_remove_fabric(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            await coord.client.async_remove_fabric(int(msg["node_id"]), int(msg["fabric_index"]))
            await coord.async_request_refresh()
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_CHECK_OTA,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_check_ota(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            res = await coord.client.async_check_node_update(int(msg["node_id"]))
            coord.set_ota_result(int(msg["node_id"]), res)
            await coord.async_request_refresh()
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True, "update": res})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_UPDATE_OTA,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
            vol.Required("software_version"): vol.Any(int, str),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_update_ota(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            res = await coord.client.async_update_node(int(msg["node_id"]), msg["software_version"])
            await coord.async_request_refresh()
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], {"ok": True, "result": res})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_START_OTA_KEEP_ALIVE,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_start_ota_keep_alive(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        try:
            res = await coord.async_start_ota_with_keep_alive(int(msg["node_id"]))
        except MatterClientError as err:
            connection.send_error(msg["id"], "matter_error", str(err))
            return
        connection.send_result(msg["id"], res)

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_STOP_OTA_KEEP_ALIVE,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_stop_ota_keep_alive(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        coord.async_stop_ota_keep_alive(int(msg["node_id"]))
        await coord.async_request_refresh()
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_SET_PRODUCT_IMAGE,
            vol.Optional("entry_id"): str,
            vol.Required("key"): str,
            vol.Optional("image_url", default=""): str,
        }
    )
    @websocket_api.require_admin
    @websocket_api.async_response
    async def ws_set_product_image(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        img_url = str(msg.get("image_url") or "").strip()
        if len(img_url) > 250_000:
            connection.send_error(msg["id"], "too_large", "Image trop volumineuse (max ~180 Ko)")
            return
        await coord.catalog.async_set_custom_image(str(msg["key"]), img_url or None)
        await coord.async_request_refresh()
        connection.send_result(msg["id"], {"ok": True})

    @websocket_api.websocket_command(
        {
            vol.Required("type"): WS_GET_DIAGNOSTIC,
            vol.Optional("entry_id"): str,
            vol.Required("node_id"): vol.Coerce(int),
        }
    )
    @websocket_api.async_response
    async def ws_get_diagnostic(
        hass: HomeAssistant,
        connection: websocket_api.ActiveConnection,
        msg: dict[str, Any],
    ) -> None:
        coord = _get_coordinator(hass, msg.get("entry_id"))
        if coord is None:
            connection.send_error(msg["id"], "not_found", "No configured DomoLink Matter entry")
            return
        diag = coord.get_sanitized_diagnostic(int(msg["node_id"]))
        if diag is None:
            connection.send_error(msg["id"], "not_found", f"Node {msg['node_id']} not found")
            return
        connection.send_result(msg["id"], {"ok": True, "diagnostic": diag})

    for cmd in (
        ws_get_dashboard,
        ws_get_node_details,
        ws_refresh,
        ws_call_entity_action,
        ws_set_node_on_off,
        ws_identify_node,
        ws_interview_node,
        ws_ping_node,
        ws_remove_node,
        ws_open_commissioning,
        ws_remove_fabric,
        ws_check_ota,
        ws_update_ota,
        ws_start_ota_keep_alive,
        ws_stop_ota_keep_alive,
        ws_set_product_image,
        ws_get_diagnostic,
    ):
        websocket_api.async_register_command(hass, cmd)
    domain_data["ws_registered"] = True


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})
    coordinator = DomoLinkMatterCoordinator(hass, entry)
    await coordinator.async_config_entry_first_refresh()

    hass.data[DOMAIN][entry.entry_id] = coordinator
    await _async_register_frontend(hass, show_panel=coordinator.show_sidebar_panel)
    _register_ws_commands(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_updated))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coord = hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if isinstance(coord, DomoLinkMatterCoordinator):
            coord.async_stop_all_keep_alives()
    return unload_ok
