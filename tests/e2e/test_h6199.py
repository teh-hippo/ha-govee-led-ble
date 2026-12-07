"""An H6199 through HA: both command languages, video, scenes by firmware, and power only without a protocol ID."""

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
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.h6199 import MODEL
from custom_components.ha_govee_led_ble.protocol.transport import COMMAND_PREFIX, QUERY_PREFIX, REPORT_PREFIX
from tests.conftest import govee_entry
from tests.fake_lamp import HEALTHY, Domain, Lamp, Speaks, frame
from tests.studio_client import apply_custom_effect, saved, ws

ENTITY = "light.govee_h6199"
NAME = "ihoment_H6199_EEFF"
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
_STUDIO = studio(MODEL.folder)
assert _STUDIO is not None
MOVIE = next(t["content"] for t in _STUDIO["catalogue"]["templates"] if t["id"] == "template:video:movie")
MOVIE_SELECTOR = 0  # the video mode sub-command
DETAIL_REPORT, LIGHT_STATUS = 0x30, 0x01  # lamp_reports.ksy
MEMBERS_REPORT, DREAMVIEW_REPORT, DREAMVIEW_SWITCH = 0x40, 0x60, 0x01
PART, MOVIE_CONTENT = 1, 1  # dreamview.ksy sample
# The Movie template on the wire: mode, white balance position 17, every edge at 100 %, blank screen off.
MOVIE_FRAMES = ("3305000100320032", "33a900030110", "33ae010464646464", "33a90a0600020a007800")


def _lamps(*speaks: Speaks) -> pytest.MarkDecorator:
    return pytest.mark.parametrize("lamp", speaks, indirect=True, ids=lambda s: s.firmware.decode())


async def _setup(setup_entry, **options) -> None:
    entry = await setup_entry(title="Govee H6199", data={"model": MODEL.sku}, options=options)
    assert entry.state.value == "loaded", entry.reason


async def _turn_on(hass, **data) -> State:
    await hass.services.async_call("light", "turn_on", {"entity_id": ENTITY, **data}, blocking=True)
    await hass.async_block_till_done()
    return hass.states.get(ENTITY)


@_lamps(UPLOADS, NO_UPLOADS)
async def test_video_modes_are_the_default_effects_and_run(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    await _setup(setup_entry)
    assert {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)} == {
        Domain.segments
    }
    assert hass.states.get(ENTITY).attributes["effect_list"] == ["off", "Game", "Movie"]

    state = await _turn_on(hass, effect="Game")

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
    await _setup(setup_entry, effect_categories=["scenes"])
    effects = hass.states.get(ENTITY).attributes["effect_list"]
    assert listed in effects and missing not in effects

    state = await _turn_on(hass, effect=listed)

    assert state.attributes["effect"] == listed
    assert "unconfirmed_state_fields" not in state.attributes


@_lamps(NO_UPLOADS)
async def test_an_effect_this_lamp_does_not_take_is_refused_before_anything_is_sent(hass, setup_entry, lamp) -> None:
    await _setup(setup_entry, effect_categories=["scenes"])
    before = len(lamp.written)

    with pytest.raises(ServiceValidationError):
        await _turn_on(hass, effect="Dracarys")  # another identity of the model plays it

    assert not lamp.power
    assert not [data for data in lamp.written[before:] if data[0] == COMMAND_PREFIX]


@_lamps(EARLY, EARLY_UPLOADS)
async def test_the_early_language_drives_the_light(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    await _setup(setup_entry)
    assert {data[1] for data in lamp.written if data[1] in (Domain.segments, Domain.colour_segments)} == {
        Domain.colour_segments
    }

    state = await _turn_on(hass, brightness=128)  # 50 %
    assert (lamp.brightness, state.attributes["brightness"]) == (EARLY_BRIGHTNESS_50, 128)

    mark = len(lamp.written)
    state = await _turn_on(hass, rgb_color=(255, 0, 0))
    selectors = [data[2] for data in lamp.written[mark:] if data[:2] == bytes((COMMAND_PREFIX, MULTI))]
    assert selectors == [EARLY_STATIC_COLOUR]
    assert {rgb for _level, rgb in lamp.segments} == {(255, 0, 0)}
    assert state.attributes["rgb_color"] == (255, 0, 0)
    assert "unconfirmed_state_fields" not in state.attributes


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
    await _setup(setup_entry, effect_categories=["scenes", "reactive"])

    state = await _turn_on(hass, effect="Energetic")
    assert lamp.mode is not None and lamp.mode[0] == EARLY_MUSIC
    assert state.attributes["effect"] == "Energetic"

    for scene in scenes:
        state = await _turn_on(hass, effect=scene)
        assert state.attributes["effect"] == scene
        assert "unconfirmed_state_fields" not in state.attributes


@_lamps(UNKNOWN)
async def test_a_lamp_without_a_protocol_id_is_power_only(hass, setup_entry, lamp: Lamp) -> None:
    await _setup(setup_entry)
    state = hass.states.get(ENTITY)
    assert state.attributes["supported_color_modes"] == [ColorMode.ONOFF]
    assert "effect_list" not in state.attributes

    assert (await _turn_on(hass)).state == STATE_ON
    await hass.services.async_call("light", "turn_off", {"entity_id": ENTITY}, blocking=True)
    assert hass.states.get(ENTITY).state == STATE_OFF and not lamp.power


@_lamps(UPLOADS)
async def test_a_video_profile_sets_the_mode_and_its_settings(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    lamp.power = True
    await _setup(setup_entry)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert set(device["video_control_states"].values()) == {"supported"}
    await saved(client, "Film night", MOVIE)

    mark = len(lamp.written)
    record = await apply_custom_effect(hass, ENTITY, effect="film night")

    sent = [frame.hex() for frame in lamp.written[mark:] if frame[0] != QUERY_PREFIX]
    assert [frame[: len(expected)] for frame, expected in zip(sent, MOVIE_FRAMES, strict=True)] == list(MOVIE_FRAMES)
    assert (record["phase"], record["target_mode"]) == ("confirmed", "video")
    assert hass.states.get(ENTITY).attributes["effect"] == "Film night"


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
    await _setup(setup_entry)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    states = device["video_control_states"]
    registers = {"white_balance", "relative_brightness", "blank_screen"}
    assert {k for k, v in states.items() if v == "supported"} & registers == supported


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
    entry = await setup_entry(title="Govee H6199", data={"model": MODEL.sku})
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
    entry = await setup_entry(title="Govee H6199", data={"model": MODEL.sku})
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
        title="Govee H6199", data={"model": MODEL.sku}, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD}
    )
    lamp.clients[-1].notify(frame(REPORT_PREFIX, DREAMVIEW_REPORT, DREAMVIEW_SWITCH, 1))
    lamp.clients[-1].notify(frame(REPORT_PREFIX, MEMBERS_REPORT, 1, 1))
    await hass.async_block_till_done()
    observed = await _observed(hass, hass_client, entry)
    assert observed["dreamview"] is True
    assert observed["dreamview_members"][:3] == [1, 1, 0]


@_lamps(UPLOADS, NO_UPLOADS, EARLY)
async def test_same_brightness_is_read_from_firmware_1_09_on_hardware_3_02_01(setup_entry, lamp: Lamp) -> None:
    await _setup(setup_entry)
    read = {data[1] for data in lamp.written if data[0] == QUERY_PREFIX}
    assert Domain.dreamview in read
    assert (Domain.dreamview_module in read) is (lamp.speaks is UPLOADS)


@_lamps(UPLOADS)
async def test_a_power_change_the_lamp_reports_is_shown_and_everything_is_read_again(
    hass, setup_entry, lamp: Lamp
) -> None:
    lamp.power = True
    entry = await setup_entry(
        title="Govee H6199", data={"model": MODEL.sku}, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD}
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
async def test_a_video_write_keeps_what_the_lamp_reports(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    lamp.power = True
    lamp.mode = bytes([MOVIE_SELECTOR, 0, 0, 30, 0, 40, 70])  # part of the screen, saturation 30, brightness 70
    lamp.blank_screen = bytes([1, 1, 5, 0, 60, 0])  # on, low brightness after 5 s, same tone after 60 s
    await _setup(setup_entry)

    await _turn_on(hass, effect="Game")
    assert lamp.mode == bytes([MOVIE_SELECTOR, 0, 1, 30, 0, 40, 70])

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
    await _setup(setup_entry)
    (entry,) = hass.config_entries.async_entries(DOMAIN)
    client = await hass_ws_client(hass)
    session = "00000000-0000-4000-8000-00000000000b"
    preview = {"sequence": 1, "updated_at": "2026-12-01T00:00:00+00:00", "name": "Draft", "content": MOVIE}
    applied = await ws(client, "preview/apply_snapshot", session_id=session, config_entry_id=entry.entry_id, **preview)
    assert applied["success"], applied
    await hass.async_block_till_done()
    assert (lamp.mode, lamp.edges, lamp.blank_screen) != before
    await entry.runtime_data.device.link.release()  # Cancel reconnects, as after an idle release

    cancelled = await ws(client, "preview/cancel", session_id=session)

    assert cancelled["result"]["devices"][0]["outcome"] == "restored", cancelled
    assert (lamp.mode, lamp.edges, lamp.blank_screen) == before


@_lamps(UPLOADS)
async def test_a_video_write_starts_from_the_reference_values(hass, setup_entry, lamp: Lamp) -> None:
    await _setup(setup_entry)
    await _turn_on(hass, effect="Game")
    assert lamp.mode == bytes([MOVIE_SELECTOR, 0, 1, 50, 0, 50, 50])  # part of the screen, saturation and softness 50


@_lamps(UPLOADS)
async def test_the_video_settings_the_lamp_reported_outlive_a_restart(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    reported = {"whole_screen": False, "saturation": 30, "sound_effects": False, "softness": 40, "brightness": 70}
    mock_restore_cache_with_extra_data(hass, [(State(ENTITY, STATE_ON, {"effect": "off"}), {"video": reported})])
    await _setup(setup_entry)

    await _turn_on(hass, effect="Game")  # the lamp was not in a video mode, so it reported none of them
    assert lamp.mode == bytes([MOVIE_SELECTOR, 0, 1, 30, 0, 40, 70])


@_lamps(UPLOADS)
async def test_the_video_settings_the_lamp_reports_are_kept_for_a_restart(hass, setup_entry, lamp: Lamp) -> None:
    lamp.power = True
    lamp.mode = bytes([MOVIE_SELECTOR, 1, 0, 80, 0, 20, 10])  # whole screen, saturation 80, softness 20, brightness 10
    await _setup(setup_entry)

    (stored,) = [s for s in restore_state.async_get(hass).async_get_stored_states() if s.state.entity_id == ENTITY]
    assert stored.extra_data is not None
    assert stored.extra_data.as_dict() == {
        "video": {"whole_screen": True, "saturation": 80, "sound_effects": False, "softness": 20, "brightness": 10}
    }


@_lamps(NO_UPLOADS)
async def test_a_video_profile_is_refused_where_its_settings_are_not_taken(
    hass, setup_entry, lamp: Lamp, hass_ws_client
) -> None:
    await _setup(setup_entry)
    client = await hass_ws_client(hass)
    (device,) = (await ws(client, "devices"))["result"]["devices"]
    assert {k for k, v in device["video_control_states"].items() if v == "supported"} == {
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
    return govee_entry(title="Govee H6199", data={"model": MODEL.sku})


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
    await _setup(setup_entry, effect_categories=["advanced"])  # only this identity takes layered effects
    entry = hass.config_entries.async_entries(DOMAIN)[0]

    assert entry.runtime_data.effect_categories == {"advanced"}


async def test_the_options_offer_what_any_identity_of_the_model_takes(hass) -> None:
    entry = govee_entry(title="Govee H6199", data={"model": MODEL.sku})
    entry.add_to_hass(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)

    assert {"effects", "advanced"} <= {str(key) for key in result["data_schema"].schema}


@_lamps(UPLOADS)
async def test_a_lamp_that_never_reports_its_wifi_versions_is_set_up(hass, setup_entry, lamp: Lamp) -> None:
    lamp.drop = {Domain.wifi_firmware: NEVER, Domain.wifi_hardware: NEVER}

    await _setup(setup_entry)

    assert hass.states.get(ENTITY).state != STATE_UNAVAILABLE
    await _turn_on(hass, effect="Game")
    assert lamp.mode is not None and lamp.mode[0] == MOVIE_SELECTOR  # the video selector


@_lamps(NO_UPLOADS)
async def test_studio_offers_this_lamp_only_the_uploads_it_takes(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    await _setup(setup_entry)
    client = await hass_ws_client(hass)

    (device,) = (await ws(client, "devices"))["result"]["devices"]

    assert device["custom_effects"]["advanced"] == "unsupported"  # this firmware takes no layered uploads
    assert device["custom_effects"]["palette_diy"] == "supported"
    assert device["catalogue"]["supports"]["advanced"] == "unsupported"  # the panel reads this one
    kinds = {flow["content_kind"] for flow in device["catalogue"]["workflows"]}
    assert "advanced" not in kinds and "palette_diy" in kinds
    assert "scene_layered" not in kinds and "scene_palette" not in kinds  # this firmware takes no scene uploads
    assert "scene_builtin" in kinds


RHYTHM = {"kind": "music_profile", "model": MODEL.sku, "mode": "rhythm", "sensitivity": 99, "parameters": {}}


@_lamps(UPLOADS, EARLY_UPLOADS)
async def test_a_saved_music_profile_shows_as_running(hass, setup_entry, lamp: Lamp, hass_ws_client) -> None:
    lamp.power = True
    await _setup(setup_entry, effect_categories=["reactive"], always_include_custom_effects=True)
    client = await hass_ws_client(hass)
    await saved(client, "Beat", RHYTHM)

    record = await apply_custom_effect(hass, ENTITY, effect="beat")

    assert record["phase"] == "confirmed"
    assert hass.states.get(ENTITY).attributes["effect"] == "Beat"
