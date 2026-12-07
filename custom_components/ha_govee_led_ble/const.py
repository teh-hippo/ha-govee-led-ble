"""Integration-wide constants."""

DOMAIN = "ha_govee_led_ble"
CONFIG_ENTRY_VERSION = 8  # entries older than this are migrated
ISSUES_URL = "https://github.com/teh-hippo/ha-govee-led-ble/issues"

CONF_MODEL = "model"
CONF_EFFECT_CATEGORIES = "effect_categories"
CONF_EFFECT_FAMILIES = "effect_families"  # legacy; read only when effect_categories is absent
CONF_PREFIX_EFFECT_NAMES = "prefix_effect_names"
CONF_ALWAYS_INCLUDE_CUSTOM_EFFECTS = "always_include_custom_effects"
CONF_REGISTER_EFFECT_STUDIO = "register_effect_studio"
CONF_SHOW_EXPERIMENTAL_FEEDBACK = "show_experimental_feedback"
CONF_CONNECTION_MODE = "connection_mode"
CONNECTION_MODE_RELEASE = "release"
CONNECTION_MODE_HOLD = "hold"

EFFECT_OFF = "off"
EFFECT_CATEGORIES = ("video", "scenes", "effects", "multi_layered", "reactive", "advanced")
FAMILY_CATEGORIES = {"scenes": "scenes", "music": "reactive", "video": "video"}


def address_id(address: str) -> str:
    """A lamp's Bluetooth address as its entities' unique IDs begin."""
    return address.replace(":", "").lower()
