"""Constants for DomoLink Matter."""
from __future__ import annotations

DOMAIN = "domolink_matter"
NAME = "DomoLink Matter"
VERSION = "1.0.0"

PANEL_URL_PATH = "domolink-matter"
PANEL_NAME = "domolink-matter-panel"
PANEL_TITLE = "DomoLink Matter"
PANEL_ICON = "mdi:hubspot"
PANEL_FILE_NAME = "domolink-matter-panel.js"
FRONTEND_URL_PATH = "/domolink_matter_panel"
PANEL_MODULE_URL = f"{FRONTEND_URL_PATH}/{PANEL_FILE_NAME}?v={VERSION}"

CONF_WS_URL = "ws_url"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_SHOW_SIDEBAR_PANEL = "show_sidebar_panel"

DEFAULT_WS_URL = "ws://core-matter-server:5580/ws"
DEFAULT_SCAN_INTERVAL = 60
DEFAULT_SHOW_SIDEBAR_PANEL = True

PLATFORMS: list[str] = ["sensor", "binary_sensor", "button"]

# WebSocket Commands
WS_GET_DASHBOARD = f"{DOMAIN}/get_dashboard"
WS_REFRESH = f"{DOMAIN}/refresh"
WS_IDENTIFY_NODE = f"{DOMAIN}/identify_node"
WS_INTERVIEW_NODE = f"{DOMAIN}/interview_node"
WS_PING_NODE = f"{DOMAIN}/ping_node"
WS_REMOVE_NODE = f"{DOMAIN}/remove_node"
WS_GET_DIAGNOSTIC = f"{DOMAIN}/get_diagnostic"

# Known Matter Vendor IDs (for Fabric / Controller identification)
MATTER_VENDORS: dict[int, str] = {
    4939: "Home Assistant",
    4937: "Apple Home",
    6006: "Google Home",
    24582: "Google Home",
    4631: "Amazon Alexa",
    4298: "Samsung SmartThings",
    4476: "IKEA",
    4447: "Aqara",
    4107: "Philips Hue",
    4874: "Eve",
    4404: "Nanoleaf",
    4996: "SwitchBot",
    5140: "Sonoff",
    5214: "Shelly",
    4417: "Tuya",
    4923: "Tapo / TP-Link",
}

BOOT_REASONS: dict[int, str] = {
    0: "Inconnu",
    1: "Alimentation / Pile (PowerOn)",
    2: "Baisse de tension (BrownOut)",
    3: "Redémarrage logiciel",
    4: "Watchdog logiciel",
    5: "Watchdog matériel",
    6: "Mise à jour firmware",
}

THREAD_ROLES: dict[int, str] = {
    0: "Non spécifié",
    1: "Non configuré",
    2: "Enfant sur pile (SED)",
    3: "Enfant (End Device)",
    4: "Routeur éligible (REED)",
    5: "Routeur",
    6: "Leader",
}
