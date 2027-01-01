"""Four-style profiles merge with and confirm against the current picture."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h66a0.video import PictureStyle
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import BlankScreenPolicy, Read
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlackBorder,
    BlankScreen,
    Query,
    VideoIntent,
    check_video,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import ADDRESS, Speaks, frame, heard
from tests.identified import resolve_for
from tests.lamps.connection import PACING

PRODUCT = MODELS["H66A0"]

SPEAKS = Speaks(
    resolve_for(PRODUCT), "H66A0_EEFF", b"1.00.01", b"3.05.01", "segments", 4, wifi=(b"1.00.01", b"6.01.01"), lights=14
)


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_profile_edits_and_confirms_each_style_independently(hass, lamp) -> None:
    model = SPEAKS.model
    product = replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=replace(PACING, reply=0.05, read=0.05)))
    template = video_template(model, "game")
    projection = catalogue(model)["video"]
    assert projection is not None
    capture = next(setting for setting in projection["settings"] if setting["id"] == "capture_region")
    field = capture["fields"][0]
    key = field["key"]
    assert template[key] is None and "full_screen" not in template
    assert [option["label"] for option in field["control"]["options"]] == ["Solid", "Vivid", "Smooth", "Delicate"]
    device = heard(Device(hass, ADDRESS, product))
    lamp.mode = bytes([0, 0, 255, 45, 1, 2, 28])
    try:
        assert await device.submit(compile_content(model, template).intent)
        assert lamp.mode == bytes([0, 1, 8, 45, 1, 2, 28])
        for option, wire in zip(field["control"]["options"], [9, 8, 10, 11], strict=True):
            profile = {**template, key: option["value"]}
            assert await device.submit(compile_content(model, profile).intent)
            assert lamp.mode == bytes([0, 1, wire, 45, 1, 2, 28])
        lamp.mode = None
        assert await device.submit(VideoIntent("movie"))
        assert lamp.mode == bytes([0, 0, 11, 45, 1, 2, 28])
        lamp.ignore_writes = True
        assert not await device.submit(compile_content(model, {**template, key: "solid"}).intent)
        assert not device.state.field("video_picture_style").confirmed
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_hdr_profile_verifies_only_an_active_matching_position(hass, lamp) -> None:
    model = SPEAKS.model
    product = replace(PRODUCT, connection=replace(PRODUCT.connection, pacing=replace(PACING, reply=0.02, read=0.02)))
    template = video_template(model, "movie")
    assert template["hdr_contrast"] is None
    device = heard(Device(hass, ADDRESS, product))
    lamp.mode = bytes([0, 0, 8, 45, 1, 2, 28])
    try:
        for position in range(1, 5):
            intent = compile_content(model, {**template, "hdr_contrast": position}).intent
            assert await device.submit(intent)
            assert lamp.hdr_contrast == bytes([1, position])
            assert lamp.mode[3] == 45
        lamp.ignore_writes = True
        for reply in (bytes([1, 3]), bytes([1, 50])):
            lamp.hdr_contrast = reply
            assert not await device.submit(intent)
            assert not device.state.field("hdr_contrast").confirmed
        lamp.hdr_contrast = bytes([0, 4])
        assert await device.submit(intent)
        assert device.state.reported("hdr_contrast") == 4
    finally:
        await device.link.release()


@pytest.mark.parametrize("identity", ["1/1", "2/1"])
def test_hdr_and_border_have_independent_unconditional_grants(identity) -> None:
    model = resolve_for(PRODUCT, protocol=identity)
    assert frames(model, BlackBorder(False)) == [frame(0x33, 0xA9, 0x0B, 1, 0)]
    for read, selector, payload, expected in (
        (Read.BLACK_BORDER, 0x0B, [1], True),
        ("hdr_contrast", 0x11, [1, 3], 3),
        ("hdr_contrast", 0x11, [0, 3], 3),
        ("hdr_contrast", 0x11, [1, 50], None),
    ):
        assert frames(model, Query(read)) == [frame(0xAA, 0xA9, selector)]
        event = decode(model, frame(0xAA, 0xA9, selector, 0, *payload))
        assert isinstance(event, Reply) and event.fields == {read: expected}


@pytest.mark.parametrize(
    ("low", "same", "offered"),
    [
        (9, 120, False),
        (10, 120, True),
        (59, 1800, True),
        (60, 180, True),
        (61, 180, False),
        (300, 1800, True),
        (300, 121, False),
    ],
)
def test_blank_screen_editor_and_data_readback(low, same, offered) -> None:
    profile = {
        **video_template(SPEAKS.model, "movie"),
        "blank_screen": True,
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": low,
        "blank_screen_same_tone_duration_seconds": same,
    }
    if not offered:
        with pytest.raises(EffectError, match="not an offered duration"):
            compile_content(SPEAKS.model, profile)
        return
    setting = BlankScreen(True, BlankScreenPolicy(1, low, same))
    intent = compile_content(SPEAKS.model, profile).intent
    assert isinstance(intent, VideoIntent) and setting in intent.settings
    payload = (1, 1, *low.to_bytes(2, "little"), *same.to_bytes(2, "little"))
    assert frames(SPEAKS.model, setting) == [frame(0x33, 0xA9, 10, 6, *payload)]
    assert frames(SPEAKS.model, Query(Read.BLANK_SCREEN)) == [frame(0xAA, 0xA9, 10)]
    reply = decode(SPEAKS.model, frame(0xAA, 0xA9, 10, 6, *payload))
    assert isinstance(reply, Reply) and reply.fields == {"blank_screen": (True, setting.policy)}


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_blank_screen_read_reports_the_lamp_policy_after_an_ack(hass, lamp) -> None:
    device = heard(
        Device(
            hass,
            ADDRESS,
            replace(
                PRODUCT,
                connection=replace(PRODUCT.connection, pacing=replace(PACING, reply=0.02, read=0.02)),
            ),
        )
    )
    try:
        setting = BlankScreen(True, BlankScreenPolicy(2, 60, 1800))
        assert await device.submit(setting)
        assert lamp.blank_screen == bytes([1, 2, 60, 0, 8, 7])
        lamp.ignore_writes = True
        assert await device.submit(BlankScreen(True, BlankScreenPolicy(1, 60, 1800)))
        assert await device.submit(Query(Read.BLANK_SCREEN))
        assert device.state.field("blank_screen").observed == (True, setting.policy)
    finally:
        await device.link.release()


def test_profiles_keep_source_and_style_independent() -> None:
    model = SPEAKS.model
    for mode in ("movie", "game"):
        template = video_template(model, mode)
        assert compile_content(model, template).intent == VideoIntent(mode)
        for style in PictureStyle:
            authored = {**template, "capture_mode": style.name.lower()}
            assert compile_content(model, authored).intent == VideoIntent(mode, capture=style)
    with pytest.raises(ValueError, match="does not support that capture area"):
        check_video(model, VideoIntent("movie", whole_screen=True))
    with pytest.raises(ValueError, match="invalid picture style"):
        check_video(model, VideoIntent("movie", capture=99))
