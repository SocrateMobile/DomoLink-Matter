"""Decode raw python-matter-server node JSON into normalized MatterNodeSummary v2.0."""
from __future__ import annotations

from typing import Any

from .const import (
    BOOT_REASONS,
    MATTER_CLUSTERS,
    MATTER_DEVICE_TYPES,
    MATTER_VENDORS,
    THREAD_ROLES,
)
from .models import (
    MatterEntityInfo,
    MatterFabricInfo,
    MatterLabelInfo,
    MatterNodeSummary,
    MatterThreadInfo,
    MatterThreadNeighbor,
)


def _safe_int(val: Any) -> int | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _safe_str(val: Any) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    if not s or s == "**REDACTED**":
        return None
    return s


def _extract_device_types(attrs: dict[str, Any]) -> tuple[list[int], int, int]:
    """Scan all endpoints' Descriptor cluster (29) to collect Matter Device Types & counts."""
    endpoints: set[int] = set()
    clusters: set[tuple[int, int]] = set()
    device_types: list[int] = []

    for key, val in attrs.items():
        parts = str(key).split("/")
        if len(parts) != 3:
            continue
        ep = _safe_int(parts[0])
        cl = _safe_int(parts[1])
        at = _safe_int(parts[2])
        if ep is None or cl is None:
            continue
        endpoints.add(ep)
        clusters.add((ep, cl))
        # Descriptor DeviceTypeList = <ep>/29/0
        if ep > 0 and cl == 29 and at == 0 and isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    dt = _safe_int(item.get("0"))
                    if dt is not None and dt not in device_types:
                        device_types.append(dt)
    return device_types, max(1, len(endpoints)), len(clusters)


def _classify_device(
    device_types: list[int],
    attrs: dict[str, Any],
    is_bridge: bool,
) -> tuple[str, str, str]:
    """Return (category, label_fr, mdi_icon) for any Matter device on the market."""
    if is_bridge:
        return ("bridge", "Pont Matter", "mdi:bridge")
    for dt in device_types:
        if dt in MATTER_DEVICE_TYPES:
            return MATTER_DEVICE_TYPES[dt]
    # Fallback by functional clusters if Descriptor wasn't populated
    if any(k.endswith("/768/0") for k in attrs) or any(k.endswith("/8/0") for k in attrs):
        return ("light", "Éclairage", "mdi:lightbulb")
    if any(k.endswith("/257/0") for k in attrs):
        return ("lock", "Serrure connectée", "mdi:lock")
    if any(k.endswith("/258/0") for k in attrs):
        return ("cover", "Volet / Store", "mdi:window-shutter")
    if any(k.endswith("/513/0") for k in attrs):
        return ("climate", "Thermostat", "mdi:thermostat")
    if any(k.endswith("/69/0") for k in attrs):
        return ("contact", "Capteur d'ouverture", "mdi:door-open")
    if any(k.endswith("/1030/0") for k in attrs):
        return ("motion", "Capteur de présence", "mdi:motion-sensor")
    if any(k.endswith("/1026/0") for k in attrs):
        return ("temperature", "Capteur de température", "mdi:thermometer")
    if any(k.endswith("/1029/0") for k in attrs):
        return ("humidity", "Capteur d'humidité", "mdi:water-percent")
    if any(k.endswith("/6/0") for k in attrs):
        return ("plug", "Prise / Relais ON/OFF", "mdi:power-socket-fr")
    return ("generic", "Appareil Matter", "mdi:hubspot")


def _find_cluster_endpoint(attrs: dict[str, Any], cluster_id: int) -> int | None:
    """Find first non-root endpoint exposing a given server cluster."""
    for key, val in attrs.items():
        parts = str(key).split("/")
        if len(parts) != 3:
            continue
        ep = _safe_int(parts[0])
        cl = _safe_int(parts[1])
        at = _safe_int(parts[2])
        if ep is None or ep == 0:
            continue
        if cl == cluster_id and at == 0:
            return ep
        if cl == 29 and at == 1 and isinstance(val, list) and cluster_id in val:
            return ep
    return None


def decode_clusters_for_inspector(raw_node: dict[str, Any]) -> list[dict[str, Any]]:
    """Build a structured endpoint -> cluster -> attributes tree for the Expert Inspector."""
    attrs: dict[str, Any] = raw_node.get("attributes") or {}
    tree: dict[int, dict[int, list[dict[str, Any]]]] = {}
    for key, val in attrs.items():
        parts = str(key).split("/")
        if len(parts) != 3:
            continue
        ep = _safe_int(parts[0])
        cl = _safe_int(parts[1])
        at = _safe_int(parts[2])
        if ep is None or cl is None or at is None:
            continue
        # Skip meta-list noise 65531/65529/65528 if huge, keep concise
        if at in (65531, 65529, 65528, 65532, 65533):
            continue
        # Sanitize sensitive fields
        safe_val = val
        if cl == 40 and at in (15, 18):
            safe_val = "***REDACTED***"
        elif cl == 62 and at in (0, 4):
            safe_val = f"[{len(val)} certificats]" if isinstance(val, list) else "***REDACTED***"
        elif cl == 53 and at in (2, 3, 4, 5):
            safe_val = "***REDACTED***"
        tree.setdefault(ep, {}).setdefault(cl, []).append(
            {"attr_id": at, "path": key, "value": safe_val}
        )

    result: list[dict[str, Any]] = []
    for ep in sorted(tree.keys()):
        ep_clusters = []
        for cl in sorted(tree[ep].keys()):
            ep_clusters.append(
                {
                    "cluster_id": cl,
                    "cluster_name": MATTER_CLUSTERS.get(cl, f"Cluster {cl}"),
                    "attributes": sorted(tree[ep][cl], key=lambda x: x["attr_id"]),
                }
            )
        result.append({"endpoint_id": ep, "clusters": ep_clusters})
    return result


def parse_matter_node(
    raw_node: dict[str, Any],
    *,
    ha_name: str | None = None,
    ha_area: str | None = None,
    ha_labels: list[MatterLabelInfo] | None = None,
    ha_device_id: str | None = None,
    ha_serial: str | None = None,
    ha_entities: list[MatterEntityInfo] | None = None,
) -> MatterNodeSummary:
    """Parse a raw python-matter-server node dictionary."""
    node_id = int(raw_node.get("node_id") or 0)
    attrs: dict[str, Any] = raw_node.get("attributes") or {}

    # 1. Basic Information (Cluster 0/40)
    manufacturer = _safe_str(attrs.get("0/40/1")) or "Inconnu"
    vendor_id = _safe_int(attrs.get("0/40/2"))
    model = _safe_str(attrs.get("0/40/3")) or f"Nœud Matter #{node_id}"
    product_id = _safe_int(attrs.get("0/40/4"))
    product_code = _safe_str(attrs.get("0/40/12"))
    hw_ver = _safe_str(attrs.get("0/40/8"))
    sw_ver = _safe_str(attrs.get("0/40/10"))
    mfg_date = _safe_str(attrs.get("0/40/11"))
    serial = _safe_str(attrs.get("0/40/15")) or ha_serial
    node_label = _safe_str(attrs.get("0/40/5"))
    display_name = ha_name or node_label or model

    # 2. Device Types & Classification
    is_bridge = bool(raw_node.get("is_bridge", False))
    device_types, ep_count, cl_count = _extract_device_types(attrs)
    category, cat_label, cat_icon = _classify_device(device_types, attrs, is_bridge)

    # 3. PowerSource / Battery (Cluster 0/47)
    bat_mv = _safe_int(attrs.get("0/47/11"))
    bat_half_pct = _safe_int(attrs.get("0/47/12"))
    bat_pct = min(100, max(0, round(bat_half_pct / 2))) if bat_half_pct is not None else None
    bat_v = round(bat_mv / 1000.0, 3) if bat_mv is not None and bat_mv > 0 else None
    bat_type = _safe_str(attrs.get("0/47/19"))
    bat_qty = _safe_int(attrs.get("0/47/20"))
    is_battery = bat_pct is not None or bat_type is not None or _safe_int(attrs.get("0/47/0")) == 1

    # 4. GeneralDiagnostics (Cluster 0/51)
    reboot_count = _safe_int(attrs.get("0/51/1"))
    uptime_s = _safe_int(attrs.get("0/51/2"))
    boot_code = _safe_int(attrs.get("0/51/4"))
    boot_reason = BOOT_REASONS.get(boot_code, f"Code {boot_code}") if boot_code is not None else None

    # 5. ICD Management (Cluster 0/70)
    icd_idle = _safe_int(attrs.get("0/70/0"))
    icd_active = _safe_int(attrs.get("0/70/1"))
    is_icd = icd_idle is not None

    # 6. Thread Diagnostics (Cluster 0/53)
    thread_info: MatterThreadInfo | None = None
    has_thread = "0/53/0" in attrs or "0/53/1" in attrs
    if has_thread:
        th_ch = _safe_int(attrs.get("0/53/0"))
        role_code = _safe_int(attrs.get("0/53/1"))
        role_label = THREAD_ROLES.get(role_code, f"Rôle {role_code}") if role_code is not None else "Inconnu"
        raw_neighbors = attrs.get("0/53/7") if isinstance(attrs.get("0/53/7"), list) else []
        raw_routes = attrs.get("0/53/8") if isinstance(attrs.get("0/53/8"), list) else []
        neighbors: list[MatterThreadNeighbor] = []
        route_lqi_out_by_rloc: dict[int, int] = {}
        for rt in raw_routes:
            if isinstance(rt, dict):
                r_rloc = _safe_int(rt.get("1"))
                r_lqi_out = _safe_int(rt.get("6"))
                if r_rloc is not None and r_lqi_out is not None:
                    route_lqi_out_by_rloc[r_rloc] = r_lqi_out

        for nb in raw_neighbors:
            if not isinstance(nb, dict):
                continue
            ext = str(nb.get("0")) if nb.get("0") is not None else None
            rloc = _safe_int(nb.get("2"))
            neighbors.append(
                MatterThreadNeighbor(
                    ext_addr=ext,
                    rloc16=rloc,
                    rssi_last_dbm=_safe_int(nb.get("6")),
                    rssi_avg_dbm=_safe_int(nb.get("7")),
                    lqi_in=_safe_int(nb.get("5")),
                    lqi_out=route_lqi_out_by_rloc.get(rloc) if rloc is not None else None,
                    is_child=bool(nb.get("13", False)),
                    age_s=_safe_int(nb.get("1")),
                )
            )

        parent_ext = neighbors[0].ext_addr if neighbors else None
        parent_rloc = neighbors[0].rloc16 if neighbors else None
        rssi_avg = neighbors[0].rssi_avg_dbm if neighbors else None
        rssi_last = neighbors[0].rssi_last_dbm if neighbors else None
        lqi_in = neighbors[0].lqi_in if neighbors else None
        lqi_out = neighbors[0].lqi_out if neighbors else None
        if lqi_out is None and raw_routes and isinstance(raw_routes[0], dict):
            lqi_out = _safe_int(raw_routes[0].get("6"))

        thread_info = MatterThreadInfo(
            channel=th_ch,
            routing_role_code=role_code,
            routing_role=role_label,
            is_router=(role_code in (4, 5, 6)),
            is_sleepy=(role_code == 2),
            parent_ext_addr=parent_ext,
            parent_rloc16=parent_rloc,
            rssi_avg_dbm=rssi_avg,
            rssi_last_dbm=rssi_last,
            lqi_in=lqi_in,
            lqi_out=lqi_out,
            neighbor_count=len(neighbors),
            neighbors=neighbors,
            tx_total=_safe_int(attrs.get("0/53/22")),
            rx_total=_safe_int(attrs.get("0/53/39")),
            tx_err=_safe_int(attrs.get("0/53/45")),
            rx_err=_safe_int(attrs.get("0/53/48")),
        )

    # 7. Wi-Fi Diagnostics (Cluster 0/54)
    wifi_rssi = _safe_int(attrs.get("0/54/4"))
    has_wifi = "0/54/0" in attrs or wifi_rssi is not None

    if is_bridge:
        transport = "bridge"
    elif has_thread:
        transport = "thread"
    elif has_wifi:
        transport = "wifi"
    elif "0/55/0" in attrs:
        transport = "ethernet"
    else:
        transport = "unknown"

    # 8. Operational Credentials / Fabrics (Cluster 0/62)
    commissioned_fabrics = _safe_int(attrs.get("0/62/3")) or 0
    supported_fabrics = _safe_int(attrs.get("0/62/2"))
    raw_fabrics = attrs.get("0/62/1") if isinstance(attrs.get("0/62/1"), list) else []
    fabrics: list[MatterFabricInfo] = []
    for f in raw_fabrics:
        if not isinstance(f, dict):
            continue
        vid = _safe_int(f.get("2"))
        fidx = _safe_int(f.get("254")) or 0
        fabrics.append(
            MatterFabricInfo(
                fabric_index=fidx,
                vendor_id=vid,
                vendor_name=MATTER_VENDORS.get(vid, f"Fabric #{vid}") if vid is not None else "Contrôleur",
                label=_safe_str(f.get("5")) or "",
                node_id=_safe_int(f.get("4")),
            )
        )
    if commissioned_fabrics < len(fabrics):
        commissioned_fabrics = len(fabrics)

    # 9. Direct On/Off & Primary functional state
    on_off_ep = _find_cluster_endpoint(attrs, 6)
    supports_on_off = on_off_ep is not None
    is_on: bool | None = None
    if on_off_ep is not None and isinstance(attrs.get(f"{on_off_ep}/6/0"), bool):
        is_on = bool(attrs[f"{on_off_ep}/6/0"])

    entities = list(ha_entities or [])
    primary_ctrl_id: str | None = None
    primary_ctrl_domain: str | None = None
    for pref_dom in ("switch", "light", "fan", "lock", "cover", "climate", "vacuum"):
        match = next((e for e in entities if e.domain == pref_dom and e.controllable), None)
        if match is not None:
            primary_ctrl_id = match.entity_id
            primary_ctrl_domain = match.domain
            if match.is_on is not None:
                is_on = match.is_on
            supports_on_off = True
            break

    primary_state: str | None = None
    if "1/69/0" in attrs and isinstance(attrs["1/69/0"], bool):
        primary_state = "Fermé" if attrs["1/69/0"] else "Ouvert"
    elif is_on is not None:
        primary_state = "Allumé" if is_on else "Éteint"
    elif "1/1026/0" in attrs and _safe_int(attrs["1/1026/0"]) is not None:
        primary_state = f"{_safe_int(attrs['1/1026/0']) / 100.0:.1f} °C"  # type: ignore[operator]
    elif "1/1030/0" in attrs and _safe_int(attrs["1/1030/0"]) is not None:
        primary_state = "Présence" if _safe_int(attrs["1/1030/0"]) else "Aucun mouvement"
    elif entities:
        primary_state = entities[0].friendly_value

    id_ep = _find_cluster_endpoint(attrs, 3)
    supports_identify = id_ep is not None

    return MatterNodeSummary(
        node_id=node_id,
        name=display_name,
        area=ha_area,
        labels=list(ha_labels or []),
        ha_device_id=ha_device_id,
        manufacturer=manufacturer,
        vendor_id=vendor_id,
        product_id=product_id,
        model=model,
        product_code=product_code,
        hardware_version=hw_ver,
        software_version=sw_ver,
        manufacturing_date=mfg_date,
        matter_version=_safe_str(raw_node.get("matter_version")),
        serial_number=serial,
        available=bool(raw_node.get("available", False)),
        is_bridge=is_bridge,
        transport=transport,  # type: ignore[arg-type]
        date_commissioned=_safe_str(raw_node.get("date_commissioned")),
        last_interview=_safe_str(raw_node.get("last_interview")),
        device_types=device_types,
        device_category=category,
        device_category_label=cat_label,
        device_icon=cat_icon,
        entities=entities,
        primary_control_entity_id=primary_ctrl_id,
        primary_control_domain=primary_ctrl_domain,
        is_on=is_on,
        supports_on_off=supports_on_off,
        on_off_endpoint=on_off_ep,
        battery_pct=bat_pct,
        battery_voltage_v=bat_v,
        battery_type=bat_type,
        battery_qty=bat_qty,
        is_battery_powered=is_battery,
        reboot_count=reboot_count,
        uptime_seconds=uptime_s,
        boot_reason_code=boot_code,
        boot_reason=boot_reason,
        is_icd=is_icd,
        icd_idle_seconds=icd_idle,
        icd_active_ms=icd_active,
        thread=thread_info,
        wifi_rssi_dbm=wifi_rssi,
        commissioned_fabrics=commissioned_fabrics,
        supported_fabrics=supported_fabrics,
        fabrics=fabrics,
        primary_state_label=primary_state,
        supports_identify=supports_identify,
        identify_endpoint=id_ep or 1,
        endpoint_count=ep_count,
        cluster_count=cl_count,
    )
