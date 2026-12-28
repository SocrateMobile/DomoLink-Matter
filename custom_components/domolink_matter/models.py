"""Data models for DomoLink Matter v2.0."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

AuditSeverity = Literal["info", "warning", "critical"]


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(slots=True)
class MatterLabelInfo:
    """Home Assistant label associated with a Matter device."""

    label_id: str
    name: str
    color: str | None = None
    icon: str | None = None


@dataclass(slots=True)
class MatterEntityInfo:
    """Live Home Assistant entity belonging to a Matter device."""

    entity_id: str
    domain: str
    name: str
    state: str
    friendly_value: str
    unit: str | None = None
    device_class: str | None = None
    icon: str | None = None
    controllable: bool = False
    is_on: bool | None = None
    attributes: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class MatterFabricInfo:
    """Paired Matter fabric / controller on a node."""

    fabric_index: int
    vendor_id: int | None = None
    vendor_name: str = "Contrôleur inconnu"
    label: str = ""
    node_id: int | None = None


@dataclass(slots=True)
class MatterThreadNeighbor:
    """Single neighbor entry from Thread NeighborTable (0/53/7)."""

    ext_addr: str | None = None
    rloc16: int | None = None
    rssi_avg_dbm: int | None = None
    rssi_last_dbm: int | None = None
    lqi_in: int | None = None
    lqi_out: int | None = None
    is_child: bool = False
    age_s: int | None = None


@dataclass(slots=True)
class MatterThreadInfo:
    """Normalized Thread mesh diagnostics (Cluster 0/53)."""

    channel: int | None = None
    routing_role_code: int | None = None
    routing_role: str = "Inconnu"
    is_router: bool = False
    is_sleepy: bool = False
    ext_addr: str | None = None
    rloc16: int | None = None
    parent_ext_addr: str | None = None
    parent_rloc16: int | None = None
    rssi_avg_dbm: int | None = None
    rssi_last_dbm: int | None = None
    lqi_in: int | None = None
    lqi_out: int | None = None
    neighbor_count: int = 0
    neighbors: list[MatterThreadNeighbor] = field(default_factory=list)
    tx_total: int | None = None
    rx_total: int | None = None
    tx_err: int | None = None
    rx_err: int | None = None


@dataclass(slots=True)
class MatterBorderRouterInfo:
    """Thread Border Router or Mesh Repeater discovered via OTBR / HA Thread / mDNS / Matter."""

    id: str
    name: str
    brand: str = "Thread"
    source: Literal["otbr", "ha_thread", "mdns", "matter_router", "inferred"] = "inferred"
    host: str | None = None
    port: int | None = None
    ext_addr: str | None = None
    rloc16: int | None = None
    network_name: str | None = None
    channel: int | None = None
    pan_id: str | None = None
    ext_pan_id: str | None = None
    role: str = "Border Router"
    is_preferred: bool = False
    online: bool = True
    thread_version: str | None = None
    node_id: int | None = None
    area: str | None = None
    child_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MatterNodeSummary:
    """Normalized Matter node enriched with HA device/area/labels/entities and DCL/images."""

    node_id: int
    name: str
    area: str | None = None
    labels: list[MatterLabelInfo] = field(default_factory=list)
    ha_device_id: str | None = None
    manufacturer: str = "Inconnu"
    vendor_id: int | None = None
    product_id: int | None = None
    model: str = "Appareil Matter"
    product_code: str | None = None
    hardware_version: str | None = None
    software_version: str | None = None
    manufacturing_date: str | None = None
    matter_version: str | None = None
    serial_number: str | None = None
    available: bool = False
    is_bridge: bool = False
    transport: Literal["thread", "wifi", "ethernet", "bridge", "unknown"] = "unknown"
    date_commissioned: str | None = None
    last_interview: str | None = None

    # Universal Matter Device Type & Visuals
    device_types: list[int] = field(default_factory=list)
    device_category: str = "generic"
    device_category_label: str = "Appareil Matter"
    device_icon: str = "mdi:hubspot"
    image_url: str | None = None
    image_source: Literal["custom", "dcl", "svg"] = "svg"
    dcl_product_url: str | None = None
    dcl_support_url: str | None = None

    # Live HA Entities & Direct Control
    entities: list[MatterEntityInfo] = field(default_factory=list)
    primary_control_entity_id: str | None = None
    primary_control_domain: str | None = None
    is_on: bool | None = None
    supports_on_off: bool = False
    on_off_endpoint: int | None = None

    # Battery / PowerSource (0/47)
    battery_pct: int | None = None
    battery_voltage_v: float | None = None
    battery_type: str | None = None
    battery_qty: int | None = None
    is_battery_powered: bool = False

    # GeneralDiagnostics (0/51)
    reboot_count: int | None = None
    uptime_seconds: int | None = None
    boot_reason_code: int | None = None
    boot_reason: str | None = None

    # ICD Sleep (0/70)
    is_icd: bool = False
    icd_idle_seconds: int | None = None
    icd_active_ms: int | None = None

    # Radio
    thread: MatterThreadInfo | None = None
    wifi_rssi_dbm: int | None = None
    rssi_history: list[dict[str, Any]] = field(default_factory=list)

    # Multi-Admin Fabrics (0/62)
    commissioned_fabrics: int = 0
    supported_fabrics: int | None = None
    fabrics: list[MatterFabricInfo] = field(default_factory=list)

    # Capabilities & OTA
    primary_state_label: str | None = None
    supports_identify: bool = False
    identify_endpoint: int = 1
    endpoint_count: int = 1
    cluster_count: int = 0
    update_entity_id: str | None = None
    ota_update_available: bool = False
    ota_target_version: str | None = None
    ota_in_progress: bool = False
    ota_progress_pct: float | None = None
    ota_keep_alive_active: bool = False
    ota_keep_alive_pings: int = 0

    # Health flags
    is_ghost_duplicate: bool = False
    duplicate_of_node_id: int | None = None
    health_status: Literal["ok", "warning", "critical", "offline"] = "ok"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MatterAuditIssue:
    """Actionable health finding on a Matter node or Thread network."""

    severity: AuditSeverity
    code: str
    title: str
    detail: str
    recommendation: str
    node_id: int | None = None
    node_name: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class MatterSnapshot:
    """Full DomoLink Matter v2.0 coordinator snapshot."""

    ws_url: str
    connected: bool = False
    server_version: str | None = None
    fabric_id: int | None = None
    compressed_fabric_id: int | None = None
    nodes: list[MatterNodeSummary] = field(default_factory=list)
    border_routers: list[MatterBorderRouterInfo] = field(default_factory=list)
    thread_network_name: str | None = None
    thread_channel: int | None = None
    thread_pan_id: str | None = None
    otbr_connected: bool = False
    otbr_url: str | None = None
    areas: list[str] = field(default_factory=list)
    labels: list[MatterLabelInfo] = field(default_factory=list)
    audit_score: int = 100
    audit_issues: list[MatterAuditIssue] = field(default_factory=list)
    last_update_utc: str = field(default_factory=utc_now_iso)

    @property
    def online_count(self) -> int:
        return sum(1 for n in self.nodes if n.available)

    @property
    def offline_count(self) -> int:
        return sum(1 for n in self.nodes if not n.available)

    @property
    def thread_count(self) -> int:
        return sum(1 for n in self.nodes if n.transport == "thread")

    @property
    def wifi_count(self) -> int:
        return sum(1 for n in self.nodes if n.transport == "wifi")

    @property
    def ghost_count(self) -> int:
        return sum(1 for n in self.nodes if n.is_ghost_duplicate)

    @property
    def router_count(self) -> int:
        return len(self.border_routers)

    def to_dashboard_dict(self) -> dict[str, Any]:
        return {
            "ws_url": self.ws_url,
            "connected": self.connected,
            "server_version": self.server_version,
            "fabric_id": self.fabric_id,
            "compressed_fabric_id": self.compressed_fabric_id,
            "thread_network": {
                "name": self.thread_network_name,
                "channel": self.thread_channel,
                "pan_id": self.thread_pan_id,
                "otbr_connected": self.otbr_connected,
                "otbr_url": self.otbr_url,
            },
            "border_routers": [br.to_dict() for br in self.border_routers],
            "areas": self.areas,
            "labels": [asdict(lb) for lb in self.labels],
            "audit_score": self.audit_score,
            "audit_issues": [i.to_dict() for i in self.audit_issues],
            "kpis": {
                "total": len(self.nodes),
                "online": self.online_count,
                "offline": self.offline_count,
                "thread": self.thread_count,
                "wifi": self.wifi_count,
                "routers": self.router_count,
                "ghosts": self.ghost_count,
                "issues": len(self.audit_issues),
            },
            "nodes": [n.to_dict() for n in self.nodes],
            "last_update_utc": self.last_update_utc,
        }
