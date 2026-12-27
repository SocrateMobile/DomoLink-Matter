"""Unit tests for DomoLink Matter parser and health audit engine."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from custom_components.domolink_matter.audit import run_matter_health_audit
from custom_components.domolink_matter.parser import parse_matter_node


def _ikea_raw(
    node_id: int,
    *,
    available: bool,
    rssi: int,
    lqi_out: int,
    reboots: int,
    boot_reason: int,
    fabrics_count: int,
    contact_closed: bool,
    bat_half_pct: int = 200,
) -> dict:
    return {
        "node_id": node_id,
        "available": available,
        "is_bridge": False,
        "matter_version": "1.4.0",
        "date_commissioned": "2026-07-04T13:50:10.584000",
        "last_interview": "2026-12-28T00:03:59.371000",
        "attributes": {
            "0/40/1": "IKEA of Sweden",
            "0/40/2": 4476,
            "0/40/3": "MYGGBETT door/window sensor",
            "0/40/8": "P2.0",
            "0/40/10": "1.1.4",
            "0/40/12": "E2492",
            "0/47/11": 1637,
            "0/47/12": bat_half_pct,
            "0/47/19": "AAA",
            "0/47/20": 1,
            "0/51/1": reboots,
            "0/51/2": 15139177,
            "0/51/4": boot_reason,
            "0/53/0": 17,
            "0/53/1": 2,
            "0/53/7": [{"0": 7123149016889418807, "2": 23552, "5": 3, "6": -25, "7": rssi}],
            "0/53/8": [{"0": 7123149016889418807, "5": 3, "6": lqi_out}],
            "0/62/2": 5,
            "0/62/3": fabrics_count,
            "0/62/1": [{"2": 4939, "4": node_id, "5": "Home", "254": 2}],
            "0/70/0": 1800,
            "0/70/1": 1000,
            "1/29/1": [3, 29, 69],
            "1/69/0": contact_closed,
        },
    }


def test_parse_and_audit_real_ikea_scenario() -> None:
    """Reproduces the exact 3-node IKEA MYGGBETT scenario (ghost #15, overloaded #26, healthy #27)."""
    n15 = parse_matter_node(
        _ikea_raw(15, available=False, rssi=-88, lqi_out=1, reboots=3, boot_reason=6, fabrics_count=2, contact_closed=True),
        ha_name="Fenêtre Salon",
        ha_area="Salon",
        ha_device_id="dev_salon",
        ha_serial="SER_SALON",
    )
    n27 = parse_matter_node(
        _ikea_raw(27, available=True, rssi=-78, lqi_out=2, reboots=1, boot_reason=6, fabrics_count=2, contact_closed=False),
        ha_name="Fenêtre Salon",
        ha_area="Salon",
        ha_device_id="dev_salon",
        ha_serial="SER_SALON",
    )
    n26 = parse_matter_node(
        _ikea_raw(26, available=False, rssi=-75, lqi_out=3, reboots=8, boot_reason=1, fabrics_count=3, contact_closed=True),
        ha_name="Fenêtre Salle à Manger",
        ha_area="Salle à Manger",
        ha_device_id="dev_sam",
        ha_serial="SER_SAM",
    )

    assert n27.battery_pct == 100
    assert n27.battery_voltage_v == 1.637
    assert n27.primary_state_label == "Ouvert"
    assert n27.transport == "thread"
    assert n27.supports_identify is True
    assert n27.is_icd is True

    score, issues = run_matter_health_audit([n15, n26, n27])
    codes = {i.code for i in issues}

    assert n15.is_ghost_duplicate is True
    assert n15.duplicate_of_node_id == 27
    assert "ghost_duplicate" in codes
    assert "offline_icd" in codes
    assert "fabric_overload" in codes
    assert "battery_power_reboots" in codes
    assert n27.health_status == "ok"
    assert score < 100


def test_weak_signal_and_low_battery_audit() -> None:
    weak = parse_matter_node(
        _ikea_raw(30, available=True, rssi=-90, lqi_out=1, reboots=1, boot_reason=3, fabrics_count=1, contact_closed=True, bat_half_pct=16),
        ha_name="Porte Garage",
        ha_area="Garage",
    )
    score, issues = run_matter_health_audit([weak])
    codes = {i.code for i in issues}
    assert "weak_thread_signal" in codes
    assert "low_battery" in codes
    assert weak.battery_pct == 8
    assert weak.health_status == "critical"
    assert score < 90
