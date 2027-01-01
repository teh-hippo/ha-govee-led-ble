"""Native projector identity, consent and response boundaries."""

import asyncio
from dataclasses import replace

import pytest
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import State
from pytest_homeassistant.common import mock_restore_cache_with_extra_data

from custom_components.ha_govee_led_ble.models.appearance import SettingEdit, SourceEdit
from custom_components.ha_govee_led_ble.models.h6093 import projector
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.upload_terms import UploadTerms
from custom_components.ha_govee_led_ble.protocol.transport import BulkAssembly, uploads
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.intents import (
    PartPower,
    Power,
    Query,
    RunAction,
    Scene,
    SetRegister,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.intents.effects import preset_scene
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.conftest import call
from tests.fake_lamp import frame, lamp_for
from tests.identified import resolve_for

LAMP_SKU = "H6093"
PRODUCT = MODELS[LAMP_SKU]


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1"])
def test_main_power_and_projection_are_separate(protocol: str) -> None:
    model = resolve_for(PRODUCT, protocol=protocol)
    assert frames(model, Power(True)) == [frame(0x33, 1, 1)]
    assert frames(model, PartPower("projection", True)) == [frame(0x33, 0x30, 1, 1)]
    assert frames(model, Query(Read.POWER)) == [frame(0xAA, 1)]
    assert frames(model, Query(Read.PARTS)) == [frame(0xAA, 0x34)]
    power = decode(model, frame(0xAA, 1, 1))
    assert isinstance(power, Reply) and power.fields == {"power": True}
    for flags, enabled in ((0x40, True), (0x2E, False)):
        reply = decode(model, frame(0xAA, 0x34, flags))
        assert isinstance(reply, Reply) and reply.fields["part", 1] is enabled
        assert "power" not in reply.fields
    for overall, projection in ((0, 1), (1, 0)):
        report = decode(model, frame(0xEE, 0x30, 1, overall, projection))
        assert isinstance(report, Reply) and report.fields == {
            "power": bool(overall),
            ("part", 1): bool(projection),
        }
    mode = decode(model, frame(0xAA, 5, 12))
    assert isinstance(mode, Reply) and mode.fields["mode"] == ("appearance", None)
    if protocol == "1/1":
        packets = projector.activate(bytes.fromhex("01 32 00 32 00 32 01 00 64 04 00 01 00 00 ff"))
        assert packets[-1] == frame(0x33, 5, 12)
        assert reply_keys(model, packets)[-2] == ("ack", 0xA3, 12)
        ((_, envelope),) = uploads(packets)
        assert frames(model, Query(Read.APPEARANCE)) == [frame(0xAC, 3, 5, 12)]
        bulk = BulkAssembly()
        assert decode(model, frame(0xAC, 0, 2, 0, 3, 3, 5, envelope[3:15]), bulk) is None
        observed = decode(model, frame(0xAC, 255, envelope[15:18]), bulk)
        assert isinstance(observed, Reply) and observed.fields["appearance"] == envelope[3:18]
    else:
        with pytest.raises(ValueError, match="cannot read"):
            frames(model, Query(Read.APPEARANCE))


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1"])
def test_projector_settings_are_packed_and_laser_is_gated(protocol: str) -> None:
    model = resolve_for(PRODUCT, protocol=protocol)
    for value in (0, 1):
        assert frames(model, SetRegister("projector_pairing", value)) == [frame(0x33, 0x30, 2, value)]
    settings = {
        16: "projector_pairing",
        8: "pairing_prompt",
        32: "quiet_start",
        4: "local_sound_enabled",
        2: "dreamview_laser",
    }
    for mask, name in settings.items():
        status = decode(model, frame(0xAA, 0x34, mask, 10, 128, 18, 100))
        assert isinstance(status, Reply)
        assert status.fields["local_sound"] == 18 and status.fields["local_volume"] == 100
        assert status.fields["local_sound_playback"] == 1
        if name == "dreamview_laser" and protocol != "2/1":
            assert name not in status.fields
            with pytest.raises(ValueError, match="dreamview laser"):
                frames(model, SetRegister("dreamview_laser", 1))
        else:
            assert status.fields[name] == 1
        assert status.fields["part", 1] is False


async def test_main_light_is_power_and_projection_shows_only_when_both_are_on(hass, lamp, setup_entry) -> None:
    lamp.power, lamp.parts = True, [False]
    await setup_entry(LAMP_SKU)
    main, projection = "light.govee_h6093", "light.govee_h6093_projection"

    def shown() -> tuple[str, str]:
        return hass.states.get(main).state, hass.states.get(projection).state

    assert shown() == ("on", "off")
    lamp.written.clear()
    await call(hass, main, "turn_off")
    assert shown() == ("off", "off")
    await call(hass, projection)
    assert shown() == ("on", "on")
    await call(hass, main, "turn_off")
    assert lamp.parts == [True] and shown() == ("off", "off")
    await call(hass, main)
    assert shown() == ("on", "on")
    await call(hass, projection, "turn_off")
    assert lamp.power and shown() == ("on", "off")
    assert [packet for packet in lamp.written if packet[0] == 0x33] == [
        frame(0x33, 1, 0),
        frame(0x33, 1, 1),
        frame(0x33, 0x30, 1, 1),
        frame(0x33, 1, 0),
        frame(0x33, 1, 1),
        frame(0x33, 0x30, 1, 0),
    ]
    lamp.clients[-1].notify(frame(0xEE, 0x30, 1, 0, 1))
    await hass.async_block_till_done()
    assert shown() == ("off", "off")


def test_projector_audio_reports_change_only_the_reported_fields() -> None:
    model = resolve_for(PRODUCT, protocol="1/2")
    volume = decode(model, frame(0xEE, 0x31, 2, 0xFF, 5))
    assert isinstance(volume, Reply) and volume.fields == {"local_volume": -1}
    for selector in (1, 0xFF):
        playback = decode(model, frame(0xEE, 0x31, selector, 0xC0, 254))
        assert isinstance(playback, Reply) and playback.fields == {
            "local_sound": 254,
            "local_sound_playback": 1,
            "bluetooth_speaker": True,
        }


async def test_later_projectors_edit_the_copy_last_written(hass, lamp, setup_entry) -> None:
    lamp.power, lamp.mode = True, b"\x0c"
    entry = await setup_entry(LAMP_SKU)
    assert Read.APPEARANCE not in entry.runtime_data.resolved.reads
    first = bytes.fromhex("01 64 01 5a 01 5a 01 0a 64 01 32 00 02 00 ff 00 00 00 ff")  # unsplit, green and blue
    stars = hass.states.get("light.govee_h6093_stars")
    assert stars.state == "on" and stars.attributes["brightness"] == 255
    lamp.written.clear()
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.govee_h6093_stars"}, blocking=True)
    assert not any(packet.startswith(b"\xac") for packet in lamp.written)
    assert list(uploads(lamp.written))[-1][1][3:22] == b"\x00" + first[1:]
    assert await entry.runtime_data.submit(SourceEdit("aurora", True, 80, (1, 2, 3)))
    edited = bytes.fromhex("00 64 01 5a 01 5a 01 0a 50 01 32 00 01 01 02 03")
    assert list(uploads(lamp.written))[-1][1][3:19] == edited
    await hass.async_block_till_done()
    aurora = hass.states.get("light.govee_h6093_aurora")
    assert aurora.attributes["rgb_color"] == (1, 2, 3)
    assert hass.states.get("light.govee_h6093_stars").state == "off"


async def test_later_projectors_restore_the_newest_copy_when_a_source_saved_a_stale_one(
    hass, lamp, setup_entry
) -> None:
    channels = "01 01 01 02 03 01 01 ff ff ff 01 01 02 03"
    kept = bytes.fromhex("01 32 00 32 00 32 00 00 64 04 00 00" + channels)
    entity = "light.govee_h6093_aurora"
    stale = bytes.fromhex("01 32 00 32 00 32 01 00 64 04 00 00" + channels)
    mock_restore_cache_with_extra_data(
        hass,
        [
            (State("light.govee_h6093_stars", "on"), {"appearance": kept.hex(), "appearance_edits": 2}),
            (State(entity, "on"), {"appearance": stale.hex(), "appearance_edits": 1}),
        ],
    )
    lamp.power, lamp.mode = True, b"\x0c"
    entry = await setup_entry(LAMP_SKU)
    assert hass.states.get(entity).state == "off"
    await entry.runtime_data.submit(SourceEdit("aurora", True, colour=(4, 5, 6)))
    assert list(uploads(lamp.written))[-1][1][3:19] == bytes.fromhex("01 32 00 32 00 32 01 00 64 04 00 00 01 04 05 06")
    assert entry.runtime_data.device.state.remembered["appearance_edits"] == 3


@pytest.mark.parametrize(
    "lamp",
    [
        replace(
            lamp_for(LAMP_SKU),
            model=resolve_for(PRODUCT, protocol="1/1"),
            advertised={0x8803: bytes([0xEC, 0, 1, 1])},
        )
    ],
    indirect=True,
)
async def test_source_edits_use_only_fresh_appearance_and_preserve_sibling(
    hass, lamp, setup_entry, monkeypatch
) -> None:
    lamp.power, lamp.mode = True, b"\x0c"
    current = bytes.fromhex("01 20 01 32 00 32 01 00 55 04 00 01 04 08 0f bb cc")
    original = lamp.handle

    def respond(client, packet):
        nonlocal current
        original(client, packet)
        if packet.startswith(b"\xac\x03") and current:
            client.notify(frame(0xAC, 0, 2, 0, len(current) - 12, 3, 5, current[:12]))
            client.notify(frame(0xAC, 255, current[12:]))
        if packet == frame(0x33, 5, 12):
            current = list(uploads(lamp.written))[-1][1][3:20]

    monkeypatch.setattr(lamp, "handle", respond)
    entry = await setup_entry(LAMP_SKU)
    assert Read.APPEARANCE in entry.runtime_data.resolved.reads
    assert not any(packet[0] == 0xA3 for packet in lamp.written)
    lamp.written.clear()
    await hass.services.async_call("light", "turn_off", {"entity_id": "light.govee_h6093_stars"}, blocking=True)
    assert current == bytes.fromhex("00 20 01 32 00 32 01 00 55 04 00 01 04 08 0f bb cc")
    assert await entry.runtime_data.submit(SourceEdit("aurora", True, 80, (1, 2, 3)))
    assert current == bytes.fromhex("00 20 01 32 00 32 01 00 50 04 00 01 01 02 03 bb cc")
    async with lamp.pause_poll(entry.runtime_data.device):
        level = asyncio.create_task(entry.runtime_data.submit(SourceEdit("aurora", True, brightness=40)))
        colour = asyncio.create_task(entry.runtime_data.submit(SourceEdit("aurora", True, colour=(4, 5, 6))))
        await asyncio.sleep(0)
    assert all(await asyncio.gather(level, colour))
    assert current == bytes.fromhex("00 20 01 32 00 32 01 00 28 04 00 01 04 05 06 bb cc")
    assert hass.states.get("light.govee_h6093_aurora_waves") is None
    assert hass.states.get("select.govee_h6093_aurora_channels") is None
    assert hass.states.get("number.govee_h6093_blink_speed").state == STATE_UNAVAILABLE  # the stars are off
    await call(hass, "number.govee_h6093_aurora_flow_rate", "set_value", domain="number", value=0)
    assert current == bytes.fromhex("00 20 01 32 00 32 01 00 28 04 00 01 04 05 06 bb cc")
    gappy = bytes.fromhex("01 20 01 32 00 32 01 05 28 04 00 03 00 00 00 04 05 06 07 08 09")
    assert projector.edit(gappy, SettingEdit("flicker_speed", 7)) == bytes.fromhex(
        "01 20 01 07 00 32 01 05 28 04 00 03 04 05 06 07 08 09 00 00 00"
    )  # black colours go last
    assert projector.edit(gappy[:-1], SettingEdit("flicker_speed", 7)) == bytes.fromhex(
        "01 20 01 07 00 32 01 05 28 04 00 01 04 05 06"
    )  # a report cut short keeps its whole lit colours
    current = b""
    lamp.written.clear()
    with pytest.raises(UnansweredError, match="live appearance"):
        await entry.runtime_data.submit(SourceEdit("stars", True))
    assert not any(packet[0] in (0x33, 0xA3) for packet in lamp.written)
    state = entry.runtime_data.device.state
    assert state.reported(Read.APPEARANCE.value) is not None
    held = state.reported(Read.APPEARANCE.value)
    await entry.runtime_data.submit(Scene("emerald aurora"))
    assert state.reported(Read.APPEARANCE.value) == held
    lamp.written.clear()  # the lamp gives no look while the scene runs: the one held is edited and started
    assert hass.states.get("light.govee_h6093_stars").state == "off"
    assert await entry.runtime_data.submit(SourceEdit("stars", True))
    assert list(uploads(lamp.written))[-1][1][3:20] == b"\x01" + held[1:]
    assert frame(0x33, 5, 12) in lamp.written


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1"])
async def test_look_controls_work_during_a_scene_and_effect_off_starts_the_look(
    hass, lamp, setup_entry, monkeypatch, protocol
) -> None:
    current = bytes.fromhex("01 20 01 32 00 32 01 00 55 04 00 01 04 08 0f")
    original = lamp.handle

    def respond(client, packet):
        nonlocal current
        original(client, packet)
        if packet.startswith(b"\xac\x03"):
            client.notify(frame(0xAC, 0, 2, 0, len(current) - 12, 3, 5, current[:12]))
            client.notify(frame(0xAC, 255, current[12:]))
        if protocol == "1/1" and packet == frame(0x33, 5, 12):
            current = list(uploads(lamp.written))[-1][1][3:18]

    lamp.model = resolve_for(PRODUCT, protocol=protocol)
    lamp.advertised = {0x8803: bytes([0xEC, 0, *map(int, protocol.split("/"))])}
    monkeypatch.setattr(lamp, "handle", respond)
    lamp.power, lamp.mode = True, b"\x04\x00\x00"
    entry = await setup_entry(LAMP_SKU)
    entry.runtime_data.async_update_listeners()  # a later controller's copy is loaded with the lights
    await hass.async_block_till_done()
    for entity in ("light.govee_h6093_stars", "switch.govee_h6093_blink", "number.govee_h6093_aurora_flow_rate"):
        assert hass.states.get(entity).state != STATE_UNAVAILABLE
    lamp.written.clear()
    await call(hass, "light.govee_h6093", "turn_on", domain="light", effect="off")
    ((_, envelope),) = uploads(lamp.written)
    if protocol == "1/1":
        assert envelope[3:18] == current
    else:
        assert envelope[3:].rstrip(b"\x00") == bytes.fromhex("01 64 01 5a 01 5a 01 0a 64 01 32 00 02 00ff00 0000ff")
    assert frame(0x33, 5, 12) in lamp.written
    assert entry.runtime_data.device.state.reported("mode") == ("appearance", None)

    await entry.runtime_data.submit(Scene("emerald aurora"))
    lamp.written.clear()
    await call(hass, "number.govee_h6093_aurora_flow_rate", "set_value", domain="number", value=20)
    ((_, envelope),) = uploads(lamp.written)
    assert envelope[3 + 7] == 20 and frame(0x33, 5, 12) in lamp.written


async def test_later_projectors_edit_each_setting_and_keep_both_colour_layouts(hass, lamp, setup_entry) -> None:
    lamp.power, lamp.mode = True, b"\x0c"
    entry = await setup_entry(LAMP_SKU)

    async def sent(domain: str, name: str, service: str, **data: object) -> bytes:
        await call(hass, f"{domain}.govee_h6093_{name}", service, domain=domain, **data)
        ((_, envelope),) = uploads(lamp.written)
        lamp.written.clear()
        return envelope[3:].rstrip(b"\x00")

    def shown(domain: str, name: str) -> str:
        return hass.states.get(f"{domain}.govee_h6093_{name}").state

    lamp.written.clear()
    green_blue, white = "00 ff 00 00 00 ff", "ff ff ff"
    wire = bytes.fromhex
    body = await sent("switch", "blink", "turn_off")
    assert body.startswith(wire("01 64 00 5a 01 5a 01 0a 64 01 32 00 02" + green_blue))
    assert shown("number", "blink_speed") == STATE_UNAVAILABLE
    await sent("number", "orbit_speed", "set_value", value=1)
    await sent("switch", "orbit", "turn_off")
    await sent("number", "aurora_flow_rate", "set_value", value=20)
    await sent("number", "aurora_change_speed", "set_value", value=70)
    body = await sent("select", "aurora_change_mode", "select_option", option="rainbow")
    assert body.startswith(wire("01 64 00 5a 00 01 01 14 64 04 46 00 02" + green_blue))
    assert shown("light", "aurora_waves") == STATE_UNAVAILABLE
    head = "01 64 00 5a 00 01 01 14 64 04 46"
    body = await sent("select", "aurora_channels", "select_option", option="split")
    assert body.startswith(wire(f"{head} 01 01 02 {green_blue} 01 01 {white}"))
    body = await sent("light", "aurora_flows", "turn_on", rgb_color=(1, 2, 3))
    assert body.startswith(wire(f"{head} 01 01 02 {green_blue} 01 01 01 02 03"))
    body = await sent("light", "aurora_waves", "turn_off")
    assert body.startswith(wire(f"{head} 01 00 02 {green_blue} 01 01 01 02 03"))
    assert shown("light", "aurora_waves") == "off"
    with pytest.raises(ValueError, match="each split channel"):
        await entry.runtime_data.submit(SourceEdit("aurora", True, colour=(4, 5, 6)))
    body = await sent("select", "aurora_channels", "select_option", option="unified")
    assert body.startswith(wire(f"{head} 00 02 {green_blue}"))
    body = await sent("select", "aurora_channels", "select_option", option="split")
    assert body.startswith(wire(f"{head} 01 00 02 {green_blue} 01 01 01 02 03"))


@pytest.mark.parametrize("track", [0, 255])
@pytest.mark.parametrize("playing", [0, 1])
async def test_playback_refuses_invalid_fresh_track(lamp, setup_entry, track, playing) -> None:
    lamp.track = 9
    entry = await setup_entry(LAMP_SKU)
    lamp.track = track
    lamp.written.clear()
    with pytest.raises(UnansweredError, match="local sound playback depends on"):
        await entry.runtime_data.submit(SetRegister("local_sound_playback", playing))
    assert frame(0xAA, 0x34) in lamp.written
    assert not any(packet.startswith(b"\x33\x31") for packet in lamp.written)


async def test_manual_track_requires_fresh_speaker_status(lamp, setup_entry) -> None:
    entry = await setup_entry(LAMP_SKU)
    lamp.bluetooth_speaker = True
    lamp.drop[0x34] = 1
    lamp.written.clear()
    with pytest.raises(UnansweredError):
        await entry.runtime_data.submit(SetRegister("local_sound", 2))
    assert frame(0xAA, 0x34) in lamp.written
    assert not any(packet[0] == 0x33 for packet in lamp.written)


async def test_speaker_blocks_manual_track_and_resume_but_not_pause(lamp, setup_entry) -> None:
    lamp.track = 9
    entry = await setup_entry(LAMP_SKU)
    lamp.bluetooth_speaker = True
    lamp.written.clear()
    for intent in (SetRegister("local_sound", 2), SetRegister("local_sound_playback", 1)):
        with pytest.raises(RejectedError, match="speaker"):
            await entry.runtime_data.submit(intent)
    assert not any(packet.startswith(b"\x33\x31") for packet in lamp.written)
    assert await entry.runtime_data.submit(SetRegister("local_sound_playback", 0))
    assert frame(0x33, 0x31, 0, 9) in lamp.written


async def test_unanswered_sound_enable_does_not_start_track(lamp, setup_entry, monkeypatch) -> None:
    entry = await setup_entry(LAMP_SKU)
    handle = lamp.handle

    def drop_enable(client, packet):
        if packet.startswith(b"\x33\x30\x06"):
            lamp.written.append(packet)
        else:
            handle(client, packet)

    monkeypatch.setattr(lamp, "handle", drop_enable)
    lamp.written.clear()
    with pytest.raises(UnansweredError):
        await entry.runtime_data.submit(SetRegister("local_sound_enabled", 1))
    assert [packet for packet in lamp.written if packet[0] == 0x33] == [frame(0x33, 0x30, 6, 1)]


async def test_sound_enable_starts_first_track_only_when_enabling(lamp, setup_entry) -> None:
    lamp.track = 9
    entry = await setup_entry(LAMP_SKU)
    lamp.written.clear()
    for enabled in (1, 0):
        assert await entry.runtime_data.submit(SetRegister("local_sound_enabled", enabled))
    assert [packet for packet in lamp.written if packet[0] == 0x33] == [
        frame(0x33, 0x30, 6, 1),
        frame(0x33, 0x31, 1, 1),
        frame(0x33, 0x30, 6, 0),
    ]


async def test_projector_audio_uses_fresh_track_and_confirms_settings(hass, lamp, setup_entry) -> None:
    entry = await setup_entry(LAMP_SKU)
    submit = entry.runtime_data.submit
    volume = "number.govee_h6093_speaker_volume"
    lamp.volume = 255
    await entry.runtime_data.device.link.release()
    await entry.runtime_data.async_refresh()
    assert float(hass.states.get(volume).state) == 255
    for register, value in (("local_volume", 101), ("local_volume", 0), ("local_sound", 254)):
        with pytest.raises(ValueError, match="does not accept"):
            frames(entry.runtime_data.resolved, SetRegister(register, value))
    for register, value in (("local_volume", 100), ("local_sound", 18), ("quiet_start", 1)):
        assert await submit(SetRegister(register, value))
    assert float(hass.states.get(volume).state) == 100
    assert lamp.track == 18 and lamp.playing and lamp.volume == 100
    lamp.track = 254
    assert await submit(SetRegister("local_sound_playback", 0))
    assert frame(0x33, 0x31, 0, 254) in lamp.written
    assert not lamp.playing and not lamp.power
    assert await submit(SetRegister("local_sound_playback", 1))
    assert frame(0x33, 0x31, 1, 254) in lamp.written
    lamp.ignore_writes = True
    assert not await submit(SetRegister("local_sound", 2))


@pytest.mark.parametrize("subtype", [12, 88])
def test_projector_upload_verdict_uses_subtype_status_byte(subtype: int) -> None:
    model = resolve_for(PRODUCT, protocol="2/1")
    for status in (0, 1):
        packet = frame(0xA3, subtype, 1 - status, status)
        verdict = decode(model, packet)
        assert isinstance(verdict, Ack) and verdict.ok is (status == (0 if subtype == 12 else 1))
        assert decode(model, packet[:-1]) is None
    assert decode(model, frame(0xA3, 5)) is None


def test_projector_scene_upload_strips_marker_before_selection() -> None:
    model = resolve_for(PRODUCT, protocol="2/1")
    assert model.scenes is not None
    for name, scene in model.scenes.by_name.items():
        packets = frames(model, Scene(name))
        start, sound = packets[-1][:5], packets[-1][5]
        assert start == bytes((0x33, 5, 4)) + scene.code.to_bytes(2, "little")
        assert sound <= 18 and not any(packets[-1][6:19])
        if scene.code == 99:
            assert len(packets) == 1
        else:
            ((_, envelope),) = uploads(packets)
            assert envelope[2:6] == b"\x58" + scene.param[1:4]


@pytest.mark.parametrize("result", ["refused", "unanswered"])
async def test_projector_catalogue_requires_upload_verdict(lamp, setup_entry, result) -> None:
    entry = await setup_entry(LAMP_SKU)
    lamp.uploads = result
    lamp.written.clear()
    with pytest.raises(RejectedError if result == "refused" else UnansweredError):
        await entry.runtime_data.submit(Scene("emerald aurora"))
    assert any(packet[0] == 0xA3 for packet in lamp.written)
    assert not any(packet.startswith(b"\x33\x05") for packet in lamp.written)


@pytest.mark.parametrize(("response", "error"), [(frame(0x33, 5, 1), RejectedError), (None, UnansweredError)])
async def test_projector_catalogue_requires_activation_ack(lamp, setup_entry, monkeypatch, response, error) -> None:
    entry = await setup_entry(LAMP_SKU)
    state = entry.runtime_data.device.state
    previous = state.reported("mode")
    handle = lamp.handle

    def fail_activation(client, packet):
        if not packet.startswith(b"\x33\x05\x04"):
            handle(client, packet)
            return
        lamp.written.append(packet)
        if response is not None:
            client.notify(response)

    monkeypatch.setattr(lamp, "handle", fail_activation)
    lamp.written.clear()
    scene = Scene("emerald aurora")
    with pytest.raises(error):
        await entry.runtime_data.submit(scene)
    assert [p for p in lamp.written if p[0] == 0xA3 or p.startswith(b"\x33\x05")] == frames(
        entry.runtime_data.resolved, scene
    )
    assert state.reported("mode") == previous
    assert not state.field("mode").pending
    armed = [
        event
        for event in entry.runtime_data.device.link.trace.snapshot()["events"]
        if event["event"] == "waiter_armed" and event.get("command") == "Scene"
    ]
    assert [(event["prefix"], event["stage"]) for event in armed] == [(0xA3, "upload"), (0x33, "activation")]


async def test_projector_catalogue_waits_before_activation_as_before_upload(lamp, setup_entry, monkeypatch) -> None:
    entry = await setup_entry(LAMP_SKU)
    interval = 0.05
    written: list[tuple[float, bytes]] = []
    lamp.on_write = lambda packet: written.append((asyncio.get_running_loop().time(), packet))
    monkeypatch.setattr(intents, "upload_terms", lambda m, intent: UploadTerms("status", interval))
    await entry.runtime_data.submit(Scene("emerald aurora"))
    gaps = [
        ("activation" if packet[0] == 0x33 else "upload", now - written[index - 1][0])
        for index, (now, packet) in enumerate(written)
        if index and (packet[0] == 0xA3 or packet.startswith(b"\x33\x05"))
    ]
    assert {kind for kind, _ in gaps} == {"upload", "activation"}
    assert all(gap >= interval for _, gap in gaps), gaps


@pytest.mark.parametrize("response", [frame(0xA3, 0x58), frame(0xA3, 12)[:-1]])
async def test_wrong_or_truncated_verdict_cannot_activate(lamp, setup_entry, monkeypatch, response) -> None:
    entry = await setup_entry(LAMP_SKU)
    handle = lamp.handle
    lamp.uploads = "unanswered"

    def wrong_verdict(client, packet):
        handle(client, packet)
        if packet.startswith(b"\xa3\xff"):
            client.notify(response)

    monkeypatch.setattr(lamp, "handle", wrong_verdict)
    with pytest.raises(UnansweredError):
        await entry.runtime_data.submit(SourceEdit("aurora", True, 80, (1, 2, 3)))
    assert frame(0x33, 5, 12) not in lamp.written


@pytest.mark.parametrize(("protocol", "offered"), [("1/1", False), ("1/2", True), ("2/1", True)])
def test_later_controllers_disconnect_the_speaker(protocol: str, offered: bool) -> None:
    model = resolve_for(PRODUCT, protocol=protocol)
    assert (model.action("disconnect_speaker") is not None) is offered
    if offered:
        assert frames(model, RunAction("disconnect_speaker")) == [frame(0x33, 0x33)]


async def test_disconnect_speaker_button_works_while_a_speaker_is_connected(hass, setup_entry, lamp) -> None:
    button = "button.govee_h6093_disconnect_speaker"
    entry = await setup_entry(LAMP_SKU)
    assert hass.states.get(button).state == STATE_UNAVAILABLE
    lamp.bluetooth_speaker = True
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    lamp.written.clear()
    await call(hass, button, "press", domain="button")
    assert frame(0x33, 0x33) in lamp.written


def test_projector_stars_require_brightness_not_colour() -> None:
    appearance = bytes.fromhex("0000 0032 0032 0100640400 010000ff")
    with pytest.raises(ValueError, match="no colour palette"):
        projector.edit(appearance, SourceEdit("stars", True, colour=(1, 2, 3)))
    with pytest.raises(ValueError, match="explicit projector source brightness"):
        projector.edit(appearance, SourceEdit("stars", True))
    bright = b"\x01\x65" + appearance[2:]
    assert projector.observed(bright)["stars"] is True
    with pytest.raises(ValueError, match="invalid projector appearance"):
        projector.edit(bright, SourceEdit("aurora", False))
    changed = projector.edit(appearance, SourceEdit("stars", True, brightness=50))
    assert changed == b"\x01\x32" + appearance[2:]


@pytest.mark.parametrize(
    ("palette", "rgb"),
    [
        (b"\x00", None),
        (b"\x09" + bytes.fromhex("010203") * 9, None),
        (bytes.fromhex("03 000000 040506 07"), (4, 5, 6)),
        (bytes.fromhex("ff 010203"), None),
    ],
)
def test_projector_observes_source_flags_independently_of_levels_and_palette(palette, rgb) -> None:
    appearance = bytes.fromhex("0200 0032 0032 01ff00feff") + palette
    observed = projector.observed(appearance)
    assert observed["stars"] and observed["aurora"]
    assert observed["star_brightness"] == observed["aurora_brightness"] == 0
    assert observed["aurora_rgb"] == rgb
    assert observed["appearance"] == appearance
    assert not projector.observed(b"\xff" + appearance[1:])["stars"]
    reported = bytes.fromhex("0132 0032 0032 0100640400") + palette
    if rgb:  # cut short after a whole colour, which is kept
        assert projector.edit(reported, SourceEdit("stars", False)) == bytes.fromhex(
            "0032 0032 0032 0100640400 01040506"
        )
    else:
        with pytest.raises(ValueError, match="invalid projector appearance"):
            projector.edit(reported, SourceEdit("stars", False))


@pytest.mark.parametrize("protocol", ["1/1", "1/2", "2/1"])
def test_a_scene_starts_with_its_linked_sound(protocol: str) -> None:
    model = resolve_for(PRODUCT, protocol=protocol)
    assert model.scenes is not None
    starts = {scene.code: frames(model, Scene(key))[-1] for key, scene in model.scenes.by_name.items()}
    assert starts[8647] == frame(0x33, 5, 4, 0xC7, 0x21, 5)
    assert starts[8717] == frame(0x33, 5, 4, 0x0D, 0x22, 16)
    assert sum(sent[5] != 0 for sent in starts.values()) == 30


def test_a_scene_kept_on_the_button_keeps_its_sound() -> None:
    model = resolve_for(PRODUCT, protocol="1/1")
    assert model.scenes is not None
    forest = next(key for key, scene in model.scenes.by_name.items() if scene.code == 8647)
    assert model.device_presets is not None
    (record,), sent = model.device_presets.add((), preset_scene(model, forest))
    assert record.description == {"type": "scene", "scene_code": 8647, "music_code": 5}
    assert sent[0] == bytes.fromhex("a3000105 0b01c72105 053c000216 000a000101 69".replace(" ", ""))
