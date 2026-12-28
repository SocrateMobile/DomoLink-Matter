"""Discover Thread Border Routers & Repeaters via OTBR, HA Thread integration, and Matter nodes."""
from __future__ import annotations

import logging
from typing import Any

import aiohttp

from .models import MatterBorderRouterInfo, MatterNodeSummary

_LOGGER = logging.getLogger(__name__)


def detect_ha_otbr_url(hass: Any) -> str | None:
    """Auto-detect OpenThread Border Router REST URL from HA's official otbr config entry."""
    try:
        for entry in hass.config_entries.async_entries("otbr"):
            url = str((entry.data or {}).get("url") or "").strip().rstrip("/")
            if url:
                return url
    except Exception:
        pass
    return None


async def _fetch_otbr_info(
    session: aiohttp.ClientSession | None, otbr_url: str | None
) -> tuple[MatterBorderRouterInfo | None, dict[str, Any]]:
    """Query local OpenThread Border Router REST API if available."""
    meta: dict[str, Any] = {}
    if not otbr_url or session is None:
        return None, meta

    base = otbr_url.rstrip("/")
    timeout = aiohttp.ClientTimeout(total=3.0)
    try:
        async with session.get(f"{base}/node", timeout=timeout) as resp:
            if resp.status != 200:
                return None, meta
            node_data = await resp.json()
            if not isinstance(node_data, dict):
                return None, meta
    except Exception as err:
        _LOGGER.debug("OTBR REST API unreachable at %s: %s", base, err)
        return None, meta

    state = str(node_data.get("State") or "router").capitalize()
    rloc16_raw = node_data.get("Rloc16")
    rloc16 = int(rloc16_raw) if isinstance(rloc16_raw, int) else None
    ext_addr_raw = node_data.get("ExtAddress")
    ext_addr = str(ext_addr_raw) if ext_addr_raw else None
    network_name = str(node_data.get("NetworkName") or "") or None
    pan_id_raw = node_data.get("PanId")
    pan_id = (
        f"0x{pan_id_raw:04X}"
        if isinstance(pan_id_raw, int)
        else (str(pan_id_raw) if pan_id_raw else None)
    )
    ext_pan_id = str(node_data.get("ExtPanId") or "") or None
    channel: int | None = None

    try:
        async with session.get(f"{base}/node/dataset/active", timeout=timeout) as ds_resp:
            if ds_resp.status == 200:
                ds = await ds_resp.json()
                if isinstance(ds, dict):
                    if isinstance(ds.get("Channel"), int):
                        channel = ds["Channel"]
                    if not network_name and ds.get("NetworkName"):
                        network_name = str(ds["NetworkName"])
                    if not pan_id and ds.get("PanId") is not None:
                        pid = ds["PanId"]
                        pan_id = f"0x{pid:04X}" if isinstance(pid, int) else str(pid)
                    if not ext_pan_id and ds.get("ExtPanId"):
                        ext_pan_id = str(ds["ExtPanId"])
    except Exception:
        pass

    meta = {
        "network_name": network_name,
        "channel": channel,
        "pan_id": pan_id,
        "ext_pan_id": ext_pan_id,
    }
    br = MatterBorderRouterInfo(
        id=f"otbr_{ext_addr or base}",
        name=f"OpenThread Border Router ({network_name or 'HA'})",
        brand="OpenThread / Home Assistant",
        source="otbr",
        host=base,
        ext_addr=ext_addr,
        rloc16=rloc16,
        network_name=network_name,
        channel=channel,
        pan_id=pan_id,
        ext_pan_id=ext_pan_id,
        role=state if state in ("Leader", "Router", "Child") else "Border Router",
        is_preferred=True,
        online=True,
    )
    return br, meta


def _discover_ha_thread_routers(hass: Any) -> tuple[list[MatterBorderRouterInfo], dict[str, Any]]:
    """Inspect Home Assistant's Thread integration store/discovery if loaded."""
    routers: list[MatterBorderRouterInfo] = []
    meta: dict[str, Any] = {}
    if hass is None:
        return routers, meta
    try:
        thread_data = (hass.data or {}).get("thread")
        if thread_data is None:
            return routers, meta

        # HA's ThreadDatasetStore may be stored directly or inside a dict
        store = None
        if hasattr(thread_data, "datasets"):
            store = thread_data
        elif isinstance(thread_data, dict):
            store = thread_data.get("dataset_store") or thread_data.get("store")

        if store is not None and hasattr(store, "datasets"):
            pref_id = getattr(store, "preferred_dataset", None)
            datasets = getattr(store, "datasets", {}) or {}
            for ds_id, entry in datasets.items():
                is_pref = ds_id == pref_id
                net_name = getattr(entry, "network_name", None)
                ch = getattr(entry, "channel", None)
                pan_id = getattr(entry, "pan_id", None)
                ext_pan = getattr(entry, "extended_pan_id", None)
                source_name = getattr(entry, "source", None) or "Thread"
                if is_pref or not meta.get("network_name"):
                    meta["network_name"] = net_name or meta.get("network_name")
                    meta["channel"] = ch if ch is not None else meta.get("channel")
                    meta["pan_id"] = pan_id or meta.get("pan_id")
                routers.append(
                    MatterBorderRouterInfo(
                        id=f"ha_thread_{ds_id}",
                        name=f"{source_name} ({net_name or 'Thread'})",
                        brand=str(source_name),
                        source="ha_thread",
                        network_name=net_name,
                        channel=ch,
                        pan_id=str(pan_id) if pan_id else None,
                        ext_pan_id=str(ext_pan) if ext_pan else None,
                        role="Border Router",
                        is_preferred=is_pref,
                        online=True,
                    )
                )

        # Also inspect HA's discovered Thread routers (mDNS _meshcop._udp) if exposed
        discovery = None
        if isinstance(thread_data, dict):
            discovery = thread_data.get("router_discovery")
        if discovery is not None and hasattr(discovery, "known_routers"):
            for key, r in (discovery.known_routers or {}).items():
                r_name = getattr(r, "model_name", None) or getattr(r, "server", None) or str(key)
                r_brand = getattr(r, "vendor_name", None) or "Border Router"
                r_net = getattr(r, "network_name", None)
                r_ext_pan = getattr(r, "extended_pan_id", None)
                r_ver = getattr(r, "thread_version", None)
                r_addrs = getattr(r, "addresses", None) or []
                routers.append(
                    MatterBorderRouterInfo(
                        id=f"mdns_{key}",
                        name=str(r_name),
                        brand=str(r_brand),
                        source="mdns",
                        host=str(r_addrs[0]) if r_addrs else None,
                        network_name=str(r_net) if r_net else None,
                        ext_pan_id=str(r_ext_pan) if r_ext_pan else None,
                        role="Border Router",
                        online=True,
                        thread_version=str(r_ver) if r_ver else None,
                    )
                )
    except Exception as err:
        _LOGGER.debug("HA Thread discovery inspection skipped: %s", err)
    return routers, meta


async def async_discover_border_routers(
    hass: Any,
    session: aiohttp.ClientSession | None,
    nodes: list[MatterNodeSummary],
    otbr_url_override: str | None = None,
) -> tuple[list[MatterBorderRouterInfo], dict[str, Any]]:
    """Aggregate Border Routers & Thread Repeaters from OTBR, HA Thread, Matter nodes, and parents."""
    otbr_url = (otbr_url_override or "").strip() or detect_ha_otbr_url(hass)
    otbr_br, otbr_meta = await _fetch_otbr_info(session, otbr_url)
    ha_routers, ha_meta = _discover_ha_thread_routers(hass)

    merged: list[MatterBorderRouterInfo] = []
    if otbr_br is not None:
        merged.append(otbr_br)
    merged.extend(ha_routers)

    # Add Matter nodes that act as Thread Routers / REEDs / Leaders
    known_ext: set[str] = {br.ext_addr for br in merged if br.ext_addr}
    known_rloc: set[int] = {br.rloc16 for br in merged if br.rloc16 is not None}

    for n in nodes:
        if n.thread and n.thread.is_router:
            merged.append(
                MatterBorderRouterInfo(
                    id=f"matter_router_{n.node_id}",
                    name=f"{n.name} (#{n.node_id})",
                    brand=n.manufacturer,
                    source="matter_router",
                    ext_addr=n.thread.ext_addr,
                    rloc16=n.thread.rloc16,
                    channel=n.thread.channel,
                    role=n.thread.routing_role,
                    online=n.available,
                    node_id=n.node_id,
                    area=n.area,
                )
            )
            if n.thread.ext_addr:
                known_ext.add(n.thread.ext_addr)
            if n.thread.rloc16 is not None:
                known_rloc.add(n.thread.rloc16)

    # Infer parent routers referenced by Thread end-devices (e.g. IKEA sensors)
    inferred_parents: dict[str, MatterBorderRouterInfo] = {}
    for n in nodes:
        if not n.thread:
            continue
        p_ext = n.thread.parent_ext_addr
        p_rloc = n.thread.parent_rloc16
        if not p_ext and p_rloc is None:
            continue

        # Try matching to an existing known router/BR
        matched = False
        for br in merged:
            if (p_ext and br.ext_addr and str(p_ext) == str(br.ext_addr)) or (
                p_rloc is not None and br.rloc16 is not None and p_rloc == br.rloc16
            ):
                br.child_count += 1
                matched = True
                break
        if matched:
            continue

        pkey = str(p_ext or f"rloc_{p_rloc}")
        if pkey not in inferred_parents:
            short = f"...{p_ext[-6:]}" if p_ext and len(p_ext) > 6 else (p_ext or "")
            rloc_hex = f"0x{p_rloc:04X}" if p_rloc is not None else None
            label = f"Routeur Thread {rloc_hex or short}".strip()
            inferred_parents[pkey] = MatterBorderRouterInfo(
                id=f"inferred_{pkey}",
                name=label,
                brand="Thread Mesh (Parent)",
                source="inferred",
                ext_addr=p_ext,
                rloc16=p_rloc,
                channel=n.thread.channel,
                role="Routeur Parent",
                online=True,
                child_count=1,
            )
        else:
            inferred_parents[pkey].child_count += 1

    merged.extend(inferred_parents.values())

    # Compute overall Thread network metadata
    net_channel = otbr_meta.get("channel") or ha_meta.get("channel")
    if net_channel is None:
        for n in nodes:
            if n.thread and n.thread.channel is not None:
                net_channel = n.thread.channel
                break

    network_meta = {
        "network_name": otbr_meta.get("network_name") or ha_meta.get("network_name"),
        "channel": net_channel,
        "pan_id": otbr_meta.get("pan_id") or ha_meta.get("pan_id"),
        "otbr_connected": otbr_br is not None,
        "otbr_url": otbr_url,
    }
    return merged, network_meta
