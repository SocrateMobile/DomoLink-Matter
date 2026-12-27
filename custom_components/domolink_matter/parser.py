"""Decode raw python-matter-server node JSON into normalized MatterNodeSummary."""
from __future__ import annotations

from typing import Any

from .const import BOOT_REASONS, MATTER_VENDORS, THREAD_ROLES
from .models import MatterFabricInfo, MatterNodeSummary, MatterThreadInfo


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


def parse_matter_node(
    raw_node: dict[str, Any],
    *,
    ha_name: str | None = None,
    ha_area: str | None = None,
    ha_device_id: str | None = None,
    ha_serial: str | None = None,
) -> MatterNodeSummary:
    """Parse a raw python-matter-server node dictionary."""
    node_id = int(raw_node.get("node_id") or 0)
    attrs: dict[str, Any] = raw_node.get("attributes") or {}

    # 1. Basic Information (Cluster 0/40)
    manufacturer = _safe_str(attrs.get("0/40/1")) or "Inconnu"
    vendor_id = _safe_int(attrs.get("0/40/2"))
    model = _safe_str(attrs.get("0/40/3")) or f"Nœud Matter #{node_id}"
    product_code = _safe_str(attrs.get("0/40/12"))
    hw_ver = _safe_str(attrs.get("0/40/8"))
    sw_ver = _safe_str(attrs.get("0/40/10"))
    mfg_date = _safe_str(attrs.get("0/40/11"))
    serial = _safe_str(attrs.get("0/40/15")) or ha_serial
    node_label = _safe_str(attrs.get("0/40/5"))
    display_name = ha_name or node_label or model

    # 2. PowerSource / Battery (Cluster 0/47)
    bat_mv = _safe_int(attrs.get("0/47/11"))
    bat_half_pct = _safe_int(attrs.get("0/47/12"))
    bat_pct = min(100, max(0, round(bat_half_pct / 2))) if bat_half_pct is not None else None
    bat_v = round(bat_mv / 1000.0, 3) if bat_mv is not None and bat_mv > 0 else None
    bat_type = _safe_str(attrs.get("0/47/19"))
    bat_qty = _safe_int(attrs.get("0/47/20"))
    is_battery = bat_pct is not None or bat_type is not None or _safe_int(attrs.get("0/47/0")) == 1

    # 3. GeneralDiagnostics (Cluster 0/51)
    reboot_count = _safe_int(attrs.get("0/51/1"))
    uptime_s = _safe_int(attrs.get("0/51/2"))
    boot_code = _safe_int(attrs.get("0/51/4"))
    boot_reason = BOOT_REASONS.get(boot_code, f"Code {boot_code}") if boot_code is not None else None

    # 4. ICD Management (Cluster 0/70)
    icd_idle = _safe_int(attrs.get("0/70/0"))
    icd_active = _safe_int(attrs.get("0/70/1"))
    is_icd = icd_idle is not None

    # 5. Thread Diagnostics (Cluster 0/53)
    thread_info: MatterThreadInfo | None = None
    has_thread = "0/53/0" in attrs or "0/53/1" in attrs
    if has_thread:
        th_ch = _safe_int(attrs.get("0/53/0"))
        role_code = _safe_int(attrs.get("0/53/1"))
        role_label = THREAD_ROLES.get(role_code, f"Rôle {role_code}") if role_code is not None else "Inconnu"
        neighbors = attrs.get("0/53/7") if isinstance(attrs.get("0/53/7"), list) else []
        routes = attrs.get("0/53/8") if isinstance(attrs.get("0/53/8"), list) else []
        parent_ext: str | None = None
        parent_rloc: int | None = None
        rssi_avg: int | None = None
        rssi_last: int | None = None
        lqi_in: int | None = None
        lqi_out: int | None = None
        if neighbors and isinstance(neighbors[0], dict):
            nb = neighbors[0]
            ext = nb.get("0")
            if ext is not None:
                parent_ext = str(ext)
            parent_rloc = _safe_int(nb.get("2"))
            rssi_last = _safe_int(nb.get("6"))
            rssi_avg = _safe_int(nb.get("7"))
            lqi_in = _safe_int(nb.get("5"))
        if routes and isinstance(routes[0], dict):
            rt = routes[0]
            if lqi_in is None:
                lqi_in = _safe_int(rt.get("5"))
            lqi_out = _safe_int(rt.get("6"))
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
            tx_total=_safe_int(attrs.get("0/53/22")),
            rx_total=_safe_int(attrs.get("0/53/39")),
        )

    # 6. Wi-Fi Diagnostics (Cluster 0/54)
    wifi_rssi = _safe_int(attrs.get("0/54/4"))
    has_wifi = "0/54/0" in attrs or wifi_rssi is not None

    is_bridge = bool(raw_node.get("is_bridge", False))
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

    # 7. Operational Credentials / Fabrics (Cluster 0/62)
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

    # 8. Primary functional state & Identify support
    primary_state: str | None = None
    if "1/69/0" in attrs and isinstance(attrs["1/69/0"], bool):
        primary_state = "Fermé" if attrs["1/69/0"] else "Ouvert"
    elif "1/6/0" in attrs and isinstance(attrs["1/6/0"], bool):
        primary_state = "Allumé" if attrs["1/6/0"] else "Éteint"
    elif "1/1026/0" in attrs and _safe_int(attrs["1/1026/0"]) is not None:
        primary_state = f"{_safe_int(attrs['1/1026/0']) / 100.0:.1f} °C"  # type: ignore[operator]
    elif "1/1030/0" in attrs and _safe_int(attrs["1/1030/0"]) is not None:
        primary_state = "Présence" if _safe_int(attrs["1/1030/0"]) else "Aucun mouvement"

    ep1_servers = attrs.get("1/29/1") if isinstance(attrs.get("1/29/1"), list) else []
    supports_identify = (3 in ep1_servers) or ("1/3/0" in attrs)

    return MatterNodeSummary(
        node_id=node_id,
        name=display_name,
        area=ha_area,
        ha_device_id=ha_device_id,
        manufacturer=manufacturer,
        vendor_id=vendor_id,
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
        identify_endpoint=1,
    )
