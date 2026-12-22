"""Saved-effect content that would set protocol bits outside its own fields, or settings its model lacks, is refused."""

import copy
from dataclasses import replace
from typing import cast

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND, EffectError
from custom_components.ha_govee_led_ble.effects.templates import music_template, video_template
from custom_components.ha_govee_led_ble.models.authoring import (
    STANDARD_PALETTE,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from custom_components.ha_govee_led_ble.models.music import (
    GRAFFITI_MUSIC_MODE,
    MUSIC_PALETTE,
    SPRAWL_MUSIC_MODE,
    STANDARD_MUSIC_MODES,
    MusicMode,
    MusicModeOverride,
    MusicParameterSpec,
    MusicPreset,
    RgbicMusicOptions,
)
from custom_components.ha_govee_led_ble.models.vocab import (
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Capability,
    Case,
    ConnectRead,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    Music,
    Outcome,
    Read,
    Recipe,
    Rule,
    SectionLayout,
    Transfer,
    VideoSetting,
    When,
    WhiteBalanceScale,
    build,
    outcomes,
    resolve,
    rgbic_music,
)
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlackBorder,
    BlankScreen,
    HdrContrast,
    MusicIntent,
    PaletteDiy,
    SegmentColour,
    VideoIntent,
    WhiteBalance,
    complete,
    frames,
)
from custom_components.ha_govee_led_ble.studio import projection
from tests.lamps import BORDER_VIDEO, DIRECT_VIDEO, HRGBIC, PAIRED_MUSIC
from tests.lamps import HVIDEO as VIDEO_MODEL
from tests.models.check import check

MODEL = resolve(HRGBIC, "1.06.00", "1.00.03", (10, 1))

FIXED_CODE = 7

ADVANCED = "template:native-diy:501"


def test_hdr_positions_are_optional_and_independent_of_saturation() -> None:
    assert BORDER_VIDEO.video is not None
    model = replace(BORDER_VIDEO, video=replace(BORDER_VIDEO.video, registers=frozenset({VideoSetting.HDR_CONTRAST})))
    template = video_template(model, "movie")
    assert template["hdr_contrast"] is None
    for position in range(1, 5):
        intent = compile_content(model, {**template, "hdr_contrast": position}).intent
        assert isinstance(intent, VideoIntent) and intent.settings == (HdrContrast(position),)
        assert frames(model, intent.settings[0])[0][:6] == bytes([0x33, 0xA9, 0x11, 2, 1, position])
    for invalid in (False, 0, 5, 50):
        with pytest.raises(EffectError, match="hdr_contrast"):
            compile_content(model, {**template, "hdr_contrast": invalid})
    omitted = compile_content(model, template).intent
    assert isinstance(omitted, VideoIntent)
    assert not complete(omitted, lambda _: None, lambda _: VideoIntent("movie", settings=(HdrContrast(2),))).settings


def test_black_border_profile_is_optional_typed_and_admitted_by_wifi_firmware() -> None:
    template = video_template(BORDER_VIDEO, "movie")
    assert template["black_border"] is None
    descriptor = next(
        setting
        for setting in projection.catalogue(BORDER_VIDEO)["video"]["settings"]
        if setting["id"] == "black_border"
    )
    assert descriptor["fields"][0]["control"] == {"kind": "switch", "default": False}
    for enabled in (False, True):
        intent = compile_content(BORDER_VIDEO, {"kind": "video", "mode": "movie", "black_border": enabled}).intent
        assert isinstance(intent, VideoIntent)
        assert intent.settings == (BlackBorder(enabled),)
        assert frames(BORDER_VIDEO, intent.settings[0])[0][:5] == bytes([0x33, 0xA9, 0x0B, 1, enabled])
    for omitted in ({}, {"black_border": None}):
        intent = compile_content(BORDER_VIDEO, {"kind": "video", "mode": "movie", **omitted}).intent
        assert isinstance(intent, VideoIntent)
        assert not complete(
            intent, lambda _key: None, lambda _intent: VideoIntent("movie", settings=(BlackBorder(True),))
        ).settings
    with pytest.raises(EffectError, match="true or false"):
        compile_content(BORDER_VIDEO, {"kind": "video", "mode": "movie", "black_border": 1})
    gated = replace(
        BORDER_VIDEO,
        rules=(
            Rule(
                "border needs Wi-Fi firmware",
                cases=(Case((When(wifi_firmware_at_least="1.00.11"),), Outcome(video_registers_black_border=True)),),
                otherwise=Outcome(video_registers_black_border=False),
            ),
        ),
    )
    for firmware, admitted in ((None, False), ("1.00.10", False), ("1.00.11", True)):
        model = resolve(gated, "9.00.00", "3.02.01", (2, 1), wifi_firmware=firmware)
        assert (VideoSetting.BLACK_BORDER in model.video_settings) is admitted
        if admitted:
            assert frames(model, BlackBorder(False))
        else:
            with pytest.raises(ValueError, match="black_border"):
                frames(model, BlackBorder(False))


def test_direct_white_balance_uses_one_scale_without_gains_or_an_assumed_position() -> None:
    assert video_template(DIRECT_VIDEO, "movie")["white_balance_position"] is None
    descriptor = next(
        setting
        for setting in projection.catalogue(DIRECT_VIDEO)["video"]["settings"]
        if setting["id"] == "white_balance"
    )
    assert descriptor["fields"][0]["control"] == {"kind": "number", "default": None, "min": 1, "max": 100}
    for position in (1, 50, 100):
        compiled = compile_content(DIRECT_VIDEO, {"kind": "video", "mode": "movie", "white_balance_position": position})
        assert isinstance(compiled.intent, VideoIntent)
        assert compiled.intent.settings == (WhiteBalance(position),)
        assert frames(DIRECT_VIDEO, compiled.intent.settings[0])[0][:5] == bytes([0x33, 0xA9, 6, 1, position])
    for invalid_position in (0, 101, -1, True, 1.5):
        with pytest.raises(EffectError):
            compile_content(
                DIRECT_VIDEO, {"kind": "video", "mode": "movie", "white_balance_position": invalid_position}
            )
        with pytest.raises(ValueError, match="white balance must be a position"):
            frames(DIRECT_VIDEO, WhiteBalance(cast(int, invalid_position)))
    for omitted in ({}, {"white_balance_position": None}):
        intent = compile_content(DIRECT_VIDEO, {"kind": "video", "mode": "movie", **omitted}).intent
        assert isinstance(intent, VideoIntent)

        def default(_intent):
            return VideoIntent("movie", settings=(WhiteBalance(50),))

        for model in (DIRECT_VIDEO, VIDEO_MODEL):
            assert complete(intent, lambda _key: None, default, model=model).settings == ()
    assert DIRECT_VIDEO.video is not None
    assert DIRECT_VIDEO.video.white_balance is WhiteBalanceScale.DIRECT_POSITION


@pytest.mark.parametrize("code", [0x4B, 0x43])
@pytest.mark.parametrize("per_mode", [False, True])
def test_counted_palette_style_edit_uploads_before_selecting(code: int, per_mode: bool) -> None:
    mode = MusicMode(
        "styled",
        CountedPaletteMusic.HeadsMode(code),
        MusicPreset(((1, 2, 3),), {"style": CountedPaletteMusic.MusicStyle.dynamic}),
        counted_palette=per_mode,
        parameters={"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.dynamic)},
    )
    music = Music(body_format="standard" if per_mode else "counted_palette", modes=(mode,))
    model = replace(MODEL, sku="MUSICCOUNTED", rules=(), music=music)
    content = music_template(model, mode.slug)
    content["parameters"]["style"] = "soft"
    intent = compile_content(model, content).intent
    assert isinstance(intent, MusicIntent)
    upload, _, selector = frames(model, replace(intent, sensitivity=50, power_on=False))
    assert upload[4:11] == bytes((0x41, code, 1, 1, 2, 3, 1))
    assert selector[:5] == bytes((0x33, 5, 0x13, code, 50))
    assert frames(model, replace(intent, sensitivity=50, sensitivity_only=True)) == [selector]


def test_counted_palette_mode_without_preset_starts_with_just_the_selector() -> None:
    mode = MusicMode("plain", 5, colour_modes=(), default_colour_mode=None)
    music = Music(body_format="counted_palette", modes=(mode,))
    model = replace(MODEL, sku="MUSICCOUNTED", rules=(), music=music)
    [selector] = frames(model, MusicIntent("plain", 40, power_on=False))
    assert selector[:5] == bytes.fromhex("3305130528")
    with pytest.raises(ValueError, match="has no fixed colour"):
        frames(model, MusicIntent("plain", 40, colour=(1, 2, 3)))


@pytest.mark.parametrize(
    "mode",
    [
        MusicMode("plain", 5),
        MusicMode("plain", 5, colour_modes=("auto",), default_colour_mode=None),
        MusicMode("plain", 5, colour_modes=(), default_colour_mode="auto"),
        MusicMode("plain", 5, colour_modes=(), default_colour_mode=None, supports_calm=True),
        MusicMode(
            "plain",
            5,
            colour_modes=(),
            default_colour_mode=None,
            parameters={"style": MusicParameterSpec("switch", False)},
        ),
        MusicMode("plain", 5, colour_modes=(), default_colour_mode=None, palette_range=(2, 3)),
        MusicMode(
            "styled",
            5,
            MusicPreset(((1, 2, 3),), {"background": (4, 5, 6)}),
            parameters={"background": MusicParameterSpec("colour", (4, 5, 6), allow_none=True)},
        ),
        MusicMode(
            "styled",
            5,
            MusicPreset(((1, 2, 3),), {"background": 0, "brightness": 15}),
            parameters={"background": MusicParameterSpec("colour", (0, 0, 0))},
        ),
    ],
)
def test_counted_palette_selector_rejects_unwritable_settings(mode: MusicMode) -> None:
    with pytest.raises(ValueError, match="counted-palette music"):
        Music(body_format="counted_palette", modes=(mode,))


def test_counted_palette_colour_and_brightness_keep_their_declared_order() -> None:
    mode = MusicMode(
        "background",
        CountedPaletteMusic.HeadsMode.hopping,
        MusicPreset(((1, 2, 3),), {"base_colour": (0, 0, 0), "relative_brightness": 15}),
        parameters={
            "base_colour": MusicParameterSpec("colour", (0, 0, 0)),
            "relative_brightness": MusicParameterSpec("number", 15, maximum=50),
        },
    )
    model = replace(MODEL, sku="MUSICCOUNTED", rules=(), music=Music(body_format="counted_palette", modes=(mode,)))
    content = music_template(model, mode.slug)
    content.update(parameters={"relative_brightness": 30, "base_colour": [4, 5, 6]}, palette=[[7, 8, 9]])
    intent = compile_content(model, content).intent
    assert isinstance(intent, MusicIntent)
    upload, _, selector = frames(model, replace(intent, power_on=False))
    assert upload[4:14] == bytes.fromhex("4148010708090405061e")
    assert selector[:5] == bytes.fromhex("3305134863")


def test_compact_music_uses_identity_format_and_mode_specific_palette_limits() -> None:
    mode = MusicMode(
        "hopping",
        0x33,
        MusicPreset(((1, 2, 3), (4, 5, 6)), {"gradient": 0, "companion": 25}),
        parameters={"gradient": MusicParameterSpec("switch", False)},
        palette_range=(2, 3),
    )
    model = replace(MODEL, sku="HZCOMPACT", rules=(), music=Music(modes=(mode,), body_format="compact"))
    limits = projection.catalogue(model)["music"]["settings"]["hopping"]["palette"]
    assert (limits["min"], limits["max"]) == (2, 3)
    content = {"kind": "music", "mode": "hopping", "sensitivity": 50, "palette": [[1, 2, 3]], "parameters": {}}
    with pytest.raises(EffectError, match="palette"):
        compile_content(model, content)
    content["palette"] = [[1, 2, 3], [4, 5, 6]]
    content["parameters"] = {"gradient": True}
    compiled = compile_content(model, content)
    assert isinstance(compiled.intent, MusicIntent)
    sent = frames(model, replace(compiled.intent, power_on=False))
    assert sent[0][4:16] == bytes.fromhex("413302010203040506011900")
    assert sent[-1][:5] == bytes.fromhex("3305133332")
    with pytest.raises(ValueError, match="2 to 3"):
        frames(model, MusicIntent("hopping", palette=((1, 2, 3),), power_on=False))


def test_compact_music_select_parameter_uses_its_declared_wire_value() -> None:
    mode = MusicMode(
        "directional",
        0x63,
        MusicPreset(((1, 2, 3),), {"gradient": 0, "direction": 0}),
        parameters={"direction": MusicParameterSpec("select", "up", options=("up", "down"), wire_values=(0, 1))},
    )
    model = replace(MODEL, sku="HZCOMPACT", rules=(), music=Music(modes=(mode,), body_format="compact"))
    sent = frames(model, MusicIntent("directional", parameters=(("direction", "down"),), power_on=False))
    assert sent[0][4:13] == bytes.fromhex("416301010203000100")
    with pytest.raises(ValueError, match="wire values"):
        MusicParameterSpec("select", "up", options=("up", "down"), wire_values=(0,))


def test_music_body_format_follows_resolved_identity() -> None:
    compact = Music(
        body_format="compact",
        modes=(MusicMode("hopping", 0x33, MusicPreset(((1, 2, 3),), {"gradient": 0, "companion": 25})),),
    )
    rule = Rule(
        "music dialect by identity",
        cases=(Case((When("2.00.00"),), Outcome(music=compact)),),
        otherwise=Outcome(music=Music(recipe=Recipe.RGBIC)),
    )
    model = replace(HRGBIC, rules=(rule,))
    standard = resolve(model, "1.00.00", "1.00.03")
    resolved_compact = replace(resolve(model, "2.00.00", "1.00.03"), sku="HZCOMPACT")
    intent = MusicIntent("hopping", sensitivity=50, power_on=False)
    assert frames(standard, intent) != frames(resolved_compact, intent)
    assert frames(resolved_compact, intent)[0][4:13] == bytes.fromhex("413301010203001900")


@pytest.mark.parametrize("field", ["brightness_algorithm", "unknown_type_high", "unknown_type_low"])
def test_named_layer_flags_are_range_checked(field: str) -> None:
    content = copy.deepcopy(projection.templates(MODEL)[ADVANCED])
    content["layers"][0][field] = 16

    with pytest.raises(EffectError):
        compile_content(MODEL, content, diy_code=0)


MOVIE = video_template(VIDEO_MODEL, "movie")


def test_layered_preset_cannot_be_redirected_to_another_destination() -> None:
    with pytest.raises(EffectError, match="runs only from code"):
        compile_content(MODEL, projection.templates(MODEL)[ADVANCED], diy_code=42)


def test_source_effects_refuse_missing_or_incompatible_targets() -> None:
    route = MODEL.effects[EffectKind.PALETTE]
    model = replace(MODEL, effects={EffectKind.SECTION_FADE: route, EffectKind.RIPPLE_COMPOSE: route})
    fade = {"kind": "section_fade", "speed": 50}
    with pytest.raises(EffectError, match="require a target"):
        compile_content(model, fade, diy_code=24)
    with pytest.raises(EffectError, match="unsupported source fade target"):
        compile_content(model, {**fade, "target": "whole"}, diy_code=24)
    with pytest.raises(EffectError, match="two to eight colours"):
        compile_content(model, {**fade, "target": "top", "palette": [[255, 0, 0]]}, diy_code=24)
    with pytest.raises(EffectError, match="combined scene"):
        compile_content(model, {"kind": "ripple_compose", "target": "missing"}, diy_code=24)


def test_saved_paint_cannot_assume_the_destination_has_the_same_styles() -> None:
    draft = {"kind": "painted", "speed": 50, "effect": "withdrawn"}
    with pytest.raises(EffectError, match="unknown painted effect"):
        compile_content(MODEL, draft, diy_code=24)
    with pytest.raises(EffectError, match="no paint authoring"):
        compile_content(replace(MODEL, paint=None), draft, diy_code=24)


def test_video_template_omits_settings_without_runtime_registers() -> None:
    assert MOVIE["white_balance_position"] is None
    assert MOVIE["relative_brightness"] is None
    assert MOVIE["blank_screen"] is None


@pytest.mark.parametrize(
    ("change", "refusal"),
    [
        pytest.param({"hdmi_input": 1}, "no video setting hdmi_input", id="another-lamp-setting"),
        pytest.param({"white_balance_position": 21}, "white_balance_position", id="off-the-scale"),
        pytest.param({"relative_brightness": {"left": 100}}, "top", id="missing-edge"),
        ({"relative_brightness": [100]}, "each zone"),
        ({"capture_mode": "smooth"}, "no three-value"),
        pytest.param({"blank_screen": None, "blank_screen_detection": 1}, "needs blank_screen", id="orphan-policy"),
        pytest.param({"sound_effects": 1}, "true or false", id="not-a-flag"),
    ],
)
def test_a_video_profile_outside_the_model_is_refused(change: dict[str, object], refusal: str) -> None:
    with pytest.raises(EffectError, match=refusal):
        compile_content(VIDEO_MODEL, {**MOVIE, **change})


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"box_enabled": True}, "all four settings"),
        ({"calibration_red": 80}, "requires HDR"),
        ({"blank_screen_duration_seconds": 10}, "delay needs blank_screen"),
        (
            {
                "blank_screen": True,
                "blank_screen_detection": 1,
                "blank_screen_low_brightness_duration_seconds": 5,
                "blank_screen_same_tone_duration_seconds": 60,
            },
            "single delay",
        ),
    ],
)
def test_hdmi_rejects_incomplete_or_camera_only_settings(changes, reason) -> None:
    assert VIDEO_MODEL.video is not None
    model = replace(VIDEO_MODEL, video=replace(VIDEO_MODEL.video, hdmi=True))
    with pytest.raises(EffectError, match=reason):
        compile_content(model, {**MOVIE, **changes})


def test_inline_profile_cannot_replay_unavailable_capture_mode_or_changed_zones() -> None:
    assert VIDEO_MODEL.video is not None
    video = replace(VIDEO_MODEL.video, inline_zones=True, brightness_zones=("left", "right"))
    model = replace(VIDEO_MODEL, video=video)
    with pytest.raises(EffectError, match="does not support video capture"):
        compile_content(model, {**MOVIE, "capture_mode": "smooth"})
    with pytest.raises(EffectError, match="unknown zone"):
        compile_content(model, {**MOVIE, "relative_brightness": {"centre": 100}})
    with pytest.raises(EffectError, match="four zones"):
        compile_content(model, {**MOVIE, "relative_brightness": {"left": 10, "right": 30}})


def test_a_video_profile_keeps_its_own_blank_screen_policy() -> None:
    policy = {
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": 5,
        "blank_screen_same_tone_duration_seconds": 60,
    }
    intent = compile_content(VIDEO_MODEL, {**MOVIE, "blank_screen": True, **policy}).intent
    assert isinstance(intent, VideoIntent)
    assert BlankScreen(True, BlankScreenPolicy(1, 5, 60)) in intent.settings


@pytest.mark.parametrize(
    ("low", "same", "offered"),
    [
        (5, 120, True),
        (59, 1800, True),
        (60, 180, True),
        (300, 240, True),
        (4, 120, False),
        (61, 120, False),
        (301, 120, False),
        (300, 119, False),
        (300, 121, False),
        (300, 1801, False),
    ],
)
def test_explicit_blank_screen_timer_choices(low: int, same: int, offered: bool) -> None:
    assert VIDEO_MODEL.video is not None
    model = replace(VIDEO_MODEL, video=replace(VIDEO_MODEL.video, blank_screen_timer_choices=BlankScreenTimerChoices()))
    content = {
        **MOVIE,
        "blank_screen": True,
        "blank_screen_detection": 2,
        "blank_screen_low_brightness_duration_seconds": low,
        "blank_screen_same_tone_duration_seconds": same,
    }
    if offered:
        intent = compile_content(model, content).intent
        assert isinstance(intent, VideoIntent)
        assert BlankScreen(True, BlankScreenPolicy(2, low, same)) in intent.settings
    else:
        with pytest.raises(EffectError, match="not an offered duration"):
            compile_content(model, content)


def test_a_route_that_fixes_its_start_code_is_what_the_record_expects() -> None:
    early = resolve(VIDEO_MODEL, "1.06.01", "1.00.05", (1, 1), wifi_firmware="1.00.30", wifi_hardware="1.03.00")
    fixed = replace(early.effects[EffectKind.PALETTE], fixed_code=FIXED_CODE)
    model = replace(early, effects={**early.effects, EffectKind.PALETTE: fixed})
    template = {
        "kind": PALETTE_KIND,
        "family": 0,
        "variant": 0,
        "speed": 50,
        "palette": [[0, 0, 255]],
    }

    with pytest.raises(EffectError, match="only from code"):
        compile_content(model, template, diy_code=FIXED_CODE + 1)

    assert compile_content(model, template).signature == f"{fixed.start.value}:{FIXED_CODE}"
    assert compile_content(model, template, diy_code=0).signature == f"{fixed.start.value}:{FIXED_CODE}"


def test_palette_shape_uses_its_kind_route() -> None:
    single = {
        "kind": PALETTE_KIND,
        "family": 0,
        "variant": 0,
        "speed": 50,
        "palette": [[0, 0, 255]],
    }
    with pytest.raises(EffectError, match="do not take an effects list"):
        compile_content(MODEL, {**single, "effects": [single]}, diy_code=24)
    with pytest.raises(EffectError, match="effects sequence"):
        compile_content(MODEL, {"kind": "palette_combined", "speed": 50, "palette": [[0, 0, 255]]}, diy_code=24)
    with pytest.raises(EffectError, match="Multi must contain"):
        compile_content(MODEL, {"kind": "palette_combined", "speed": 50, "effects": []}, diy_code=24)
    with pytest.raises(EffectError, match="DIY code"):
        compile_content(MODEL, single, diy_code=True)


def test_section_palette_checks_each_part_after_inheriting_defaults() -> None:
    family = STANDARD_PALETTE.families[0]
    model = replace(MODEL, palette=replace(STANDARD_PALETTE, section_families=(family,)))
    part = {"family": family.code, "variant": family.substyles[0].code}
    draft = {"kind": "palette_combined", "speed": 50, "palette": [[255, 0, 0]]}
    for parts, reason in (
        ([part] * 3, "at most two"),
        ([part, {**part, "variant": 255}], "unknown section"),
        ([part, {**part, "palette": []}], "section palette size"),
        ([part, {**part, "secondary": [[0, 0, 0]]}], "secondary palette size"),
    ):
        with pytest.raises(EffectError, match=reason):
            compile_content(model, {**draft, "effects": parts}, diy_code=24)


@pytest.mark.parametrize("combined", [False, True])
def test_selected_palette_family_bounds_reach_compiler_runtime_and_studio(combined: bool) -> None:
    first, second = STANDARD_PALETTE.families[:2]
    families = (replace(first, palette_max=3), replace(second, palette_min=2))
    model = replace(MODEL, palette=PaletteSpec(families=families))
    catalogue = projection.catalogue(model)["palette"]
    assert [family["palette_min"] for family in catalogue["effects"]] == [1, 2]
    pair = {"family": second.code, "variant": second.substyles[0].code}
    selection = (
        {"kind": "palette_combined", "effects": [{"family": first.code, "variant": first.substyles[0].code}, pair]}
        if combined
        else {"kind": PALETTE_KIND, **pair}
    )
    content = {**selection, "speed": 50, "palette": [[255, 0, 0]] * 2}
    compiled = compile_content(model, content, diy_code=24)
    assert isinstance(compiled.intent, PaletteDiy)
    assert frames(model, compiled.intent)
    for count in (1, 4 if combined else 9):
        with pytest.raises(EffectError, match="palette must contain 2"):
            compile_content(model, {**content, "palette": [[255, 0, 0]] * count}, diy_code=24)
        with pytest.raises(ValueError, match="palette must contain 2"):
            frames(model, replace(compiled.intent, palette=((255, 0, 0),) * count))


def test_palette_family_uses_its_declared_wire_layout() -> None:
    family = PaletteFamily(
        0x8C,
        "strike",
        "Strike",
        (PaletteSubstyle(0, "default", "Default"),),
        supports_multi=False,
        layout="strike",
        tail=(20, 80),
    )
    model = replace(MODEL, palette=PaletteSpec(families=(family,)))
    content = {
        "kind": PALETTE_KIND,
        "family": family.code,
        "variant": 0,
        "speed": 50,
        "palette": [[255, 0, 0]],
    }

    compiled = compile_content(model, content, diy_code=24)
    uploaded = frames(model, compiled.intent)

    assert uploaded[0][4:13] == bytes.fromhex("048c3203ff00001450")


@pytest.mark.parametrize(
    ("palette", "message"),
    [
        (replace(STANDARD_PALETTE, families=()), "valid records"),
        (replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], palette_min=0),)), "valid records"),
        (replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], palette_min=9),)), "valid records"),
        (replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], palette_max=86),)), "valid records"),
        (
            replace(
                STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], layout="strike", palette_max=9),)
            ),
            "valid records",
        ),
        (replace(STANDARD_PALETTE, families=(None,)), "valid records"),
        (
            replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], code=256),)),
            "valid records",
        ),
        (
            replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], key=""),)),
            "valid records",
        ),
        (
            replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], supports_multi=1),)),
            "valid records",
        ),
        (
            replace(STANDARD_PALETTE, families=(STANDARD_PALETTE.families[0],) * 2),
            "codes must be unique",
        ),
        (
            replace(STANDARD_PALETTE, families=(replace(STANDARD_PALETTE.families[0], supports_multi=None),)),
            "need multi_families",
        ),
        (replace(STANDARD_PALETTE, multi_families=True), "integer byte codes"),
        (replace(STANDARD_PALETTE, multi_families=frozenset({True})), "integer byte codes"),
        (replace(STANDARD_PALETTE, multi_families=frozenset({"0"})), "integer byte codes"),
        (replace(STANDARD_PALETTE, multi_families=frozenset({-1})), "integer byte codes"),
        (replace(STANDARD_PALETTE, multi_families=frozenset({256})), "integer byte codes"),
        (replace(STANDARD_PALETTE, multi_families=frozenset({99})), "absent family"),
        (replace(STANDARD_PALETTE, multi_families=frozenset({4})), "fixed false"),
    ],
)
def test_palette_admission_rejects_invalid_raw_profiles(palette: PaletteSpec, message: str) -> None:
    model = replace(HRGBIC, palette=palette)
    with pytest.raises(ValueError, match=message):
        build(model)
    assert any(message in error for error in check(model))


def test_palette_admission_keeps_fixed_flags_and_never_inserts_or_inherits_routes() -> None:
    base = replace(
        VIDEO_MODEL,
        music=Music(modes=STANDARD_MUSIC_MODES),
        rules=(),
        status=replace(
            VIDEO_MODEL.status,
            connect=tuple(
                step for step in VIDEO_MODEL.status.connect if step.read not in {Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE}
            ),
        ),
    )
    gated = replace(STANDARD_PALETTE.families[0], supports_multi=None)
    fixed_true = STANDARD_PALETTE.families[1]
    fixed_false = STANDARD_PALETTE.families[4]
    single = replace(MODEL.effects[EffectKind.PALETTE], transfer=Transfer.EARLY)
    combined = replace(MODEL.effects[EffectKind.PALETTE_COMBINED], transfer=Transfer.BYTE_INDEX)
    for admitted in (frozenset(), frozenset({gated.code}), frozenset({fixed_true.code})):
        model = replace(
            base,
            palette=PaletteSpec(families=(gated, fixed_true, fixed_false), multi_families=admitted),
            effects={EffectKind.PALETTE: single, EffectKind.PALETTE_COMBINED: combined},
        )
        resolved = build(model)
        assert resolved.palette is not None
        assert tuple(family.supports_multi for family in resolved.palette.families) == (
            gated.code in admitted,
            True,
            False,
        )
        assert resolved.palette.families[1] is fixed_true and resolved.palette.families[2] is fixed_false
        assert resolved.effects[EffectKind.PALETTE] is single
        assert resolved.effects[EffectKind.PALETTE_COMBINED] is combined
        rebuilt = build(resolved)
        assert rebuilt == resolved and rebuilt.palette is resolved.palette
        assert check(model) == []
        without_route = build(replace(model, effects={EffectKind.PALETTE: single}))
        assert EffectKind.PALETTE_COMBINED not in without_route.effects
    for admitted in (frozenset(), frozenset({1})):
        profile = PaletteSpec(
            families=(gated, replace(fixed_true, supports_multi=None)),
            multi_families=admitted,
        )
        resolved = build(
            replace(base, palette=profile, effects={EffectKind.PALETTE: single, EffectKind.PALETTE_COMBINED: combined})
        )
        assert resolved.palette is not None
        assert tuple(family.supports_multi for family in resolved.palette.families) == (False, 1 in admitted)
        assert (EffectKind.PALETTE_COMBINED in resolved.effects) == bool(admitted)
        assert check(resolved) == []
    default = replace(
        base,
        palette=PaletteSpec(families=(fixed_false,)),
        effects={EffectKind.PALETTE: single, EffectKind.PALETTE_COMBINED: combined},
    )
    assert build(default).effects is default.effects
    assert any("palette_combined" in error for error in check(default))
    default_model = build(base)
    assert default_model.palette is base.palette and default_model.effects is base.effects


@pytest.mark.parametrize("firmware", ["1.02.02", "1.02.03"])
def test_palette_admission_keeps_static_policy_in_resolved_outcomes_and_music(firmware: str) -> None:
    gated = replace(STANDARD_PALETTE.families[0], supports_multi=None)
    fixed_false = STANDARD_PALETTE.families[4]
    rule = Rule(
        "firmware admits the static gated family",
        (Case((When("1.02.03"),), Outcome(palette_multi_families=frozenset({gated.code}))),),
        Outcome(palette_multi_families=frozenset()),
    )
    model = replace(
        VIDEO_MODEL,
        music=Music(modes=STANDARD_MUSIC_MODES),
        palette=PaletteSpec(families=(gated, fixed_false)),
        effects={kind: MODEL.effects[kind] for kind in (EffectKind.PALETTE, EffectKind.PALETTE_COMBINED)},
        rules=(rule,),
        status=replace(
            VIDEO_MODEL.status,
            connect=tuple(
                step for step in VIDEO_MODEL.status.connect if step.read not in {Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE}
            ),
        ),
    )
    assert check(model) == []
    resolved = resolve(model, firmware, "1.00.03", (2, 1))
    assert resolved.palette is not None
    copied = replace(
        resolved,
        palette=replace(resolved.palette, families=tuple(replace(family) for family in resolved.palette.families)),
    )
    declaration_error = "palette.multi_families is set on the model and by a rule: leave it at its default on the model"
    assert copied == resolved and check(copied) == [declaration_error]
    assert {
        tuple(family.supports_multi for family in outcome.palette.families)
        for outcome in outcomes(copied)
        if outcome.palette is not None
    } == {(False, False), (True, False)}
    for target in ("1.02.02", "1.02.03", "1.02.02", "1.02.03"):
        copied = resolve(copied, target, "1.00.03", (2, 1))
        assert copied.palette is not None
        assert tuple(family.supports_multi for family in copied.palette.families) == (target == "1.02.03", False)
        assert build(copied) is copied and check(copied) == [declaration_error]
        if target == "1.02.02":
            assert EffectKind.PALETTE_COMBINED not in copied.effects
        compiled = compile_content(copied, {"kind": "music", "mode": "energetic", "sensitivity": 50})
        assert compiled.mode == ("music", 5)
        assert frames(copied, compiled.intent)[-1][:4] == bytes((0x33, 0x05, 0x13, 5))
    older = resolve(model, "1.02.02", "1.00.03", (2, 1))
    assert older.palette is not None
    disabled = older.palette.families[0]
    genuinely_fixed = replace(gated, supports_multi=False)
    assert len({disabled, genuinely_fixed}) == 2
    assert replace(disabled) == disabled
    newer = resolve(model, "1.02.03", "1.00.03", (2, 1))
    assert newer.palette is not None
    assert len({newer.palette.families[0], replace(gated, supports_multi=True)}) == 2
    fixed = replace(older, palette=replace(older.palette, families=(genuinely_fixed, fixed_false)))
    with pytest.raises(ValueError, match="fixed false"):
        resolve(fixed, "1.02.03", "1.00.03", (2, 1))
    assert any("fixed false" in error for error in check(fixed))
    assert EffectKind.PALETTE_COMBINED not in resolve(older, "1.02.03", "1.00.03", (2, 1)).effects


def test_sprawl_music_start_point_is_a_named_mode_parameter() -> None:
    music = rgbic_music(MODEL.lights or 20)
    model = replace(
        MODEL,
        music=replace(music, modes=(*music.modes, SPRAWL_MUSIC_MODE, GRAFFITI_MUSIC_MODE)),
    )
    compiled = compile_content(
        model,
        {
            "kind": "music",
            "mode": SPRAWL_MUSIC_MODE.slug,
            "sensitivity": 50,
            "palette": [[255, 0, 0], [0, 0, 255]],
            "parameters": {"start_point": "down"},
        },
    )

    uploaded = frames(model, compiled.intent)

    assert uploaded[1][4:14] == bytes.fromhex("417c02ff00000000ff02")


def test_static_rgb_groups_scaled_segments_from_one() -> None:
    content = {
        "kind": "static_rgb",
        "segments": [[255, 0, 0], [255, 0, 0], *([None] * (MODEL.segments - 2))],
        "rgb_scale": 50,
    }
    compiled = compile_content(MODEL, content)
    assert compiled.mode == ("static", None)
    assert compiled.signature == "static"
    assert compiled.intent == SegmentColour((((1, 2), (128, 0, 0)),))
    without_segments = replace(MODEL, capabilities=MODEL.capabilities - {Capability.SEGMENT_RGB})
    with pytest.raises(EffectError, match="cannot render"):
        compile_content(without_segments, content)
    with pytest.raises(EffectError, match="segments"):
        compile_content(MODEL, {**content, "segments": [[255, 0, 0]]})
    with pytest.raises(EffectError, match="at least one"):
        compile_content(MODEL, {**content, "segments": [None] * MODEL.segments})


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"calm": 0}, "calm must"),
        ({"palette": "red"}, "sequence of colours"),
        ({"parameters": []}, "mapping"),
        ({"part_palettes": {}}, "paired music"),
        ({"colour": [255, 0, 0]}, "no fixed colour"),
    ],
)
def test_music_rejects_incompatible_saved_controls(changes, reason) -> None:
    mode = MusicMode("rhythm", 3, colour_modes=("auto",))
    model = replace(MODEL, music=Music(modes=(mode,)), rules=())
    with pytest.raises(EffectError, match=reason):
        compile_content(model, {**music_template(model, "rhythm"), **changes})


def test_partial_music_intent_keeps_each_saved_attribute() -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if mode.slug == "piano_keys")
    assert mode.preset is not None
    saved = MusicIntent(
        mode.slug,
        70,
        True,
        (1, 2, 3),
        tuple(reversed(mode.preset.palette)),
        (("gradient", True), ("key_count", 9)),
    )
    edited = MusicIntent(mode.slug, palette=mode.preset.palette, parameters=(("gradient", False),))

    completed = complete(edited, lambda _key: None, lambda _intent: saved)

    assert completed == MusicIntent(
        mode.slug,
        70,
        True,
        (1, 2, 3),
        mode.preset.palette,
        (("gradient", False), ("key_count", 9)),
    )


def test_authored_automatic_music_colour_overrides_a_fixed_colour_default() -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if "specified" in mode.colour_modes)
    saved = MusicIntent(mode.slug, colour=(1, 2, 3))
    authored = compile_content(
        MODEL,
        {
            "kind": "music",
            "mode": mode.slug,
            "sensitivity": 50,
            "colour": None,
            "calm": None,
            "parameters": {},
        },
    ).intent

    assert isinstance(authored, MusicIntent)
    assert complete(authored, lambda _key: None, lambda _intent: saved).colour is None


def test_music_target_defaults_can_be_overridden_by_whole_light_or_automatic() -> None:
    saved = MusicIntent("rhythm", colour=(1, 2, 3), colour_target="left")
    inherit = complete(MusicIntent("rhythm"), lambda _key: None, lambda _intent: saved)
    whole = complete(MusicIntent("rhythm", whole_colour=True), lambda _key: None, lambda _intent: saved)
    automatic = complete(MusicIntent("rhythm", auto_colour=True), lambda _key: None, lambda _intent: saved)
    assert inherit.colour_target == "left"
    assert whole.colour_target is None and whole.colour is None
    assert automatic.colour_target is None and automatic.colour is None
    with pytest.raises(ValueError, match="needs a fixed colour"):
        complete(MusicIntent("rhythm", colour_target="right"), lambda _key: None, lambda _intent: saved)
    profile = compile_content(MODEL, {"kind": "music", "mode": "rhythm", "sensitivity": 50, "colour": [4, 5, 6]}).intent
    result = complete(profile, lambda _key: None, lambda _intent: saved)
    assert isinstance(result, MusicIntent) and result.colour_target is None
    missing_colour = compile_content(MODEL, {"kind": "music", "mode": "rhythm", "sensitivity": 50}).intent
    result = complete(missing_colour, lambda _key: None, lambda _intent: saved)
    assert isinstance(result, MusicIntent) and result.colour is None and result.colour_target is None


def test_music_targets_are_mode_and_identity_specific() -> None:
    model = replace(
        PAIRED_MUSIC,
        music=Music(modes=(MusicMode("rhythm", 3, colour_targets={"left": 1}), MusicMode("other", 1))),
    )
    base = {"kind": "music", "mode": "rhythm", "sensitivity": 30, "colour": [1, 2, 3]}
    for content in (
        {**base, "colour_target": "right"},
        {**base, "mode": "other", "colour_target": "left"},
        {**base, "colour": None, "colour_target": "left"},
    ):
        with pytest.raises(EffectError):
            compile_content(model, content)
    intent = replace(compile_content(model, {**base, "colour_target": "left"}).intent, power_on=False)
    other_identity = replace(model, music=Music(modes=(MusicMode("rhythm", 3),)))
    with pytest.raises(ValueError, match="no colour target"):
        frames(other_identity, intent)
    with pytest.raises(ValueError, match="fixed colour"):
        frames(model, MusicIntent("rhythm", colour_target="left", power_on=False))


def test_targeted_music_cannot_use_a_selector_that_discards_the_target() -> None:
    intent = MusicIntent("rhythm", colour=(1, 2, 3), colour_target="left", power_on=False)
    assert PAIRED_MUSIC.music is not None
    compact = replace(PAIRED_MUSIC, music=replace(PAIRED_MUSIC.music, body_format="compact"))
    for model, request in (
        (compact, intent),
        (compact, replace(intent, sensitivity_only=True)),
        (PAIRED_MUSIC, replace(intent, sensitivity_only=True)),
    ):
        with pytest.raises(ValueError, match="cannot target"):
            frames(model, request)


def test_music_target_projection_only_lists_declared_modes() -> None:
    targeted = projection.catalogue(PAIRED_MUSIC)["music"]["settings"]["rhythm"]
    assert targeted["colour_targets"] == [{"id": "left", "label": "Left"}, {"id": "right", "label": "Right"}]
    without_targets = replace(PAIRED_MUSIC, music=Music(modes=(MusicMode("rhythm", 3),)))
    assert "colour_targets" not in projection.catalogue(without_targets)["music"]["settings"]["rhythm"]


def test_music_target_compilation_cannot_mix_identity_capabilities() -> None:
    targeted = MusicMode("rhythm", 3, colour_targets={"left": 1})
    styled = MusicMode("rhythm", 3, supports_calm=True)
    rule = Rule(
        "target by identity",
        cases=(Case((When("2.00.00"),), Outcome(music_modes=(targeted,))),),
        otherwise=Outcome(music_modes=(styled,)),
    )
    model = replace(PAIRED_MUSIC, music=Music(modes=(styled,)), rules=(rule,))
    content = {"kind": "music", "mode": "rhythm", "sensitivity": 30, "colour": [1, 2, 3], "colour_target": "left"}
    with pytest.raises(EffectError):
        compile_content(model, {**content, "calm": True})
    intent = replace(compile_content(model, content).intent, power_on=False)
    old = resolve(model, "1.00.00", "1.00.00", None)
    new = resolve(model, "2.00.00", "1.00.00", None)
    assert frames(new, intent)[0][7] == 1
    with pytest.raises(ValueError, match="no colour target"):
        frames(old, intent)


@pytest.mark.parametrize(
    ("spec", "value", "refusal"),
    [
        pytest.param(MusicParameterSpec("number", 5, 2, 8), 1, "integer from 2 to 8", id="below-minimum"),
        pytest.param(MusicParameterSpec("number", 5, 2, 8), 9, "integer from 2 to 8", id="above-maximum"),
        pytest.param(MusicParameterSpec("number", 5, 2, 8), True, "integer from 2 to 8", id="bool-is-not-number"),
        pytest.param(MusicParameterSpec("switch", False), 1, "true or false", id="not-switch"),
        pytest.param(MusicParameterSpec("select", "one", options=("one", "two")), "three", "one of", id="not-option"),
        pytest.param(MusicParameterSpec("colour", (1, 2, 3)), None, "cannot be null", id="colour-null"),
    ],
)
def test_music_parameters_follow_their_specs(spec: MusicParameterSpec, value: object, refusal: str) -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if mode.slug == "rhythm")
    model = replace(MODEL, music=Music(modes=(replace(mode, parameters={"value": spec}),)))
    content = {
        "kind": "music",
        "mode": mode.slug,
        "sensitivity": 50,
        "colour": None,
        "calm": None,
        "parameters": {"value": value},
    }

    with pytest.raises(EffectError, match=refusal):
        compile_content(model, content)


def test_music_colour_parameter_allows_none_only_when_its_spec_allows_it() -> None:
    assert MODEL.music is not None
    mode = next(mode for mode in MODEL.music.modes if mode.slug == "rhythm")
    spec = MusicParameterSpec("colour", None, allow_none=True)
    model = replace(MODEL, music=Music(modes=(replace(mode, parameters={"value": spec}),)))
    content = {
        "kind": "music",
        "mode": mode.slug,
        "sensitivity": 50,
        "colour": None,
        "calm": None,
        "parameters": {"value": None},
    }

    intent = compile_content(model, content).intent

    assert isinstance(intent, MusicIntent)
    assert intent.parameters == (("value", None),)


@pytest.mark.parametrize(
    ("code", "slug", "minimum"), [(0x51, "fireflies", 4), (0x51, "shiny_palette", 1), (0x85, "spring", 2)]
)
def test_mode_palette_bounds_are_shared_by_studio_compiler_and_runtime(code: int, slug: str, minimum: int) -> None:
    mode = MusicMode(slug, code, MusicPreset(MUSIC_PALETTE, {}), palette_range=(minimum, 8))
    model = replace(MODEL, music=Music(modes=(mode,)))
    template = music_template(model, slug)
    settings = projection.catalogue(model)["music"]["settings"][slug]
    assert settings["palette"]["min"] == minimum
    assert settings["palette"]["max"] == 8
    colours = [[255, 0, 0]] * minimum
    assert frames(model, compile_content(model, {**template, "palette": colours}).intent)
    with pytest.raises(EffectError, match=f"{minimum} to 8 colours"):
        compile_content(model, {**template, "palette": colours[:-1]})
    with pytest.raises(ValueError, match=f"{minimum} to 8 colours"):
        frames(model, MusicIntent(slug, palette=((255, 0, 0),) * (minimum - 1)))


def test_music_compilation_accepts_palette_for_any_identity_but_runtime_checks_the_current_one() -> None:
    wide = MusicMode("palette", 0x51, MusicPreset(MUSIC_PALETTE, {}), palette_range=(1, 8))
    narrow = replace(wide, palette_range=(4, 8))
    rule = Rule(
        "palette limits",
        cases=(Case((When("2.00.00"),), Outcome(music_modes=(wide,))),),
        otherwise=Outcome(music_modes=(narrow,)),
    )
    model = replace(HRGBIC, music=Music(modes=(narrow,)), rules=(*HRGBIC.rules, rule))
    content = {"kind": "music", "mode": "palette", "sensitivity": 50, "palette": [[255, 0, 0]]}
    intent = compile_content(model, content).intent
    assert frames(resolve(model, "2.00.00", "1.00.03"), intent)
    with pytest.raises(ValueError, match="4 to 8 colours"):
        frames(resolve(model, "1.00.00", "1.00.03"), intent)


def test_recipe_music_can_select_count_dependent_defaults_without_changing_other_recipes() -> None:
    options = RgbicMusicOptions(
        scaled_piano=True,
        scaled_day_and_night=True,
    )
    strip = replace(
        HRGBIC,
        geometry=Geometry(SectionLayout(2, 100), lights=20),
        music=Music(recipe=Recipe.RGBIC, rgbic=options, mode_overrides={"piano_keys": MusicModeOverride(code=0x07)}),
    )
    for count, keys, speed, off_min, off_max, segments, day_speed in (
        (20, 15, 10, 5, 7, 10, 10),
        (30, 9, 35, 1, 4, 5, 20),
        (31, 10, 35, 1, 5, 5, 20),
        (45, 14, 35, 1, 7, 7, 20),
        (200, 60, 35, 1, 30, 28, 20),
    ):
        model = resolve(strip, "1.06.00", "1.00.03", lights=count)
        assert model.music is not None
        piano = next(mode for mode in model.music.modes if mode.slug == "piano_keys")
        day = next(mode for mode in model.music.modes if mode.slug == "day_and_night")
        assert piano.code == 0x07 and day.parameters["speed"].maximum == 50
        assert bytes([0, keys, speed, off_min, off_max]) in b"".join(frames(model, MusicIntent("piano_keys")))
        assert bytes([segments, day_speed, 0]) in b"".join(frames(model, MusicIntent("day_and_night")))
    model = resolve(strip, "1.06.00", "1.00.03", lights=200)
    edited = MusicIntent("piano_keys", parameters=(("key_count", 12),))
    assert bytes([0, 12, 35, 1, 6]) in b"".join(frames(model, edited))
    day_content = music_template(model, "day_and_night")
    with pytest.raises(EffectError, match="from 1 to 50"):
        compile_content(model, {**day_content, "parameters": {**day_content["parameters"], "speed": 51}})


@pytest.mark.parametrize(("lights", "pieces", "ui_speed"), [(29, 14, 10), (30, 5, 20), (60, 9, 20), (300, 42, 20)])
def test_positional_day_and_night_maps_editor_choices_to_the_uploaded_tail(lights, pieces, ui_speed) -> None:
    strip = replace(
        HRGBIC,
        geometry=Geometry(SectionLayout(2, 150), lights=lights),
        music=Music(
            recipe=Recipe.RGBIC, rgbic=RgbicMusicOptions(scaled_day_and_night=True, positional_day_and_night=True)
        ),
    )
    model = resolve(strip, "1.06.00", "1.00.03", lights=lights)
    template = music_template(model, "day_and_night")
    assert template["parameters"] == {"segment_count": pieces, "speed": ui_speed, "gradient": False}
    assert frames(model, MusicIntent("day_and_night"))[-2][11:14] == bytes((pieces, pieces, 0))
    for changes, speed, fade in (
        ({}, pieces, 0),
        ({"gradient": True}, pieces, 0),
        ({"speed": 1}, pieces, 1),
        ({"segment_count": 1, "speed": 2, "gradient": True}, 1, 0),
        ({"segment_count": 60 if lights == 300 else 2}, 50 if lights == 300 else 2, 0),
    ):
        intent = compile_content(model, {**template, "parameters": template["parameters"] | changes}).intent
        assert frames(model, intent)[-2][11:14] == bytes((pieces, speed, fade))


def test_recipe_can_give_a_standard_mode_fixed_colour_without_changing_other_models() -> None:
    override = MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto")
    model = replace(HRGBIC, music=Music(recipe=Recipe.RGBIC, mode_overrides={"energetic": override}))
    model = resolve(model, "1.06.00", "1.00.03")
    content = {**music_template(model, "energetic"), "colour": [1, 2, 3]}
    assert projection.catalogue(model)["music"]["settings"]["energetic"]["colour"] is True
    assert frames(model, compile_content(model, content).intent)[-1][1:11] == bytes(
        [0x05, 0x13, 0x05, 99, 0, 1, 1, 2, 3, 0]
    )
    assert "specified" not in STANDARD_MUSIC_MODES[0].colour_modes


def test_recipe_combines_identity_selectors_and_per_mode_overrides_across_rebuilds() -> None:
    standard = (
        replace(STANDARD_MUSIC_MODES[0], code=0x03),
        replace(STANDARD_MUSIC_MODES[1], code=0x05),
        *STANDARD_MUSIC_MODES[2:],
    )
    rule = Rule(
        "selector by identity",
        cases=(Case((When("2.00.00"),), Outcome(music_modes=standard)),),
        otherwise=Outcome(music_modes=STANDARD_MUSIC_MODES),
    )
    music = Music(
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(scaled_piano=True),
        mode_overrides={
            "energetic": MusicModeOverride(colour_modes=("auto", "specified"), default_colour_mode="auto"),
            "piano_keys": MusicModeOverride(code=0x07),
        },
    )
    strip = replace(
        HRGBIC,
        geometry=Geometry(SectionLayout(2, 25), lights=20),
        status=replace(
            HRGBIC.status,
            connect=(*HRGBIC.status.connect[:2], ConnectRead(Read.PHYSICAL_IC_COUNT), *HRGBIC.status.connect[2:]),
        ),
        music=music,
        rules=(*HRGBIC.rules, rule),
    )
    assert check(strip) == []
    model = resolve(strip, "2.00.00", "1.00.03", lights=30)
    assert model.music is not None
    modes = {mode.slug: mode for mode in model.music.modes}
    assert [modes[mode.slug].code for mode in standard] == [0x03, 0x05, 0x04, 0x06]
    assert modes["energetic"].colour_modes == ("auto", "specified")
    assert modes["piano_keys"].code == 0x07
    assert b"\x00\x09\x23\x01\x04" in b"".join(frames(model, MusicIntent("piano_keys")))
    assert build(model) == model
    resized = build(replace(model, geometry=replace(model.geometry, lights=31)))
    assert resized.music is not None
    assert next(mode for mode in resized.music.modes if mode.slug == "energetic").code == 0x03
    assert b"\x00\x0a\x23\x01\x05" in b"".join(frames(resized, MusicIntent("piano_keys")))
    explicit = replace(model.music, mode_overrides={**model.music.mode_overrides, "rhythm": MusicModeOverride(code=0)})
    overridden = build(replace(model, music=explicit))
    assert overridden.music is not None
    assert next(mode for mode in overridden.music.modes if mode.slug == "rhythm").code == 0


def test_recipe_rejects_invalid_mode_overrides() -> None:
    with pytest.raises(ValueError, match="unknown music mode"):
        build(replace(HRGBIC, music=Music(recipe=Recipe.RGBIC, mode_overrides={"typo": MusicModeOverride(code=7)})))
    with pytest.raises(ValueError, match="no inline colour"):
        build(
            replace(
                HRGBIC,
                music=Music(
                    recipe=Recipe.RGBIC,
                    mode_overrides={"piano_keys": MusicModeOverride(colour_modes=("auto",))},
                ),
            )
        )
    with pytest.raises(ValueError, match="default music colour mode"):
        MusicModeOverride(colour_modes=("auto",), default_colour_mode="specified")
    fixed = replace(
        MODEL,
        music=Music(modes=STANDARD_MUSIC_MODES),
        geometry=Geometry(sections=MODEL.segments),
    )
    assert fixed.music is not None
    remapped = build(
        replace(
            fixed,
            music=replace(
                fixed.music,
                mode_overrides={"rhythm": MusicModeOverride(code=5), "energetic": MusicModeOverride(code=0)},
            ),
        )
    )
    assert remapped.music is not None
    assert tuple(mode.code for mode in remapped.music.modes) == (0, 5, 4, 6)
    assert all(
        mode is standard for mode, standard in zip(remapped.music.modes[2:], STANDARD_MUSIC_MODES[2:], strict=True)
    )
    assert build(remapped) is remapped
    for mode_overrides, message in (
        ({"absent": MusicModeOverride(code=0)}, "unknown music mode"),
        ({"energetic": MusicModeOverride(code=3)}, "slugs and codes must be unique"),
        ({"energetic": MusicModeOverride(colour_modes=("auto",))}, "code overrides only"),
    ):
        invalid = replace(fixed, music=replace(fixed.music, mode_overrides=mode_overrides))
        with pytest.raises(ValueError, match=message):
            build(invalid)
        assert any(message in error for error in check(invalid))
    collision = replace(
        HRGBIC,
        music=Music(recipe=Recipe.RGBIC, mode_overrides={"piano_keys": MusicModeOverride(code=3)}),
    )
    with pytest.raises(ValueError, match="slugs and codes must be unique"):
        build(collision)
    assert any("slugs and codes must be unique" in error for error in check(collision))


@pytest.mark.parametrize(("lights", "speed"), [(20, 10), (30, 10), (31, 35)])
def test_fixed_piano_edit_keeps_existing_speed_recalculation(lights: int, speed: int) -> None:
    piano = next(mode for mode in rgbic_music(lights).modes if mode.slug == "piano_keys")
    assert piano.preset is not None
    piano = replace(piano, preset=replace(piano.preset, settings={**piano.preset.settings, "speed": 73}))
    model = replace(
        MODEL,
        geometry=Geometry(SectionLayout(2, 25), lights=lights),
        music=Music(modes=(piano,)),
    )
    edited = MusicIntent("piano_keys", parameters=(("key_count", 12),))
    assert bytes([0, 12, speed, 1 if lights >= 30 else 5, 6]) in b"".join(frames(model, edited))


@pytest.mark.parametrize(("lights", "edited"), [(None, (1, 1, 1, 73)), (30, (1, 2, 3, 85))])
def test_fixed_fountain_only_direction_recalculates_geometry(lights: int | None, edited: tuple[int, ...]) -> None:
    fountain = next(mode for mode in rgbic_music(30).modes if mode.slug == "fountain")
    assert fountain.preset is not None
    settings = {"start_point": 0, "piece_len": 4, "piece_num": 6, "speed": 73}
    fountain = replace(fountain, preset=replace(fountain.preset, settings=settings))
    model = replace(MODEL, geometry=Geometry(SectionLayout(2, 25), lights=lights), music=Music(modes=(fountain,)))
    unchanged = MusicIntent("fountain", palette=((1, 2, 3), (4, 5, 6)))
    assert bytes((0, 4, 6, 73)) in b"".join(frames(model, unchanged))
    direction = MusicIntent("fountain", parameters=(("direction", "two_way"),))
    assert bytes(edited) in b"".join(frames(model, direction))


def test_rgbic_music_scales_bounds_and_wire_tails_across_light_counts() -> None:
    strip = replace(
        HRGBIC,
        geometry=Geometry(SectionLayout(per_section=2, max_sections=15), lights=20, fit_layered=True),
        music=Music(recipe=Recipe.RGBIC, sensitivity_default=80),
    )
    at_15 = resolve(strip, "1.06.00", "1.00.03", lights=15)
    at_30 = resolve(strip, "1.06.00", "1.00.03", lights=30)
    at_45 = resolve(strip, "1.06.00", "1.00.03", lights=45)

    for candidate, piano_bounds, seg_max in ((at_15, (8, 15), 7), (at_30, (9, 18), 6), (at_45, (9, 27), 9)):
        assert candidate.music is not None and candidate.music.sensitivity_default == 80
        modes = {mode.slug: mode for mode in candidate.music.modes}
        assert (modes["separation"].parameters["point"].minimum, modes["separation"].parameters["point"].maximum) == (
            1,
            5,
        )
        piano = modes["piano_keys"].parameters["key_count"]
        assert (piano.minimum, piano.maximum) == piano_bounds
        segments = modes["day_and_night"].parameters["segment_count"]
        assert (segments.minimum, segments.maximum) == (1, seg_max)

    # Unedited companion presets refresh with the reported physical IC count (`20 -> 15` and `20 -> 45`).
    assert b"\x03\x00\x61" in b"".join(frames(at_15, MusicIntent("separation")))
    assert b"\x03\x00\x63" in b"".join(frames(at_45, MusicIntent("separation")))
    assert b"\x00\x0b\x0a\x04\x05" in b"".join(frames(at_15, MusicIntent("piano_keys")))
    assert b"\x00\x0f\x23\x01\x07" in b"".join(frames(at_45, MusicIntent("piano_keys")))
    assert b"\x01\x02\x05\x55" in b"".join(frames(at_45, MusicIntent("fountain")))
    assert b"\x01\x03\x06" in b"".join(frames(at_45, MusicIntent("hopping")))

    # Separation gradient speed switches between <30 (94/97) and >=30 (98/99).
    sep_30 = b"".join(frames(at_30, MusicIntent("separation", parameters=(("gradient", True),))))
    assert b"\x03\x01\x62" in sep_30

    # Piano keys speed uses strict >30 (10 at 30 lights, 35 at 45 lights).
    piano_30 = b"".join(frames(at_30, MusicIntent("piano_keys", parameters=(("key_count", 12),))))
    piano_45 = b"".join(frames(at_45, MusicIntent("piano_keys", parameters=(("key_count", 12),))))
    assert b"\x00\x0c\x0a\x01\x06" in piano_30
    assert b"\x00\x0c\x23\x01\x06" in piano_45

    at_29 = resolve(strip, "1.06.00", "1.00.03", lights=29)
    for candidate, two, one in (
        (resolve(strip, None, None, lights=1), b"\x01\x01\x01\x50", b"\x00\x01\x01\x50"),
        (resolve(strip, None, None, lights=3), b"\x01\x01\x01\x50", b"\x00\x01\x01\x50"),
        (at_29, b"\x01\x01\x07\x50", b"\x00\x01\x09\x50"),
        (at_30, b"\x01\x02\x03\x55", b"\x00\x03\x05\x55"),
    ):
        default = frames(candidate, MusicIntent("fountain"))
        assert default == frames(candidate, MusicIntent("fountain", parameters=(("direction", "two_way"),)))
        assert two in b"".join(default)
        assert one in b"".join(frames(candidate, MusicIntent("fountain", parameters=(("direction", "clockwise"),))))

    fountain_45 = b"".join(frames(at_45, MusicIntent("fountain", parameters=(("direction", "clockwise"),))))
    assert b"\x00\x03\x08\x55" in fountain_45

    # At 30 lights, unedited day_and_night sends piece_count=7 while Studio's picker maximum (6) sends 6.
    unedited_30 = b"".join(frames(at_30, MusicIntent("day_and_night")))
    authored_30 = b"".join(frames(at_30, compile_content(at_30, music_template(at_30, "day_and_night")).intent))
    assert b"\x07\x14\x00" in unedited_30
    assert b"\x06\x14\x00" in authored_30


@pytest.mark.parametrize("sections", [SectionLayout(per_section=2, max_sections=15), 14])
def test_reported_count_sets_music_and_segment_bounds(sections) -> None:
    strip = replace(
        HRGBIC,
        geometry=Geometry(sections, lights=20, fit_layered=True),
        music=Music(recipe=Recipe.RGBIC),
        layered_recipe=Recipe.RGBIC,
    )
    reported = resolve(strip, "1.06.00", "1.00.03", lights=13)

    assert reported.music == replace(rgbic_music(13), recipe=Recipe.RGBIC)
    assert reported.segments == (7 if isinstance(sections, SectionLayout) else sections)
    if isinstance(sections, SectionLayout):
        assert reported.light_capacity == 20
    # Compiler outcomes() uses the reported light count: at 13 lights day_and_night allows at most 6 segments, not 10.
    content = music_template(reported, "day_and_night")
    assert compile_content(reported, {**content, "parameters": {**content["parameters"], "segment_count": 6}})
    with pytest.raises(EffectError, match="from 1 to 6"):
        compile_content(reported, {**content, "parameters": {**content["parameters"], "segment_count": 7}})


@pytest.mark.parametrize("sections", [SectionLayout(per_section=2, max_sections=25), 14])
def test_rule_music_modes_survive_a_reported_light_count_change(sections) -> None:
    rule = Rule(
        "music modes",
        cases=(Case((When("1.00.09"),), Outcome(music_modes=(SPRAWL_MUSIC_MODE, GRAFFITI_MUSIC_MODE))),),
        otherwise=Outcome(music_modes=()),
    )
    strip = replace(
        HRGBIC,
        geometry=Geometry(sections, lights=50, fit_layered=True),
        music=Music(recipe=Recipe.RGBIC),
        layered_recipe=Recipe.RGBIC,
        rules=(*HRGBIC.rules, rule),
    )
    at_13 = resolve(strip, "1.06.00", "1.00.03", lights=13)
    at_45 = resolve(strip, "1.06.00", "1.00.03", lights=45)

    assert at_13.music is not None and at_45.music is not None
    assert at_13.music.modes == (*rgbic_music(13).modes, SPRAWL_MUSIC_MODE, GRAFFITI_MUSIC_MODE)
    assert at_45.music.modes == (*rgbic_music(45).modes, SPRAWL_MUSIC_MODE, GRAFFITI_MUSIC_MODE)
    sprawl = compile_content(
        at_13,
        {
            "kind": "music",
            "mode": SPRAWL_MUSIC_MODE.slug,
            "sensitivity": 50,
            "palette": [[255, 0, 0], [0, 0, 255]],
            "parameters": {"start_point": "down"},
        },
    )
    assert frames(at_13, sprawl.intent)
    returned = resolve(at_45, "1.06.00", "1.00.03", lights=13)
    assert returned.music == at_13.music
    assert returned.layered_presets == at_13.layered_presets
    assert build(returned) == returned
    day_13 = music_template(at_13, "day_and_night")
    with pytest.raises(EffectError, match="from 1 to 6"):
        compile_content(at_13, {**day_13, "parameters": {**day_13["parameters"], "segment_count": 7}})
    day_45 = music_template(at_45, "day_and_night")
    assert compile_content(at_45, {**day_45, "parameters": {**day_45["parameters"], "segment_count": 9}})


def test_recipe_build_is_idempotent() -> None:
    rule = Rule(
        "music modes",
        cases=(Case((When("1.00.09"),), Outcome(music_modes=(SPRAWL_MUSIC_MODE, GRAFFITI_MUSIC_MODE))),),
        otherwise=Outcome(music_modes=()),
    )
    strip = replace(
        HRGBIC,
        geometry=Geometry(SectionLayout(per_section=2, max_sections=15), lights=20, fit_layered=True),
        music=Music(recipe=Recipe.RGBIC),
        layered_recipe=Recipe.RGBIC,
        rules=(*HRGBIC.rules, rule),
    )
    resolved = resolve(strip, "1.06.00", "1.00.03", lights=13)

    assert build(resolved) == resolved
    assert build(build(resolved)) == resolved
