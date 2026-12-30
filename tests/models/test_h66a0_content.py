"""Content settings on both H66A0 protocol IDs, without a lamp."""

import asyncio
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import EffectKind
from custom_components.ha_govee_led_ble.runtime.commands import UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from tests.fake_lamp import ADDRESS, Speaks, frame, heard
from tests.identified import answered_within, resolve_for
from tests.lamps.connection import PACING

PRODUCT = MODELS["H66A0"]


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
@pytest.mark.parametrize(("installed", "keys"), [(None, 27), (12, 9), (30, 9)])
def test_piano_uses_installed_lights_not_sections(protocol, installed, keys) -> None:
    model = resolve_for(PRODUCT, protocol=protocol, lights=installed)
    assert model.geometry.sections == 14
    assert model.music is not None
    piano = next(mode for mode in model.music.modes if mode.slug == "piano_keys")
    assert piano.preset is not None
    assert piano.preset.settings["key_count"] == keys


def test_normal_editor_choices_and_starts() -> None:
    model = resolve_for(PRODUCT)
    assert model.palette is not None and model.paint is not None
    assert {family.code for family in model.palette.families} == {0, 1, 2, 3, 8, 9, 10, 37, 38, 39, 40}
    assert {family.code for family in model.palette.families if family.supports_multi} == {0, 1, 2, 3, 8, 9}
    assert {style.code for style in model.paint.styles} == {2, 9, 10, 15, 19, 20}
    route = model.effects[EffectKind.LAYERED]
    assert route.fixed_code == 402 and route.upload_reply == "prefix_status"


@pytest.mark.parametrize(
    "lamp",
    [Speaks(resolve_for(PRODUCT), "H66A0_EEFF", b"1.00.01", b"3.05.01", "segments", 4, lights=14)],
    indirect=True,
)
async def test_late_upload_ack_cannot_start_another_grouped_template(hass, lamp, monkeypatch) -> None:
    device = heard(
        Device(
            hass,
            ADDRESS,
            answered_within(
                replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=replace(PACING, reply=0.1, read=0.03))),
                0.5,
            ),
        )
    )
    device.link.hold = True
    model = resolve_for(PRODUCT)
    first, second = (compile_content(model, layered_template(model, preset)).intent for preset in (17, 19))
    lamp.uploads = "unanswered"
    accepted = frame(0xA3, 2, 1, 0)
    selector = b"\x33\x05\x04"
    try:
        with pytest.raises(UnansweredError):
            await device.submit(first)
        client = lamp.clients[-1]
        client.notify(accepted)  # the first upload's acceptance, late
        final = asyncio.Event()
        handle = lamp.handle

        def answer(client, data):
            handle(client, data)
            if data[:2] == b"\xa3\xff":
                final.set()

        monkeypatch.setattr(lamp, "handle", answer)
        task = asyncio.create_task(device.submit(second))
        try:
            await asyncio.wait_for(final.wait(), 2)
            client.notify(accepted)  # and again, while the second waits
            await asyncio.sleep(0)
            assert not any(packet.startswith(selector) for packet in lamp.written)
            lamp.clients[-1].notify(accepted)
            assert await task
            assert [packet[3:5] for packet in lamp.written if packet.startswith(selector)] == [b"\xf8\x01"]
            assert lamp.clients[-1] is not client
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
    finally:
        await device.link.release()
