"""Picture/capture video with fresh state and no inferred defaults."""

from dataclasses import replace
from functools import partial
from unittest.mock import patch

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.ha_govee_led_ble.defaults import get_defaults
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import video_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.video_routes import bind_video
from custom_components.ha_govee_led_ble.models.vocab import (
    Pacing,
    PictureStyle,
    VideoLayout,
)
from custom_components.ha_govee_led_ble.protocol.transport import COMMAND_PREFIX, QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import BlankScreen, EdgeBrightness, VideoIntent, check_video
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from custom_components.ha_govee_led_ble.studio import DATA_KEY
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import ADDRESS, Domain, Speaks, frame
from tests.lamps import PARTS
from tests.runtime.products import paced
from tests.studio_client import SESSION, live, ws


def _picture(unit, spec, via, read, *, layout, settings=False):
    start = {
        VideoLayout.FOUR_STYLE: via.four_style,
        VideoLayout.PICTURE_CAPTURE_NORMALISED: via.normalised_capture,
    }.get(layout, via.clamped_capture)
    yield spec.light(power=via.power, rgb=via.rgb, white=via.kelvin(2000, 9000))
    yield spec.video(
        ("movie", "game"),
        start,
        edit=via.edit_fresh_video,
        sound=via.sound_effects,
        edges=via.edge_levels if settings else None,
        blank_screen=via.blank_screen(10, 120) if settings else None,
    )
    yield spec.reports(read.mode, read.video)


def _product(layout, *, settings=False):
    return paced(
        replace(PARTS, sku="HPICTURE", describe=partial(_picture, layout=layout, settings=settings)),
        Pacing(reply=0.05, read=0.05),
    )


MODEL = _product(VideoLayout.PICTURE_CAPTURE_CLAMPED).resolve()
SPEAKS = Speaks(MODEL, "HPICTURE_EEFF", b"1.00.01", b"3.05.01", "segments", 4)
pytestmark = pytest.mark.parametrize("lamp", [SPEAKS], indirect=True)
INITIAL = bytes([0, 0, 8, 35, 1, 2, 25])


def test_picture_capture_refuses_inline_or_invalid_retained_settings(lamp) -> None:
    intent = VideoIntent("game")
    with pytest.raises(ValueError, match="inline video"):
        intents.inline_video(MODEL, intent, None)
    with pytest.raises(ValueError, match="between 1 and 100"):
        intents.picture_capture_video(MODEL, intent, intents.PictureSettings(True, 101, False, 25))


FULL = VideoIntent("game", whole_screen=True, saturation=40, sound_effects=False, softness=60)


def test_four_style_profiles_keep_source_and_style_independent(lamp) -> None:
    assert MODEL.video is not None
    model = _product(VideoLayout.FOUR_STYLE).resolve()
    for mode in ("movie", "game"):
        template = video_template(model, mode)
        assert compile_content(model, template).intent == VideoIntent(mode)
        for style in PictureStyle:
            authored = {**template, "capture_mode": style.name.lower()}
            assert compile_content(model, authored).intent == VideoIntent(mode, picture_style=style)
    with pytest.raises(ValueError, match="Boolean capture"):
        check_video(model, FULL)
    with pytest.raises(ValueError, match="invalid picture style"):
        check_video(model, VideoIntent("movie", picture_style=99))
    with pytest.raises(ValueError, match="does not support picture style"):
        check_video(MODEL, VideoIntent("movie", picture_style=next(iter(PictureStyle))))
    with pytest.raises(ValueError, match="inline-zone"):
        check_video(MODEL, VideoIntent("movie", inline_zones=(10, 20, 30, 40)))


@pytest.fixture(
    params=[VideoLayout.PICTURE_CAPTURE, VideoLayout.PICTURE_CAPTURE_CLAMPED, VideoLayout.PICTURE_CAPTURE_NORMALISED]
)
def model(request, monkeypatch):
    if request.param is VideoLayout.PICTURE_CAPTURE:
        # The unmodified capture layout has no production route.
        def raw_capture(model):
            video = bind_video(model)
            if model.sku != "HPICTURE":
                return video
            assert video is not None
            return replace(video, layout=request.param)

        monkeypatch.setattr("custom_components.ha_govee_led_ble.models.product.bind_video", raw_capture)
    return _product(request.param).resolve()


@pytest.fixture
async def device(hass, lamp, model):
    lamp.mode = INITIAL
    device = Device(hass, ADDRESS, model.product)
    yield device
    await device.release()


@pytest.fixture
async def studio(hass, setup_entry, lamp, hass_ws_client, model):
    lamp.power, lamp.mode = True, INITIAL
    with patch.dict(MODELS, {model.sku: model.product}):
        entry = await setup_entry(model.sku)
        client = await hass_ws_client(hass)
        yield model, entry, client


@pytest.mark.parametrize(("picture", "whole"), [(0, False), (0, True), (1, False), (1, True)])
async def test_explicit_selection_emits_picture_before_capture(device, lamp, picture, whole) -> None:
    lamp.mode = None
    intent = replace(FULL, mode="movie" if picture == 0 else "game", whole_screen=whole)
    assert await device.submit(intent)
    assert lamp.mode == bytes([0, picture, 9 if whole else 8, 40, 0, 2, 60])


async def test_partial_video_preserves_fresh_parameters_without_brightness(device, lamp) -> None:
    device.state.remembered.update(video_saturation=99, video_softness=88, video_brightness=77)
    assert await device.submit(VideoIntent("game", saturation=75))
    assert lamp.mode == bytes([0, 1, 8, 75, 1, 2, 25])
    assert device.state.field("video_softness").confirmed
    assert "video_brightness" not in device.state.fields
    queries = [i for i, item in enumerate(lamp.written) if item[:2] == bytes([QUERY_PREFIX, Domain.colour_mode])]
    writes = [i for i, item in enumerate(lamp.written) if item[0] == COMMAND_PREFIX]
    assert len(queries) == 2 and queries[0] < writes[0] < queries[1]


@pytest.mark.parametrize(
    "body", [bytes([0, 7, 8, 35, 1, 2, 25]), bytes([0, 0, 8, 35, 1, 2, 0]), bytes([0, 0, 8, 35, 1, 2, 127])]
)
async def test_unknown_picture_or_softness_refuses_partial_but_allows_complete(device, lamp, body) -> None:
    lamp.mode = body
    with pytest.raises(ValueError, match="fresh usable current"):
        await device.submit(VideoIntent("movie", saturation=70))
    assert not any(item[0] == COMMAND_PREFIX for item in lamp.written)
    assert await device.submit(FULL)
    assert lamp.mode == bytes([0, 1, 9, 40, 0, 2, 60])


async def test_malformed_capture_keeps_each_declared_policy(device, lamp, model) -> None:
    lamp.mode = bytes([0, 0, 10, 35, 1, 2, 25])
    assert model.video is not None
    if model.video.layout is VideoLayout.PICTURE_CAPTURE:
        with pytest.raises(ValueError, match="fresh usable current"):
            await device.submit(VideoIntent("movie", saturation=70))
        assert not any(item[0] == COMMAND_PREFIX for item in lamp.written)
    else:
        assert await device.submit(VideoIntent("movie", saturation=70))
        capture = 9 if model.video.layout is VideoLayout.PICTURE_CAPTURE_CLAMPED else 8
        assert lamp.mode == bytes([0, 0, capture, 70, 1, 2, 25])


def test_raw_reply_diagnostics_and_fixed_byte_are_preserved(model, lamp) -> None:
    reply = decode(model, frame(QUERY_PREFIX, Domain.colour_mode, bytes([0, 7, 10, 255, 2, 99, 255])))
    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("video", 7)
    assert reply.fields["video_capture_raw"] == 10
    assert reply.fields["video_saturation"] == 1
    assert reply.fields["video_sound_effects"] is False
    assert reply.fields["video_softness"] == -1
    assert "video_brightness" not in reply.fields


@pytest.mark.parametrize("missing", ["whole_screen", "saturation", "sound_effects", "softness"])
async def test_partial_selection_cannot_enter_without_current_video(device, lamp, missing) -> None:
    lamp.mode = None
    with pytest.raises(ValueError, match="fresh usable current"):
        await device.submit(replace(FULL, **{missing: None}))
    assert not any(item[0] == COMMAND_PREFIX for item in lamp.written)


async def test_ack_or_remembered_values_do_not_confirm_ignored_video(device, lamp) -> None:
    lamp.ignore_writes = True
    assert not await device.submit(VideoIntent("movie", saturation=70))
    assert not device.state.field("video_saturation").confirmed
    assert not device.state.field("mode").confirmed


@pytest.mark.parametrize("intent", [FULL, VideoIntent("game")])
async def test_missing_fresh_mode_reply_prevents_even_complete_write(device, lamp, intent) -> None:
    lamp.drop[Domain.colour_mode] = 1
    with pytest.raises(ValueError, match="fresh complete video reply"):
        await device.submit(intent)
    assert not any(item[0] == COMMAND_PREFIX for item in lamp.written)


@pytest.mark.parametrize("mode", ["movie", "game"])
def test_fresh_template_only_includes_authored_registers(model, lamp, mode) -> None:
    model = _product(model.video.layout, settings=True).resolve()
    template = video_template(model, mode)
    assert compile_content(model, template).intent == VideoIntent(mode)
    edits = {"relative_brightness": {"left": 20, "top": 30, "right": 40, "bottom": 50}, "blank_screen": False}
    assert compile_content(model, {**template, **edits}).intent == VideoIntent(
        mode, settings=(EdgeBrightness((20, 30, 40, 50)), BlankScreen(False))
    )


async def test_profile_and_studio_reuse_existing_choices_without_defaults(device, lamp, model) -> None:
    template = video_template(model, "game")
    assert all(
        template[key] is None for key in ("full_screen", "saturation", "sound_effects", "sound_effects_softness")
    )
    assert await device.submit(compile_content(model, {**template, "saturation": 70}).intent)
    assert lamp.mode == bytes([0, 1, 8, 70, 1, 2, 25])
    projection = catalogue(model)["video"]
    assert projection is not None
    assert [item["id"] for item in projection["modes"]] == ["movie", "game"]
    capture = next(item for item in projection["settings"] if item["id"] == "capture_region")
    assert capture["fields"][0]["key"] == "full_screen"
    assert capture["partial"]


@pytest.mark.parametrize("complete", [False, True])
async def test_studio_live_preserves_omissions_and_does_not_save(hass, lamp, studio, complete) -> None:
    model, entry, client = studio
    defaults = get_defaults(hass)
    assert defaults is not None
    catalogue = video_template(model, "movie")
    saved = {**catalogue, "full_screen": True, "saturation": 99, "sound_effects": True, "sound_effects_softness": 88}
    await defaults.set_template(entry.entry_id, model, "template:video:movie", saved, "2026-12-01T00:00:00Z")
    assert defaults.saved(entry.entry_id, model, VideoIntent("movie")) == compile_content(model, saved).intent
    assert defaults.saved(entry.entry_id, model, VideoIntent("game")) is None
    assert entry.runtime_data.device.state.reported("video_softness") == 25
    lamp.mode = bytes([0, 0, 9, 22, 0, 2, 55])
    content = (
        {**catalogue, "full_screen": False, "saturation": 75, "sound_effects": True, "sound_effects_softness": 60}
        if complete
        else {**catalogue, "saturation": 75}
    )
    before = len(lamp.written)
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
    assert lamp.mode == bytes([0, 0, 8, 75, 1, 2, 60] if complete else [0, 0, 9, 75, 0, 2, 55])
    physical = lamp.written[before:]
    queries = [i for i, item in enumerate(physical) if item[:2] == bytes([QUERY_PREFIX, Domain.colour_mode])]
    writes = [i for i, item in enumerate(physical) if item[0] == COMMAND_PREFIX]
    assert len(queries) == 2 and len(writes) == 1 and queries[0] < writes[0] < queries[1]
    stored = defaults.template(entry.entry_id, "template:video:movie")
    assert stored is not None and stored["content"] == saved


@pytest.mark.parametrize(
    "fresh", [None, bytes([0, 7, 8, 35, 1, 2, 25]), bytes([0, 0, 8, 35, 1, 2, 0]), bytes([0, 0, 8, 35, 1, 2, 127])]
)
async def test_studio_live_partial_refuses_unusable_fresh_reply_before_write(hass, lamp, studio, fresh) -> None:
    model, entry, client = studio
    lamp.mode = fresh
    before = len(lamp.written)
    content = {**video_template(model, "movie"), "saturation": 75}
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
    assert session.status is not None and session.status["phase"] == "failed"
    assert not any(item[0] == COMMAND_PREFIX for item in lamp.written[before:])
    defaults = get_defaults(hass)
    assert defaults is not None and defaults.template(entry.entry_id, "template:video:movie") is None


async def test_studio_template_save_validates_complete_and_partial_then_resets_without_writes(lamp, studio) -> None:
    model, entry, client = studio
    catalogue = video_template(model, "movie")
    target = {
        "config_entry_id": entry.entry_id,
        "template_id": "template:video:movie",
        "updated_at": "2026-12-01T00:00:00Z",
    }
    before = len(lamp.written)
    full = {**catalogue, "full_screen": True, "saturation": 40, "sound_effects": False, "sound_effects_softness": 60}
    with patch(
        "custom_components.ha_govee_led_ble.protocol.writers.standard_commands.picture_capture_video_selector",
        side_effect=AssertionError("template validation must not construct a physical frame"),
    ):
        for content in (full, {**catalogue, "saturation": 70}, catalogue):
            result = await ws(client, "template/default/set", **target, content=content)
            assert result["success"], result
            assert result["result"]["has_default"] is (content != catalogue)
            assert result["result"]["content"] == content
    assert len(lamp.written) == before


async def test_studio_live_refuses_unsupported_selector_field_before_write(lamp, studio) -> None:
    model, entry, client = studio
    before = len(lamp.written)
    result = await live(
        client,
        entry,
        1,
        {**video_template(model, "movie"), "brightness": 40},
        origin_kind="catalogue_template",
        origin_id="template:video:movie",
    )
    assert not result["success"]
    assert not any(item[0] == COMMAND_PREFIX for item in lamp.written[before:])


@pytest.mark.parametrize("mode", ["movie", "game"])
@pytest.mark.parametrize("complete", [False, True])
async def test_named_video_recall_after_save_and_reset_preserves_fresh_omissions(
    hass, lamp, studio, mode, complete
) -> None:
    model, entry, client = studio
    catalogue = video_template(model, mode)
    content = (
        {**catalogue, "full_screen": False, "saturation": 70, "sound_effects": True, "sound_effects_softness": 60}
        if complete
        else {**catalogue, "saturation": 70}
    )
    target = {
        "config_entry_id": entry.entry_id,
        "template_id": f"template:video:{mode}",
        "updated_at": "2026-12-01T00:00:00Z",
    }
    assert (await ws(client, "template/default/set", **target, content=content))["success"]
    source = int(mode == "game")
    named = next(item for item in entry.runtime_data.effect_entries() if item.source == "video" and item.value == mode)
    select = {"entity_id": f"light.govee_{model.sku.lower()}", "effect": named.display_label}
    lamp.mode = bytes([0, 0, 9, 22, 0, 2, 55])
    before = len(lamp.written)
    await hass.services.async_call("light", "turn_on", select, blocking=True)
    assert lamp.mode == bytes([0, source, 9, 22, 0, 2, 55])
    physical = lamp.written[before:]
    queries = [i for i, item in enumerate(physical) if item[:2] == bytes([QUERY_PREFIX, Domain.colour_mode])]
    writes = [i for i, item in enumerate(physical) if item[0] == COMMAND_PREFIX]
    assert len(queries) == 2 and len(writes) == 1 and queries[0] < writes[0] < queries[1]
    lamp.mode = bytes([0, source, 8, 24, 1, 2, 45])
    assert await entry.runtime_data.submit(VideoIntent(mode, saturation=90))
    assert lamp.mode == bytes([0, source, 8, 90, 1, 2, 45])
    assert (await ws(client, "template/default/set", **target, content=catalogue))["success"]
    lamp.mode = bytes([0, 0, 9, 21, 0, 2, 65])
    await hass.services.async_call("light", "turn_on", select, blocking=True)
    assert lamp.mode == bytes([0, source, 9, 21, 0, 2, 65])


@pytest.mark.parametrize("fresh", [None, bytes([0, 7, 8, 35, 1, 2, 25])])
async def test_named_video_enters_from_known_non_video_but_refuses_unusable_video(hass, lamp, studio, fresh) -> None:
    model, entry, client = studio
    assert (
        await ws(
            client,
            "template/default/set",
            config_entry_id=entry.entry_id,
            template_id="template:video:movie",
            content={**video_template(model, "movie"), "saturation": 70},
            updated_at="2026-12-01T00:00:00Z",
        )
    )["success"]
    named = next(
        item for item in entry.runtime_data.effect_entries() if item.source == "video" and item.value == "movie"
    )
    lamp.mode = fresh
    before = len(lamp.written)
    select = {"entity_id": f"light.govee_{model.sku.lower()}", "effect": named.display_label}
    if fresh is None:
        await hass.services.async_call("light", "turn_on", select, blocking=True)
        assert lamp.mode == bytes([0, 0, 8, 50, 0, 2, 50])
    else:
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call("light", "turn_on", select, blocking=True)
        assert not any(item[0] == COMMAND_PREFIX for item in lamp.written[before:])
