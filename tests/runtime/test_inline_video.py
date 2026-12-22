"""State-preserving inline video writes at the BLE boundary."""

import asyncio
from dataclasses import replace
from unittest.mock import patch

import pytest

from custom_components.ha_govee_led_ble.defaults import get_defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    FLAGGED_COLOUR_QUERY,
    VERSION_READS,
    ConnectRead,
    InlineVideoState,
    Pacing,
    Read,
    VideoSetting,
    VideoSubmode,
)
from custom_components.ha_govee_led_ble.protocol.transport import COMMAND_PREFIX, QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.commands import CompiledSubmission
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import EdgeBrightness, VideoIntent
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from custom_components.ha_govee_led_ble.studio import DATA_KEY
from custom_components.ha_govee_led_ble.studio.projection import catalogue, video_settings
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame
from tests.lamps import HVIDEO
from tests.studio_client import SESSION, cancel, live, ws

assert HVIDEO.video is not None
MODEL = replace(
    HVIDEO,
    sku="HINLINE",
    rules=(),
    pacing=Pacing(reply=0.05, read=0.05),
    status=replace(
        HVIDEO.status,
        connect=(*VERSION_READS, ConnectRead(Read.COLOUR_MODE)),
        queries=replace(HVIDEO.status.queries, colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    video=replace(
        HVIDEO.video,
        inline_zones=True,
        three_submodes=True,
        sound_effects=True,
        registers=frozenset({VideoSetting.RELATIVE_BRIGHTNESS}),
    ),
)
SPEAKS = Speaks(MODEL, "HINLINE_EEFF", b"1.10.04", b"3.02.01", "segments", 4)
pytestmark = pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
INITIAL = bytes([0, 2, 0, 35, 1, 25, 0, 10, 20, 30, 40])
FULL = VideoIntent(
    "game", submode=VideoSubmode.TWO, saturation=40, sound_effects=False, softness=1, inline_zones=(12, 23, 34, 45)
)


def test_video_commands_cannot_cross_layouts(lamp) -> None:
    with pytest.raises(ValueError, match="fresh-layout"):
        intents.check_video(HVIDEO, FULL)
    with pytest.raises(ValueError, match="inline settings"):
        intents.frames(HVIDEO, FULL)
    with pytest.raises(ValueError, match="picture/capture"):
        intents.picture_capture_video(MODEL, FULL, None)
    assert MODEL.video is not None
    two_modes = replace(MODEL, video=replace(MODEL.video, three_submodes=False))
    with pytest.raises(ValueError, match="third video submode"):
        intents.check_video(two_modes, FULL)


@pytest.fixture
async def device(hass, lamp):
    lamp.mode = INITIAL
    device = Device(hass, ADDRESS, MODEL)
    yield device
    await device.release()


@pytest.mark.parametrize("submode", list(VideoSubmode))
def test_inline_mode_reply_retains_all_values(lamp, submode) -> None:
    reply = decode(MODEL, frame(QUERY_PREFIX, Domain.colour_mode, bytes([0, submode, *INITIAL[2:]])))

    assert isinstance(reply, Reply)
    assert reply.fields["video_inline"] == InlineVideoState(submode, 0, 35, True, 25, (10, 20, 30, 40))


async def test_partial_zone_write_keeps_other_fields_and_zones(device, lamp) -> None:
    device.state.remembered["video_inline"] = "stale"
    assert await device.submit(VideoIntent("game", inline_zones=(None, 55, None, 65)))

    assert lamp.mode == bytes([0, 2, 1, 35, 1, 25, 0, 10, 55, 30, 65])
    assert all(item[2] == 1 for item in lamp.written if item[:2] == bytes([QUERY_PREFIX, Domain.colour_mode]))
    assert device.state.field("video_inline").confirmed


async def test_silent_independent_zones_leave_inline_video_usable(hass, lamp) -> None:
    assert MODEL.video is not None
    model = replace(MODEL, video=replace(MODEL.video, independent_zone_register=True))
    lamp.mode = INITIAL
    lamp.edges = bytes([1, 4, 60, 70, 80, 90])
    device = Device(hass, ADDRESS, model)
    domain = Domain.relative_brightness
    key = Read.RELATIVE_BRIGHTNESS.value
    query = frame(QUERY_PREFIX, domain, 1)
    try:
        await device.refresh()
        assert device.state.reported(key) == (60, 70, 80, 90)
        assert lamp.written.count(query) == 1
        await device.release()

        lamp.drop[domain] = 100
        await device.refresh()
        assert device.state.reported(key) is None
        assert device.state.reported("video_inline") == InlineVideoState(
            VideoSubmode.TWO, 0, 35, True, 25, (10, 20, 30, 40)
        )
        assert lamp.written.count(query) == 2
        assert await device.submit(VideoIntent("game"))
        assert lamp.mode == bytes([0, 2, 1, *INITIAL[3:]])
        assert not any(item[:2] == bytes([COMMAND_PREFIX, domain]) for item in lamp.written)
    finally:
        await device.release()


async def test_profile_compiles_into_one_inline_zone_write(device, lamp) -> None:
    content = {
        **video_template(MODEL, "game"),
        "capture_mode": "vivid",
        "relative_brightness": {"left": 15, "top": 25, "right": 35, "bottom": 45},
    }

    assert await device.submit(compile_content(MODEL, content).intent)
    assert lamp.mode == bytes([0, 0, 1, 35, 1, 25, 0, 15, 25, 35, 45])
    assert all(item[:2] != bytes([COMMAND_PREFIX, Domain.relative_brightness]) for item in lamp.written)


async def test_partial_profile_preserves_unedited_zones(device, lamp) -> None:
    content = {**video_template(MODEL, "movie"), "relative_brightness": {"top": 55}}

    assert await device.submit(compile_content(MODEL, content).intent)
    assert lamp.mode == bytes([0, 2, 0, 35, 1, 25, 0, 10, 55, 30, 40])


@pytest.mark.parametrize(
    "mode",
    [None, bytes([0x04, 0x34, 0x12]), bytes([0x0A, 0x34, 0x12]), bytes([0x13, 0x30, 50])],
    ids=["static", "scene", "diy", "music"],
)
@pytest.mark.parametrize("zone_setting", [False, True], ids=["inline-zones", "edge-setting"])
async def test_complete_explicit_video_enters_from_fresh_non_video(device, lamp, mode, zone_setting) -> None:
    lamp.mode = mode
    intent = replace(FULL, inline_zones=None, settings=(EdgeBrightness((12, 23, 34, 45)),)) if zone_setting else FULL

    assert await device.submit(intent)
    assert lamp.mode == bytes([0, 2, 1, 40, 0, 1, 0, 12, 23, 34, 45])
    assert device.state.field("video_inline").confirmed
    mode_queries = [i for i, item in enumerate(lamp.written) if item[:2] == bytes([QUERY_PREFIX, Domain.colour_mode])]
    mode_writes = [i for i, item in enumerate(lamp.written) if item[:2] == bytes([COMMAND_PREFIX, Domain.colour_mode])]
    assert len(mode_queries) == 2 and len(mode_writes) == 1
    assert mode_queries[0] < mode_writes[0] < mode_queries[1]


async def test_two_submode_boolean_request_can_enter_video(device, lamp) -> None:
    assert MODEL.video is not None
    device.identity.model = replace(MODEL, video=replace(MODEL.video, three_submodes=False))
    lamp.mode = None

    assert await device.submit(replace(FULL, submode=None, whole_screen=False))
    assert lamp.mode == bytes([0, 0, 1, 40, 0, 1, 0, 12, 23, 34, 45])


async def test_complete_profile_can_enter_video(device, lamp) -> None:
    lamp.mode = None
    content = {
        **video_template(MODEL, "game"),
        "capture_mode": "smooth",
        "saturation": 40,
        "sound_effects": False,
        "sound_effects_softness": 1,
        "relative_brightness": {"left": 12, "top": 23, "right": 34, "bottom": 45},
    }

    assert await device.submit(compile_content(MODEL, content).intent)
    assert lamp.mode == bytes([0, 2, 1, 40, 0, 1, 0, 12, 23, 34, 45])


async def test_queued_partial_after_complete_entry_uses_new_video_state(device, lamp) -> None:
    lamp.mode = None
    results = await asyncio.gather(
        device.submit(FULL),
        device.submit(VideoIntent("game", inline_zones=(None, 55, None, None))),
    )

    assert results[0] is True and results[1] is True
    assert lamp.mode == bytes([0, 2, 1, 40, 0, 1, 0, 12, 55, 34, 45])


@pytest.mark.parametrize(
    "changes",
    [
        {"submode": None},
        {"saturation": None},
        {"sound_effects": None},
        {"softness": None},
        {"inline_zones": None},
        {"inline_zones": (12, None, 34, 45)},
    ],
    ids=["submode", "saturation", "sound", "softness", "zones", "one-zone"],
)
async def test_partial_explicit_video_never_enters_from_non_video(device, lamp, changes) -> None:
    await device.refresh()
    lamp.mode = None

    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(replace(FULL, **changes))
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


@pytest.mark.parametrize(
    "mode",
    [bytes([0xFF])],
    ids=["unknown-mode"],
)
async def test_complete_request_refuses_unrecognised_or_malformed_reply(device, lamp, mode) -> None:
    lamp.mode = mode

    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(FULL)
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


async def test_bare_entry_does_not_use_video_history_when_the_mode_query_is_unanswered(device, lamp) -> None:
    await device.refresh()
    lamp.mode = None
    lamp.drop[Domain.colour_mode] = 1

    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(VideoIntent("movie"))
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


async def test_mode_only_profile_does_not_use_inline_video_history_from_static(device, lamp) -> None:
    await device.refresh()
    lamp.mode = None
    model = device.identity.current
    profile = compile_content(model, {"kind": "video", "mode": "movie"})

    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(profile.intent, submission=CompiledSubmission(model))
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


@pytest.mark.parametrize(
    "changes",
    [
        {"mode": "unknown"},
        {"sound_effects": 1},
        {"saturation": 0},
        {"softness": 101},
        {"softness": 0},
        {"submode": 3},
        {"whole_screen": False},
        {"inline_zones": (50, 50, 50)},
        {"inline_zones": (1, 2, 3, 101)},
        {"settings": (EdgeBrightness((1, 2, 3, 4)),)},
    ],
)
async def test_invalid_profile_cannot_partially_change_video(device, lamp, changes) -> None:
    with pytest.raises(ValueError, match=r"video|capture|zone"):
        await device.submit(replace(FULL, **changes))
    assert lamp.mode == INITIAL
    assert not any(packet[0] == COMMAND_PREFIX for packet in lamp.written)


async def test_complete_entry_requires_matching_video_readback(device, lamp) -> None:
    lamp.mode = None
    lamp.ignore_writes = True

    assert not await device.submit(FULL)
    assert not device.state.field("video_inline").confirmed
    assert lamp.mode is None


async def test_complete_entry_requires_an_answered_mode_query(device, lamp) -> None:
    lamp.mode = None
    lamp.drop[Domain.colour_mode] = 1

    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(FULL)
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


async def test_complete_entry_does_not_write_if_ownership_changes_after_the_read(device, lamp, monkeypatch) -> None:
    lamp.mode = None
    active = True
    reply = lamp.query_reply

    def supersede(domain, group):
        nonlocal active
        if domain == Domain.colour_mode:
            active = False
        return reply(domain, group)

    monkeypatch.setattr(lamp, "query_reply", supersede)
    assert not await device.submit(FULL, when=lambda: active)
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


async def test_queued_partial_writes_merge_from_each_fresh_reply(device, lamp) -> None:
    results = await asyncio.gather(
        device.submit(VideoIntent("movie", saturation=75)),
        device.submit(VideoIntent("movie", inline_zones=(None, 55, None, None))),
    )

    assert results[0] is True and results[1] is True
    assert lamp.mode == bytes([0, 2, 0, 75, 1, 25, 0, 10, 55, 30, 40])


async def test_queued_updates_to_the_same_field_coalesce(device, lamp) -> None:
    lamp.delay[Domain.colour_mode] = 0.01
    results = await asyncio.gather(
        device.submit(VideoIntent("movie", saturation=10)),
        device.submit(VideoIntent("movie", saturation=20)),
        device.submit(VideoIntent("movie", saturation=30)),
    )

    assert results[0] is False and results[1] is False and results[2] is True
    assert lamp.mode == bytes([0, 2, 0, 30, 1, 25, 0, 10, 20, 30, 40])


async def test_older_inline_confirmation_cannot_replace_a_newer_mode_request(device, lamp, monkeypatch) -> None:
    reply = lamp.query_reply
    requested = False

    def newer(domain, group):
        nonlocal requested
        if domain == Domain.colour_mode and not requested:
            requested = True
            device.state.request({"mode": ("scene", 123)})
        return reply(domain, group)

    monkeypatch.setattr(lamp, "query_reply", newer)
    assert await device.submit(VideoIntent("movie", saturation=75))
    mode = device.state.field("mode")
    assert mode.requested == ("scene", 123) and not mode.confirmed


@pytest.mark.parametrize("submode", list(VideoSubmode))
async def test_each_submode_round_trips_without_changing_zones(device, lamp, submode) -> None:
    assert await device.submit(VideoIntent("movie", submode=submode))
    assert lamp.mode == bytes([0, submode, 0, 35, 1, 25, 0, 10, 20, 30, 40])


@pytest.mark.parametrize(
    "mode",
    [None],
    ids=["non-video"],
)
async def test_non_video_or_invalid_reply_never_writes(device, lamp, mode) -> None:
    lamp.mode = mode

    with pytest.raises(ValueError, match="fresh complete"):
        await device.submit(VideoIntent("movie", saturation=75))

    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


@pytest.mark.parametrize(
    ("reported", "repeated"),
    [
        ("00 02 00 23 01 19 00 0a 14 1e 65", "00 02 00 4b 01 19 00 0a 14 1e 65"),
        ("00 03 00 23 01 19 01 0a 14 1e ff 01", "00 03 00 4b 01 19 00 0a 14 1e ff"),
        ("00 01 00 00 02 64 00 00 14 1e 28", "00 01 00 4b 00 64 00 00 14 1e 28"),
    ],
)
async def test_an_edit_repeats_unusual_values_as_the_lamp_reported_them(device, lamp, reported, repeated) -> None:
    lamp.mode = bytes.fromhex(reported)
    assert await device.submit(VideoIntent("movie", saturation=75))
    (sent,) = [item for item in lamp.written if item[0] == COMMAND_PREFIX]
    assert sent[2:13] == bytes.fromhex(repeated)


async def test_checking_an_effect_judges_its_settings_without_writing(device, lamp) -> None:
    device.check(VideoIntent("movie", saturation=75))
    with pytest.raises(ValueError, match="saturation must be between"):
        device.check(VideoIntent("movie", saturation=101))
    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


async def test_ack_without_matching_readback_does_not_confirm(device, lamp) -> None:
    lamp.ignore_writes = True

    assert not await device.submit(VideoIntent("movie", saturation=75))
    assert not device.state.field("video_inline").confirmed
    assert lamp.mode == INITIAL


async def test_inline_video_snapshot_does_not_promise_unsafe_restoration(device) -> None:
    assert await device.submit(VideoIntent("movie", saturation=75))
    assert device.snapshot() is None


@pytest.mark.parametrize("restorable", [False, True], ids=["live-only", "restorable"])
async def test_live_with_inline_video_without_a_snapshot(hass, setup_entry, lamp, hass_ws_client, restorable) -> None:
    model = replace(
        MODEL,
        status=replace(
            MODEL.status,
            connect=(*VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)),
            mode_colour=restorable,
            polled=(),
        ),
    )
    lamp.power, lamp.mode = True, INITIAL
    with patch.dict(MODELS, {model.sku: model}):
        entry = await setup_entry(model.sku)
        assert entry.state.value == "loaded", entry.reason
        assert entry.runtime_data.resolved.restorable is restorable
        client = await hass_ws_client(hass)
        (listed,) = (await ws(client, "devices"))["result"]["devices"]
        assert listed["live_restore"] is restorable
        before = len(lamp.written)
        assert (await live(client, entry, 1, {**video_template(model, "movie"), "saturation": 75}))["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        session = hass.data[DATA_KEY].live.sessions[SESSION]
        assert session.snapshot is None
        assert session.status is not None
        assert session.status["phase"] == "confirmed"
        assert not session.status["can_cancel"]
        assert any(item[0] == COMMAND_PREFIX for item in lamp.written[before:])
        assert lamp.mode == bytes([0, 2, 0, 75, 1, 25, 0, 10, 20, 30, 40])
        before_cancel = len(lamp.written)
        assert (await cancel(client))[0]["outcome"] == "not_restorable"
        assert len(lamp.written) == before_cancel
        assert lamp.mode == bytes([0, 2, 0, 75, 1, 25, 0, 10, 20, 30, 40])


async def test_live_only_ownership_and_cancellation_keep_foreground_write(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    model = replace(
        MODEL,
        status=replace(
            MODEL.status, connect=(*VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)), polled=()
        ),
    )
    lamp.power, lamp.mode = True, INITIAL
    with patch.dict(MODELS, {model.sku: model}):
        entry = await setup_entry(model.sku)
        client, rival = await hass_ws_client(hass), await hass_ws_client(hass)
        first = {**video_template(model, "movie"), "saturation": 75}
        assert (await live(client, entry, 1, first))["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        session = hass.data[DATA_KEY].live.sessions[SESSION]
        assert session.written and session.snapshot is None
        assert entry.runtime_data.device.commands.owner is session
        refused = await ws(rival, "preview/cancel", session_id=SESSION)
        assert refused["error"]["code"] == "preview_session_unauthorized"
        for command, fields in (("preview/stop", {"sequence": 99}), ("preview/release", {})):
            refused = await ws(rival, command, session_id=SESSION, **fields)
            assert refused["error"]["code"] == "preview_session_unauthorized"
        rival_session = "f82a2460-16dc-4bc3-8d8d-25b8fbbab2ae"
        mark = len(lamp.written)
        assert (await live(rival, entry, 1, first, session=rival_session))["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        assert not [frame for frame in lamp.written[mark:] if frame[0] == COMMAND_PREFIX]
        assert entry.runtime_data.device.commands.owner is session
        assert await entry.runtime_data.submit(VideoIntent("movie", saturation=45))
        assert entry.runtime_data.device.commands.owner is None
        before = len(lamp.written)
        assert (await live(client, entry, 2, {**first, "saturation": 90}))["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        assert session.status["error_code"] == "changed_outside"
        assert not await cancel(client)
        assert len(lamp.written) == before
        assert lamp.mode == bytes([0, 2, 0, 45, 1, 25, 0, 10, 20, 30, 40])


async def test_inline_partial_template_save_and_live_keep_fresh_values(hass, setup_entry, lamp, hass_ws_client) -> None:
    model = replace(
        MODEL,
        status=replace(
            MODEL.status, connect=(*VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)), polled=()
        ),
    )
    lamp.power, lamp.mode = True, INITIAL
    with patch.dict(MODELS, {model.sku: model}):
        entry = await setup_entry(model.sku)
        client = await hass_ws_client(hass)
        content = {**video_template(model, "movie"), "saturation": 75}
        result = await ws(
            client,
            "template/default/set",
            config_entry_id=entry.entry_id,
            template_id="template:video:movie",
            content=content,
            updated_at="2026-12-01T00:00:00Z",
        )
        assert result["success"], result
        lamp.mode = bytes([0, 1, 0, 35, 0, 55, 0, 11, 22, 33, 44])
        assert (
            await live(
                client,
                entry,
                1,
                content,
                origin_kind="catalogue_template",
                origin_id="template:video:movie",
            )
        )["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        session = hass.data[DATA_KEY].live.sessions[SESSION]
        assert session.status is not None and session.status["phase"] == "confirmed"
        assert lamp.mode == bytes([0, 1, 0, 75, 0, 55, 0, 11, 22, 33, 44])
        defaults = get_defaults(hass)
        assert defaults is not None
        stored = defaults.template(entry.entry_id, "template:video:movie")
        assert stored is not None and stored["content"] == content
        await cancel(client)


async def test_live_stop_waits_for_active_work_and_drops_queued_update(hass, setup_entry, lamp, hass_ws_client) -> None:
    model = replace(
        MODEL,
        status=replace(
            MODEL.status, connect=(*VERSION_READS, ConnectRead(Read.POWER), ConnectRead(Read.COLOUR_MODE)), polled=()
        ),
    )
    lamp.power, lamp.mode = True, INITIAL
    with patch.dict(MODELS, {model.sku: model}):
        entry = await setup_entry(model.sku)
        client = await hass_ws_client(hass)
        first = {**video_template(model, "movie"), "saturation": 75}
        assert (await live(client, entry, 1, first))["success"]
        await hass.async_block_till_done(wait_background_tasks=True)
        studio = hass.data[DATA_KEY]
        session = studio.live.sessions[SESSION]
        assert session.written and session.snapshot is None
        before = len(lamp.written)
        started, release, closing = asyncio.Event(), asyncio.Event(), asyncio.Event()
        submit, stop = entry.runtime_data.submit, studio.live.stop

        async def blocked(*args, **kwargs):
            started.set()
            await release.wait()
            return await submit(*args, **kwargs)

        async def mark_stopping(current, sequence):
            closing.set()
            await stop(current, sequence)

        with (
            patch.object(entry.runtime_data, "submit", side_effect=blocked),
            patch.object(studio.live, "stop", side_effect=mark_stopping),
        ):
            assert (await live(client, entry, 2, {**first, "saturation": 80}))["success"]
            await asyncio.wait_for(started.wait(), 2)
            assert (await live(client, entry, 3, {**first, "saturation": 90}))["success"]
            cancellation = asyncio.create_task(ws(client, "preview/stop", session_id=SESSION, sequence=3))
            await asyncio.wait_for(closing.wait(), 2)
            assert not session.closed and not cancellation.done()
            release.set()
            assert (await asyncio.wait_for(cancellation, 2))["success"]
        assert len(lamp.written) == before
        assert lamp.mode == bytes([0, 2, 0, 75, 1, 25, 0, 10, 20, 30, 40])


async def test_unanswered_mode_read_never_writes(device, lamp) -> None:
    lamp.drop[Domain.colour_mode] = 1

    with pytest.raises(ValueError, match="fresh complete"):
        await device.submit(VideoIntent("movie", saturation=75))

    assert not [item for item in lamp.written if item[0] == COMMAND_PREFIX]


async def test_readback_must_preserve_the_other_zones(device, lamp, monkeypatch) -> None:
    reply = lamp.query_reply
    reads = 0

    def changed(domain, group):
        nonlocal reads
        if domain == Domain.colour_mode:
            reads += 1
            if reads == 2:
                lamp.mode = bytes([0, 2, 0, 75, 1, 25, 0, 10, 20, 99, 40])
        return reply(domain, group)

    monkeypatch.setattr(lamp, "query_reply", changed)
    assert not await device.submit(VideoIntent("movie", saturation=75))
    assert not device.state.field("video_inline").confirmed


async def test_unsolicited_matching_state_does_not_confirm_a_mismatching_readback(device, lamp, monkeypatch) -> None:
    handle = lamp.handle

    def unsolicited(client, packet):
        handle(client, packet)
        if packet[0] == COMMAND_PREFIX:
            client.notify(frame(QUERY_PREFIX, Domain.colour_mode, lamp.mode))
            lamp.mode = bytes([0, 2, 0, 75, 1, 25, 0, 10, 20, 99, 40])

    monkeypatch.setattr(lamp, "handle", unsolicited)
    assert not await device.submit(VideoIntent("movie", saturation=75))
    assert not device.state.field("video_inline").confirmed


async def test_a_late_mode_reply_cannot_answer_a_later_read(device, lamp) -> None:
    lamp.drop[Domain.colour_mode] = 1
    with pytest.raises(ValueError, match="fresh complete"):
        await device.submit(VideoIntent("movie", saturation=75))
    client = lamp.clients[-1]
    client.notify(frame(QUERY_PREFIX, Domain.colour_mode, INITIAL))  # the dropped reply, late
    lamp.mode = bytes([0, 1, 0, 40, 0, 15, 0, 11, 22, 33, 44])
    assert await device.submit(VideoIntent("movie", saturation=75))
    assert lamp.mode == bytes([0, 1, 0, 75, 0, 15, 0, 11, 22, 33, 44])
    assert lamp.clients == [client]


@pytest.mark.parametrize(
    ("three", "names", "capture", "submode"),
    [
        (False, ["Part", "All"], "part", VideoSubmode.ZERO),
        (True, ["Smooth", "Vivid", "Solid"], "smooth", VideoSubmode.TWO),
    ],
)
def test_profile_layout_and_compiler_preserve_omitted_fields(lamp, three, names, capture, submode) -> None:
    assert MODEL.video is not None
    model = replace(MODEL, video=replace(MODEL.video, three_submodes=three))
    assert VideoSetting.CAPTURE_REGION in video_settings(model)
    assert Read.RELATIVE_BRIGHTNESS not in model.setting_reads
    descriptor = next(s for s in catalogue(model)["video"]["settings"] if s["id"] == "capture_region")
    assert [option["label"] for option in descriptor["fields"][0]["control"]["options"]] == names
    content = video_template(model, "movie")
    assert content["capture_mode"] is None
    assert content["saturation"] is None
    assert content["relative_brightness"] is None
    intent = compile_content(model, {**content, "capture_mode": capture}).intent
    assert isinstance(intent, VideoIntent) and intent.submode is submode


def test_inline_profile_bounds_follow_its_wire_fields(lamp) -> None:
    settings = {s["id"]: s for s in catalogue(MODEL)["video"]["settings"]}
    saturation = settings[VideoSetting.SATURATION]["fields"][0]["control"]
    softness = settings[VideoSetting.SOUND_EFFECTS]["fields"][1]["control"]
    assert (saturation["min"], saturation["max"]) == (1, 100)
    assert (softness["min"], softness["max"]) == (1, 100)
    assert settings[VideoSetting.SOUND_EFFECTS]["partial"] is True
    assert settings[VideoSetting.RELATIVE_BRIGHTNESS]["partial"] is True
