"""H605C detail admission and mode-dependent camera reads."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ServiceValidationError

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, VideoSetting, resolve
from custom_components.ha_govee_led_ble.runtime.intents import VideoIntent, WholeRelativeBrightness, frames
from tests.conftest import call
from tests.fake_lamp import Domain, lamp_for
from tests.studio_client import cancel, live


@pytest.mark.parametrize(
    "lamp",
    [
        replace(lamp_for("H605C"), advertised=advertised)
        for advertised in ({}, {0x8803: bytes.fromhex("ec000102")}, {0x8803: bytes.fromhex("ec000901")})
    ],
    indirect=True,
)
async def test_inadmissible_pair_never_queries_lamp(lamp, setup_entry) -> None:
    entry = await setup_entry("H605C")
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert not lamp.written


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H605C"), firmware=b"1.01.00", wifi=(b"1.00.18", b"1.03.30"))],
    indirect=True,
)
@pytest.mark.parametrize("video", [False, True])
async def test_camera_read_requires_video_mode(lamp, setup_entry, quick_reads, video: bool) -> None:
    if video:
        lamp.mode = bytes.fromhex("0001003200320064646464")
    lamp.drop[0xAE] = 100
    entry = await setup_entry("H605C")
    assert entry.state is ConfigEntryState.LOADED
    assert sum(packet.startswith(bytes.fromhex("aaae01")) for packet in lamp.written) == 1
    assert not any(frame.startswith(bytes.fromhex("aa41")) for frame in lamp.written)
    assert any(frame.startswith(bytes.fromhex("aa32")) for frame in lamp.written) is video


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H605C"), firmware=b"1.01.00", wifi=(b"1.00.18", b"1.03.30"))],
    indirect=True,
)
@pytest.mark.parametrize("identity_change", ["none", "silent-wifi", "new-ble-firmware", "new-wifi-firmware"])
async def test_native_video_resumes_last_reported_settings_after_static(
    hass, lamp, setup_entry, quick_reads, identity_change
) -> None:
    entity = "light.govee_h605c"
    lamp.power = True
    lamp.mode = bytes.fromhex("000201050118002035004a")
    lamp.drop[0xAE] = 100
    entry = await setup_entry("H605C", options={"effect_categories": ["video"]})
    device = entry.runtime_data.device
    await call(hass, entity, rgb_color=(120, 45, 80))
    assert lamp.mode is None or lamp.mode[0] != 0
    if identity_change == "silent-wifi":
        lamp.drop[Domain.wifi_firmware] = 100
    elif identity_change == "new-ble-firmware":
        lamp.versions[Domain.firmware] = b"1.01.01"
    elif identity_change == "new-wifi-firmware":
        lamp.versions[Domain.wifi_firmware] = b"1.00.19"
    await device.release()
    await device.refresh()

    mark = len(lamp.written)
    if identity_change.startswith("new-"):
        with pytest.raises(ServiceValidationError):
            await call(hass, entity, effect="Movie")
        assert not any(packet[:2] == b"\x33\x05" for packet in lamp.written[mark:])
        return
    state = await call(hass, entity, effect="Movie")
    assert state.attributes["effect"] == "Movie"
    assert lamp.mode == bytes.fromhex("000200050118002035004a")
    mode_packets = [packet for packet in lamp.written[mark:] if packet[1] == Domain.colour_mode]
    assert [packet[:3].hex() for packet in mode_packets] == ["aa0501", "330500", "aa0501"]


@pytest.mark.parametrize("lamp", ["H605C"], indirect=True)
async def test_static_cancel_does_not_replay_unobserved_zones(
    hass, lamp, setup_entry, quick_reads, hass_ws_client
) -> None:
    lamp.power = True
    lamp.edges = bytes([1, 4, 62, 71, 83, 94])
    entry = await setup_entry("H605C")
    device = entry.runtime_data.device
    await call(hass, "light.govee_h605c", rgb_color=(120, 45, 80), brightness_pct=70)
    before = list(lamp.segments)
    assert device.state.reported("relative_brightness") == (62, 71, 83, 94)
    client = await hass_ws_client(hass)
    draft = {"kind": "static_rgb", "segments": [[255, 0, 0]] * 14, "rgb_scale": 100}
    assert (await live(client, entry, 1, draft))["success"]
    await hass.async_block_till_done(wait_background_tasks=True)
    assert lamp.segments != before

    lamp.drop[0xAE] = 100
    await device.release()
    await device.refresh()
    assert device.state.reported("relative_brightness") is None
    lamp.written.clear()
    assert (await cancel(client))[0]["outcome"] == "restored"
    assert lamp.segments == before
    assert not any(packet.startswith(b"\x33\xae") for packet in lamp.written)


@pytest.mark.parametrize(
    ("firmware", "wifi", "zones", "third"),
    [
        ("1.00.11", "1.00.09", False, False),
        ("1.00.12", "1.00.07", False, False),
        ("1.00.12", "1.00.08", True, False),
        ("1.00.14", "1.00.09", True, False),
        ("1.00.15", "1.00.08", True, False),
        ("1.00.15", "1.00.09", True, True),
    ],
)
def test_independent_video_limits(firmware: str, wifi: str, zones: bool, third: bool) -> None:
    model = resolve(MODELS["H605C"], firmware, "3.02.01", (1, 1), wifi_firmware=wifi)
    assert model.video is not None
    assert (VideoSetting.RELATIVE_BRIGHTNESS in model.video.registers) is zones
    assert any(step.read is Read.RELATIVE_BRIGHTNESS and step.optional for step in model.recovery_settings) is zones
    assert model.video.three_submodes is third


@pytest.mark.parametrize(
    ("firmware", "wifi", "hardware", "available"),
    [
        ("1.00.08", "1.00.04", "1.03.30", False),
        ("1.00.09", "1.00.03", "1.03.30", False),
        ("1.00.09", "1.00.04", "1.03.29", False),
        ("1.00.09", "1.00.04", None, False),
        ("1.00.09", "1.00.04", "1.03.30", True),
        ("1.00.11", "1.00.08", "1.03.30", True),
        ("1.00.12", "1.00.07", "1.03.30", True),
        ("1.00.12", "1.00.08", "1.03.30", False),
    ],
)
def test_whole_strip_limits(firmware: str, wifi: str, hardware: str | None, available: bool) -> None:
    model = resolve(MODELS["H605C"], firmware, "3.02.01", (1, 1), wifi_firmware=wifi, wifi_hardware=hardware)
    assert (Read.WHOLE_RELATIVE_BRIGHTNESS in model.reads) is available
    if available:
        assert Read.RELATIVE_BRIGHTNESS not in model.reads
        for value in (1, 100):
            assert frames(model, WholeRelativeBrightness(value))[0][:5] == bytes([0x33, 0xA9, 2, 1, value])
        for value in (0, 101, True):
            with pytest.raises(ValueError, match="whole-strip video brightness"):
                frames(model, WholeRelativeBrightness(value))
    else:
        with pytest.raises(ValueError, match="does not support video whole_relative_brightness"):
            frames(model, WholeRelativeBrightness(47))


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H605C"), firmware=b"1.00.11", wifi=(b"1.00.08", b"1.03.30"))],
    indirect=True,
)
@pytest.mark.parametrize("mode", [None, bytes.fromhex("000001250118006500354a")], ids=["static", "malformed-video"])
async def test_cold_movie_entry_uses_non_adjustable_zone_defaults(lamp, setup_entry, mode) -> None:
    entry = await setup_entry("H605C")
    device = entry.runtime_data.device
    lamp.mode = mode
    lamp.written.clear()
    intent = VideoIntent("movie", whole_screen=False, saturation=37, sound_effects=True, softness=24)
    if mode is not None:
        with pytest.raises(ValueError, match="recognised non-video mode"):
            await device.submit(intent)
        assert not any(packet[0] == 0x33 for packet in lamp.written)
        return
    with pytest.raises(ValueError, match="does not support video relative_brightness"):
        await device.submit(replace(intent, inline_zones=(1, 1, 1, 1)))
    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(replace(intent, saturation=None))
    assert not any(packet[0] == 0x33 for packet in lamp.written)
    assert await device.submit(VideoIntent("game"))
    assert lamp.mode == bytes.fromhex("0000013200320000000000")
    lamp.mode = None
    assert await device.submit(intent)
    assert lamp.mode == bytes.fromhex("0000002501180000000000")
    assert device.state.field("video_inline").confirmed


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H605C"), firmware=b"1.00.11", wifi=(b"1.00.08", b"1.03.30"))],
    indirect=True,
)
async def test_movie_preserves_edges_and_confirms_scalar_separately(lamp, setup_entry) -> None:
    lamp.mode = bytes.fromhex("000001250118000020354a")
    entry = await setup_entry("H605C")
    device = entry.runtime_data.device
    model = device.identity.current
    lamp.written.clear()
    content = {**video_template(model, "movie"), "whole_relative_brightness": 47}
    assert await device.submit(compile_content(model, content).intent)
    writes = [packet for packet in lamp.written if packet[0] == 0x33]
    assert [packet[:5].hex() for packet in writes] == ["3305000000", "33a902012f"]
    assert writes[0][:13] == bytes.fromhex("3305000000250118000020354a")
    assert any(packet[:3] == bytes.fromhex("aaa902") for packet in lamp.written[lamp.written.index(writes[1]) + 1 :])
    assert device.state.reported("whole_relative_brightness") == 47
    lamp.ignore_writes = True
    assert not await device.submit(WholeRelativeBrightness(65))
    lamp.written.clear()
    assert not await device.submit(compile_content(model, {**content, "mode": "game"}).intent)
    assert not any(packet[:3] == bytes.fromhex("33a902") for packet in lamp.written)
