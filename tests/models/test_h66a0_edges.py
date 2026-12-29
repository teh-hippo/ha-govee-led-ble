"""Four screen edges share a register with two retained bytes."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.defaults import Defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Pacing
from custom_components.ha_govee_led_ble.runtime.commands import UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import BlackBorder, EdgeBrightness, VideoIntent
from tests.fake_lamp import ADDRESS, frame, heard, lamp_for
from tests.models.test_h66a0_video import SPEAKS

PRODUCT = MODELS["H66A0"]


@pytest.mark.parametrize("lamp", [SPEAKS, lamp_for("H6199"), lamp_for("H8604")], indirect=True)
async def test_edges_read_merge_and_confirm(hass, lamp, monkeypatch) -> None:
    product = lamp.speaks.model.product
    device = heard(
        Device(
            hass,
            ADDRESS,
            replace(
                product,
                connection=replace(product.connection, pacing=Pacing(reply=0.02, read=0.02, identity_interval=0.0)),
            ),
        )
    )
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    query = frame(0xAA, 0xAE, 1)
    levels = (12, 34, 56, 78)
    lamp.edges = bytes([1, 4, 90, 80, 70, 60, 5, 6])
    try:
        await device.refresh()
        assert [f for f in lamp.written if f[1] == 0xAE] == [query]
        assert device.state.reported("retained_edge_pair") == b"\x05\x06"
        lamp.written.clear()
        for invalid in (levels[:-1], (12, 34, 56, 0)):
            with pytest.raises(ValueError, match="relative brightness"):
                await device.submit(EdgeBrightness(invalid))
        assert not lamp.written
        lamp.edges = lamp.edges[:-2] + bytes([42, 17])
        assert await device.submit(EdgeBrightness(levels))
        assert [f for f in lamp.written if f[1] == 0xAE] == [query, frame(0x33, 0xAE, 1, 4, *levels, 42, 17), query]
        lamp.drop[0xAE] = 1
        lamp.written.clear()
        with pytest.raises(UnansweredError, match="fresh complete edge"):
            await device.submit(EdgeBrightness(levels))
        assert [f for f in lamp.written if f[1] == 0xAE] == [query]
        apply = lamp.apply_command

        def lose_pair(command, data):
            apply(command, data)
            if data[1] == 0xAE:
                lamp.edges = lamp.edges[:-1] + b"\x00"

        monkeypatch.setattr(lamp, "apply_command", lose_pair)
        lamp.written.clear()
        assert not await device.submit(EdgeBrightness(levels))
        assert [f for f in lamp.written if f[1] == 0xAE] == [
            query,
            frame(0x33, 0xAE, 1, 4, *levels, 42, 17),
            query,
            query,
        ]
        assert not device.state.field("relative_brightness").confirmed
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
async def test_incomplete_edges_stop_remaining_video_settings(hass, lamp) -> None:
    device = heard(
        Device(
            hass,
            ADDRESS,
            replace(
                PRODUCT,
                connection=replace(PRODUCT.connection, pacing=Pacing(reply=0.02, read=0.02, identity_interval=0.0)),
            ),
        )
    )
    lamp.mode = bytes([0, 0, 8, 45, 1, 2, 28])
    lamp.edges = bytes([1, 3, 10, 20, 30])
    try:
        with pytest.raises(UnansweredError, match="fresh complete edge"):
            await device.submit(VideoIntent("game", settings=(EdgeBrightness((20, 30, 40, 50)), BlackBorder(True))))
        assert lamp.mode[1] == 1
        assert [f for f in lamp.written if f[1] == 0xAE or f[:3] == b"\x33\xa9\x0b"] == [frame(0xAA, 0xAE, 1)]
    finally:
        await device.link.release()


@pytest.mark.parametrize("lamp", [lamp_for("H6097"), lamp_for("H6099")], indirect=True)
@pytest.mark.parametrize("count", [4, 6])
async def test_camera_edges_keep_count_and_trailing_pair(hass, lamp, count) -> None:
    device = heard(Device(hass, ADDRESS, lamp.speaks.model.product))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    levels = (12, 34, 56, 78)
    query = frame(0xAA, 0xAE, 1)
    lamp.edges = bytes([1, count, 90, 80, 70, 60, 5, 6])
    try:
        await device.refresh()
        lamp.written.clear()
        lamp.edges = lamp.edges[:-2] + bytes([42, 17])
        assert await device.submit(EdgeBrightness(levels))
        assert [f for f in lamp.written if f[1] == 0xAE] == [query, frame(0x33, 0xAE, 1, count, *levels, 42, 17), query]
    finally:
        await device.link.release()


@pytest.mark.parametrize(
    "lamp", [lamp_for(sku) for sku in ("H6097", "H6099", "H6199", "H8604", "H66A0")], indirect=True
)
async def test_an_edge_left_alone_keeps_the_lamps_own_level(hass, lamp, monkeypatch) -> None:
    model = lamp.speaks.model
    connection = replace(model.product.connection, pacing=Pacing(reply=0.02, read=0.02, identity_interval=0.0))
    device = heard(Device(hass, ADDRESS, replace(model.product, connection=connection)))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    movie = video_template(model, "movie")
    untouched = compile_content(model, movie).intent
    assert isinstance(untouched, VideoIntent) and not untouched.settings
    assert compile_content(model, {**movie, "relative_brightness": {}}).intent == untouched
    content = {**movie, "relative_brightness": {"top": 55}}
    assert Defaults(hass).check_template(model, "template:video:movie", content)
    lamp.edges = bytes([1, 4, 90, 80, 0xFF, 60, 5, 6])
    try:
        await device.refresh()
        assert await device.submit(compile_content(model, content).intent)
        assert lamp.edges[2:6] == bytes([90, 55, 0xFF, 60])
        reported = device.state.reported("relative_brightness")
        assert isinstance(reported, tuple) and bytes(level & 0xFF for level in reported) == lamp.edges[2:6]

        apply = lamp.apply_command

        def ignore_edges(command, data):
            if data[1] != 0xAE:
                apply(command, data)

        monkeypatch.setattr(lamp, "apply_command", ignore_edges)
        assert not await device.submit(EdgeBrightness((None, 20, None, None)))
        assert not device.state.field("relative_brightness").confirmed
    finally:
        await device.link.release()
