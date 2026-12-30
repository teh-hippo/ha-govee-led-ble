"""Installed geometry and changes during model-specific writes."""

from typing import Any

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, SectionLayout
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.exchange import UnansweredError
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Intent,
    PutBack,
    Query,
    SegmentColour,
    SetLightCount,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import reply_keys
from tests.fake_lamp import ADDRESS, Domain, heard
from tests.identified import resolve_for


@pytest.mark.parametrize("sku", ["H605C", "H6097", "H6099", "H66A0"])
def test_installed_count_sizes_paint_not_sections(sku: str) -> None:
    model = resolve_for(MODELS[sku], lights=17)
    assert model.paint_count == 17
    assert model.segments == 14


def test_h8604_offers_no_paint() -> None:
    model = resolve_for(MODELS["H8604"], lights=101)
    assert model.paint is None
    assert model.segments == 14


@pytest.mark.parametrize(
    ("sku", "unit", "diy_code"),
    [
        ("H61F5", {"protocol": "2/2", "lights": 280}, 24),
        ("H6127", {"protocol": None, "firmware": "1.06.00", "hardware": "1.00.03", "lights": 300}, 800),
        ("H1A42", {"protocol": "1/1", "lights": 300}, 24),
        ("H1A43", {"protocol": "1/1", "lights": 300}, 24),
        ("H1AB2", {"protocol": "1/1", "lights": 300}, 24),
    ],
)
def test_paint_covers_every_reported_light_and_wraps_what_one_byte_cannot_hold(
    sku: str, unit: dict[str, Any], diy_code: int
) -> None:
    model, lights = resolve_for(MODELS[sku], **unit), unit["lights"]
    assert model.paint_count == lights and model.paint is not None
    red, blue = [255, 0, 0], [0, 0, 255]
    draft = {
        "kind": "painted",
        "background": [0, 0, 0],
        "speed": 50,
        "brightness": 100,
        "effect": model.paint.styles[0].key,
    }
    intent = compile_content(model, {**draft, "segments": [blue] + [red] * (lights - 1)}, diy_code=diy_code).intent
    ((_end, envelope),) = uploads(frames(model, intent))
    body = envelope[3:]
    assert body[6:12] == bytes((2, 1, 0, 0, 255, 0))
    assert body[12:16] == bytes(((lights - 1) & 0xFF, 255, 0, 0))
    assert body[16 : 15 + lights] == bytes(index & 0xFF for index in range(1, lights))


def test_h6127_sends_a_sketch_of_300_frames_as_the_app_numbers_them() -> None:
    model = resolve_for(MODELS["H6127"], protocol=None, firmware="1.06.00", hardware="1.00.03", lights=5080)
    assert model.paint is not None
    draft = {
        "kind": "painted",
        "background": [0, 0, 0],
        "speed": 50,
        "brightness": 100,
        "effect": model.paint.styles[0].key,
    }
    intent = compile_content(model, {**draft, "segments": [[255, 0, 0]] * 5080}, diy_code=800).intent
    written = frames(model, intent)
    assert [frame[1] for frame in written[:300]] == [index & 0xFF for index in range(299)] + [0xFF]
    assert written[0][3] == 300 & 0xFF
    assert [key is not None for key in reply_keys(model, written)[:300]] == [False] * 299 + [True]


UNREADABLE_LARGE_COUNT = {"H1A42", "H1A43", "H1AB2", "H612A", "H61E5", "H61F5", "H7046", "H705A", "H705F"}
COUNTS_FROM_ZERO = {"H1A42", "H1A43", "H1AB2", "H6097", "H61E5", "H61F5", "H7046", "H705A", "H705F"}
COUNTING = sorted(sku for sku, model in MODELS.items() if Read.PHYSICAL_IC_COUNT in model.required_reads)


@pytest.mark.parametrize("lamp", ["H612A"], indirect=True)
async def test_failed_output_read_does_not_replace_the_installation(hass, lamp, quick_reads) -> None:
    device = heard(Device(hass, ADDRESS, MODELS["H612A"]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    device.identity.physical_ic_count = 14
    lamp.versions[Domain.physical_ic_count] = bytes((0, 20, 5))
    lamp.drop[Domain.power] = 100
    try:
        with pytest.raises(TimeoutError):
            await device.refresh()
        assert device.identity.physical_ic_count == 14
        assert device.commands.read_sections == 10
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", ["H612A"], indirect=True)
@pytest.mark.parametrize(
    ("sections", "second", "records"),
    [((4, 1), 0, 5), ((14, 255), 0, 13), ((1, 255), 0, 10), ((1, 255), 5, 1)],
)
async def test_output_sections_size_only_the_current_read(hass, lamp, quick_reads, sections, second, records) -> None:
    device = heard(Device(hass, ADDRESS, MODELS["H612A"]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    lamp.versions[Domain.physical_ic_count] = bytes((0, 20, sections[0], 0, second, sections[1]))
    lamp.segments = lamp.segments[:1] * 16
    try:
        await device.refresh()
        assert [p[2] for p in lamp.written if p.startswith(b"\xaa\xa5")] == list(range(1, (records + 3) // 4 + 1))
        evidence = device.connection_evidence()
        assert evidence is not None and isinstance(evidence["field_revisions"], dict)
        assert str(("colour", records)) in evidence["field_revisions"]
        assert str(("colour", records + 1)) not in evidence["field_revisions"]
        assert (device.identity.current.lights, device.identity.current.segments) == (20 + second, 10)
        last_page = await device.commands.read([Query(Read.SEGMENTS, (records + 3) // 4)], once=True)
        assert ("colour", records) in last_page
        assert ("colour", records + 1) not in last_page
        await device.link.release()
        lamp.written.clear()
        lamp.versions[Domain.physical_ic_count] = bytes((0, 14))
        await device.refresh()
        # No sections and no second output, so every section is read.
        assert [p[2] for p in lamp.written if p.startswith(b"\xaa\xa5")] == [1, 2, 3]
        assert (device.identity.current.lights, device.identity.current.segments) == (14, 7)
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", ["H612A"], indirect=True)
async def test_every_section_stays_controllable_after_calibration(hass, lamp, quick_reads) -> None:
    device = heard(Device(hass, ADDRESS, MODELS["H612A"]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)

    def report_sections(packet: bytes) -> None:
        if packet.startswith(b"\xaa\x40"):
            lamp.versions[Domain.physical_ic_count] = bytes((0, lamp.lights, 7))

    lamp.on_write = report_sections
    try:
        await device.refresh()
        assert [p[2] for p in lamp.written if p.startswith(b"\xaa\xa5")] == [1, 2]
        lamp.written.clear()
        assert await device.submit(SetLightCount(14))
        assert [p[2] for p in lamp.written if p.startswith(b"\xaa\xa5")] == [1, 2, 3]
        assert (device.identity.current.lights, device.identity.current.segments) == (14, 7)
        assert await device.submit(SegmentColour((((7,), (1, 2, 3)),)))
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    ("lamp", "count"), [("H61F5", 30), ("H61F5", 23), ("H1AB2", 20), ("H1AB2", 7)], indirect=["lamp"]
)
async def test_cut_length_is_confirmed_by_the_count_the_lamp_reports(hass, lamp, count) -> None:
    device = heard(Device(hass, ADDRESS, MODELS[lamp.speaks.model.sku]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        assert await device.submit(SetLightCount(count))
        assert lamp.lights == device.identity.current.lights == count
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
async def test_missing_bulk_count_cannot_authorise_old_segments(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODELS["H7046"]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        await device.link.release()
        lamp.bulk_omissions[Domain.physical_ic_count] = 20
        lamp.written.clear()
        with pytest.raises(UnansweredError, match="installed light count"):
            await device.submit(SegmentColour((((20,), (1, 2, 3)),)))
        assert not any(packet[0] == 0x33 for packet in lamp.written)
        assert await device.submit(Brightness(70))
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
@pytest.mark.parametrize("restore", [False, True])
async def test_count_change_stops_remaining_appearance_writes(hass, lamp, monkeypatch, restore) -> None:
    lamp.power, lamp.mode = True, bytes((0x15, 1, 0, 0))
    lamp.segments = [(100, (255, 0, 0))] * 20
    lamp.lower_colours = {2: ((0, 255, 0), (0, 0, 255))}
    device = heard(Device(hass, ADDRESS, MODELS["H7046"]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        model = device.identity.current
        if restore:
            snapshot = device.static_snapshot()
            assert snapshot is not None
            intent: Intent = PutBack(snapshot)
            trigger = b"\x33"
        else:
            child = {"kind": "palette", "family": 114, "style": 0, "speed": 0, "palette": [[1, 2, 3], [4, 5, 6]]}
            content = {"kind": "grouped", "groups": [{"bulbs": [2], "child": child}]}
            intent = compile_content(model, content, diy_code=23).intent
            trigger = frames(model, intent)[-2]
        handle = lamp.handle

        def shrink(client, data: bytes) -> None:
            handle(client, data)
            if data.startswith(trigger):
                device.identity.update({Read.PHYSICAL_IC_COUNT.value: "55"})

        monkeypatch.setattr(lamp, "handle", shrink)
        lamp.written.clear()
        with pytest.raises(UnansweredError, match="geometry changed"):
            await device.submit(intent)
        assert sum(packet[0] == 0x33 for packet in lamp.written) == int(restore)
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", COUNTING, indirect=True)
@pytest.mark.parametrize("reported", [-1, 0, 0x7FFF])
async def test_an_odd_installed_count_does_not_block_setup(hass, setup_entry, lamp, quick_reads, reported) -> None:
    speaks = lamp.speaks
    unreadable = reported >= 0x1000 and speaks.model.sku in UNREADABLE_LARGE_COUNT
    if reported > 0:
        expected = speaks.lights if unreadable else speaks.model.geometry.physical_limit
    else:
        no_lights = {0: COUNTS_FROM_ZERO, -1: COUNTS_FROM_ZERO - {"H7046"} | {"H612A"}}[reported]
        expected = 0 if speaks.model.sku in no_lights else speaks.lights
    sections = speaks.model.geometry.sections
    lamp.white_balance_position = b"\x01"  # the HDMI-free video lamps report a position before setup completes
    lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2, signed=True)
    lamp.segments = lamp.segments[:1] * (
        sections.count(expected) if isinstance(sections, SectionLayout) else speaks.model.segments
    )

    entry = await setup_entry(speaks.model.sku)

    assert entry.state is ConfigEntryState.LOADED, entry.reason
    identity = entry.runtime_data.device.identity
    assert identity.physical_ic_count == expected
    assert identity.factory_geometry().lights == speaks.lights


@pytest.mark.parametrize("lamp", ["H1AB2", "H612A", "H61E5", "H7046"], indirect=True)
async def test_a_count_of_0x1000_or_more_leaves_the_count_as_it_was(hass, lamp, quick_reads) -> None:
    device = heard(Device(hass, ADDRESS, MODELS[lamp.speaks.model.sku]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    device.identity.physical_ic_count = 14
    lamp.segments = lamp.segments[:1] * device.identity.current.segments
    lamp.versions[Domain.physical_ic_count] = bytes((0x10, 0))
    try:
        await device.refresh()
        assert device.identity.physical_ic_count == 14
        assert device.state.field(Read.PHYSICAL_IC_COUNT.value).observed is None
    finally:
        await device.link.release()
