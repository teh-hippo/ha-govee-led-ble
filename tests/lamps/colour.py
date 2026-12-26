"""Steady colour for made-up lamps."""

from custom_components.ha_govee_led_ble.models.static_colour import StaticColour, on_pages, or_as_tint, whole
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands, whole_colour

SECTIONED = StaticColour(standard_commands.static_colour, on_pages, or_as_tint)
WHOLE = StaticColour(whole_colour.static_colour, whole, or_as_tint)
