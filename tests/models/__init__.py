from custom_components.ha_govee_led_ble.models.capabilities import Capability
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.status import Read
from tests.fake_lamp import mode_colours


def supports_static_restore(model: Resolved) -> bool:
    colour_read = Read.SEGMENTS in model.reads or bool(mode_colours(model))
    return colour_read and bool(model.capabilities & {Capability.RGB, Capability.SEGMENT_RGB, Capability.COLOUR_TEMP})
