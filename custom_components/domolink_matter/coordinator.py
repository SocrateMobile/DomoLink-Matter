"""DataUpdateCoordinator for DomoLink Matter v2.0."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import asyncio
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
try:
    from homeassistant.helpers import entity_registry as er
except ImportError:  # pragma: no cover
    er = None  # type: ignore[assignment]
try:
    from homeassistant.helpers import label_registry as lr
except ImportError:  # pragma: no cover
    lr = None  # type: ignore[assignment]
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .audit import run_matter_health_audit
from .border_routers import async_discover_border_routers
from .catalog import MatterProductCatalog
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
from .models import (
    MatterEntityInfo,
    MatterLabelInfo,
    MatterNodeSummary,
    MatterSnapshot,
)
from .parser import decode_clusters_for_inspector, parse_matter_node

_LOGGER = logging.getLogger(__name__)
# Matches BOTH root devices ("deviceid_<fab>-<16hex>-MatterNodeDevice") AND endpoint devices ("deviceid_<fab>-<16hex>-1" or without suffix)
_NODE_ID_HEX_RE = re.compile(r"deviceid_[0-9A-Fa-f]+-([0-9A-Fa-f]{16})")
_CONTROLLABLE_DOMAINS = {"switch", "light", "fan", "lock", "cover", "climate", "vacuum", "button"}
_HISTORY_MAX_POINTS = 24


def _format_entity_state(domain: str, state: str, unit: str | None, device_class: str | None) -> str:
    """Format HA state into a concise, human-friendly French label."""
    low = state.lower()
    if low in ("unavailable", "unknown"):
        return "Indisponible"
    if domain in ("switch", "light", "fan"):
        return "Allumé" if low == "on" else "Éteint"
    if domain == "lock":
        return {"locked": "Verrouillé", "unlocked": "Déverrouillé", "jammed": "Bloqué"}.get(low, state)
    if domain == "cover":
        return {"open": "Ouvert", "closed": "Fermé", "opening": "Ouverture", "closing": "Fermeture"}.get(low, state)
    if domain == "update":
        return "MAJ disponible" if low == "on" else "À jour"
    if domain == "binary_sensor":
        if device_class in ("door", "window", "opening", "garage_door"):
            return "Ouvert" if low == "on" else "Fermé"
        if device_class in ("motion", "occupancy", "presence"):
            return "Présence" if low == "on" else "RAS"
        if device_class in ("moisture", "smoke", "gas", "carbon_monoxide", "problem"):
            return "Alerte" if low == "on" else "Normal"
        return "Actif" if low == "on" else "Inactif"
    if unit:
        return f"{state} {unit}"
    return state


class DomoLinkMatterCoordinator(DataUpdateCoordinator[MatterSnapshot]):
    """Coordinator polling python-matter-server and enriching with HA registries, OTBR, and DCL."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.ws_url: str = str(entry.data.get(CONF_WS_URL) or DEFAULT_WS_URL)
        opts = entry.options or {}
        scan_s = int(opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))
        self.otbr_url_override: str = str(opts.get(CONF_OTBR_URL, DEFAULT_OTBR_URL) or "").strip()
        self.notify_service: str = str(opts.get(CONF_NOTIFY_SERVICE, "") or "").strip()
        self.notify_offline: bool = bool(opts.get(CONF_NOTIFY_OFFLINE, True))
        self.notify_battery: bool = bool(opts.get(CONF_NOTIFY_BATTERY, True))
        self.notify_reboots: bool = bool(opts.get(CONF_NOTIFY_REBOOTS, True))

        session = async_get_clientsession(hass)
        self.client = MatterServerClient(session, self.ws_url)
        self.catalog = MatterProductCatalog(hass, session)
        self._raw_nodes: dict[int, dict[str, Any]] = {}
        self._rssi_history: dict[int, list[dict[str, Any]]] = {}
        self._prev_online: dict[int, bool] = {}
        self._prev_reboots: dict[int, int] = {}
        self._notified_low_battery: set[int] = set()
        self._ota_cache: dict[int, dict[str, Any]] = {}
        self._ota_keep_alive_tasks: dict[int, asyncio.Task[Any]] = {}
        self._ota_keep_alive_pings: dict[int, int] = {}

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

    def _index_ha_matter_devices(
        self,
    ) -> tuple[dict[int, dict[str, Any]], dict[str, dict[str, Any]]]:
        """Map Matter node_id (and serial fallback) -> {name, area, labels, device_id, serial, entities}."""
        by_node: dict[int, dict[str, Any]] = {}
        by_serial: dict[str, dict[str, Any]] = {}
        try:
            dev_reg = dr.async_get(self.hass) if hasattr(dr, "async_get") else None
            area_reg = ar.async_get(self.hass) if (ar is not None and hasattr(ar, "async_get")) else None
            label_reg = lr.async_get(self.hass) if (lr is not None and hasattr(lr, "async_get")) else None
            ent_reg = er.async_get(self.hass) if (er is not None and hasattr(er, "async_get")) else None
            if dev_reg is None:
                return by_node, by_serial

            # Group entities by device_id once
            entities_by_dev: dict[str, list[MatterEntityInfo]] = {}
            if ent_reg is not None:
                for ent in ent_reg.entities.values():
                    if not ent.device_id or ent.disabled_by is not None:
                        continue
                    ent_id = str(ent.entity_id)
                    dom = ent_id.split(".", 1)[0] if "." in ent_id else "sensor"
                    st_obj = self.hass.states.get(ent_id) if hasattr(self.hass, "states") else None
                    raw_state = str(st_obj.state) if st_obj is not None else "unknown"
                    attrs = dict(st_obj.attributes) if (st_obj is not None and st_obj.attributes) else {}
                    unit = attrs.get("unit_of_measurement")
                    dev_class = attrs.get("device_class") or getattr(ent, "device_class", None) or getattr(ent, "original_device_class", None)
                    friendly_name = str(attrs.get("friendly_name") or ent.name or ent.original_name or ent_id)
                    icon = attrs.get("icon") or ent.icon or ent.original_icon
                    controllable = dom in _CONTROLLABLE_DOMAINS
                    is_on: bool | None = None
                    if dom in ("switch", "light", "fan"):
                        is_on = raw_state == "on"
                    elif dom == "lock":
                        is_on = raw_state == "locked"
                    elif dom == "cover":
                        is_on = raw_state == "open"

                    safe_attrs: dict[str, Any] = {}
                    if dom == "light" and attrs.get("brightness") is not None:
                        try:
                            safe_attrs["brightness_pct"] = round(int(attrs["brightness"]) * 100 / 255)
                        except (TypeError, ValueError):
                            pass
                    if dom == "climate":
                        for k in ("temperature", "current_temperature", "min_temp", "max_temp", "hvac_modes"):
                            if k in attrs:
                                safe_attrs[k] = attrs[k]
                        safe_attrs["hvac_mode"] = raw_state
                    if dom == "cover" and attrs.get("current_position") is not None:
                        safe_attrs["current_position"] = attrs["current_position"]
                    if dom == "update":
                        safe_attrs["installed_version"] = attrs.get("installed_version")
                        safe_attrs["latest_version"] = attrs.get("latest_version")
                        raw_prog = attrs.get("in_progress", False)
                        safe_attrs["in_progress"] = bool(raw_prog)
                        raw_pct = attrs.get("update_percentage")
                        if raw_pct is None and isinstance(raw_prog, (int, float)) and not isinstance(raw_prog, bool):
                            raw_pct = raw_prog
                        if raw_pct is not None:
                            try:
                                safe_attrs["update_percentage"] = round(float(raw_pct), 1)
                            except (TypeError, ValueError):
                                pass

                    entities_by_dev.setdefault(str(ent.device_id), []).append(
                        MatterEntityInfo(
                            entity_id=ent_id,
                            domain=dom,
                            name=friendly_name,
                            state=raw_state,
                            friendly_value=_format_entity_state(dom, raw_state, unit, dev_class),
                            unit=str(unit) if unit else None,
                            device_class=str(dev_class) if dev_class else None,
                            icon=str(icon) if icon else None,
                            controllable=controllable,
                            is_on=is_on,
                            attributes=safe_attrs,
                        )
                    )

            for dev in dev_reg.devices.values():
                has_matter_ident = any(dom == "matter" for dom, _ in (dev.identifiers or ()))
                if not has_matter_ident:
                    continue

                area_name: str | None = None
                if dev.area_id and area_reg is not None:
                    a_obj = area_reg.async_get_area(dev.area_id)
                    if a_obj is not None:
                        area_name = str(getattr(a_obj, "name", "") or "") or None

                labels_list: list[MatterLabelInfo] = []
                if getattr(dev, "labels", None) and label_reg is not None:
                    for lid in dev.labels:
                        l_obj = label_reg.async_get_label(lid)
                        if l_obj is not None:
                            labels_list.append(
                                MatterLabelInfo(
                                    label_id=str(lid),
                                    name=str(getattr(l_obj, "name", lid)),
                                    color=getattr(l_obj, "color", None),
                                    icon=getattr(l_obj, "icon", None),
                                )
                            )

                serial_hint: str | None = getattr(dev, "serial_number", None)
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
                            nid = int(m.group(1), 16)
                            if nid not in node_ids:
                                node_ids.append(nid)

                ha_name = str(dev.name_by_user or dev.name or "") or None
                meta = {
                    "name": ha_name,
                    "area": area_name,
                    "labels": labels_list,
                    "device_id": str(dev.id),
                    "serial": serial_hint,
                    "entities": entities_by_dev.get(str(dev.id), []),
                }
                for nid in node_ids:
                    # Prefer entry that has an area or more entities if multiple HA devices share a node_id
                    prev = by_node.get(nid)
                    if prev is None or (not prev.get("area") and area_name) or len(meta["entities"]) > len(prev.get("entities") or []):
                        by_node[nid] = meta
                if serial_hint:
                    by_serial[str(serial_hint)] = meta
        except Exception as err:
            _LOGGER.debug("Could not index HA Matter devices: %s", err)
        return by_node, by_serial

    def _record_rssi_history(self, node: MatterNodeSummary) -> None:
        rssi = node.thread.rssi_avg_dbm if node.thread else node.wifi_rssi_dbm
        lqi = node.thread.lqi_out if node.thread else None
        if rssi is None and lqi is None:
            return
        hist = self._rssi_history.setdefault(node.node_id, [])
        ts = datetime.now(timezone.utc).strftime("%H:%M")
        pt = {"ts": ts, "rssi": rssi, "lqi": lqi}
        if hist and hist[-1].get("ts") == ts:
            hist[-1] = pt
        else:
            hist.append(pt)
        if len(hist) > _HISTORY_MAX_POINTS:
            del hist[:-_HISTORY_MAX_POINTS]
        node.rssi_history = list(hist)

    def sync_live_ha_states(self) -> None:
        """Overlay real-time hass.states onto cached snapshot nodes (prevents stale switch/entity snap-back)."""
        if self.data is None or not hasattr(self.hass, "states") or self.hass.states is None:
            return
        for node in self.data.nodes:
            for ent in node.entities:
                st_obj = self.hass.states.get(ent.entity_id)
                if st_obj is None:
                    continue
                raw_state = str(st_obj.state)
                attrs = dict(st_obj.attributes) if st_obj.attributes else {}
                unit = attrs.get("unit_of_measurement") or ent.unit
                dev_class = attrs.get("device_class") or ent.device_class
                ent.state = raw_state
                ent.friendly_value = _format_entity_state(ent.domain, raw_state, unit, dev_class)
                if ent.domain in ("switch", "light", "fan"):
                    ent.is_on = raw_state == "on"
                elif ent.domain == "lock":
                    ent.is_on = raw_state == "locked"
                elif ent.domain == "cover":
                    ent.is_on = raw_state == "open"
                if ent.domain == "light" and attrs.get("brightness") is not None:
                    try:
                        ent.attributes["brightness_pct"] = round(int(attrs["brightness"]) * 100 / 255)
                    except (TypeError, ValueError):
                        pass
                elif ent.domain == "climate":
                    for k in ("temperature", "current_temperature", "min_temp", "max_temp", "hvac_modes"):
                        if k in attrs:
                            ent.attributes[k] = attrs[k]
                    ent.attributes["hvac_mode"] = raw_state
                elif ent.domain == "cover" and attrs.get("current_position") is not None:
                    ent.attributes["current_position"] = attrs["current_position"]
                elif ent.domain == "update":
                    raw_prog = attrs.get("in_progress", False)
                    ent.attributes["in_progress"] = bool(raw_prog)
                    ent.attributes["latest_version"] = attrs.get("latest_version")
                    ent.attributes["installed_version"] = attrs.get("installed_version")
                    raw_pct = attrs.get("update_percentage")
                    if raw_pct is None and isinstance(raw_prog, (int, float)) and not isinstance(raw_prog, bool):
                        raw_pct = raw_prog
                    if raw_pct is not None:
                        try:
                            ent.attributes["update_percentage"] = round(float(raw_pct), 1)
                        except (TypeError, ValueError):
                            pass
                    node.ota_in_progress = bool(raw_prog)
                    node.ota_progress_pct = ent.attributes.get("update_percentage")
                    if raw_state == "on":
                        node.ota_update_available = True
                        if attrs.get("latest_version"):
                            node.ota_target_version = str(attrs["latest_version"])
                    elif raw_state == "off" and node.node_id not in self._ota_cache:
                        node.ota_update_available = False

                if node.primary_control_entity_id == ent.entity_id and ent.is_on is not None:
                    node.is_on = ent.is_on
                    if ent.domain in ("switch", "light", "fan"):
                        node.primary_state_label = "Allumé" if ent.is_on else "Éteint"
                    else:
                        node.primary_state_label = ent.friendly_value

            ka_task = self._ota_keep_alive_tasks.get(node.node_id)
            node.ota_keep_alive_active = ka_task is not None and not ka_task.done()
            node.ota_keep_alive_pings = self._ota_keep_alive_pings.get(node.node_id, 0)

    async def _async_dispatch_alerts(self, nodes: list[MatterNodeSummary]) -> None:
        """Fire HA events and optional notify.* messages on state regressions."""
        for n in nodes:
            if n.is_ghost_duplicate:
                continue
            prev_up = self._prev_online.get(n.node_id)
            self._prev_online[n.node_id] = n.available
            if prev_up is True and not n.available and self.notify_offline:
                await self._async_send_alert(
                    "node_offline",
                    f"Appareil Matter hors ligne : {n.name} (#{n.node_id})",
                    f"{n.name} ({n.model}) est passé hors ligne sur le réseau {n.transport.upper()}.",
                    n.node_id,
                )

            if n.battery_pct is not None and n.battery_pct <= 15 and self.notify_battery:
                if n.node_id not in self._notified_low_battery:
                    self._notified_low_battery.add(n.node_id)
                    await self._async_send_alert(
                        "low_battery",
                        f"Batterie critique ({n.battery_pct} %) : {n.name}",
                        f"Pensez à remplacer la pile ({n.battery_type or 'pile'}) sur {n.name} (#{n.node_id}).",
                        n.node_id,
                    )
            elif n.battery_pct is not None and n.battery_pct > 25:
                self._notified_low_battery.discard(n.node_id)

            if n.reboot_count is not None:
                prev_rb = self._prev_reboots.get(n.node_id)
                self._prev_reboots[n.node_id] = n.reboot_count
                if prev_rb is not None and (n.reboot_count - prev_rb) >= 3 and self.notify_reboots:
                    await self._async_send_alert(
                        "reboot_spike",
                        f"Redémarrages répétés sur {n.name} (#{n.node_id})",
                        f"+{n.reboot_count - prev_rb} redémarrages détectés (cause : {n.boot_reason or 'inconnue'}).",
                        n.node_id,
                    )

    async def _async_send_alert(self, kind: str, title: str, message: str, node_id: int) -> None:
        try:
            if hasattr(self.hass, "bus") and self.hass.bus is not None:
                self.hass.bus.async_fire(
                    f"{DOMAIN}_alert",
                    {"kind": kind, "title": title, "message": message, "node_id": node_id},
                )
            if self.notify_service and hasattr(self.hass, "services") and self.hass.services is not None:
                parts = self.notify_service.split(".", 1)
                if len(parts) == 2:
                    await self.hass.services.async_call(
                        parts[0],
                        parts[1],
                        {"title": title, "message": message},
                        blocking=False,
                    )
        except Exception as err:
            _LOGGER.debug("Failed sending DomoLink Matter alert: %s", err)

    async def _async_update_data(self) -> MatterSnapshot:
        """Fetch all nodes from Matter Server, enrich with HA registries, DCL/images, OTBR, and audit."""
        await self.catalog.async_load()
        try:
            server_info, raw_nodes = await self.client.async_fetch_nodes()
        except MatterClientError as err:
            raise UpdateFailed(str(err)) from err

        by_node, by_serial = self._index_ha_matter_devices()
        nodes: list[MatterNodeSummary] = []
        self._raw_nodes = {}

        for raw in raw_nodes:
            if not isinstance(raw, dict):
                continue
            nid = int(raw.get("node_id") or 0)
            self._raw_nodes[nid] = raw

            meta = by_node.get(nid)
            if meta is None:
                raw_serial = (raw.get("attributes") or {}).get("0/40/15")
                if raw_serial and str(raw_serial) in by_serial:
                    meta = by_serial[str(raw_serial)]
            meta = meta or {}

            node = parse_matter_node(
                raw,
                ha_name=meta.get("name"),
                ha_area=meta.get("area"),
                ha_labels=meta.get("labels"),
                ha_device_id=meta.get("device_id"),
                ha_serial=meta.get("serial"),
                ha_entities=meta.get("entities"),
            )

            # Enrich with DCL metadata (cached) + custom/SVG product visual
            dcl = await self.catalog.async_lookup_dcl(node.vendor_id, node.product_id)
            if dcl:
                node.dcl_product_url = dcl.get("product_url")
                node.dcl_support_url = dcl.get("support_url")
            img_url, img_src = self.catalog.resolve_visual(
                node.node_id, node.vendor_id, node.product_id, node.device_category
            )
            node.image_url = img_url
            node.image_source = img_src  # type: ignore[assignment]

            # Attach native HA update.* entity status & cached Matter Server OTA state
            upd_ent = next((e for e in node.entities if e.domain == "update"), None)
            if upd_ent is not None:
                node.update_entity_id = upd_ent.entity_id
                node.ota_in_progress = bool(upd_ent.attributes.get("in_progress", False))
                node.ota_progress_pct = upd_ent.attributes.get("update_percentage")
                if upd_ent.state == "on":
                    node.ota_update_available = True
                    latest = upd_ent.attributes.get("latest_version")
                    if latest:
                        node.ota_target_version = str(latest)

            ota = self._ota_cache.get(nid)
            if ota and ota.get("software_version_string"):
                node.ota_update_available = True
                node.ota_target_version = str(ota["software_version_string"])

            ka_task = self._ota_keep_alive_tasks.get(nid)
            node.ota_keep_alive_active = ka_task is not None and not ka_task.done()
            node.ota_keep_alive_pings = self._ota_keep_alive_pings.get(nid, 0)

            self._record_rssi_history(node)
            nodes.append(node)

        nodes.sort(key=lambda n: (n.is_ghost_duplicate, not n.available, n.node_id))

        border_routers, net_meta = await async_discover_border_routers(
            self.hass,
            async_get_clientsession(self.hass),
            nodes,
            otbr_url_override=self.otbr_url_override,
        )

        score, issues = run_matter_health_audit(nodes)
        await self._async_dispatch_alerts(nodes)

        areas = sorted({n.area for n in nodes if n.area})
        labels_by_id: dict[str, MatterLabelInfo] = {}
        for n in nodes:
            for lb in n.labels:
                labels_by_id[lb.label_id] = lb

        return MatterSnapshot(
            ws_url=self.ws_url,
            connected=True,
            server_version=str(server_info.get("sdk_version") or server_info.get("schema_version") or "") or None,
            fabric_id=server_info.get("fabric_id"),
            compressed_fabric_id=server_info.get("compressed_fabric_id"),
            nodes=nodes,
            border_routers=border_routers,
            thread_network_name=net_meta.get("network_name"),
            thread_channel=net_meta.get("channel"),
            thread_pan_id=net_meta.get("pan_id"),
            otbr_connected=bool(net_meta.get("otbr_connected", False)),
            otbr_url=net_meta.get("otbr_url"),
            areas=areas,
            labels=sorted(labels_by_id.values(), key=lambda x: x.name.lower()),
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
        if d.get("image_url") and str(d["image_url"]).startswith("data:"):
            d["image_url"] = "<svg_data_uri>"
        for f in d.get("fabrics") or []:
            if isinstance(f, dict) and f.get("label"):
                f["label"] = "***REDACTED***"
        return d

    def get_node_details(self, node_id: int) -> dict[str, Any] | None:
        """Return full expert details for a node: summary + decoded endpoints/clusters + sanitized diagnostic."""
        if self.data is None:
            return None
        node = next((n for n in self.data.nodes if n.node_id == node_id), None)
        if node is None:
            return None
        raw = self._raw_nodes.get(node_id) or {}
        return {
            "node": node.to_dict(),
            "endpoints": decode_clusters_for_inspector(raw),
            "diagnostic": self.get_sanitized_diagnostic(node_id),
        }

    def set_ota_result(self, node_id: int, ota_info: dict[str, Any] | None) -> None:
        if ota_info:
            self._ota_cache[node_id] = ota_info
        else:
            self._ota_cache.pop(node_id, None)

    async def async_start_ota_with_keep_alive(self, node_id: int) -> dict[str, Any]:
        """Launch OTA firmware update on a Matter node and automatically engage Keep-Alive until completion."""
        node = (
            next((n for n in self.data.nodes if n.node_id == node_id), None)
            if self.data is not None
            else None
        )
        if node is None:
            raise MatterClientError(f"Nœud Matter #{node_id} introuvable")

        # 1. Start Keep-Alive loop FIRST so sleepy/ICD Thread sensors stay awake
        self._start_keep_alive_task(node_id)

        # 2. If DomoLink KeepActive is installed, also trigger its OTA defibrillator in synergy
        try:
            ka_data = (self.hass.data or {}).get("domolink_keep_active")
            ota_mgr = ka_data.get("ota_manager") if isinstance(ka_data, dict) else None
            if ota_mgr is not None and hasattr(ota_mgr, "async_start_ota"):
                target_ent = (
                    node.primary_control_entity_id
                    or (node.entities[0].entity_id if node.entities else None)
                    or node.update_entity_id
                )
                if target_ent:
                    await ota_mgr.async_start_ota(
                        target_ent,
                        duration_minutes=30,
                        ping_interval=10,
                        ping_method="matter_ping",
                        auto_triggered=True,
                    )
        except Exception as err:
            _LOGGER.debug("KeepActive synergy skipped for node #%s: %s", node_id, err)

        # 3. Trigger actual firmware update (prefer native HA update.install, fallback to Matter Server WS)
        started_via = "matter_server"
        if node.update_entity_id and hasattr(self.hass, "services") and self.hass.services.has_service("update", "install"):
            await self.hass.services.async_call(
                "update",
                "install",
                {"entity_id": node.update_entity_id},
                blocking=False,
            )
            started_via = "ha_update"
        else:
            target_ver = node.ota_target_version
            if not target_ver:
                checked = await self.client.async_check_node_update(node_id)
                if checked:
                    self.set_ota_result(node_id, checked)
                    target_ver = checked.get("software_version") or checked.get("software_version_string")
            if not target_ver:
                self.async_stop_ota_keep_alive(node_id)
                raise MatterClientError("Aucune version firmware cible disponible pour ce nœud.")
            await self.client.async_update_node(node_id, target_ver)

        await self.async_request_refresh()
        return {"ok": True, "started_via": started_via, "keep_alive": True}

    def _start_keep_alive_task(self, node_id: int) -> None:
        """Start a background ping loop to keep a Matter/Thread node awake during OTA."""
        self.async_stop_ota_keep_alive(node_id)
        self._ota_keep_alive_pings[node_id] = 0

        async def _loop() -> None:
            max_cycles = 150  # 150 * 12s = 30 min max safety bound
            try:
                for cycle in range(max_cycles):
                    try:
                        await self.client.async_ping_node(node_id, attempts=1)
                        self._ota_keep_alive_pings[node_id] = self._ota_keep_alive_pings.get(node_id, 0) + 1
                    except Exception as err:
                        _LOGGER.debug("OTA Keep-Alive ping #%s error on node %s: %s", cycle + 1, node_id, err)
                    await asyncio.sleep(12.0)
                    # Auto-stop once OTA finished (after at least 2 cycles so HA state has settled)
                    if cycle >= 2 and self.data is not None:
                        cur = next((n for n in self.data.nodes if n.node_id == node_id), None)
                        if cur is not None and not cur.ota_in_progress and not cur.ota_update_available:
                            _LOGGER.info("OTA terminée sur le nœud #%s — arrêt automatique du Keep-Alive.", node_id)
                            break
            except asyncio.CancelledError:
                pass
            finally:
                self._ota_keep_alive_tasks.pop(node_id, None)

        self._ota_keep_alive_tasks[node_id] = self.hass.async_create_task(_loop())

    def async_stop_ota_keep_alive(self, node_id: int) -> None:
        task = self._ota_keep_alive_tasks.pop(node_id, None)
        if task is not None and not task.done():
            task.cancel()

    def async_stop_all_keep_alives(self) -> None:
        for nid in list(self._ota_keep_alive_tasks.keys()):
            self.async_stop_ota_keep_alive(nid)
