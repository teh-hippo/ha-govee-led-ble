"""Count-first uploads must be accepted before the lamp starts the scene."""

import asyncio
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.layered_presets import DEFAULT_BLANK_LAYER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import PaletteDiy
from tests.fake_lamp import ADDRESS, heard, lamp_for
from tests.identified import resolve_for


def _h6199(protocol, firmware, hardware):
    return replace(
        lamp_for("H6199"),
        model=resolve_for(
            MODELS["H6199"], protocol=f"{protocol}/1", firmware=firmware.decode(), hardware=hardware.decode()
        ),
        pages="colour_segments" if protocol == 1 else "segments",
        advertised={0x8803: bytes([0xEC, 0, protocol, 1])},
        kelvin_static=protocol == 1,
        firmware=firmware,
        hardware=hardware,
    )


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware"),
    [
        ("H6199", "1/1", "1.06.00", "1.00.00"),
        ("H6199", "2/1", "1.07.01", "3.02.01"),
        ("H6199", "3/1", "1.07.01", "3.04.00"),
        ("H6072", "2/1", "1.00.99", "1.00.01"),
        ("H6072", "2/1", "1.06.10", "1.00.00"),
        ("H6053", "2/1", "1.00.99", "1.00.00"),
        ("H6053", "2/1", "1.06.10", "0.00.00"),
    ],
)
def test_workshop_unavailable(sku, protocol, firmware, hardware):
    model = resolve_for(MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    content = {"kind": "layered", "layers": [preset_layer_content(DEFAULT_BLANK_LAYER)]}
    with pytest.raises(EffectError):
        compile_content(model, content, draft=True)


@pytest.mark.parametrize(
    ("lamp", "selector", "fallback"),
    [
        ("H617A", 402, False),
        ("H617C", 402, False),
        ("H617E", 402, False),
        ("H617F", 402, False),
        ("H618A", 402, False),
        ("H612A", 402, False),
        ("H61E5", 402, False),
        ("H605C", 402, False),
        ("H6097", 402, False),
        ("H6099", 402, False),
        ("H6102", 402, False),
        ("H6127", 402, False),
        ("H619A", 402, False),
        ("H70C2", 402, False),
        ("H6117", 402, False),
        ("H1A42", 402, False),
        ("H1A43", 402, False),
        ("H1AB2", 402, False),
        ("H66A0", 402, False),
        ("H61F5", 402, False),
        ("H7020", 402, False),
        ("H7029", 402, False),
        ("H705A", 402, False),
        ("H8604", 402, False),
        ("H6072", 402, False),
        ("H6076", 402, False),
        ("H607C", 402, False),
        ("H6042", 402, False),
        ("H6046", 402, False),
        ("H6053", 402, False),
        pytest.param(_h6199(1, b"1.06.01", b"1.00.00"), 402, False, id="counted-uploads"),
        pytest.param(_h6199(2, b"1.07.02", b"3.02.01"), 402, False, id="standard"),
        pytest.param(_h6199(2, b"1.07.02", b"3.05.00"), 402, False, id="standard-later-board"),
        pytest.param(_h6199(3, b"1.07.02", b"3.04.00"), 402, False, id="protocol-3"),
        pytest.param(_h6199(4, b"1.06.00", b"3.04.00"), 402, False, id="protocol-4"),
    ],
    indirect=["lamp"],
)
@pytest.mark.parametrize("response", ["accepted", "refused", "unanswered"])
async def test_workshop_activation_requires_controller_ack(hass, lamp, selector, fallback, response):
    lamp.white_balance_position = bytes([50])
    base = lamp.speaks.model.product
    connection = replace(base.connection, pacing=replace(base.pacing, reply=0.1))
    device = heard(Device(hass, ADDRESS, replace(base, connection=connection)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        content = {"kind": "layered", "layers": [preset_layer_content(DEFAULT_BLANK_LAYER)]}
        effect = compile_content(device.identity.current, content, draft=True)
        assert effect.mode == ("scene", selector)
        lamp.layered_reply_prefix = int((response == "refused") == fallback)
        lamp.uploads = (
            "unanswered" if response == "unanswered" else "refused" if not lamp.layered_reply_prefix else "accepted"
        )
        lamp.written.clear()
        if response == "accepted":
            await device.submit(effect.intent)
        else:
            with pytest.raises(RejectedError if response == "refused" else UnansweredError):
                await device.submit(effect.intent)
        assert any(packet.startswith(b"\xa3\xff") for packet in lamp.written)
        starts = [packet[:5] for packet in lamp.written if packet.startswith(b"\x33\x05\x04")]
        assert starts == ([b"\x33\x05\x04" + selector.to_bytes(2, "little")] if response == "accepted" else [])
    finally:
        await device.release()


@pytest.mark.parametrize(
    ("lamp", "pauses"),
    [
        pytest.param(_h6199(2, b"1.07.02", b"1.00.05"), (None, 0.12), id="hardware-1x"),
        pytest.param(_h6199(2, b"1.07.02", b"2.01.05"), (None, None), id="hardware-2.01"),
        pytest.param(_h6199(2, b"1.07.02", b"3.02.01"), (None, None), id="hardware-3x"),
    ],
    indirect=["lamp"],
)
async def test_h6199_waits_before_layer_writes_on_hardware_1x_and_never_before_palettes(
    hass, lamp, monkeypatch, pauses
):
    lamp.white_balance_position = bytes([50])
    base = lamp.speaks.model.product
    device = Device(
        hass, ADDRESS, replace(base, connection=replace(base.connection, pacing=replace(base.pacing, reply=0.1)))
    )
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    handle, sleep, events = lamp.handle, asyncio.sleep, []

    def write(client, data: bytes) -> None:
        if data[0] != QUERY_PREFIX:
            events.append("write")
        handle(client, data)

    async def record(delay: float) -> None:
        if delay:
            events.append(delay)
        await sleep(0)

    monkeypatch.setattr(lamp, "handle", write)
    monkeypatch.setattr(asyncio, "sleep", record)
    layered = compile_content(
        device.identity.current, {"kind": "layered", "layers": [preset_layer_content(DEFAULT_BLANK_LAYER)]}
    )
    try:
        palette = PaletteDiy(((0, 0),), 50, ((255, 0, 0),) * 8, combined=True, code=1)
        for intent, pause in zip((palette, layered.intent), pauses, strict=True):
            events.clear()
            await device.submit(intent)
            writes = [index for index, event in enumerate(events) if event == "write"]
            assert len(writes) > 1
            if pause:
                assert all(index and events[index - 1] == pause for index in writes)
            else:
                assert not [event for event in events if event != "write"]
    finally:
        await device.release()
