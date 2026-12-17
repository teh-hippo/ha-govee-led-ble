from custom_components.ha_govee_led_ble.protocol import load_generated_class
from custom_components.ha_govee_led_ble.protocol.frame import parse
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands, standard_queries


def test_low_blue_light_query_uses_scale_mode() -> None:
    assert standard_queries.low_blue_light().hex() == "aaba010000000000000000000000000000000011"


def test_low_blue_light_write_sets_requested_level() -> None:
    assert standard_commands.set_low_blue_light(True, 20).hex() == "33ba01016464140000000000000000000000009d"


def test_low_blue_light_status_parses_method_and_channels() -> None:
    status = load_generated_class("standard_status", "StandardStatus")
    assert status.Domain.low_blue_light == 0xBA

    reply = parse(status.LowBlueLightBody, bytes((1, 1, 100, 100, 20)) + bytes(12))

    assert (reply.method, reply.enabled, reply.red, reply.green, reply.blue) == (1, 1, 100, 100, 20)
