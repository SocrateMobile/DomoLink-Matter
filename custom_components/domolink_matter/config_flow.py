"""ConfigFlow & OptionsFlow for DomoLink Matter v2.0."""
from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

try:
    from homeassistant.config_entries import ConfigFlowResult
except ImportError:
    ConfigFlowResult = Any  # type: ignore[misc,assignment]

from .border_routers import detect_ha_otbr_url
from .const import (
    CONF_NOTIFY_BATTERY,
    CONF_NOTIFY_OFFLINE,
    CONF_NOTIFY_REBOOTS,
    CONF_NOTIFY_SERVICE,
    CONF_OTBR_URL,
    CONF_SCAN_INTERVAL,
    CONF_SHOW_SIDEBAR_PANEL,
    CONF_WS_URL,
    DEFAULT_OTBR_URL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SHOW_SIDEBAR_PANEL,
    DEFAULT_WS_URL,
    DOMAIN,
    NAME,
)
from .matter_client import MatterClientError, MatterServerClient


def _detect_ha_matter_ws_url(hass: Any) -> str:
    """Auto-detect the WebSocket URL configured in the official Home Assistant Matter integration."""
    try:
        for entry in hass.config_entries.async_entries("matter"):
            url = str((entry.data or {}).get("url") or "").strip()
            if url:
                return url
    except Exception:
        pass
    return DEFAULT_WS_URL


class DomoLinkMatterConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle setup flow for DomoLink Matter."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        detected_url = _detect_ha_matter_ws_url(self.hass)

        if user_input is not None:
            ws_url = str(user_input.get(CONF_WS_URL) or detected_url).strip()
            client = MatterServerClient(async_get_clientsession(self.hass), ws_url)
            try:
                await client.async_fetch_nodes()
            except MatterClientError:
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"matter_{ws_url.lower()}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=NAME,
                    data={CONF_WS_URL: ws_url},
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_WS_URL, default=detected_url): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
            description_placeholders={"detected_url": detected_url},
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        return DomoLinkMatterOptionsFlow()


class DomoLinkMatterOptionsFlow(config_entries.OptionsFlow):
    """Options flow for DomoLink Matter v2.0."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        opts = self.config_entry.options or {}
        detected_otbr = detect_ha_otbr_url(self.hass) or DEFAULT_OTBR_URL
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_SHOW_SIDEBAR_PANEL,
                    default=bool(opts.get(CONF_SHOW_SIDEBAR_PANEL, DEFAULT_SHOW_SIDEBAR_PANEL)),
                ): bool,
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=int(opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
                ): vol.All(vol.Coerce(int), vol.Range(min=15, max=600)),
                vol.Optional(
                    CONF_OTBR_URL,
                    default=str(opts.get(CONF_OTBR_URL, detected_otbr) or ""),
                ): str,
                vol.Optional(
                    CONF_NOTIFY_SERVICE,
                    default=str(opts.get(CONF_NOTIFY_SERVICE, "") or ""),
                ): str,
                vol.Optional(
                    CONF_NOTIFY_OFFLINE,
                    default=bool(opts.get(CONF_NOTIFY_OFFLINE, True)),
                ): bool,
                vol.Optional(
                    CONF_NOTIFY_BATTERY,
                    default=bool(opts.get(CONF_NOTIFY_BATTERY, True)),
                ): bool,
                vol.Optional(
                    CONF_NOTIFY_REBOOTS,
                    default=bool(opts.get(CONF_NOTIFY_REBOOTS, True)),
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
