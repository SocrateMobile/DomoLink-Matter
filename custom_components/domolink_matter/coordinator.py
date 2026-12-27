"""DataUpdateCoordinator for DomoLink Matter."""
from __future__ import annotations

from datetime import timedelta
import logging
import re
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
try:
    from homeassistant.helpers import area_registry as ar
except ImportError:  # pragma: no cover
    ar = None  # type: ignore[assignment]
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .audit import run_matter_health_audit
from .const import (
    CONF_SCAN_INTERVAL,
    CONF_SHOW_SIDEBAR_PANEL,
    CONF_WS_URL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SHOW_SIDEBAR_PANEL,
    DEFAULT_WS_URL,
    DOMAIN,
    NAME,
)
from .matter_client import MatterClientError, MatterServerClient
from .models import MatterNodeSummary, MatterSnapshot
from .parser import parse_matter_node

_LOGGER = logging.getLogger(__name__)
_NODE_ID_HEX_RE = re.compile(r"deviceid_[0-9A-Fa-f]+-([0-9A-Fa-f]{16})-MatterNodeDevice")


class DomoLinkMatterCoordinator(DataUpdateCoordinator[MatterSnapshot]):
    """Coordinator polling python-matter-server and enriching with HA device/area registries."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.ws_url: str = str(entry.data.get(CONF_WS_URL) or DEFAULT_WS_URL)
        scan_s = int((entry.options or {}).get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        self.client = MatterServerClient(async_get_clientsession(hass), self.ws_url)
        self._raw_nodes: dict[int, dict[str, Any]] = {}
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=timedelta(seconds=max(15, min(600, scan_s))),
        )

    @property
    def show_sidebar_panel(self) -> bool:
        return bool((self.entry.options or {}).get(CONF_SHOW_SIDEBAR_PANEL, DEFAULT_SHOW_SIDEBAR_PANEL))

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            name=NAME,
            manufacturer="DomoLink",
            model="Matter & Thread Supervisor",
            sw_version=self.data.server_version if self.data else None,
        )

    def _index_ha_matter_devices(self) -> dict[int, dict[str, str | None]]:
        """Map Matter node_id -> {name, area, device_id, serial} from HA registries."""
        mapping: dict[int, dict[str, str | None]] = {}
        try:
            dev_reg = dr.async_get(self.hass) if hasattr(dr, "async_get") else None
            area_reg = ar.async_get(self.hass) if (ar is not None and hasattr(ar, "async_get")) else None
            if dev_reg is None:
                return mapping
            for dev in dev_reg.devices.values():
                area_name: str | None = None
                if dev.area_id and area_reg is not None:
                    a_obj = area_reg.async_get_area(dev.area_id)
                    if a_obj is not None:
                        area_name = str(getattr(a_obj, "name", "") or "") or None
                serial_hint: str | None = None
                node_ids: list[int] = []
                for dom, ident in dev.identifiers or ():
                    if dom != "matter":
                        continue
                    s_id = str(ident)
                    if s_id.startswith("serial_"):
                        serial_hint = s_id[7:]
                    else:
                        m = _NODE_ID_HEX_RE.search(s_id)
                        if m:
                            node_ids.append(int(m.group(1), 16))
                if node_ids:
                    ha_name = str(dev.name_by_user or dev.name or "") or None
                    for nid in node_ids:
                        mapping[nid] = {
                            "name": ha_name,
                            "area": area_name,
                            "device_id": str(dev.id),
                            "serial": serial_hint,
                        }
        except Exception as err:
            _LOGGER.debug("Could not index HA Matter devices: %s", err)
        return mapping

    async def _async_update_data(self) -> MatterSnapshot:
        """Fetch all nodes from Matter Server and run health audit."""
        try:
            server_info, raw_nodes = await self.client.async_fetch_nodes()
        except MatterClientError as err:
            raise UpdateFailed(str(err)) from err

        ha_map = self._index_ha_matter_devices()
        nodes: list[MatterNodeSummary] = []
        self._raw_nodes = {}
        for raw in raw_nodes:
            if not isinstance(raw, dict):
                continue
            nid = int(raw.get("node_id") or 0)
            self._raw_nodes[nid] = raw
            meta = ha_map.get(nid, {})
            nodes.append(
                parse_matter_node(
                    raw,
                    ha_name=meta.get("name"),
                    ha_area=meta.get("area"),
                    ha_device_id=meta.get("device_id"),
                    ha_serial=meta.get("serial"),
                )
            )

        nodes.sort(key=lambda n: (n.is_ghost_duplicate, not n.available, n.node_id))
        score, issues = run_matter_health_audit(nodes)

        return MatterSnapshot(
            ws_url=self.ws_url,
            connected=True,
            server_version=str(server_info.get("sdk_version") or server_info.get("schema_version") or "") or None,
            fabric_id=server_info.get("fabric_id"),
            compressed_fabric_id=server_info.get("compressed_fabric_id"),
            nodes=nodes,
            audit_score=score,
            audit_issues=issues,
        )

    def get_sanitized_diagnostic(self, node_id: int) -> dict[str, Any] | None:
        """Return an anonymized diagnostic summary for a node (safe to share on forums)."""
        if self.data is None:
            return None
        node = next((n for n in self.data.nodes if n.node_id == node_id), None)
        if node is None:
            return None
        d = node.to_dict()
        if d.get("serial_number"):
            d["serial_number"] = "***REDACTED***"
        for f in d.get("fabrics") or []:
            if isinstance(f, dict) and f.get("label"):
                f["label"] = "***REDACTED***"
        return d
