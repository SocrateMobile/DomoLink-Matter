"""Constants for DomoLink Matter v2.0."""
from __future__ import annotations

DOMAIN = "domolink_matter"
NAME = "DomoLink Matter"
VERSION = "2.1.1"

PANEL_URL_PATH = "domolink-matter"
PANEL_NAME = "domolink-matter-panel"
PANEL_TITLE = "DomoLink Matter"
PANEL_ICON = "mdi:hubspot"
PANEL_FILE_NAME = "domolink-matter-panel.js"
FRONTEND_URL_PATH = "/domolink_matter_panel"
PANEL_MODULE_URL = f"{FRONTEND_URL_PATH}/{PANEL_FILE_NAME}?v={VERSION}"

CONF_WS_URL = "ws_url"
CONF_OTBR_URL = "otbr_url"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_SHOW_SIDEBAR_PANEL = "show_sidebar_panel"
CONF_NOTIFY_SERVICE = "notify_service"
CONF_NOTIFY_OFFLINE = "notify_offline"
CONF_NOTIFY_BATTERY = "notify_battery"
CONF_NOTIFY_REBOOTS = "notify_reboots"

DEFAULT_WS_URL = "ws://core-matter-server:5580/ws"
DEFAULT_OTBR_URL = ""
DEFAULT_SCAN_INTERVAL = 60
DEFAULT_SHOW_SIDEBAR_PANEL = True

PLATFORMS: list[str] = ["sensor", "binary_sensor", "button"]

# WebSocket Commands
WS_GET_DASHBOARD = f"{DOMAIN}/get_dashboard"
WS_GET_NODE_DETAILS = f"{DOMAIN}/get_node_details"
WS_REFRESH = f"{DOMAIN}/refresh"
WS_IDENTIFY_NODE = f"{DOMAIN}/identify_node"
WS_INTERVIEW_NODE = f"{DOMAIN}/interview_node"
WS_PING_NODE = f"{DOMAIN}/ping_node"
WS_REMOVE_NODE = f"{DOMAIN}/remove_node"
WS_GET_DIAGNOSTIC = f"{DOMAIN}/get_diagnostic"
WS_CALL_ENTITY_ACTION = f"{DOMAIN}/call_entity_action"
WS_SET_NODE_ON_OFF = f"{DOMAIN}/set_node_on_off"
WS_OPEN_COMMISSIONING = f"{DOMAIN}/open_commissioning_window"
WS_REMOVE_FABRIC = f"{DOMAIN}/remove_fabric"
WS_CHECK_OTA = f"{DOMAIN}/check_ota"
WS_UPDATE_OTA = f"{DOMAIN}/update_ota"
WS_START_OTA_KEEP_ALIVE = f"{DOMAIN}/start_ota_keep_alive"
WS_STOP_OTA_KEEP_ALIVE = f"{DOMAIN}/stop_ota_keep_alive"
WS_SET_PRODUCT_IMAGE = f"{DOMAIN}/set_product_image"

# Known Matter Vendor IDs (for Fabric / Controller & Manufacturer identification)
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
    5264: "Shelly",
    4417: "Tuya",
    4923: "Tapo / TP-Link",
    4965: "WiZ / Signify",
    4889: "Meross",
    5132: "Govee",
    4908: "Nuki",
    4449: "Yale / ASSA ABLOY",
    5182: "Tedee",
    4972: "Netatmo / Legrand",
    5016: "Tado",
    4614: "Bosch",
    4990: "Somfy",
    4742: "ThirdReality",
    4891: "Inovelli",
    4448: "Espressif",
    4627: "Silicon Labs",
    4622: "Nordic Semiconductor",
    5230: "Roborock",
    5310: "Dreame",
    4129: "LG Electronics",
    4456: "Schneider Electric",
    4967: "Zemismart",
    5147: "Moes",
    4660: "Ecobee",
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

# Matter 1.0 → 1.4 Device Types (Descriptor cluster 0x001D / attr 0)
# Maps device_type_id -> (category, label_fr, mdi_icon)
MATTER_DEVICE_TYPES: dict[int, tuple[str, str, str]] = {
    10: ("lock", "Serrure connectée", "mdi:lock"),
    11: ("lock", "Contrôleur de serrure", "mdi:lock-smart"),
    14: ("bridge", "Pont Matter", "mdi:bridge"),
    19: ("bridge", "Appareil ponté", "mdi:lan-connect"),
    21: ("contact", "Capteur d'ouverture", "mdi:door-open"),
    34: ("media", "Enceinte", "mdi:speaker"),
    35: ("media", "Lecteur vidéo / TV", "mdi:television"),
    40: ("media", "TV / Vidéo", "mdi:television"),
    43: ("fan", "Ventilateur", "mdi:fan"),
    44: ("air_purifier", "Purificateur d'air", "mdi:air-purifier"),
    45: ("air_quality", "Capteur qualité d'air", "mdi:air-filter"),
    66: ("water_sensor", "Détecteur de gel", "mdi:snowflake-alert"),
    67: ("water_sensor", "Détecteur de fuite d'eau", "mdi:water-alert"),
    68: ("water_sensor", "Capteur de pluie", "mdi:weather-rainy"),
    112: ("appliance", "Réfrigérateur", "mdi:fridge"),
    113: ("appliance", "Cave / Armoire réfrigérée", "mdi:fridge-outline"),
    114: ("climate", "Climatiseur", "mdi:air-conditioner"),
    115: ("appliance", "Lave-linge", "mdi:washing-machine"),
    116: ("vacuum", "Aspirateur robot", "mdi:robot-vacuum"),
    117: ("appliance", "Lave-vaisselle", "mdi:dishwasher"),
    118: ("smoke", "Détecteur fumée / CO", "mdi:smoke-detector"),
    119: ("appliance", "Table de cuisson", "mdi:stove"),
    120: ("appliance", "Plaque de cuisson", "mdi:stove"),
    121: ("appliance", "Four", "mdi:oven"),
    122: ("appliance", "Hotte aspirante", "mdi:fan"),
    123: ("appliance", "Micro-ondes", "mdi:microwave"),
    124: ("appliance", "Sèche-linge", "mdi:tumble-dryer"),
    256: ("light", "Éclairage ON/OFF", "mdi:lightbulb"),
    257: ("light", "Éclairage dimmable", "mdi:lightbulb-on"),
    259: ("switch", "Interrupteur", "mdi:light-switch"),
    260: ("switch", "Variateur mural", "mdi:dimmer-switch"),
    261: ("switch", "Variateur couleur", "mdi:palette"),
    262: ("sensor", "Capteur de luminosité", "mdi:brightness-6"),
    263: ("motion", "Capteur de présence", "mdi:motion-sensor"),
    266: ("plug", "Prise / Relais ON/OFF", "mdi:power-socket-fr"),
    267: ("plug", "Prise dimmable", "mdi:power-socket-fr"),
    268: ("light", "Éclairage blanc variable", "mdi:lightbulb-variant"),
    269: ("light", "Éclairage couleur RGB", "mdi:lightbulb-multiple"),
    271: ("button", "Bouton / Télécommande", "mdi:gesture-tap-button"),
    514: ("cover", "Volet / Store", "mdi:window-shutter"),
    769: ("climate", "Thermostat", "mdi:thermostat"),
    770: ("temperature", "Capteur de température", "mdi:thermometer"),
    773: ("sensor", "Capteur de pression", "mdi:gauge"),
    774: ("sensor", "Capteur de débit", "mdi:water-pump"),
    775: ("humidity", "Capteur d'humidité", "mdi:water-percent"),
    1293: ("evse", "Borne de recharge VE", "mdi:ev-station"),
    1296: ("energy", "Capteur d'énergie", "mdi:flash"),
}

# Matter Cluster IDs -> Human-readable French labels (for Cluster Inspector)
MATTER_CLUSTERS: dict[int, str] = {
    3: "Identify (Clignotement LED)",
    4: "Groups",
    5: "Scenes",
    6: "On/Off (Interrupteur)",
    8: "Level Control (Variation)",
    29: "Descriptor (Endpoints & Types)",
    30: "Binding",
    31: "Access Control (ACL)",
    40: "Basic Information",
    41: "OTA Software Update Provider",
    42: "OTA Software Update Requestor",
    43: "Localization Configuration",
    45: "Unit Localization",
    47: "Power Source (Batterie / Alim)",
    48: "General Commissioning",
    49: "Network Commissioning",
    50: "Diagnostic Logs",
    51: "General Diagnostics (Uptime / Reboots)",
    52: "Software Diagnostics",
    53: "Thread Network Diagnostics",
    54: "Wi-Fi Network Diagnostics",
    55: "Ethernet Network Diagnostics",
    59: "Switch (Bouton)",
    60: "Administrator Commissioning (Multi-Admin)",
    62: "Operational Credentials (Fabrics)",
    63: "Group Key Management",
    69: "Boolean State (Contact / Fuite)",
    70: "ICD Management (Veille pile)",
    81: "RVC Run Mode (Aspirateur)",
    84: "RVC Operational State",
    91: "Air Quality",
    92: "Smoke / CO Alarm",
    128: "Boolean State Configuration",
    144: "Electrical Power Measurement",
    145: "Electrical Energy Measurement",
    152: "Device Energy Management",
    153: "Energy EVSE (Borne VE)",
    257: "Door Lock (Serrure)",
    258: "Window Covering (Volet / Store)",
    513: "Thermostat",
    514: "Fan Control",
    516: "Thermostat UI Config",
    768: "Color Control (Couleur / Temp.)",
    1024: "Illuminance Measurement (Lux)",
    1026: "Temperature Measurement (°C)",
    1027: "Pressure Measurement (hPa)",
    1028: "Flow Measurement",
    1029: "Relative Humidity (%)",
    1030: "Occupancy Sensing (Présence)",
    1036: "Carbon Monoxide (CO)",
    1037: "Carbon Dioxide (CO2)",
    1066: "PM2.5 Concentration",
    1069: "PM10 Concentration",
    1070: "TVOC Concentration",
}
