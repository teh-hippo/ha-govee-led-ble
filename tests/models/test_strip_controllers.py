"""Controller selection across the RGBIC strip firmware boundary."""

import asyncio
from dataclasses import replace
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigEntry

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.vocab import ACK, Capability, Register
from custom_components.ha_govee_led_ble.protocol.transport import (
    BYTE_INDEX_UPLOAD_PREFIX,
    COMMAND_PREFIX,
    COUNTED_UPLOAD_PREFIX,
)
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import colour_segments
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    MusicIntent,
    PaletteDiy,
    Query,
    Scene,
    SegmentBrightness,
    SegmentColour,
    SetRegister,
    frames,
)
from custom_components.ha_govee_led_ble.studio.websocket import scene_catalogue
from tests.conftest import call
from tests.fake_lamp import ADDRESS, advertisement, heard, lamp_for
from tests.frames import frame
from tests.identified import before_write_interval, protocol_ids, resolve_for
from tests.studio_client import ws


@pytest.mark.parametrize(
    ("lamp", "gap"),
    [
        (replace(lamp_for("H6125"), firmware=b"1.03.00"), 0.0),
        ("H6125", 0.0),
        (replace(lamp_for("H6127"), firmware=b"1.03.00"), 0.0),
        (replace(lamp_for("H6127"), hardware=b"2.01.09"), 0.0),
        (replace(lamp_for("H6127"), hardware=b"2.02.00"), 0.0),
        ("H6144", 0.0),
    ],
    indirect=["lamp"],
)
async def test_strip_palette_upload_paces_through_activation(hass, lamp, gap: float) -> None:
    effect = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 7, combined=False, code=17)
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    writes: list[tuple[int, float]] = []
    elapsed = 0.0

    async def sleep(seconds: float) -> None:
        nonlocal elapsed
        elapsed += seconds

    def capture(data: bytes) -> None:
        nonlocal elapsed
        if data[0] in (BYTE_INDEX_UPLOAD_PREFIX, COMMAND_PREFIX):
            writes.append((data[0], elapsed))
            elapsed = 0.0

    lamp.on_write = capture
    try:
        with patch("custom_components.ha_govee_led_ble.runtime.exchange.asyncio", wraps=asyncio) as clock:
            clock.sleep = sleep
            await device.submit(effect)
        assert writes == [(BYTE_INDEX_UPLOAD_PREFIX, 0.0), (BYTE_INDEX_UPLOAD_PREFIX, gap), (COMMAND_PREFIX, gap)]
    finally:
        await device.link.release()


@pytest.mark.parametrize("sku", ["H6125", "H6127"])
@pytest.mark.parametrize(
    ("firmware", "pair", "hardware", "minimum", "raw"),
    [
        ("1.03.00", (10, 2), "2.01.00", 1, 50),
        ("1.03.00", (10, 3), "1.00.04", 6, 128),
        ("1.03.00", (10, 3), "2.01.00", 1, 50),
        ("1.03.01", (10, 1), "1.00.04", 6, 128),
        ("1.03.01", (10, 3), "1.00.04", 6, 128),
        ("1.03.01", (1, 1), "2.01.00", 1, 50),
        ("1.07.00", (1, 1), "1.00.04", 6, 128),
    ],
)
def test_brightness_scale(sku, firmware, pair, hardware, minimum, raw) -> None:
    model = resolve_for(MODELS[sku], firmware=firmware, hardware=hardware, protocol=f"{pair[0]}/{pair[1]}")
    assert frames(model, Query(Read.BRIGHTNESS)) == [frame(0xAA, 4)]
    assert frames(model, Brightness(1)) == [frame(0x33, 4, minimum)]
    assert frames(model, Brightness(50)) == [frame(0x33, 4, raw)]
    assert status.decode(model, frame(0xAA, 4, raw)) == status.Reply(
        (Read.BRIGHTNESS, 0), {"brightness": 50, BRIGHTNESS_NUMBER: raw}
    )
    assert status.decode(model, frame(0xEE, 0x20, raw)) == status.Reply(
        (status.REPORT, 0x20), {"brightness": 50, BRIGHTNESS_NUMBER: raw}
    )


@pytest.mark.parametrize("sku", ["H6102", "H6125", "H6127"])
@pytest.mark.parametrize(("firmware", "brightness"), [("1.03.00", 0), ("1.03.01", 1)])
@pytest.mark.parametrize(("protocol", "hardware"), [("10/2", "1.00.04"), ("1/1", "2.01.00"), (None, "2.01.00")])
def test_zero_brightness_report_floors_from_sections(sku, firmware, brightness, protocol, hardware) -> None:
    model = resolve_for(MODELS[sku], firmware=firmware, hardware=hardware, protocol=protocol)
    report = status.decode(model, frame(0xEE, 0x20, 0))
    if sku == "H6102" and firmware == "1.03.00":
        assert report is None
    else:
        assert report == status.Reply((status.REPORT, 0x20), {"brightness": brightness, BRIGHTNESS_NUMBER: 0})
    assert status.decode(model, frame(0xAA, 4, 0)) == status.Reply(
        (Read.BRIGHTNESS, 0), {"brightness": 0, BRIGHTNESS_NUMBER: 0}
    )


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1", "2/2", "3/1"])
@pytest.mark.parametrize(("hardware", "raw"), [(None, 100), ("1.00.02", 254), ("2.01.00", 100)])
def test_h6117_brightness_follows_hardware(protocol, hardware, raw) -> None:
    model = resolve_for(MODELS["H6117"], firmware="1.06.00", hardware=hardware, protocol=protocol)
    assert frames(model, Brightness(100)) == [frame(0x33, 4, raw)]
    assert status.decode(model, frame(0xEE, 0x20, raw)) == status.Reply(
        (status.REPORT, 0x20), {"brightness": 100, BRIGHTNESS_NUMBER: raw}
    )


@pytest.mark.parametrize(
    ("protocol", "firmware", "dims"),
    [
        ("10/1", "1.03.00", False),
        ("10/2", "1.03.00", False),
        ("10/3", "1.03.00", True),
        ("10/1", "1.03.01", True),
        ("10/2", "1.03.01", True),
    ],
)
def test_h6125_dims_sections_from_1_03_01_or_on_10_3(protocol, firmware, dims) -> None:
    model = resolve_for(MODELS["H6125"], protocol=protocol, firmware=firmware, hardware="1.00.02")
    assert (Capability.SEGMENT_BRIGHTNESS in model.capabilities) is dims


@pytest.mark.parametrize("protocol", ["2/1", "2/2", "3/1"])
@pytest.mark.parametrize("firmware", ["1.03.18", "1.06.00"])
def test_h6117_older_hardware_dims_sections_it_cannot_read_back(protocol, firmware) -> None:
    model = resolve_for(MODELS["H6117"], protocol=protocol, firmware=firmware, hardware="1.00.01")
    assert frames(model, SegmentBrightness((1,), 50)) == [frame(0x33, 5, 0x15, 2, 50, 1, 0)]
    assert frames(model, SegmentColour((((1,), (1, 2, 3)),)))[0][:3] == bytes((0x33, 5, 0x0B))
    assert model.evidence(Capability.SEGMENT_BRIGHTNESS) == ACK
    reply = status.decode(model, frame(0xAA, 0xA2, 1, *(1, 2, 3) * 4))
    assert isinstance(reply, status.Reply)
    assert reply.fields == {("colour", section): (1, 2, 3) for section in range(1, 5)}
    first_protocol = resolve_for(MODELS["H6117"], protocol="1/1", firmware=firmware, hardware="1.00.01")
    assert first_protocol.sections is not None and first_protocol.sections.brightness is None


@pytest.mark.parametrize("selector", [0x02, 0x0B, 0x0D, 0x15])
@pytest.mark.parametrize("kelvin", [-1, 0, 4000])
def test_h6127_1_03_on_10_3_whole_colour_uses_signed_kelvin(selector, kelvin) -> None:
    model = resolve_for(MODELS["H6127"], firmware="1.03.00", hardware="1.00.04", protocol="10/3")
    reply = status.decode(model, frame(0xAA, 5, selector, 0, kelvin.to_bytes(2, signed=True)))
    assert isinstance(reply, status.Reply)
    assert reply.fields["mode"] == ("colour_fallback" if selector == 0x0B else "static", kelvin)
    assert reply.fields.get(("colour", 1)) == (kelvin if kelvin > 0 else None)


def test_h6127_1_03_on_10_3_blending_keeps_one_section_with_own_music_and_uploads() -> None:
    model = resolve_for(MODELS["H6127"], firmware="1.03.00", hardware="1.00.04", protocol="10/3")
    assert model.segments == 1
    assert frames(model, Query(Read.COLOUR_MODE)) == [frame(0xAA, 5, 1)]
    assert frames(model, MusicIntent("energetic", sensitivity=50)) == [frame(0x33, 5, 1, 0, 50)]
    palette = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 7, combined=False, code=17)
    assert frames(model, palette)[0][0] == BYTE_INDEX_UPLOAD_PREFIX
    reply = status.decode(model, frame(0xAA, 5, 1, 0, 50))
    assert isinstance(reply, status.Reply) and reply.fields["mode"] == ("music", 0)
    assert Read.GRADUAL in model.setting_reads
    assert frames(model, Query(Read.GRADUAL)) == [frame(0xAA, 0xA3)]
    assert frames(model, SetRegister(Register.GRADUAL, 1)) == [frame(0x33, 0xA3, 1)]
    assert status.decode(model, frame(0xAA, 0xA3, 1)) == status.Reply((Read.GRADUAL, 0), {"gradual": 1})

    previous = resolve_for(MODELS["H6127"], firmware="1.03.00", hardware="2.01.00", protocol="10/2")
    assert Read.GRADUAL not in previous.setting_reads
    assert frames(previous, MusicIntent("energetic", sensitivity=50)) == [frame(0x33, 5, 1, 0, 50)]


@pytest.mark.parametrize(
    ("protocol", "prefix"),
    [
        (None, COUNTED_UPLOAD_PREFIX),
        ("1/1", COUNTED_UPLOAD_PREFIX),
        ("1/2", COUNTED_UPLOAD_PREFIX),
        ("10/1", BYTE_INDEX_UPLOAD_PREFIX),
        ("10/2", BYTE_INDEX_UPLOAD_PREFIX),
        ("10/3", BYTE_INDEX_UPLOAD_PREFIX),
    ],
)
@pytest.mark.parametrize("sku", ["H6125", "H6127"])
def test_palette_upload_follows_the_protocol_before_sections(sku: str, protocol: str | None, prefix: int) -> None:
    model = resolve_for(MODELS[sku], firmware="1.03.00", hardware="2.01.00", protocol=protocol)
    palette = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 7, combined=False, code=17)
    assert frames(model, palette)[0][0] == prefix


@pytest.mark.parametrize(
    "lamp", [replace(lamp_for("H6117"), advertised={0x8803: bytes.fromhex("ec 00 03 01")})], indirect=True
)
async def test_power_on_select_uses_ack_without_readback(hass, setup_entry, lamp) -> None:
    await setup_entry("H6117")
    entity = "select.govee_h6117_power_off_memory"
    assert hass.states.get(entity).state == "unknown"

    state = await call(hass, entity, "select_option", domain="select", option="off")

    assert state.state == "off"
    assert frame(0x33, 0x41, 2, 2) in lamp.written
    assert not any(written[:2] == bytes([0xAA, 0x41]) for written in lamp.written)


@pytest.mark.parametrize(
    ("sku", "protocol"),
    [
        ("H6138", None),
        ("H6139", None),
        *((sku, "65535/255") for sku in ("H613B", "H613C", "H613D", "H613E")),
        ("H6159", None),
        ("H6195", "1/1"),
    ],
)
def test_a_first_board_strip_gets_time_to_store_each_music_packet(sku: str, protocol: str | None) -> None:
    model = resolve_for(MODELS[sku], firmware="1.07.00", hardware="1.00.01", protocol=protocol)
    sent = frames(model, MusicIntent("bloom", 50))
    assert sum(packet[0] == BYTE_INDEX_UPLOAD_PREFIX for packet in sent) > 1
    assert before_write_interval(model, MusicIntent("bloom", 50)) == 0.3


@pytest.mark.parametrize(
    ("sku", "protocol"),
    [("H6102", "10/1"), ("H6117", "2/1"), ("H6125", "10/1"), ("H6127", "10/1"), ("H6144", "2/1")],
)
@pytest.mark.parametrize(("hardware", "scene_wait"), [("1.00.03", 0.12), ("2.01.05", 0.12), ("3.00.01", 0.0)])
def test_shared_page_strips_pace_scenes_and_palettes_as_their_siblings(
    sku: str, protocol: str, hardware: str, scene_wait: float
) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware="1.04.00", hardware=hardware)
    assert model.scenes is not None
    assert before_write_interval(model, Scene(next(iter(model.scenes.by_name)))) == scene_wait
    palette = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 7, combined=False, code=17)
    assert not before_write_interval(model, palette)


@pytest.mark.parametrize(
    "sku",
    "H6053 H6117 H6125 H6127 H6138 H6139 H613B H613C H613D H613E H6144 H6159 H6179 H6181 H6182 H6195 H6199".split(),
)
@pytest.mark.parametrize("hardware", ["1.00.03", "2.01.05", "3.00.01"])
def test_counted_upload_palettes_wait_as_the_device_page_does(sku: str, hardware: str) -> None:
    palette = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 4, combined=False, code=17)
    waits = set()
    for protocol in (*protocol_ids(MODELS[sku]), *((None,) if MODELS[sku].name_chosen else ())):
        for firmware in ("1.02.00", "1.04.00", "1.08.00"):
            model = resolve_for(MODELS[sku], protocol, firmware=firmware, hardware=hardware)
            try:
                sent = frames(model, palette)
            except ValueError:
                continue
            if sent[0][0] == COUNTED_UPLOAD_PREFIX:
                waits.add(before_write_interval(model, palette))
    assert waits in ({0.12}, set())


@pytest.mark.parametrize("protocol", ["1/1", "1/2", None])
@pytest.mark.parametrize(
    ("firmware", "hardware", "wait"),
    [
        ("1.03.00", "1.00.03", 0.3),
        ("1.03.00", "3.00.01", 0.3),
        ("1.03.01", "1.00.03", 0.12),
        ("1.03.01", "2.01.05", 0.12),
        ("1.03.01", "3.00.01", 0.12),
    ],
)
def test_h6102_counted_upload_palettes_wait_as_its_old_or_shared_page_does(
    protocol: str, firmware: str, hardware: str, wait: float
) -> None:
    model = resolve_for(MODELS["H6102"], protocol, firmware=firmware, hardware=hardware)
    palette = PaletteDiy(((1, 0),), 50, ((255, 0, 0),) * 4, combined=False, code=17)
    assert frames(model, palette)[0][0] == COUNTED_UPLOAD_PREFIX
    assert before_write_interval(model, palette) == wait


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware", "fixed"),
    [
        ("H6127", None, "1.01.16", "1.00.03", 800),
        ("H6127", None, "1.03.01", "1.00.03", 800),
        ("H6127", "1/1", "1.03.05", "1.00.01", 800),
        ("H6127", "1/1", "1.06.00", "1.00.03", None),
        ("H6127", "10/1", "1.03.01", "1.00.03", None),
        ("H6144", "1/1", "1.03.05", "1.00.01", 800),
        ("H6144", "1/1", "1.06.00", "1.00.01", None),
        ("H6144", "2/1", "1.03.05", "2.00.00", None),
    ],
)
def test_strips_paint_from_their_sketch_tab_as_800_unless_their_diy_page_offers_any_slot(
    sku: str, protocol: str | None, firmware: str, hardware: str, fixed: int | None
) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    assert [design.apply.route.fixed_code for design in model.designs if design.editor.name == "paint"] == [fixed]


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware", "wait"),
    [
        *(
            case
            for sku in ("H6102", "H6125", "H6127", "H6144")
            for case in (
                (sku, "1/1", "1.07.00", "1.00.01", 0.3),
                (sku, "1/2", "1.06.99", "1.00.01", 0.0),
                (sku, "1/1", "1.07.00", "2.01.00", 0.0),
            )
        ),
        *((sku, "10/1", "1.07.00", "1.00.01", 0.0) for sku in ("H6102", "H6125", "H6127")),
        ("H6144", "2/1", "1.07.00", "1.00.01", 0.0),
        ("H6117", "1/1", "1.07.00", "1.00.02", 0.3),
        ("H6117", "1/2", "1.06.99", "1.00.02", 0.0),
        ("H6117", "2/1", "2.04.00", "2.01.00", 0.0),
        ("H6117", "1/1", "1.07.00", "2.01.00", 0.0),
    ],
)
def test_music_waits_only_where_its_first_board_page_does(
    sku: str, protocol: str, firmware: str, hardware: str, wait: float
) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    assert model.music_spec is not None and model.music_spec.before_write_interval == wait


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware", "uploaded"),
    [
        ("H6144", "1/1", "1.07.00", "1.00.00", True),
        ("H6144", "1/1", "1.06.99", "1.00.00", False),
        ("H6144", "1/1", "2.04.00", "2.01.00", False),
        ("H6144", "2/1", "2.04.00", "2.01.00", True),
        ("H6144", "2/1", "2.04.00", "2.0.100", False),
        ("H6144", "2/1", "1.07.00", "1.00.01", False),
        ("H6144", "2/1", "3.01.00", "3.01.00", False),
    ],
)
def test_uploaded_music_follows_the_page_that_offers_it(
    sku: str, protocol: str, firmware: str, hardware: str, uploaded: bool
) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    assert model.music is not None and model.music.has_preset("separation") is uploaded


_OWN_MICROPHONE = ["energetic", "rhythm", "spectrum", "rolling"]
_WITH_UPLOADS = [*_OWN_MICROPHONE, "separation", "hopping", "piano_keys", "fountain", "day_and_night", "bloom", "shiny"]


@pytest.mark.parametrize(
    ("protocol", "firmware", "hardware", "offered"),
    [
        *(
            (protocol, firmware, hardware, offered)
            for protocol in ("1/1", "1/2")
            for hardware in ("1.00.02", "2.01.00")
            for firmware, offered in (("1.06.99", _OWN_MICROPHONE), ("1.07.00", _WITH_UPLOADS))
        ),
        *((protocol, "1.07.00", "1.00.02", []) for protocol in ("2/1", "2/2", "3/1")),
        ("2/1", "2.03.99", "2.01.00", []),
        ("2/1", "2.04.00", "2.01.00", _WITH_UPLOADS),
        *(
            ("3/1", firmware, hardware, offered)
            for hardware, uploads in (("3.00.00", True), ("3.03.00", True), ("3.04.00", False), ("3.05.00", True))
            for firmware, offered in (("3.00.99", []), ("3.01.00", _WITH_UPLOADS if uploads else []))
        ),
    ],
)
def test_h6117_music_follows_its_protocol_firmware_and_hardware(
    protocol: str, firmware: str, hardware: str, offered: list[str]
) -> None:
    model = resolve_for(MODELS["H6117"], protocol=protocol, firmware=firmware, hardware=hardware)
    assert [mode.slug for mode in (model.music.modes if model.music else ())] == offered
    if not offered:
        with pytest.raises(ValueError, match=r"(?i)music"):
            frames(model, MusicIntent("rhythm", 50))


@pytest.mark.parametrize("sku", ["H6138", "H6159", "H6182"])
def test_a_name_chosen_strip_before_1_03_offers_only_dynamic_music(sku: str) -> None:
    model = resolve_for(MODELS[sku], firmware="1.02.99", hardware="2.00.01")
    assert frames(model, MusicIntent("dynamic", 50))
    with pytest.raises(ValueError, match=r"(?i)music"):
        frames(model, MusicIntent("soft", 50))


@pytest.mark.parametrize(
    "sku",
    "H6138 H6139 H613B H613C H613D H613E H6159 H6179 H6181 H6182 H6195 H61E5 H61F5 H1A42 H1A43 H1AB2".split(),
)
@pytest.mark.parametrize(
    ("hardware", "wait"), [("1.00.03", 0.12), ("2.01.05", 0.12), ("2.02.00", 0.0), ("3.00.01", 0.0)]
)
def test_strips_wait_before_each_scene_upload_packet_by_hardware(sku: str, hardware: str, wait: float) -> None:
    waits = set()
    for protocol in (*protocol_ids(MODELS[sku]), *((None,) if MODELS[sku].name_chosen else ())):
        model = resolve_for(MODELS[sku], protocol, firmware="1.08.00", hardware=hardware)
        assert model.scenes is not None
        if model.scenes.uploads:
            scene = next(key for key, each in model.scenes.by_name.items() if each.param and model.scenes.accepts(each))
            waits.add(before_write_interval(model, Scene(scene)))
    assert waits == {wait} or (sku in {"H6181", "H6182"} and hardware == "1.00.03" and not waits)


@pytest.mark.parametrize("sku", ["H6138", "H6139", "H613B", "H613C", "H613D", "H613E"])
@pytest.mark.parametrize(
    ("protocol", "sent"),
    [("10/1", "33050dff8d0b07d0ff8d0b"), ("10/2", "33050dff8d0b07d0ff8d0b"), (None, "330502ffffff01ff8d0b")],
)
def test_a_picked_colour_from_the_white_table_carries_its_temperature(
    sku: str, protocol: str | None, sent: str
) -> None:
    if protocol is None and not MODELS[sku].name_chosen:
        protocol = "65535/255"
    model = resolve_for(MODELS[sku], protocol, firmware="1.08.00", hardware="3.00.01")
    assert frames(model, Colour((255, 141, 11))) == [frame(*bytes.fromhex(sent))]


def test_h6179_names_scene_8_as_the_app_does() -> None:
    model = resolve_for(MODELS["H6179"], "1/1", firmware="1.08.00", hardware="3.00.01")
    assert model.scenes is not None
    assert [each.label for each in model.scenes.by_name.values() if each.code == 8] == ["Twinkle"]


@pytest.mark.parametrize("protocol", ["1/1", "10/1", None])
@pytest.mark.parametrize("firmware", ["1.01.16", "1.01.19"])
def test_h6127_oldest_firmware_takes_eight_colours_and_music_styles(protocol, firmware) -> None:
    model = resolve_for(MODELS["H6127"], protocol, firmware=firmware, hardware="1.00.01")
    effect = PaletteDiy(((4, 8),), 50, ((255, 0, 0),) * 8, combined=False, code=17)
    assert frames(model, effect)
    with pytest.raises(ValueError, match="combine"):
        frames(model, PaletteDiy(((0, 0), (1, 0)), 50, ((255, 0, 0),), combined=True, code=17))


@pytest.mark.parametrize("protocol", ["1/1", "1/2", None])
def test_h6127_oldest_firmware_selects_snow_flake(protocol) -> None:
    model = resolve_for(MODELS["H6127"], protocol, firmware="1.01.16", hardware="1.00.01")
    assert model.scenes is not None
    assert 15 in {scene.code for scene in model.scenes.by_name.values() if model.scenes.accepts(scene)}


_WARM_SWATCH = (255, 141, 11)


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware"),
    [
        ("H6102", "10/1", "1.03.01", "1.00.01"),
        ("H6102", None, "1.06.00", "1.00.03"),
        ("H6117", "2/1", "1.06.00", "1.00.02"),
        ("H6125", "10/2", "1.03.01", "1.00.01"),
        ("H6127", "1/1", "1.06.00", "1.00.03"),
        ("H6144", "1/1", "1.06.00", "1.00.01"),
    ],
)
def test_picked_white_is_sent_and_kept_as_that_white_with_temperature(sku, protocol, firmware, hardware) -> None:
    model = resolve_for(MODELS[sku], protocol, firmware=firmware, hardware=hardware)
    sent = frame(0x33, 5, 0x15, 1, 0xFF, 0xFF, 0xFF, 0x07, 0xD0, *_WARM_SWATCH, 0xFF, 0x7F)
    assert frames(model, Colour(_WARM_SWATCH)) == [sent]
    assert model.settable_colour.white_of(_WARM_SWATCH, model.segments) == 2000


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "hardware"),
    [
        ("H6117", "1/1", "1.03.00", "1.00.01"),
        ("H6127", "1/1", "1.03.00", "1.00.01"),
        ("H6127", "10/3", "1.01.20", "1.00.01"),
    ],
)
def test_picked_white_keeps_its_colour_beside_the_temperature_flag(sku, protocol, firmware, hardware) -> None:
    model = resolve_for(MODELS[sku], protocol, firmware=firmware, hardware=hardware)
    kelvin = model.settable_colour.white_of((255, 169, 87), model.segments)
    assert kelvin == 2700
    assert frames(model, Colour((255, 169, 87))) == [frame(0x33, 5, 2, 0xFF, 0xFF, 0xFF, 1, 255, 169, 87)]


@pytest.mark.parametrize(("protocol", "low"), [("10/1", 2700), ("10/2", 2700), ("10/3", 2000), (None, 2700)])
def test_h6127_shared_page_of_10_3_offers_the_wider_whites(protocol, low) -> None:
    model = resolve_for(MODELS["H6127"], protocol, firmware="1.01.20", hardware="1.00.01")
    assert model.commands.kelvin.low == low
    if protocol != "10/3":
        assert model.sections is None
        return
    assert model.sections is not None and (model.sections.count, model.sections.rgb) == (1, None)
    assert frames(model, SegmentBrightness((1,), 40)) == [frame(0x33, 5, 0x15, 2, 40, 1)]


def test_h6127_without_protocol_id_reads_full_state_below_1_03_01() -> None:
    model = resolve_for(MODELS["H6127"], None, firmware="1.01.20", hardware="1.00.01")
    assert {Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE} <= {step.read for step in model.status.connect}
    assert model.evidence(Capability.BRIGHTNESS) != ACK


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware", "calm_modes"),
    [
        ("H6102", "10/1", "1.03.01", {"energetic", "rhythm", "spectrum", "rolling"}),
        ("H6102", "1/1", "1.03.01", {"rhythm"}),
        ("H6117", "1/1", "1.06.99", {"rhythm"}),
        ("H6125", "10/1", "1.03.01", {"energetic", "rhythm", "spectrum", "rolling"}),
        ("H6127", "10/1", "1.03.01", {"energetic", "rhythm", "spectrum", "rolling"}),
        ("H6144", "2/1", "1.06.00", {"energetic", "rhythm", "spectrum", "rolling"}),
    ],
)
def test_protocol_editors_start_music_in_the_soft_style(sku, protocol, firmware, calm_modes) -> None:
    model = resolve_for(MODELS[sku], protocol, firmware=firmware, hardware="1.00.02")
    assert model.music is not None
    calm = {mode.slug for mode in model.music.modes if mode.default_calm}
    assert calm >= calm_modes
    assert frames(model, MusicIntent("rhythm", 50)) == frames(model, MusicIntent("rhythm", 50, calm=True))


@pytest.mark.parametrize(
    ("sku", "protocol", "firmware"),
    [
        ("H6102", None, "1.01.20"),
        ("H6102", "10/1", "1.03.00"),
        ("H6117", "1/1", "1.03.00"),
        ("H6125", "1/1", "1.02.00"),
        ("H6127", "1/1", "1.03.01"),
        ("H6144", "1/1", "1.03.00"),
        ("H6199", "2/1", "1.05.00"),
    ],
)
def test_short_scene_lists_use_their_own_names(sku, protocol, firmware) -> None:
    model = resolve_for(MODELS[sku], protocol, firmware=firmware, hardware="1.00.01")
    assert model.scenes is not None
    names = {scene.code: scene.label for scene in model.scenes.by_name.values() if model.scenes.accepts(scene)}
    expected = {8: "Twinkle", 15: "Snow Flake", 16: "Energetic", 22: "Rainbow"}
    assert {code: names[code] for code in expected if code in names}.items() <= expected.items()
    assert frames(model, Scene("twinkle")) == [frame(0x33, 5, 4, 8, 0)]


def test_h6053_short_scene_list_uses_its_own_names() -> None:
    model = resolve_for(MODELS["H6053"], firmware="1.00.09", hardware="1.00.01")
    assert model.scenes is not None
    names = {scene.code: scene.label for scene in model.scenes.by_name.values() if model.scenes.accepts(scene)}
    assert (names[7], names[15], names[30]) == ("Romantic", "Snow Flake", "Bloom")
    entry = cast(ConfigEntry, SimpleNamespace(runtime_data=SimpleNamespace(resolved=model)))
    shown = [scene["display_name"] for scene in scene_catalogue(entry)["scenes"]]
    assert sorted(shown) == sorted(names.values()), "Studio lists the same scenes"


@pytest.mark.parametrize("sku", ["H6125", "H6127"])
@pytest.mark.parametrize("firmware", ["1.01.19", "1.03.00"])
def test_protocol_10_3_offers_the_full_editors_before_sections(sku, firmware) -> None:
    model = resolve_for(MODELS[sku], "10/3", firmware=firmware, hardware="1.00.04")
    assert model.palette is not None and len(model.palette.families) == 8 and model.palette.combined_max == 4
    assert len(model.layered_presets) == 13 and model.paint is not None
    other = resolve_for(MODELS[sku], "10/2", firmware=firmware, hardware="1.00.04")
    assert not other.layered_presets


def _h6102(firmware: str, protocol: str | None):
    model = resolve_for(MODELS["H6102"], protocol, firmware=firmware, hardware="1.00.03")
    speaks = replace(
        lamp_for("H6102"),
        model=model,
        firmware=firmware.encode(),
        hardware=b"1.00.03",
        pages="colour_segments" if model.status.queries.segments is colour_segments else "segments",
        group_size=model.status.segment_group_size or 3,
    )
    if protocol is None:
        return replace(speaks, name="ihoment_H6102_EEFF", advertised={})
    return replace(speaks, advertised=advertisement(protocol))


async def _applied(client, lamp, entry, family: int, style: int, speed: int) -> tuple[dict[str, Any], list[bytes]]:
    """Apply a one-effect palette of one colour, and return the answer and the upload packets."""
    content = {"kind": "palette", "family": family, "style": style, "speed": speed, "palette": [[1, 2, 3]]}
    lamp.written.clear()
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        name="Draft",
        content=content,
        updated_at="2026-12-01T00:00:00+00:00",
    )
    return result, [packet for packet in lamp.written if packet[0] == COUNTED_UPLOAD_PREFIX]


@pytest.mark.parametrize("speed", [1, 50, 100])
@pytest.mark.parametrize(
    "lamp", [_h6102("1.03.01", None), _h6102("1.07.00", None), _h6102("1.03.01", "1/1")], indirect=True
)
async def test_h6102_device_page_music_sends_the_chosen_value(hass, setup_entry, lamp, hass_ws_client, speed) -> None:
    lamp.power = True
    entry = await setup_entry("H6102")
    client = await hass_ws_client(hass)
    devices = (await ws(client, "devices"))["result"]["devices"]
    music = next(effect for effect in devices[0]["catalogue"]["palette"]["effects"] if effect["id"] == "music")
    assert (music["rate_min"], music["rate_max"], music["rate_default"]) == (1, 100, 50)
    for style in (8, 6, 7):
        result, upload = await _applied(client, lamp, entry, 4, style, speed)
        assert result["success"], result
        assert upload[1].startswith(bytes((0xA1, 2, 1, 0xFE, 4, style, speed, 3, 1, 2, 3)))


_OLDER_EFFECTS = ((0, 0), (1, 0), (2, 0), (3, 3))  # Fade, Jumping, Blinking and Marquee, each in a first style


@pytest.mark.parametrize(
    "lamp",
    [_h6102(firmware, protocol) for firmware in ("1.00.00", "1.02.00", "1.03.00") for protocol in (None, "1/1")],
    indirect=True,
)
async def test_h6102_older_page_effects_accept_speed_zero(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry("H6102")
    client = await hass_ws_client(hass)
    devices = (await ws(client, "devices"))["result"]["devices"]
    offered = {effect["family"]: effect for effect in devices[0]["catalogue"]["palette"]["effects"]}
    for family, style in _OLDER_EFFECTS:
        assert [offered[family][key] for key in ("rate_min", "rate_max", "rate_default")] == [0, 100, 50]
        result, upload = await _applied(client, lamp, entry, family, style, 0)
        assert result["success"], result
        assert upload[1][:3] == bytes((0xA1, 2, 1))
        assert upload[1][4:11] == bytes((family, style, 0, 3, 1, 2, 3))
    result, upload = await _applied(client, lamp, entry, 4, 8, 0)
    assert result["success"], result
    assert upload[1][4:11] == bytes((4, 8, 0, 3, 1, 2, 3))
    assert [offered[4][key] for key in ("rate_min", "rate_max")] == [0, 0]


@pytest.mark.parametrize("lamp", [_h6102("1.03.01", None), _h6102("1.03.01", "1/1")], indirect=True)
async def test_h6102_device_page_effects_refuse_speed_zero(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry("H6102")
    client = await hass_ws_client(hass)
    for family, style in _OLDER_EFFECTS:
        result, upload = await _applied(client, lamp, entry, family, style, 1)
        assert result["success"], result
        result, upload = await _applied(client, lamp, entry, family, style, 0)
        assert not result["success"]
        assert not upload


@pytest.mark.parametrize("sku", ["H617C", "H617E"])
def test_a_new_day_and_night_effect_starts_outside_its_segment_slider(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    assert model.music is not None
    mode = next(mode for mode in model.music.modes if mode.slug == "day_and_night")
    count = mode.parameters["segment_count"]
    assert (count.default, count.minimum, count.maximum) == (7, 1, 6)
    template = music_template(model, "day_and_night")
    assert template["parameters"]["segment_count"] == 7
    assert compile_content(model, template).intent
