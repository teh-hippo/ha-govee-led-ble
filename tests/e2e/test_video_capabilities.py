"""An HVIDEO through HA: both command languages, video, scenes by firmware, and power only without a protocol ID."""

from dataclasses import replace
from typing import Any

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import State
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import restore_state
from pytest_homeassistant.common import mock_restore_cache_with_extra_data
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD, DOMAIN
from custom_components.ha_govee_led_ble.models.authoring import video_template
from custom_components.ha_govee_led_ble.models.vocab import outcomes
from custom_components.ha_govee_led_ble.protocol.transport import (
    A1_PREFIX,
    A3_PREFIX,
    COMMAND_PREFIX,
    QUERY_PREFIX,
    REPORT_PREFIX,
)
from tests.conftest import call, govee_entry, setup_loaded
from tests.fake_lamp import HEALTHY, Domain, Lamp, Speaks, frame
from tests.lamps import HVIDEO as MODEL
from tests.studio_client import apply_custom_effect, cancel, live, saved, ws

ENTITY = "light.govee_hvideo"
NAME = "ihoment_HVIDEO_EEFF"
# Manufacturer data keyed as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code.
WIFI = (b"1.00.30", b"1.03.00")
STANDARD_PROTOCOL = {0x8803: bytes.fromhex("ec000201")}
UPLOADS = Speaks(MODEL, NAME, b"1.10.04", b"3.02.01", "segments", 4, STANDARD_PROTOCOL, wifi=WIFI)
NO_UPLOADS = Speaks(MODEL, NAME, b"1.05.00", b"3.00.00", "segments", 4, STANDARD_PROTOCOL, wifi=WIFI)
EARLY_PROTOCOL = {0x8803: bytes.fromhex("ec000101")}
EARLY = Speaks(MODEL, NAME, b"1.06.00", b"1.00.05", "colour_segments", 4, EARLY_PROTOCOL, early=True, wifi=WIFI)
EARLY_UPLOADS = Speaks(MODEL, NAME, b"1.06.01", b"1.00.05", "colour_segments", 4, EARLY_PROTOCOL, early=True, wifi=WIFI)
# Broadcast version 0 carries no protocol ID, so which language the lamp speaks is unknown.
UNKNOWN = Speaks(
    MODEL, NAME, b"1.10.04", b"3.02.01", "colour_segments", 4, {0x8800: bytes.fromhex("ec000201")}, wifi=WIFI
)
EARLY_BRIGHTNESS_50 = 136  # the register for 50 %
EARLY_STATIC_COLOUR, EARLY_MUSIC = 0x0B, 0x0C
MULTI = 0x05  # the opcode carrying mode selectors
ADDR = "aabbccddeeff"
CAMERA_ROWS = {
    ("select", f"{ADDR}_strip_direction"),
    ("select", f"{ADDR}_camera_position"),
    ("select", f"{ADDR}_gradient"),
    ("sensor", f"{ADDR}_camera_status"),
}
ANTICLOCKWISE = 1
NEVER = 10**6  # replies dropped: the lamp never answers
MOVIE = video_template(max(outcomes(MODEL), key=lambda m: len(m.video_settings)), "movie")
MOVIE_SELECTOR = 0  # the video mode sub-command
DETAIL_REPORT, LIGHT_STATUS = 0x30, 0x01  # lamp_reports.ksy
MEMBERS_REPORT, DREAMVIEW_REPORT, DREAMVIEW_SWITCH = 0x40, 0x60, 0x01
PART, MOVIE_CONTENT = 1, 1  # dreamview.ksy sample
# The untouched Movie template on the wire: mode, every zone at 100 %, blank screen off (white balance left unset).
MOVIE_FRAMES = ("3305000100320032", "33ae010464646464", "33a90a0600020a007800")


def _lamps(*speaks: Speaks) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("lamp", speaks, indirect=True, ids=lambda s: s.firmware.decode())


@_lamps(UPLOADS, NO_UPLOADS)
async def test_video_modes_are_the_default_effects_and_run(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL)
    assert {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)} == {
        Domain.segments
    }
    assert hass.states.get(ENTITY).attributes["effect_list"] == ["off", "Game", "Movie"]

    state = await call(hass, ENTITY, effect="Game")

    assert lamp.mode is not None and lamp.mode[0] == 0  # the video selector
    assert state.attributes["effect"] == "Game"
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize(
    ("lamp", "listed", "missing"),
    [
        pytest.param(UPLOADS, "Dracarys", None, id="uploads"),
        pytest.param(NO_UPLOADS, "Breathe", "Dracarys", id="selector-only"),
    ],
    indirect=["lamp"],
)
async def test_scenes_follow_the_firmware(hass, setup_entry, lamp: Lamp, listed: str, missing: str | None) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL, effect_categories=["scenes"])
    effects = hass.states.get(ENTITY).attributes["effect_list"]
    assert listed in effects and missing not in effects

    state = await call(hass, ENTITY, effect=listed)

    assert state.attributes["effect"] == listed
    assert "unconfirmed_state_fields" not in state.attributes


@_lamps(NO_UPLOADS)
async def test_an_effect_this_lamp_does_not_take_is_refused_before_anything_is_sent(hass, setup_entry, lamp) -> None:
    await setup_loaded(setup_entry, MODEL, effect_categories=["scenes"])
    before = len(lamp.written)

    with pytest.raises(ServiceValidationError):
        await call(hass, ENTITY, effect="Dracarys")  # another identity of the model plays it

    assert not lamp.power
    assert not [data for data in lamp.written[before:] if data[0] == COMMAND_PREFIX]


@_lamps(EARLY, EARLY_UPLOADS)
async def test_the_early_language_drives_the_light(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL)
    assert {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)} == {
        Domain.colour_segments
    }

    state = await call(hass, ENTITY, brightness=128)  # 50 %
    assert (lamp.brightness, state.attributes["brightness"]) == (EARLY_BRIGHTNESS_50, 128)

    mark = len(lamp.written)
    state = await call(hass, ENTITY, rgb_color=(255, 0, 0))
    selectors = [data[2] for data in lamp.written[mark:] if data[:2] == bytes((COMMAND_PREFIX, MULTI))]
    assert selectors == [EARLY_STATIC_COLOUR]
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}
    assert state.attributes["rgb_color"] == (255, 0, 0)
    assert "unconfirmed_state_fields" not in state.attributes


@pytest.mark.parametrize(
    ("lamp", "selector"),
    [
        pytest.param(EARLY_UPLOADS, 401, id="early"),
        pytest.param(UPLOADS, 403, id="standard"),
    ],
    indirect=["lamp"],
)
async def test_layered_effects_use_the_resolved_scene_selector(
    hass, setup_entry, lamp: Lamp, hass_ws_client, selector: int
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    content = {"kind": "layered", "layers": [device["catalogue"]["layered"]["default_layer"]]}

    result = await live(client, entry, 1, content)

    assert result["success"], result
    await hass.async_block_till_done()
    assert lamp.mode is not None
    assert int.from_bytes(lamp.mode[1:], "little") == selector
    await cancel(client)


@pytest.mark.parametrize(
    ("lamp", "transfer"),
    [
        pytest.param(EARLY_UPLOADS, A1_PREFIX, id="early"),
        pytest.param(UPLOADS, A3_PREFIX, id="standard"),
    ],
    indirect=["lamp"],
)
async def test_combined_palette_requires_destination_consent_and_uses_the_command_language_transfer(
    hass, setup_entry, lamp: Lamp, hass_ws_client, transfer: int
) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert device["catalogue"]["destinations"]["palette_combined"] == {"min": 1, "max": 240}
    content = {
        "kind": "palette_combined",
        "effects": [{"family": 0, "variant": 0}],
        "speed": 50,
        "palette": [[255, 0, 0]],
    }
    consent = {
        "config_entry_id": entry.entry_id,
        "destination": 1,
        "minimum": 1,
        "maximum": 240,
        "overwrite_confirmed": True,
    }

    mark = len(lamp.written)
    bare = await live(client, entry, 1, content, diy_code=consent["destination"])
    rejected = await live(client, entry, 2, content, diy_destination_consent={**consent, "maximum": 239})
    accepted = await live(client, entry, 3, content, diy_destination_consent=consent)

    assert bare["error"]["code"] == "unsupported_model"
    assert rejected["error"]["code"] == "unsupported_model"
    assert accepted["success"], accepted
    await hass.async_block_till_done()
    assert {frame[0] for frame in lamp.written[mark:] if frame[0] in (A1_PREFIX, A3_PREFIX)} == {transfer}
    await cancel(client)


@pytest.mark.parametrize(
    ("lamp", "scenes"),
    [
        pytest.param(EARLY, ["Breathe"], id="selector-only"),
        pytest.param(EARLY_UPLOADS, ["Dracarys", "Awaken C"], id="uploads"),  # two scenes behind one selector
    ],
    indirect=["lamp"],
)
async def test_early_music_and_scenes_run_and_read_back(hass, setup_entry, lamp: Lamp, scenes: list[str]) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL, effect_categories=["scenes", "reactive"])

    state = await call(hass, ENTITY, effect="Energetic")
    assert lamp.mode is not None and lamp.mode[0] == EARLY_MUSIC
    assert state.attributes["effect"] == "Energetic"

    for scene in scenes:
        state = await call(hass, ENTITY, effect=scene)
        assert state.attributes["effect"] == scene
        assert "unconfirmed_state_fields" not in state.attributes


@_lamps(UNKNOWN)
async def test_a_lamp_without_a_protocol_id_is_power_only(hass, setup_entry, lamp: Lamp) -> None:
    await setup_loaded(setup_entry, MODEL)
    state = hass.states.get(ENTITY)
    assert state.attributes["supported_color_modes"] == [ColorMode.ONOFF]
    assert "effect_list" not in state.attributes

    assert (await call(hass, ENTITY)).state == STATE_ON
    await hass.services.async_call("light", "turn_off", {"entity_id": ENTITY}, blocking=True)
    assert hass.states.get(ENTITY).state == STATE_OFF and not lamp.power


@_lamps(UPLOADS)
async def test_a_video_profile_sets_the_mode_and_its_settings(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    settings = device["catalogue"]["video"]["settings"]
    assert settings == [
        {
            "id": "capture_region",
            "label": "Capture region",
            "kind": "scalar",
            "fields": [
                {
                    "key": "full_screen",
                    "label": "Capture area",
                    "section": "general",
                    "control": {
                        "kind": "select",
                        "default": True,
                        "options": [
                            {"value": True, "label": "Full screen"},
                            {"value": False, "label": "Part screen"},
                        ],
                    },
                }
            ],
            "blank_screen_policy": None,
        },
        {
            "id": "sound_effects",
            "label": "Sound effects",
            "kind": "scalar",
            "fields": [
                {
                    "key": "sound_effects",
                    "label": "Sound effects",
                    "section": "general",
                    "control": {"kind": "switch", "default": False},
                },
                {
                    "key": "sound_effects_softness",
                    "label": "Softness",
                    "section": "general",
                    "when_true": "sound_effects",
                    "control": {"kind": "number", "default": 50, "min": 1, "max": 100},
                },
            ],
            "blank_screen_policy": None,
        },
        {
            "id": "blank_screen",
            "label": "Blank screen",
            "kind": "scalar",
            "fields": [
                {
                    "key": "blank_screen",
                    "label": "Blank screen",
                    "section": "general",
                    "control": {"kind": "switch", "default": False},
                }
            ],
            "blank_screen_policy": {
                "default_detection": 2,
                "default_low_brightness_seconds": 10,
                "default_same_tone_seconds": 120,
                "duration_min": 0,
                "duration_max": 65535,
            },
        },
        {
            "id": "saturation",
            "label": "Saturation",
            "kind": "scalar",
            "fields": [
                {
                    "key": "saturation",
                    "label": "Saturation",
                    "section": "image",
                    "control": {"kind": "number", "default": 50, "min": 0, "max": 100},
                }
            ],
            "blank_screen_policy": None,
        },
        {
            "id": "white_balance",
            "label": "White balance",
            "kind": "scalar",
            "fields": [
                {
                    "key": "white_balance_position",
                    "label": "White balance",
                    "section": "image",
                    "control": {
                        "kind": "number",
                        "default": 10,
                        "min": 1,
                        "max": 20,
                        "endpoints": ["Cool", "Warm"],
                    },
                }
            ],
            "blank_screen_policy": None,
        },
        {
            "id": "relative_brightness",
            "label": "Relative brightness",
            "kind": "zones",
            "key": "relative_brightness",
            "zones": ["left", "top", "right", "bottom"],
            "min": 1,
            "max": 100,
            "default": 100,
        },
    ]
    assert "video_control_states" not in device
    await saved(client, "Film night", MOVIE)

    mark = len(lamp.written)
    record = await apply_custom_effect(hass, ENTITY, effect="film night")

    sent = [frame.hex() for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert [frame[: len(expected)] for frame, expected in zip(sent, MOVIE_FRAMES, strict=True)] == list(MOVIE_FRAMES)
    assert (record["phase"], record["target_mode"]) == ("confirmed", "video")
    assert hass.states.get(ENTITY).attributes["effect"] == "Film night"

    await saved(client, "Warm film", {**MOVIE, "white_balance_position": 17})
    mark = len(lamp.written)
    await apply_custom_effect(hass, ENTITY, effect="warm film")
    sent = [frame.hex() for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert any(frame.startswith("33a900030110") for frame in sent)


@pytest.mark.parametrize(
    ("lamp", "supported"),
    [
        (replace(UPLOADS, wifi=(b"1.00.29", b"1.03.00")), {"white_balance"}),
        (replace(UPLOADS, wifi=(b"1.00.33", b"1.04.00")), {"white_balance"}),
        (replace(UPLOADS, wifi=(b"1.00.22", b"1.03.00")), set()),
    ],
    indirect=["lamp"],
    ids=["older-wifi-firmware", "other-wifi-hardware", "oldest-wifi-firmware"],
)
async def test_the_wifi_chip_decides_the_video_registers(
    hass, setup_entry, lamp: Lamp, hass_ws_client, supported: set[str]
) -> None:
    await setup_loaded(setup_entry, MODEL)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    settings = {setting["id"] for setting in device["catalogue"]["video"]["settings"]}
    registers = {"white_balance", "relative_brightness", "blank_screen"}
    assert settings & registers == supported


async def _observed(hass, hass_client, entry) -> dict[str, Any]:
    fields = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]["fields"]
    return {key: field["observed"] for key, field in fields.items() if key.startswith("dreamview")}


@_lamps(UPLOADS)
async def test_dreamview_is_read_with_the_settings_and_switched_by_its_service(
    hass, hass_client, setup_entry, lamp: Lamp
) -> None:
    lamp.dreamview |= {
        Domain.dreamview_saturation: bytes([80]),
        Domain.dreamview_sample: bytes([PART, MOVIE_CONTENT]),
        Domain.dreamview_members: bytes([1]).ljust(10, b"\0"),
        Domain.dreamview_brightness: bytes([100, 60]),
    }
    entry = await setup_entry(MODEL.sku, title="Govee HVIDEO")
    observed = await _observed(hass, hass_client, entry)
    assert observed["dreamview"] is False
    assert observed["dreamview_saturation"] == 80
    assert observed["dreamview_sample"] == ["part", "movie"]
    assert observed["dreamview_same_brightness"] is False
    assert observed["dreamview_members"][:2] == [1, 0]
    assert observed["dreamview_brightness"][:2] == [100, 60]

    await hass.services.async_call(
        DOMAIN, "set_dreamview_switch", {"entity_id": ENTITY, "enabled": True}, blocking=True
    )
    assert lamp.dreamview[Domain.dreamview] == b"\x01"
    lamp.power = True
    await entry.runtime_data.async_refresh()  # the power reply now carries DreamView's byte too
    assert hass.states.get(ENTITY).state == STATE_ON
    fields = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]["fields"]
    assert fields["dreamview"]["requested"] is True
    assert fields["dreamview"]["confirmed"] is True  # by the ACK, as the reference trusts it


@_lamps(UPLOADS)
async def test_every_dreamview_setting_is_written_as_the_reference_writes_it(
    hass, hass_client, setup_entry, lamp: Lamp
) -> None:
    lamp.dreamview[Domain.dreamview_members] = bytes([1]).ljust(10, b"\0")
    entry = await setup_entry(MODEL.sku, title="Govee HVIDEO")
    calls: dict[str, dict[str, Any]] = {
        "set_dreamview_saturation": {"saturation": 70},
        "set_dreamview_video_settings": {"apply_area": "part", "content_mode": "movie"},
        "set_dreamview_sound_effects": {"enabled": True, "softness": 40},
        "set_dreamview_same_brightness": {"enabled": True},
        "set_dreamview_member_brightness": {"index": 1, "level": 60},
        "set_dreamview_member_connect": {"index": 0, "connected": False},
    }
    mark = len(lamp.written)
    for name, data in calls.items():
        await hass.services.async_call(DOMAIN, name, {"entity_id": ENTITY, **data}, blocking=True)
    sent = [data[:5].hex() for data in lamp.written[mark:] if data[0] == COMMAND_PREFIX]
    assert sent == ["3351460000", "3352010100", "3353012800", "3360040100", "33503c0100", "3343000000"]

    fields = (await get_diagnostics_for_config_entry(hass, hass_client, entry))["coordinator"]["fields"]
    assert fields["dreamview_sample"]["requested"] == ["part", "movie"]
    assert fields["dreamview_brightness"]["observed"][:2] == [100, 60]  # read back after the write
    assert fields["dreamview_members"]["observed"][0] == 0

    with pytest.raises(ServiceValidationError):  # a group holds five members
        await hass.services.async_call(
            DOMAIN, "set_dreamview_member_connect", {"entity_id": ENTITY, "index": 5, "connected": True}, blocking=True
        )


@_lamps(UPLOADS)
async def test_dreamview_the_lamp_reports_unasked_is_taken(hass, hass_client, setup_entry, lamp: Lamp) -> None:
    entry = await setup_entry(
        MODEL.sku, title="Govee HVIDEO", data={"model": MODEL.sku}, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD}
    )
    lamp.clients[-1].notify(frame(REPORT_PREFIX, DREAMVIEW_REPORT, DREAMVIEW_SWITCH, 1))
    lamp.clients[-1].notify(frame(REPORT_PREFIX, MEMBERS_REPORT, 1, 1))
    await hass.async_block_till_done()
    observed = await _observed(hass, hass_client, entry)
    assert observed["dreamview"] is True
    assert observed["dreamview_members"][:3] == [1, 1, 0]


@_lamps(UPLOADS, NO_UPLOADS, EARLY)
async def test_same_brightness_is_read_from_firmware_1_09_on_hardware_3_02_01(setup_entry, lamp: Lamp) -> None:
    await setup_loaded(setup_entry, MODEL)
    read = {data[1] for data in lamp.written if data[0] == QUERY_PREFIX}
    assert Domain.dreamview in read
    assert (Domain.dreamview_module in read) is (lamp.speaks is UPLOADS)


@_lamps(UPLOADS)
async def test_a_power_change_the_lamp_reports_is_shown_and_everything_is_read_again(
    hass, setup_entry, lamp: Lamp
) -> None:
    lamp.power = True
    entry = await setup_entry(
        MODEL.sku, title="Govee HVIDEO", data={"model": MODEL.sku}, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD}
    )
    assert hass.states.get(ENTITY).state == STATE_ON

    lamp.power = False  # the remote
    lamp.clients[-1].notify(frame(REPORT_PREFIX, DETAIL_REPORT, LIGHT_STATUS, 0))
    await hass.async_block_till_done()
    assert hass.states.get(ENTITY).state == STATE_OFF

    mark = len(lamp.written)
    await entry.runtime_data.async_refresh()
    read = {data[1] for data in lamp.written[mark:] if data[0] == QUERY_PREFIX}
    assert {Domain.segments, Domain.display_setting, Domain.strip_direction} <= read


@_lamps(UPLOADS)
@pytest.mark.parametrize(
    ("reported", "expected"),
    [
        pytest.param(None, bytes([MOVIE_SELECTOR, 0, 1, 50, 0, 50, 50]), id="reference-defaults"),
        pytest.param(
            bytes([MOVIE_SELECTOR, 0, 0, 30, 0, 40, 70]),
            bytes([MOVIE_SELECTOR, 0, 1, 30, 0, 40, 70]),
            id="reported-settings",
        ),
    ],
)
async def test_a_video_write_keeps_what_the_lamp_reports(
    hass, setup_entry, lamp: Lamp, hass_ws_client, reported: bytes | None, expected: bytes
) -> None:
    lamp.power = True
    lamp.mode = reported
    if reported is not None:
        lamp.blank_screen = bytes([1, 1, 5, 0, 60, 0])  # on, low brightness after 5 s, same tone after 60 s
    await setup_loaded(setup_entry, MODEL)

    await call(hass, ENTITY, effect="Game")
    assert lamp.mode == expected

    if reported is not None:
        client = await hass_ws_client(hass)
        await saved(client, "Film night", {**MOVIE, "blank_screen": True})
        await apply_custom_effect(hass, ENTITY, effect="film night")
        assert lamp.blank_screen == bytes([1, 1, 5, 0, 60, 0])


@_lamps(UPLOADS)
async def test_cancel_puts_back_the_video_mode_and_settings_live_changed(
    hass, setup_entry, lamp: Lamp, hass_ws_client
) -> None:
    lamp.power = True
    lamp.mode = bytes([MOVIE_SELECTOR, 0, 1, 30, 0, 40, 70])  # game, part of the screen, saturation 30, brightness 70
    lamp.edges = bytes([1, 4, 50, 60, 70, 80])
    lamp.blank_screen = bytes([1, 1, 5, 0, 60, 0])
    before = (lamp.mode, lamp.edges, lamp.blank_screen)
    await setup_loaded(setup_entry, MODEL)
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    client = await hass_ws_client(hass)
    applied = await live(client, entry, 1, MOVIE)
    assert applied["success"], applied
    await hass.async_block_till_done()
    assert (lamp.mode, lamp.edges, lamp.blank_screen) != before
    await entry.runtime_data.device.link.release()  # Cancel reconnects, as after an idle release

    cancelled = await cancel(client)

    assert cancelled[0]["outcome"] == "restored", cancelled
    assert (lamp.mode, lamp.edges, lamp.blank_screen) == before


@_lamps(UPLOADS)
async def test_the_video_settings_the_lamp_reported_outlive_a_restart(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    lamp.mode = bytes([MOVIE_SELECTOR, 1, 0, 80, 0, 20, 10])  # whole screen, saturation 80, softness 20, brightness 10
    await setup_loaded(setup_entry, MODEL)

    (stored,) = [s for s in restore_state.async_get(hass).async_get_stored_states() if s.state.entity_id == ENTITY]
    assert stored.extra_data is not None
    reported = {"whole_screen": True, "saturation": 80, "sound_effects": False, "softness": 20, "brightness": 10}
    assert stored.extra_data.as_dict() == {"video": reported}

    lamp.mode = None  # after the restart the lamp is not in a video mode, so it reports none of them
    mock_restore_cache_with_extra_data(hass, [(State(ENTITY, STATE_ON, {"effect": "off"}), {"video": reported})])
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    await call(hass, ENTITY, effect="Game")
    assert lamp.mode == bytes([MOVIE_SELECTOR, 1, 1, 80, 0, 20, 10])


@_lamps(NO_UPLOADS)
async def test_a_video_profile_is_refused_where_its_settings_are_not_taken(
    hass, setup_entry, lamp: Lamp, hass_ws_client
) -> None:
    await setup_loaded(setup_entry, MODEL)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert {setting["id"] for setting in device["catalogue"]["video"]["settings"]} == {
        "capture_region",
        "saturation",
    }
    item = await saved(client, "Film night", MOVIE)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert device["effect_compatibilities"][item["id"]]["state"] == "incompatible"  # this identity, not the model
    assert "Film night" not in hass.states.get(ENTITY).attributes["effect_list"]

    mark = len(lamp.written)
    with pytest.raises(ServiceValidationError):
        await apply_custom_effect(hass, ENTITY, effect="film night")
    assert not [frame for frame in lamp.written[mark:] if frame[0] == COMMAND_PREFIX]


def _entry():
    return govee_entry(MODEL.sku, title="Govee HVIDEO")


@_lamps(UPLOADS, NO_UPLOADS, EARLY)
async def test_camera_controls_write_and_read_back(hass, setup_entry, lamp: Lamp) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    # An existing user enabled the strip direction; its row and entity ID carry over.
    kept = registry.async_get_or_create("select", DOMAIN, f"{ADDR}_strip_direction", config_entry=entry)
    await setup_entry(entry)

    rows = {(r.domain, r.unique_id): r for r in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert rows.keys() >= CAMERA_ROWS
    assert not [row for row in rows if row[0] == "switch"]  # its gradual register is the gradient select alone
    assert rows["select", f"{ADDR}_gradient"].disabled_by is er.RegistryEntryDisabler.INTEGRATION
    assert rows["sensor", f"{ADDR}_camera_status"].entity_category is er.EntityCategory.DIAGNOSTIC
    assert hass.states.get(kept.entity_id).state == "clockwise"

    await hass.services.async_call(
        "select", "select_option", {"entity_id": kept.entity_id, "option": "anticlockwise"}, blocking=True
    )

    assert lamp.camera[Domain.strip_direction] == ANTICLOCKWISE
    assert hass.states.get(kept.entity_id).state == "anticlockwise"
    assert lamp.camera[Domain.camera_status] == HEALTHY


@_lamps(UNKNOWN)
async def test_an_unknown_language_has_camera_controls_unavailable(hass, setup_entry, lamp: Lamp) -> None:
    entry = _entry()
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    for domain, unique_id in CAMERA_ROWS:
        registry.async_get_or_create(domain, DOMAIN, unique_id, config_entry=entry)
    await setup_entry(entry)

    rows = {(r.domain, r.unique_id): r for r in er.async_entries_for_config_entry(registry, entry.entry_id)}
    assert rows.keys() >= CAMERA_ROWS  # the entities exist for every identity; only this one cannot use them
    assert {hass.states.get(rows[row].entity_id).state for row in CAMERA_ROWS} == {STATE_UNAVAILABLE}
    assert not [data for data in lamp.written if data[0] == QUERY_PREFIX and data[1] in lamp.camera]


@_lamps(EARLY_UPLOADS)
async def test_categories_follow_this_lamps_identity_not_the_models_declaration(hass, setup_entry, lamp) -> None:
    await setup_loaded(setup_entry, MODEL, effect_categories=["advanced"])  # only this identity takes layered effects
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    assert entry.runtime_data.effect_categories == {"advanced"}


async def test_the_options_offer_what_any_identity_of_the_model_takes(hass) -> None:
    entry = govee_entry(MODEL.sku, title="Govee HVIDEO")
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert {"effects", "advanced"} <= {str(key) for key in result["data_schema"].schema}


@_lamps(UPLOADS)
async def test_a_lamp_that_never_reports_its_wifi_versions_is_set_up(hass, setup_entry, lamp: Lamp) -> None:
    lamp.drop = {Domain.wifi_firmware: NEVER, Domain.wifi_hardware: NEVER}

    await setup_loaded(setup_entry, MODEL)

    assert hass.states.get(ENTITY).state != STATE_UNAVAILABLE
    for domain in (Domain.wifi_firmware, Domain.wifi_hardware):
        assert sum(data[:2] == bytes([QUERY_PREFIX, domain]) for data in lamp.written) == 1  # asked once
    await call(hass, ENTITY, effect="Game")
    assert lamp.mode is not None and lamp.mode[0] == MOVIE_SELECTOR  # the video selector


@_lamps(NO_UPLOADS)
async def test_studio_offers_this_lamp_only_the_uploads_it_takes(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    await setup_loaded(setup_entry, MODEL)
    client = await hass_ws_client(hass)

    (device,) = (await ws(client, "devices"))["result"]["devices"]

    assert "layered" not in device["catalogue"]["custom_kinds"]
    assert "palette" in device["catalogue"]["custom_kinds"]


RHYTHM = {
    "kind": "music",
    "mode": "rhythm",
    "sensitivity": 99,
    "colour": None,
    "calm": None,
    "parameters": {},
}


@_lamps(UPLOADS, EARLY_UPLOADS)
async def test_a_saved_music_profile_shows_as_running(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    lamp.power = True
    await setup_loaded(setup_entry, MODEL, effect_categories=["reactive"], always_include_custom_effects=True)
    client = await hass_ws_client(hass)
    await saved(client, "Beat", RHYTHM)

    record = await apply_custom_effect(hass, ENTITY, effect="beat")

    assert record["phase"] == "confirmed"
    assert hass.states.get(ENTITY).attributes["effect"] == "Beat"
