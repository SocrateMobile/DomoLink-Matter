"""Unit tests for DomoLink Matter v2.0 (parser, audit, catalog, border routers, regex)."""
from __future__ import annotations

import asyncio

from custom_components.domolink_matter.audit import run_matter_health_audit
from custom_components.domolink_matter.border_routers import async_discover_border_routers
from custom_components.domolink_matter.catalog import MatterProductCatalog, build_category_svg_data_uri
from custom_components.domolink_matter.coordinator import _NODE_ID_HEX_RE
from custom_components.domolink_matter.models import MatterEntityInfo, MatterLabelInfo
from custom_components.domolink_matter.parser import decode_clusters_for_inspector, parse_matter_node


def _make_ikea_node(
    node_id: int,
    *,
    available: bool,
    rssi_avg: int,
    lqi_out: int,
    fabrics: int,
    reboots: int,
    boot_reason: int,
    bat_half_pct: int = 200,
    serial: str = "SER1",
) -> dict:
    return {
        "node_id": node_id,
        "available": available,
        "is_bridge": False,
        "matter_version": "1.4.0",
        "attributes": {
            "0/40/1": "IKEA of Sweden",
            "0/40/2": 4476,
            "0/40/3": "MYGGBETT door/window sensor",
            "0/40/4": 32775,
            "0/40/10": "1.1.4",
            "0/40/15": serial,
            "0/47/11": 1620,
            "0/47/12": bat_half_pct,
            "0/47/19": "AAA",
            "0/47/20": 1,
            "0/51/1": reboots,
            "0/51/2": 500000,
            "0/51/4": boot_reason,
            "0/53/0": 17,
            "0/53/1": 2,
            "0/53/7": [{"0": 7123149016889418807, "1": 100, "2": 23552, "5": 3, "6": -25, "7": rssi_avg}],
            "0/53/8": [{"0": 7123149016889418807, "1": 23552, "5": 3, "6": lqi_out}],
            "0/53/22": 100000,
            "0/53/39": 50000,
            "0/62/2": 5,
            "0/62/3": fabrics,
            "0/62/1": [{"2": 4939, "4": node_id, "5": "Maison", "254": 2}],
            "0/70/0": 1800,
            "0/70/1": 1000,
            "1/29/0": [{"0": 21, "1": 1}],
            "1/29/1": [3, 69],
            "1/69/0": True,
        },
    }


def _make_shelly_node() -> dict:
    return {
        "node_id": 4,
        "available": True,
        "is_bridge": False,
        "matter_version": "1.2.0",
        "attributes": {
            "0/40/1": "Shelly",
            "0/40/2": 5264,
            "0/40/3": "Shelly 1 Mini Gen3",
            "0/40/4": 1001,
            "0/40/10": "1.2.0-s2",
            "0/51/1": 65,
            "0/51/2": 340045,
            "0/51/4": 5,
            "0/54/0": 1,
            "0/54/4": -63,
            "0/62/2": 5,
            "0/62/3": 3,
            "0/62/1": [{"2": 4939, "4": 4, "5": "Maison", "254": 2}],
            "1/29/0": [{"0": 266, "1": 1}],
            "1/29/1": [3, 6],
            "1/6/0": False,
        },
    }


def test_ha_device_id_regex_matches_root_and_endpoint_devices() -> None:
    m1 = _NODE_ID_HEX_RE.search("deviceid_1234ABCD5678EF01-0000000000000004-MatterNodeDevice")
    m2 = _NODE_ID_HEX_RE.search("deviceid_1234ABCD5678EF01-000000000000001A-1")
    m3 = _NODE_ID_HEX_RE.search("deviceid_1234ABCD5678EF01-000000000000001B")
    assert m1 and int(m1.group(1), 16) == 4
    assert m2 and int(m2.group(1), 16) == 26
    assert m3 and int(m3.group(1), 16) == 27


def test_parse_and_audit_v2_scenario() -> None:
    n27 = parse_matter_node(
        _make_ikea_node(27, available=True, rssi_avg=-78, lqi_out=2, fabrics=2, reboots=1, boot_reason=6, serial="AAA"),
        ha_name="Fenêtre Salon",
        ha_area="Salon",
        ha_labels=[MatterLabelInfo(label_id="sec", name="Sécurité", color="red")],
        ha_device_id="dev_salon",
        ha_entities=[
            MatterEntityInfo(
                entity_id="binary_sensor.fenetre_salon_door",
                domain="binary_sensor",
                name="Fenêtre Salon",
                state="off",
                friendly_value="Fermé",
                device_class="window",
            )
        ],
    )
    n15 = parse_matter_node(
        _make_ikea_node(15, available=False, rssi_avg=-88, lqi_out=1, fabrics=2, reboots=3, boot_reason=6, serial="AAA"),
        ha_name="Fenêtre Salon",
        ha_area="Salon",
        ha_device_id="dev_salon",
    )
    n26 = parse_matter_node(
        _make_ikea_node(26, available=False, rssi_avg=-75, lqi_out=3, fabrics=3, reboots=8, boot_reason=1, bat_half_pct=30, serial="BBB"),
        ha_name="Fenêtre Salle à Manger",
        ha_area="Salle à Manger",
        ha_device_id="dev_sam",
    )
    n4 = parse_matter_node(
        _make_shelly_node(),
        ha_name="BBQ - Matter",
        ha_area="Jardin",
        ha_device_id="dev_bbq",
        ha_entities=[
            MatterEntityInfo(
                entity_id="switch.bbq_matter",
                domain="switch",
                name="BBQ - Matter",
                state="off",
                friendly_value="Éteint",
                controllable=True,
                is_on=False,
            )
        ],
    )

    assert n27.device_category == "contact"
    assert n27.labels[0].name == "Sécurité"
    assert n4.device_category == "plug"
    assert n4.supports_on_off is True
    assert n4.primary_control_entity_id == "switch.bbq_matter"
    assert n4.is_on is False

    score, issues = run_matter_health_audit([n27, n15, n26, n4])
    codes = {i.code for i in issues}
    assert "ghost_duplicate" in codes
    assert "offline_icd" in codes
    assert "fabric_overload" in codes
    assert "battery_power_reboots" in codes
    assert "low_battery" in codes
    assert "mains_watchdog_reboots" in codes
    assert n15.is_ghost_duplicate is True
    assert n15.duplicate_of_node_id == 27
    assert 0 <= score < 70


def test_catalog_custom_image_and_svg() -> None:
    svg = build_category_svg_data_uri("plug")
    assert svg.startswith("data:image/svg+xml;utf8,")

    cat = MatterProductCatalog(hass=None, session=None)
    asyncio.run(cat.async_set_custom_image("5264:1001", "https://example.com/shelly.png"))
    img, src = cat.resolve_visual(4, 5264, 1001, "plug")
    assert img == "https://example.com/shelly.png"
    assert src == "custom"

    img2, src2 = cat.resolve_visual(27, 4476, 32775, "contact")
    assert src2 == "svg"
    assert img2.startswith("data:image/svg+xml")


def test_border_routers_inferred_and_inspector() -> None:
    n27 = parse_matter_node(
        _make_ikea_node(27, available=True, rssi_avg=-78, lqi_out=2, fabrics=2, reboots=1, boot_reason=6, serial="AAA")
    )
    brs, meta = asyncio.run(async_discover_border_routers(None, None, [n27]))
    assert len(brs) == 1
    assert brs[0].rloc16 == 23552
    assert brs[0].child_count == 1
    assert meta["channel"] == 17

    endpoints = decode_clusters_for_inspector(_make_shelly_node())
    assert len(endpoints) == 2
    assert endpoints[1]["endpoint_id"] == 1
    assert any(c["cluster_id"] == 6 for c in endpoints[1]["clusters"])
