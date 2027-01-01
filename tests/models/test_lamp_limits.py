"""A lamp that states a different limit, starting value or menu gets it."""

import importlib
from dataclasses import replace
from types import SimpleNamespace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.breathing import Programme, ProgrammeCode, Session, inhale, upload
from custom_components.ha_govee_led_ble.models.editing import EffectError, RefusedValueError
from custom_components.ha_govee_led_ble.models.effects import NativeEffects
from custom_components.ha_govee_led_ble.models.lamp_presets import DevicePresets, PresetEdit, StoredScene
from custom_components.ha_govee_led_ble.models.music import (
    BY_LAMP,
    MusicParameterSpec,
    Repeated,
    bind_music,
    music_for_parts,
)
from custom_components.ha_govee_led_ble.models.music_effects import SeparationGradient, fountain, separation
from custom_components.ha_govee_led_ble.models.music_replies import BarColours
from custom_components.ha_govee_led_ble.models.part_status import individual_switches
from custom_components.ha_govee_led_ble.models.product import Music, Operations, Video
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.static_colour import flagged, send_section_rgb
from custom_components.ha_govee_led_ble.models.status import Read, exactly_one
from custom_components.ha_govee_led_ble.models.upload_terms import UploadTerms
from custom_components.ha_govee_led_ble.models.video import (
    AreaNames,
    Captures,
    PictureVideo,
    WhiteBalanceScale,
    WhiteBalanceSteps,
    capture_region_video,
    observe_picture,
    timed_blank_screen,
)
from custom_components.ha_govee_led_ble.models.vocab import (
    ACK,
    BlankScreenTimerChoices,
    Control,
    KelvinRange,
    MusicCode,
    MusicMode,
    SentDelay,
    Span,
    VideoSettings,
    WhiteBalanceGains,
)
from custom_components.ha_govee_led_ble.protocol.frame import RefusedFrameError, guard
from custom_components.ha_govee_led_ble.protocol.generated.standard_status import StandardStatus
from custom_components.ha_govee_led_ble.protocol.transport import Transfer, xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers import effect_bodies, standard_commands
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import (
    FIXED_DIY_DESTINATION,
    counted_upload_palette_diy,
)
from custom_components.ha_govee_led_ble.protocol.writers.video_settings import (
    white_balance_position,
    whole_relative_brightness,
)
from custom_components.ha_govee_led_ble.runtime.intents import (
    MusicIntent,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetOwn,
    frames,
)
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for
from tests.lamps import HRGBIC
from tests.lamps.picture import LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION
from tests.lamps.settings import GRADUAL
from tests.lamps.video import BORDER_VIDEO
from tests.models.variants import variants

PALETTE = ((1, 2, 3), (4, 5, 6))


def test_plain_music_sends_the_colour_the_lamp_states() -> None:
    frame = Operations.plain_music(automatic=(1, 2, 3))(1, 49, calm=False, colour=None)
    assert frame[5:8] == bytes((1, 2, 3))


def test_an_upload_takes_the_slots_the_lamp_states() -> None:
    assert Operations.upload_then_start(
        slots=(3, 9),
        upload_reply="status",
        write_start=Operations.diy_selector,
        numbered=False,
        confirm_start=False,
        before_write_interval=0.0,
    ).route.destination_range == (3, 9)
    assert (
        Operations.upload_then_start(
            fixed=800,
            upload_reply="status",
            write_start=Operations.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).route.destination_range
        is None
    )
    with pytest.raises(ValueError, match="DIY slots"):
        Operations.upload_then_start(
            upload_reply="status",
            write_start=Operations.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        )


def _separation(colours: tuple[int, int], sensitivity_alone: bool = False) -> MusicMode:
    return separation(
        code=MusicCode.separation,
        label="Separation",
        point=Span(1, 5, 3),
        gradient=False,
        speeds=SeparationGradient(99, 98),
        palette=PALETTE,
        colours=colours,
        sensitivity_alone=sensitivity_alone,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        point_label="Separation point",
        gradient_label="Gradient",
    )


def test_music_takes_the_palette_and_directions_the_lamp_states() -> None:
    mode = _separation((1, 8))
    assert mode.preset is not None and mode.preset.palette == PALETTE
    assert _separation((1, 8), sensitivity_alone=True).sensitivity_alone
    flow = fountain(
        code=MusicCode.fountain,
        label="Fountain",
        pieces={"clockwise": (3, 5)},
        speed=85,
        direction="clockwise",
        palette=PALETTE,
        directions=("clockwise",),
        colours=(1, 8),
        direction_labels={"clockwise": "Clockwise", "counterclockwise": "Counterclockwise", "two_way": "Two-way"},
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        setting_label="Direction",
    )
    assert flow.code == MusicCode.fountain
    assert flow.preset is not None and flow.preset.palette == PALETTE
    assert flow.parameters["direction"].options == ("clockwise",)


def test_a_lamp_is_asked_for_a_register_with_its_own_query() -> None:
    def own_query() -> bytes:
        return b""

    def describe(unit, spec, via, read):
        yield from HRGBIC.describe(unit, spec, via, read)
        yield spec.settings(
            replace(
                via.gradual(
                    GRADUAL,
                    is_on=exactly_one,
                    recover=False,
                    required=True,
                    readable=True,
                    trusts_ack=False,
                    ack_each=False,
                ),
                query=own_query,
            )
        )

    assert resolve_for(replace(HRGBIC, describe=describe)).status.queries.gradual is own_query


def test_part_music_starts_with_the_palette_the_lamp_states() -> None:
    mode = _separation((1, 8))
    combined = music_for_parts(
        "both",
        MusicCode.separation,
        {"ring": (mode,)},
        label="Both",
        palette=PALETTE,
        colours=(1, 8),
        ring="separation",
        sensitivity_alone=False,
        upload=effect_bodies.music_body,
        starts=BY_LAMP,
        part_labels={"ring": "Ring"},
    )
    assert combined.preset is not None and combined.preset.palette == PALETTE


def test_a_black_left_bar_keeps_the_colour_the_lamp_states() -> None:
    black, lit = SimpleNamespace(red=0, green=0, blue=0), SimpleNamespace(red=9, green=9, blue=9)
    body = SimpleNamespace(
        raw_sensitivity=1,
        mode_id=MusicCode.separation,
        sensitivity=1,
        has_fixed_colour=1,
        bar_colours=[black, lit],
        uploaded=False,
    )
    reading = BarColours(unlit=(1, 2, 3))(SimpleNamespace(mode_body=body, mode=0))
    assert reading.detail is not None and reading.detail.colours_by_target is not None
    assert reading.detail.colours_by_target[None] == (1, 2, 3)


def test_a_picture_starts_with_the_sound_and_saturation_bounds_the_lamp_states() -> None:
    start = VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50)
    video = capture_region_video(
        levels=(5, 90),
        start=start,
        whole_screen=False,
        start_level=50,
        start_sound=True,
        remembers=False,
        partial_edits=True,
        sound_is_on=exactly_one,
        areas=AreaNames("Capture region", "Capture area", "Full screen", "Part screen"),
    )
    assert isinstance(video.fresh, PictureVideo)
    assert video.fresh.first(0).sound_effects
    reply = SimpleNamespace(saturation=2, sound_effects=0, softness=50)
    assert observe_picture(reply, (5, 90), exactly_one)["saturation"] == 5
    assert observe_picture(reply, (5, 90), lambda value: value == 0)["sound_effects"]


def test_white_balance_starts_where_the_lamp_states() -> None:
    gains = (WhiteBalanceGains(1, 2), WhiteBalanceGains(3, 4), WhiteBalanceGains(5, 6))
    control = WhiteBalanceSteps(gains, adjustable=True, start=3, end_labels=("Blue", "Red"), evidence=ACK).control
    assert control == {"default": 3, "endpoints": ["Blue", "Red"]}
    with pytest.raises(ValueError, match="off the scale"):
        WhiteBalanceSteps(gains, adjustable=True, start=4, end_labels=("Blue", "Red"), evidence=ACK)


def test_a_self_reported_white_balance_starts_where_the_lamp_states() -> None:
    assert WhiteBalanceScale(range(1, 4), adjustable=True, start=2, evidence=Read.WHITE_BALANCE).control["default"] == 2
    assert (
        WhiteBalanceScale(range(1, 4), adjustable=True, start=None, evidence=Read.WHITE_BALANCE).control["default"]
        is None
    )
    with pytest.raises(ValueError, match="off the scale"):
        WhiteBalanceScale(range(1, 4), adjustable=True, start=4, evidence=Read.WHITE_BALANCE)


def test_video_capture_starts_on_the_choice_the_lamp_states() -> None:
    choices = (("one", 1), ("two", 2))
    named = {"one": "One", "two": "Two"}
    with pytest.raises(ValueError, match="not offered"):
        Captures(choices, "Capture", "Capture", partial=False, start="three", labels=named)
    contract = capture_region_video(
        levels=(1, 100),
        start=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
        whole_screen=False,
        start_level=50,
        start_sound=False,
        areas=AreaNames("Capture region", "Capture area", "Full screen", "Part screen"),
        remembers=False,
        partial_edits=True,
        sound_is_on=exactly_one,
    )
    captures = Captures(choices, "Capture", "Capture", partial=False, start="two", labels=named)
    with pytest.raises(ValueError, match="start on different captures"):
        replace(contract, captures=captures, areas=None)  # its command starts on a part screen

    def describe(unit, spec, via, read):
        for item in BORDER_VIDEO.describe(unit, spec, via, read):
            yield (
                replace(item, contract=replace(contract, captures=captures, fresh=None, areas=None))
                if isinstance(item, Video)
                else item
            )

    model = resolve_for(replace(BORDER_VIDEO, describe=describe), protocol="2/1", wifi_firmware="1.00.11")
    region = next(item for item in catalogue(model)["video"]["settings"] if item["id"] == "capture_region")
    assert region["fields"][0]["control"]["default"] == "two"


@pytest.mark.parametrize("detection", [LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION])
def test_blank_screen_starts_on_the_detection_the_lamp_states(detection) -> None:
    timers = BlankScreenTimerChoices(
        (LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION), (10,), (20,), SentDelay(5, 300, 10), SentDelay(120, 1800, 300)
    )
    control = timed_blank_screen(detection, 10, 20, timers, is_on=exactly_one, evidence=ACK, start=True)
    assert control.policy.detection == detection.code
    with pytest.raises(ValueError, match="detection is not offered"):
        timed_blank_screen(
            detection, 10, 20, timers._replace(detections=()), is_on=exactly_one, evidence=ACK, start=True
        )


def test_the_logo_takes_the_least_brightness_its_lamp_states() -> None:
    model = next(variant for variant in MODELS["H6042"].variants if "logo" in variant.own.settings)
    assert frames(model, SetOwn("logo", {"colour": (1, 2, 3), "brightness": 1}))
    with pytest.raises(RefusedValueError, match="between 1 and 100"):
        frames(model, SetOwn("logo", {"colour": (1, 2, 3), "brightness": 0}))


@pytest.mark.parametrize("start", [True, False])
def test_video_switches_start_as_the_lamp_states(start: bool) -> None:
    def describe(unit, spec, via, read):
        for item in BORDER_VIDEO.describe(unit, spec, via, read):
            if isinstance(item, Video) and item.blank_screen:
                blank = replace(item.blank_screen, start=start)
                yield replace(
                    item,
                    blank_screen=blank,
                    border=via.black_border(is_on=exactly_one, evidence=Read.BLACK_BORDER, start=start),
                )
            else:
                yield item

    model = resolve_for(replace(BORDER_VIDEO, describe=describe), protocol="2/1", wifi_firmware="1.00.11")
    settings = catalogue(model)["video"]["settings"]
    switches = [item for item in settings if item["id"] in {"blank_screen", "black_border"}]
    assert [item["fields"][0]["control"]["default"] for item in switches] == [start, start]


def test_a_music_palette_is_held_only_to_what_one_byte_counts() -> None:
    mode = _separation((1, 255))
    assert mode.palette_range == (1, 255)
    with pytest.raises(ValueError, match="palette range"):
        replace(mode, palette_range=(1, 256))


def test_music_takes_the_least_sensitivity_the_lamp_states() -> None:
    def describe(unit, spec, via, read):
        for item in HRGBIC.describe(unit, spec, via, read):
            yield replace(item, sensitivity=Span(5, 90, 70)) if isinstance(item, Music) else item

    model = resolve_for(replace(HRGBIC, describe=describe))
    assert model.music is not None
    content = {"kind": "music", "mode": model.music.modes[0].slug}
    assert catalogue(model)["music"]["sensitivity_min"] == 5
    assert compile_content(model, {**content, "sensitivity": 5})
    with pytest.raises(EffectError):
        compile_content(model, {**content, "sensitivity": 4})
    with pytest.raises(ValueError, match="outside model limits"):
        model.music.effective_sensitivity(4)
    assert model.music.effective_sensitivity(None) == 70
    assert catalogue(model)["music"]["sensitivity_start"] == 70
    assert music_template(model, content["mode"])["sensitivity"] == 70


_VARIANTS = [(sku, variant) for sku, product in MODELS.items() for variant in product.variants]
_PAIRED = {"H6046", "H6053"}  # their music selector shares its sub-command with the styled one
_SENSITIVITY_SUBS = {0x01, 0x03, 0x0C, 0x0E, 0x0F, 0x11}
_BREATHING = Programme(ProgrammeCode.relaxing, (inhale(4, (1, 2, 3), pause_ms=0),))


def _refused(model, sent: list[bytes], position: int, index: int, value: int) -> None:
    """The lamp takes the frames as built, and not with one byte changed."""
    guard(model.schema, sent, model.transfers)
    frame = bytearray(sent[position])
    frame[index] = value
    frame[-1] = xor_checksum(frame[:-1])
    with pytest.raises(RefusedFrameError):
        guard(model.schema, [*sent[:position], bytes(frame), *sent[position + 1 :]], model.transfers)


def test_each_lamp_refuses_a_music_sensitivity_past_its_own_limit() -> None:
    seen = set()
    for sku, model in _VARIANTS:
        spec = model.music_spec
        if spec is None or isinstance(spec.carry.sensitivity, Repeated):  # a repeated reading carries no limit
            continue
        music = bind_music(model, lights=model.lights or 20)
        for mode in music.modes if music else ():
            settings = mode.preset.settings if mode.preset else {}
            if callable(mode.starts):
                frame = mode.starts(mode.code, 50, settings)
            else:
                assert spec.start
                frame = spec.start(mode.code, 50, calm=False, colour=None)
            if frame[2] in _SENSITIVITY_SUBS or (sku in _PAIRED and frame[2] == 0x13):
                _refused(model, [frame], 0, 4, 100)
                seen.add(frame[2])
    assert seen == _SENSITIVITY_SUBS | {0x13}


def test_each_lamp_refuses_video_levels_past_its_own_limits() -> None:
    seen = set()
    for _sku, model in _VARIANTS:
        video = model.video
        if video is None:
            continue
        fresh = video.fresh
        if isinstance(fresh, PictureVideo) and type(fresh.start) is bool:
            frame = fresh.compose(0, fresh.first(0))
            for index in (5, 8):  # saturation, softness
                _refused(model, [frame], 0, index, 0)
                _refused(model, [frame], 0, index, 101)
            seen.add("picture")
        if video.whole_brightness is not None:
            for value in (0, 101):
                _refused(model, [whole_relative_brightness(50)], 0, 4, value)
            seen.add("whole brightness")
        if isinstance(video.white_balance, WhiteBalanceScale):
            for value in (0, 101):
                _refused(model, [white_balance_position(50)], 0, 4, value)
            seen.add("white balance")
    assert seen == {"picture", "whole brightness", "white balance"}


def test_each_lamp_refuses_a_section_mask_past_its_own_sections() -> None:
    seen = set()
    for sku, model in _VARIANTS:
        if model.static_colour and model.static_colour.write is send_section_rgb:
            _refused(model, [send_section_rgb((1, 2, 3), 0, (1, 2, 3), 1)], 0, 7, 0x80)
            seen.add(sku)
    assert seen


def test_each_lamp_refuses_a_breathing_brightness_past_its_own_limits() -> None:
    seen = set()
    for sku, model in _VARIANTS:
        if model.action("start_relaxing_breathing") is None:
            continue
        session = Session(1, 50, keeps_light_on=True, unknown_first=10, unknown_second=1)
        sent = [*upload(_BREATHING, session).frames, standard_commands.breathing(start=True)]
        brightness = 7  # after the frame head, the upload head and the programme's length
        for value in (19, 101):
            _refused(model, sent, 0, brightness, value)
        seen.add(sku)
    assert seen


@pytest.mark.parametrize(
    "intent",
    [
        lambda past: SegmentColour((((past,), (1, 2, 3)),)),
        lambda past: SegmentBrightness((past,), 50),
        lambda past: SegmentColourTemp((past,), 4000),
    ],
    ids=["colour", "brightness", "temperature"],
)
def test_each_lamp_refuses_a_section_it_does_not_have(intent) -> None:
    for _sku, model in _VARIANTS:
        past = max(model.segments, 0) + 1
        with pytest.raises(ValueError, match=r"out of range|does not support|with this identity"):
            frames(model, intent(past))


def test_a_choice_starts_on_an_option_the_lamp_lists() -> None:
    with pytest.raises(ValueError, match="not offered"):
        MusicParameterSpec.choice(
            MusicCode.sprawl,
            labels={},
            label="Setting",
        )


def test_a_flagged_reply_reads_the_whites_the_lamp_states() -> None:
    narrow = KelvinRange(2000, 9000, palette_aliases=True)
    assert flagged(narrow) == flagged(narrow) != flagged(KelvinRange(1000, 10000, palette_aliases=True))


def test_a_lamp_without_a_white_control_has_no_whites() -> None:
    commands = replace(resolve_for(HRGBIC).commands, whites=None, direct_rgb=None)
    for name in ("kelvin", "kelvin_direct_rgb"):
        with pytest.raises(ValueError, match="no white control"):
            getattr(commands, name)


def test_individual_switches_carry_what_the_lamp_states() -> None:
    status = individual_switches(remembers_appearance=True, confirm=ACK, restore_order="as listed")
    assert status.remembers_appearance


def _stored(name: str) -> StoredScene:
    return StoredScene(0, None)


def test_a_white_preset_outside_the_lamps_range_is_refused() -> None:
    presets = DevicePresets(
        request=lambda _: None,
        decode=lambda *_: (),
        add=lambda current, _: (current, []),
        reorder=lambda *_: [],
        delete=lambda *_: [],
        combined=False,
        upload=UploadTerms("status", before_write_interval=0.0),
    )
    white = KelvinRange(2700, 6500, palette_aliases=False)
    with pytest.raises(RefusedValueError, match="2700 to 6500 K"):
        PresetEdit(colour=2000).prepare(presets, (), white, None, 1, _stored)
    with pytest.raises(RefusedValueError, match="no white control"):
        PresetEdit(colour=3000).prepare(presets, (), None, None, 1, _stored)


def test_reported_sensitivity_stops_where_the_lamp_states() -> None:
    for most in (99, 200):
        reply = StandardStatus.ShortMusicReply(most)
        reply.raw_sensitivity = 150
        assert reply.reported_sensitivity == min(150, most)


@pytest.mark.parametrize(
    ("sku", "offered", "refused"),
    [("H7020", 2, 3), ("H705A", 9, 10), ("H705F", 9, 10), ("H7029", 24, 17)],
)
def test_each_lamp_refuses_more_strings_than_it_states(sku: str, offered: int, refused: int) -> None:
    schema = resolve_for(MODELS[sku]).schema
    assert guard(schema, [standard_commands.configured_strings(offered)], frozenset({Transfer.BYTE_INDEX}))
    with pytest.raises(RefusedFrameError):
        guard(schema, [standard_commands.configured_strings(refused)], frozenset({Transfer.BYTE_INDEX}))


@pytest.mark.parametrize(("sku", "offered", "refused"), [("H6102", 240, 241), ("H6199", FIXED_DIY_DESTINATION, 1)])
def test_each_lamp_refuses_a_destination_past_its_limit(sku: str, offered: int, refused: int) -> None:
    schema = resolve_for(MODELS[sku]).schema

    def upload(slot: int) -> list[bytes]:
        return counted_upload_palette_diy([(0, 0)], 50, [(1, 2, 3)], combined=False, slot=slot)

    assert guard(schema, upload(offered), frozenset({Transfer.COUNTED}))
    with pytest.raises(RefusedFrameError):
        guard(schema, upload(refused), frozenset({Transfer.COUNTED}))


def test_a_lamp_that_keeps_its_sensitivity_is_sent_the_value_it_states(monkeypatch) -> None:
    model = resolve_for(HRGBIC)
    music = model.music
    assert music is not None
    intent = MusicIntent(music.start_mode, 50)
    for kept in (7, 9):
        carry = replace(music.carry, sensitivity=Repeated(kept))
        monkeypatch.setitem(vars(model), "music", replace(music, carry=carry))
        sent = frames(model, intent)
        assert sent == frames(model, replace(intent, sensitivity=60))
        assert sent == frames(model, replace(intent, retained=kept))
        assert sent != frames(model, replace(intent, retained=kept + 1))


def test_a_new_native_design_starts_on_a_preset_the_lamp_offers() -> None:
    with pytest.raises(ValueError, match="starting preset is not offered"):
        NativeEffects({}, start=1, sections=None)


def test_every_lamp_that_takes_a_light_count_states_the_counts() -> None:
    lamps = 0
    for sku, model in variants():
        if Control.LIGHT_COUNT in model.controls:
            lamps += 1
            assert model.installation is not None and model.installation.counts, sku
    assert lamps


@pytest.mark.parametrize("sku", ["h6117", "h6125", "h6127"])
def test_a_short_strip_counts_its_fountain_pieces_from_its_own_length(sku: str) -> None:
    music = importlib.import_module(f"custom_components.ha_govee_led_ble.models.{sku}.music")
    modes = {mode.slug: mode for mode in music.uploaded_effects(15)}
    fountain_mode = modes["fountain"]

    assert fountain_mode.preset is not None and fountain_mode.preset.settings["speed"] == 80
    direction = fountain_mode.parameters["direction"]
    straight = direction.settings("direction", "clockwise")
    two_way = direction.settings("direction", "two_way")
    assert max(straight.values()) == 5 and max(two_way.values()) == 3
