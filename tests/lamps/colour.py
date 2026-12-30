"""Steady colour for made-up lamps."""

from custom_components.ha_govee_led_ble.models.static_colour import (
    StaticColour,
    colour_from_mode_reply,
    colour_from_section_pages,
    white_or_its_reported_rgb,
)
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands, whole_colour

SECTIONED = StaticColour(
    standard_commands.static_colour, colour_from_section_pages, white_or_its_reported_rgb, swatches=None
)
WHOLE = StaticColour(whole_colour.static_colour, colour_from_mode_reply, white_or_its_reported_rgb, swatches=None)
