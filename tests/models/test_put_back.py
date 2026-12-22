"""What a lamp reports goes back as the reference sends it, and no reported value stops the rest going back."""

from collections.abc import Iterator, Mapping
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    Capability,
    Model,
    Pacing,
    PartDialect,
    Read,
    VideoSetting,
    outcomes,
    resolve,
)
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import settings as reported_settings
from custom_components.ha_govee_led_ble.runtime.status import FieldKey, Reply, decode
from tests.fake_lamp import ADDRESS, Domain, frame

RED = (255, 0, 0)
SHIPPED = tuple(MODELS)  # before a test registers its own lamps
ASKED = 50
VALUES = (0, 1, 2, 5, 50, 100, 101, 127, 128, 255)
OMITS_SECTION_LEVELS = {"H6046", "H6053", "H6144"}
SECTION_LEVELS = (
    "H1771 H1A42 H1A43 H1AB2 H6020 H6042 H6046 H6053 H605C H6072 H6076 H607C H6097 H6099 H60A6 H60B0 H60B2 H6102 "
    "H6117 H6125 H6127 H612A H6144 H617A H617C H617E H617F H618A H6199 H619A H61E5 H61F5 H66A0 H7020 H7025 H7029 "
    "H7046 H705A H705F H70C2 H8604"
).split()
EDGES = ["H605C", "H6097", "H6099", "H6199", "H66A0", "H8604"]
BLANK_SCREEN = ["H605C", "H6097", "H6099", "H6199", "H66A0"]
SOURCE = {("white_kelvin", 3): 4000, ("white_level", 3): 50, ("ripple_speed", 1): 50}


def _with(sku: str, *, capability: Capability | None = None, setting: VideoSetting | None = None) -> list[Model]:
    found = [
        model
        for model in outcomes(MODELS[sku])
        if (capability is None or capability in model.capabilities)
        and (setting is None or (Capability.VIDEO in model.capabilities and setting in model.video_settings))
    ]
    assert found
    return found


def _h8604(*, hdr: bool = True) -> Model:
    return resolve(MODELS["H8604"], None, None, (1, 1), wifi_firmware="2.02.11", wifi_hardware=f"2.01.1{2 - hdr}")


def _replies(model: Model, value: int) -> Iterator[bytes]:
    yield frame(0xAA, 4, value)
    if model.video is None:
        return
    edges = len(model.video.brightness_zones)
    for count in range(edges + 1):
        yield frame(0xAA, 0xAE, 1, count, bytes([value] * count))
    for manual in (0, 1, value):
        yield frame(0xAA, 7, 8, 0, 0, 1, value, manual, value)
    for setting, size in {0: 6, 1: 1, 2: 1, 3: 2, 5: 4, 6: 1, 10: 6, 11: 1, 12: 3, 14: 1, 17: 2}.items():
        yield frame(0xAA, 0xA9, setting, size, bytes([value] * size))


def _fields(model: Model, *reply: int | bytes) -> Mapping[FieldKey, object]:
    event = decode(model, frame(0xAA, *reply))
    assert isinstance(event, Reply)
    return event.fields


def _writes(model: Model, reported: Mapping[FieldKey, object]) -> list[bytes]:
    """The frames that put changed settings back, once each is something else."""
    snapshot = intents.Snapshot(None, intents.Scene("any"), reported_settings(model, reported.get))
    *writes, _effect = intents.put_back(model, snapshot, lambda _key: "changed")
    return [packet for write in writes for packet in _frames(model, write)]


def _frames(model: Model, write: intents.Intent) -> list[bytes]:
    if isinstance(write, intents.EdgeBrightness):
        return write.frames(model, b"\x07\x08" if model.video and model.video.preserve_edge_pair else None)
    return intents.frames(model, write)


def _levels(model: Model, value: int) -> list[intents.Intent]:
    baseline: dict[FieldKey, object] = {("colour", 1): RED, ("level", 1): value}
    if model.status.part_dialect is PartDialect.SOURCE:
        baseline |= SOURCE
    return [write for write in intents.restore(model, baseline) if isinstance(write, intents.SegmentBrightness)]


@pytest.mark.parametrize("sku", SHIPPED)
def test_no_reported_setting_stops_the_rest_going_back(sku: str) -> None:
    for model in outcomes(MODELS[sku]):
        if not model.restorable:
            continue
        for value in VALUES:
            for reply in _replies(model, value):
                if isinstance(event := decode(model, reply), Reply):
                    _writes(model, event.fields)


def test_section_levels_cover_every_model_that_has_them() -> None:
    assert [
        sku
        for sku in SHIPPED
        if any(Capability.SEGMENT_BRIGHTNESS in model.capabilities for model in outcomes(MODELS[sku]))
    ] == SECTION_LEVELS


@pytest.mark.parametrize("sku", SECTION_LEVELS)
def test_section_level_goes_back_as_reported(sku: str) -> None:
    for model in _with(sku, capability=Capability.SEGMENT_BRIGHTNESS):
        asked = intents.frames(model, intents.SegmentBrightness((1,), ASKED))
        for value in VALUES:
            restored = [packet for write in _levels(model, value) for packet in intents.frames(model, write)]
            if value > 100 and sku in OMITS_SECTION_LEVELS:
                assert restored == []
                continue
            assert len(restored) == len(asked)
            for sent, template in zip(restored, asked, strict=True):
                changed = {(old, new) for old, new in zip(template[:-1], sent[:-1], strict=True) if old != new}
                assert changed == ({(ASKED, value)} if value != ASKED else set())
        for value in (-1, 101, 255):
            with pytest.raises(ValueError, match="brightness must be between"):
                intents.frames(model, intents.SegmentBrightness((1,), value))


@pytest.mark.parametrize("sku", EDGES)
def test_edge_levels_go_back_as_reported_but_requests_are_limited(sku: str) -> None:
    for model in _with(sku, setting=VideoSetting.RELATIVE_BRIGHTNESS):
        if Read.RELATIVE_BRIGHTNESS not in model.reads:
            continue
        reported = _fields(model, 0xAE, 1, 4, 0, 101, 200, 255)
        pair = b"\x07\x08" if model.video is not None and model.video.preserve_edge_pair else b""
        assert _writes(model, reported) == [frame(0x33, 0xAE, 1, 4, 0, 101, 200, 255, pair)]
        for value in (0, 101):
            with pytest.raises(ValueError, match="one percentage per edge"):
                intents.frames(model, intents.EdgeBrightness((50, 50, 50, value)), defer_edges=True)


@pytest.mark.parametrize("sku", ["H6199", "H8604"])
def test_a_profile_cannot_ask_for_an_unlit_edge(sku: str) -> None:
    model = _with(sku, setting=VideoSetting.RELATIVE_BRIGHTNESS)[0]
    assert model.video is not None
    levels = dict.fromkeys(model.video.brightness_zones, 50)
    content = {"kind": "video", "mode": "movie", "relative_brightness": levels}
    compile_content(model, content)
    levels[model.video.brightness_zones[0]] = 0
    with pytest.raises(EffectError, match="must be"):
        compile_content(model, content)


@pytest.mark.parametrize("sku", BLANK_SCREEN)
@pytest.mark.parametrize(("reported", "sent"), [(0, 2), (1, 1), (2, 2), (3, 2), (255, 2)])
def test_blank_screen_detection_other_than_low_brightness_is_same_tone(sku: str, reported: int, sent: int) -> None:
    for model in _with(sku, setting=VideoSetting.BLANK_SCREEN):
        fields = _fields(model, 0xA9, 10, 6, 1, reported, 30, 0, 44, 1)
        assert _writes(model, fields) == [frame(0x33, 0xA9, 10, 6, 1, sent, 30, 0, 44, 1)]


@pytest.mark.parametrize(
    ("reply", "sent"),
    [
        ((7, 8, 0, 0, 1, 200, 1, 3), (0xB6, 1, 200, 1, 3)),
        ((7, 8, 0, 0, 1, 0, 1, 3), (0xB6, 1, 1, 1, 3)),
        ((7, 8, 0, 0, 1, 50, 0, 200), (0xB6, 1, 50, 0, 200)),
        ((7, 8, 0, 0, 1, 50, 1, 200), (0xB6, 1, 50, 1, 9)),
        ((0xA9, 5, 4, 0, 50, 101, 255), (0xA9, 5, 4, 1, 50, 100, 100)),
        *(((0xA9, setting, 1, 70), (0xA9, setting, 1, 70)) for setting in (1, 14)),
        *(((0xA9, setting, 1, value), None) for setting in (1, 14) for value in (0, 101, 255)),
        ((0xA9, 3, 2, 4, 1), (0xA9, 3, 1, 4)),
        *(((0xA9, 3, 2, value, 1), None) for value in (0, 5, 255)),
    ],
)
def test_hdmi_settings_go_back_as_the_reference_sends_them(
    reply: tuple[int, ...], sent: tuple[int, ...] | None
) -> None:
    model = _h8604()
    assert _writes(model, _fields(model, *reply)) == ([] if sent is None else [frame(0x33, *sent)])


@pytest.mark.parametrize("read", [Read.VIDEO_SENSITIVITY, Read.VIDEO_SATURATION])
@pytest.mark.parametrize("value", [0, 101])
def test_hdmi_levels_are_limited_where_they_are_asked_for(read: Read, value: int) -> None:
    with pytest.raises(ValueError, match="invalid HDMI"):
        intents.frames(_h8604(), intents.HdmiSetting(read, value))


@pytest.mark.parametrize("box", [(True, 101, True, 3), (True, 50, True, 11), (True, 50, False, 0)])
def test_hdmi_box_light_is_limited_where_it_is_asked_for(box: tuple[bool, int, bool, int]) -> None:
    with pytest.raises(ValueError, match="invalid HDMI"):
        intents.frames(_h8604(), intents.HdmiSetting(Read.HDMI_BOX_LIGHT, box))


@pytest.mark.parametrize("sku", ["H6006", "H600A", "H600B", "H6093"])
def test_unlit_brightness_goes_back_as_reported(sku: str) -> None:
    for model in outcomes(MODELS[sku]):
        reported = _fields(model, 4, 0)
        assert reported["brightness"] == 0
        assert _writes(model, reported) == [frame(0x33, 4, 0)]


def test_reported_video_sound_goes_back_where_the_lamp_does_not_offer_it() -> None:
    silent = [
        model
        for model in outcomes(MODELS["H6199"])
        if Capability.VIDEO in model.capabilities and model.video is not None and not model.video.sound_effects
    ]
    assert silent
    for model in silent:
        reported = _fields(model, 5, 0, 1, 0, 50, 1, 20, 30)
        resumed = intents.resumed(model, reported["mode"], reported.get)
        assert isinstance(resumed, intents.VideoIntent)
        assert intents.frames(model, resumed) == [frame(0x33, 5, 0, 1, 0, 50, 1, 20, 30)]
        with pytest.raises(ValueError, match="does not support video sound_effects"):
            intents.frames(model, intents.VideoIntent("movie", sound_effects=True))


@pytest.fixture
async def hdr_device(hass, lamp):
    device = Device(hass, ADDRESS, replace(MODELS["H8604"], pacing=Pacing(reply=0.05, read=0.05)))
    lamp.versions.update({Domain.wifi_firmware: b"2.02.11", Domain.wifi_hardware: b"2.01.11"})
    yield device
    await device.release()


@pytest.mark.parametrize("lamp", ["H8604"], indirect=True)
@pytest.mark.parametrize("original", ["video", "music"])
async def test_cancel_puts_back_a_separate_saturation(hdr_device, lamp, original: str) -> None:
    lamp.hdmi[14] = bytes([70])
    await hdr_device.refresh()
    before = intents.VideoIntent("movie") if original == "video" else intents.MusicIntent("energetic", sensitivity=50)
    assert await hdr_device.submit(before)
    await hdr_device.refresh()
    snapshot = hdr_device.snapshot()
    if original == "music" and snapshot is None:
        settings = reported_settings(hdr_device.identity.current, hdr_device.state.reported)
        snapshot = intents.Snapshot(None, before, settings)
    assert snapshot is not None

    assert await hdr_device.submit(intents.VideoIntent("movie", saturation=30))
    assert lamp.hdmi[14] == bytes([30])
    lamp.written.clear()
    assert await hdr_device.submit(intents.PutBack(snapshot))
    assert lamp.hdmi[14] == bytes([70])
    assert lamp.written.count(frame(0x33, 0xA9, 14, 1, 70)) == 1


@pytest.mark.parametrize("lamp", ["H617A"], indirect=True)
@pytest.mark.parametrize("level", [100, 101, 255])
async def test_effect_off_works_whatever_section_level_was_reported(hass, lamp, setup_entry, level: int) -> None:
    lamp.segments = [(level, colour) for _level, colour in lamp.segments]
    device = (await setup_entry("H617A")).runtime_data.device
    await device.refresh()
    snapshot = device.snapshot(static=True)
    assert snapshot is not None
    lamp.segments = [(10, colour) for _level, colour in lamp.segments]
    assert await device.submit(intents.PutBack(snapshot))
    assert {reported for reported, _colour in lamp.segments} == {level}
