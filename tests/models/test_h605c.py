"""H605C detail admission and mode-dependent camera reads."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import ServiceValidationError

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h605c.video import THREE_STYLES, CaptureStyle, InlineVideoState
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, VideoSetting
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.intents import VideoIntent, WholeRelativeBrightness, edit_video, frames
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call
from tests.fake_lamp import Domain, frame, lamp_for
from tests.identified import resolve_for


@pytest.mark.parametrize(("sku", "protocol"), [("H605C", "1/1"), ("H1A42", "1/1"), ("H1A42", "1/2")])
def test_white_replaces_stale_section_display_without_confirming_a_page(sku: str, protocol: str) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    page = decode(model, frame(QUERY_PREFIX, Domain.segments, 1, 55, 1, 2, 3))
    white = decode(model, frame(QUERY_PREFIX, Domain.colour_mode, 0x15, 1, 0x0F, 0xA0))
    assert isinstance(page, Reply)
    assert isinstance(white, Reply)
    state.observe(page.fields, source=Read.SEGMENTS)
    state.observe(white.fields, source=Read.COLOUR_MODE)
    assert state.value(("colour", 1)) == (255, 213, 161)
    assert state.value(("level", 1)) == 100
    assert state.field(("colour", 1)).observed == (1, 2, 3)
    assert state.field(("level", 1)).observed == 55
    state.observe(page.fields, source=Read.SEGMENTS)
    assert state.value(("colour", 1)) == (1, 2, 3)
    assert state.value(("level", 1)) == 55
    assert state.value(("level", model.segments)) == 100


@pytest.mark.parametrize(
    ("raw", "saturation", "softness"),
    [(0, 1, 0), (99, 99, 99), (100, 100, 99), (127, 100, 99), (128, 1, 0), (255, 1, 0)],
)
def test_signed_video_values_survive_saturation_edit(raw: int, saturation: int, softness: int) -> None:
    model = resolve_for(MODELS["H605C"], protocol="1/1", firmware="1.00.11")
    payload = bytes([0, 1, 0, raw, 1, raw, 0, 10, 20, 30, 40])
    reply = decode(model, frame(QUERY_PREFIX, Domain.colour_mode, payload))
    assert isinstance(reply, Reply)
    observed = reply.fields["video_inline"]
    assert isinstance(observed, InlineVideoState)
    assert observed == InlineVideoState(CaptureStyle.SOLID, 0, saturation, True, softness, (10, 20, 30, 40))
    packets, _ = edit_video(model, VideoIntent("movie", saturation=37), observed)
    assert packets[0][5:8] == bytes([37, 1, softness])


@pytest.mark.parametrize(
    ("sku", "protocol"),
    [("H605C", "1/1"), ("H605C", "1/2"), ("H6097", "1/1"), ("H6097", "2/1"), ("H6099", "1/1"), ("H6099", "2/1")],
)
def test_camera_mixed_palette_speed(sku: str, protocol: str) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    content = {"kind": "palette_combined", "effects": [{"family": 3, "style": 3}], "palette": [[1, 2, 3]]}
    with pytest.raises(EffectError, match="speed"):
        compile_content(model, {**content, "speed": 0}, diy_code=37)
    compile_content(model, {**content, "speed": 1}, diy_code=37)


@pytest.mark.parametrize(
    "lamp",
    [
        replace(lamp_for("H605C"), advertised=advertised)
        for advertised in ({}, {0x8803: bytes.fromhex("ec000103")}, {0x8803: bytes.fromhex("ec000901")})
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
    assert sum(packet.startswith(bytes.fromhex("aaae01")) for packet in lamp.written) == 2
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
    await device.link.release()
    await device.refresh()

    mark = len(lamp.written)
    if identity_change.startswith("new-"):
        with pytest.raises(ServiceValidationError):
            await call(hass, entity, effect="Movie")
        assert not any(packet[:2] == b"\x33\x05" for packet in lamp.written[mark:])
        complete = VideoIntent(
            "movie", capture=CaptureStyle.SMOOTH, saturation=5, sound_effects=True, softness=24, zones=(10, 20, 30, 40)
        )
        assert await device.submit(complete)
        assert lamp.mode is not None and lamp.mode[:2] == bytes([0, 2])
        return
    state = await call(hass, entity, effect="Movie")
    assert state.attributes["effect"] == "Movie"
    assert lamp.mode == bytes.fromhex("000200050118002035004a")
    mode_packets = [packet for packet in lamp.written[mark:] if packet[1] == Domain.colour_mode]
    expected = ["aa0501", "330500", "aa0501"]
    if identity_change == "silent-wifi":
        expected.append("aa0501")
    assert [packet[:3].hex() for packet in mode_packets] == expected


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
    model = resolve_for(MODELS["H605C"], firmware=firmware, hardware="3.02.01", protocol="1/1", wifi_firmware=wifi)
    assert model.video is not None
    assert (VideoSetting.RELATIVE_BRIGHTNESS in model.video.registers) is zones
    assert any(step.read == Read.RELATIVE_BRIGHTNESS and step.optional for step in model.recovery_settings) is zones
    assert (model.video.contract.captures is THREE_STYLES) is third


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
    model = resolve_for(
        MODELS["H605C"],
        firmware=firmware,
        hardware="3.02.01",
        protocol="1/1",
        wifi_firmware=wifi,
        wifi_hardware=hardware,
    )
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
async def test_cold_movie_entry_uses_non_adjustable_zone_defaults(lamp, setup_entry) -> None:
    entry = await setup_entry("H605C")
    device = entry.runtime_data.device
    lamp.mode = None
    lamp.written.clear()
    intent = VideoIntent("movie", whole_screen=False, saturation=37, sound_effects=True, softness=24)
    with pytest.raises(ValueError, match="does not support video relative_brightness"):
        await device.submit(replace(intent, zones=(1, 1, 1, 1)))
    assert not any(packet[0] == 0x33 for packet in lamp.written)
    assert await device.submit(VideoIntent("game"))
    assert lamp.mode == bytes.fromhex("0000013200320000000000")
    lamp.mode = None
    assert await device.submit(replace(intent, saturation=None))
    assert lamp.mode == bytes.fromhex("0000003201180000000000")
    lamp.mode = None
    assert await device.submit(intent)
    assert lamp.mode == bytes.fromhex("0000002501180000000000")
    assert device.state.field("video_inline").confirmed


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H605C"), firmware=b"1.00.11", wifi=(b"1.00.08", b"1.03.30"))],
    indirect=True,
)
async def test_top_softness_is_sent_and_confirmed(lamp, setup_entry) -> None:
    lamp.mode = bytes.fromhex("000001250118000020354a")
    entry = await setup_entry("H605C")
    assert await entry.runtime_data.device.submit(VideoIntent("movie", softness=100))
    assert lamp.mode[5] == 100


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


@pytest.mark.parametrize("flags", [0, 1])
def test_a_switch_notice_leaves_power_to_the_poll(flags: int) -> None:
    notice = frame(0xEE, 0x30, 1, flags)
    ignored = decode(resolve_for(MODELS["H605C"]), notice)
    assert isinstance(ignored, Reply) and not ignored.fields
    reply = decode(resolve_for(MODELS["H6099"]), notice)
    assert isinstance(reply, Reply) and reply.fields["power"] is bool(flags)


@pytest.mark.parametrize(("sku", "puts_white_back"), [("H6099", False), ("H66A0", False), ("H6097", True)])
def test_section_pages_under_a_white_show_as_this_page_reports_them(sku: str, puts_white_back: bool) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    white = decode(model, frame(QUERY_PREFIX, Domain.colour_mode, 0x15, 1, 0x0F, 0xA0))
    page = decode(model, frame(QUERY_PREFIX, Domain.segments, 1, 100, 255, 0, 0, 100, 0, 255, 0, 100, 0, 0, 255))
    assert isinstance(white, Reply) and isinstance(page, Reply)
    state.observe(white.fields, source=Read.COLOUR_MODE)
    state.observe(page.fields, source=Read.SEGMENTS)
    shown = [state.value(("colour", number)) for number in (1, 2, 3)]
    assert shown == ([(255, 213, 161)] * 3 if puts_white_back else [(255, 0, 0), (0, 255, 0), (0, 0, 255)])
