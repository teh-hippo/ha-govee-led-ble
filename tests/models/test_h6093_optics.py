"""Authored projection body vectors, excluding the saved-content marker."""

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h6093.projection import defaults, encode
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.intents import frames
from custom_components.ha_govee_led_ble.runtime.status import Ack, decode
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import frame
from tests.identified import resolve_for

MODEL = resolve_for(MODELS["H6093"])


def test_projection_uses_supplied_slot_and_distinct_upload_verdict() -> None:
    content = defaults()[-1]
    with pytest.raises(EffectError, match="destination"):
        compile_content(MODEL, content)
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    assert sent[0][4:9] == bytes.fromhex("58 01 1e 00 32")
    assert sent[-1] == frame(0x33, 5, 10, 37)
    for status in (0, 1):
        verdict = decode(MODEL, frame(0xA3, 0x58, 1 - status, status))
        assert isinstance(verdict, Ack) and verdict.template_ok is (status == 0)


@pytest.mark.parametrize("lamp", ["H6093"], indirect=True)
async def test_rejected_projection_never_activates(lamp, setup_entry, monkeypatch) -> None:
    entry = await setup_entry(MODEL.sku)
    handle = lamp.handle
    lamp.uploads = "unanswered"

    def reject(client, packet):
        handle(client, packet)
        if packet.startswith(b"\xa3\xff"):
            client.notify(frame(0xA3, 0x58, 0, 1))

    monkeypatch.setattr(lamp, "handle", reject)
    lamp.written.clear()
    with pytest.raises(RejectedError):
        await entry.runtime_data.submit(compile_content(entry.runtime_data.resolved, defaults()[0], diy_code=37).intent)
    assert not any(packet.startswith(b"\x33\x05\x0a") for packet in lamp.written)


def test_projection_defaults() -> None:
    bodies = [encode(document) for document in defaults()]
    assert len(set(bodies)) == 14
    assert bodies[0] == bytes.fromhex(
        "01 2500 0a0001 0164010a07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff 000101010101 0000"
    )
    assert bodies[11] == bytes.fromhex("01 1b00 0a0002 0164010a01 0000ff 0164020a01 0000ff 0164010a0001 0000")
    assert bodies[12] == bytes.fromhex("01 1b00 0a0002 0164020a01 0000ff 0164010a01 0000ff 0164000a010a 0000")
    assert bodies[13] == bytes.fromhex("01 1e00 320002 0132013202 00ff00 0000ff 0132013201 ffffff 013201320132 0000")


@pytest.mark.parametrize(
    ("index", "speed", "expected"),
    [
        (4, 100, "01 1800 640102 0164026401 010203 0001010100 000101010101 0000"),
        (8, 1, "01 1e00 010102 0064010a02 00c7cb fef1ff 0164030101 010203 000101010101 0000"),
        (9, 0, "01 1300 000101 0164040001 010203 016401000001 0000"),
        (10, 40, "01 1300 280101 0164046301 010203 0164000a0128 0000"),
    ],
)
def test_simple_projection(index: int, speed: int, expected: str) -> None:
    document = defaults()[index]
    document.update(speed=speed, direction="down", colours=[[1, 2, 3]])
    assert encode(document) == bytes.fromhex(expected)


def test_advanced_projection_retains_inactive_settings() -> None:
    document = defaults()[-1]
    document["aurora"].update(speed=0, direction="down")
    document["aurora"]["coarse"].update(enabled=False, pattern="rainbow", brightness=1, speed=100)
    document["stars"].update(flicker=False, flicker_speed=17, movement_speed=64)
    assert encode(document) == bytes.fromhex(
        "01 1e00 000102 0001046402 00ff00 0000ff 0132013201 ffffff 013200110140 0000"
    )
    document["aurora"]["enabled"] = False
    assert encode(document) == bytes.fromhex(
        "01 1e00 000102 0001046402 00ff00 0000ff 0032013201 ffffff 013200110140 0000"
    )
    document["stars"]["enabled"] = False
    with pytest.raises(EffectError, match="source"):
        encode(document)


def test_studio_is_sent_the_star_speed_limits_the_lamp_enforces() -> None:
    low, high = catalogue(MODEL)["projection_controls"]["star_speed"]
    for field in ("flicker_speed", "movement_speed"):
        for speed in (low, high):
            document = defaults()[-1]
            document["stars"][field] = speed
            encode(document)
        for speed in (low - 1, high + 1):
            document = defaults()[-1]
            document["stars"][field] = speed
            with pytest.raises(EffectError, match=field):
                encode(document)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("speed", True),
        ("speed", 101),
        ("layer", "fine"),
        ("direction", "up"),
        ("colours", []),
        ("colours", [[0, 0, 0]] * 9),
        ("colours", [[256, 0, 0]]),
    ],
)
def test_sky_rejects_invalid_edits(field: str, value: object) -> None:
    document = defaults()[11]
    document[field] = value
    with pytest.raises(EffectError):
        encode(document)


def test_advanced_requires_positive_star_speed_and_active_channel() -> None:
    document = defaults()[-1]
    document["stars"]["movement_speed"] = 0
    with pytest.raises(EffectError, match="movement_speed"):
        encode(document)
    document["stars"]["movement_speed"] = 1
    for channel in ("coarse", "fine"):
        document["aurora"][channel]["enabled"] = False
    with pytest.raises(EffectError, match="channel"):
        encode(document)


@pytest.mark.parametrize("protocol", ["1/1", "1/2"])
def test_projector_reads_parts_on_connect_and_skips_routine_polls(protocol: str) -> None:
    status = resolve_for(MODELS["H6093"], protocol=protocol).status
    assert [step.read for step in status.connect].count(Read.PARTS) == 1
    assert all(step.read != Read.PARTS for step in status.polled)
