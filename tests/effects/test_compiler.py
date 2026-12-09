"""Saved-effect content that would set protocol bits outside its own fields, or settings its model lacks, is refused."""

import copy
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_KIND, EffectError
from custom_components.ha_govee_led_ble.models.authoring import MusicParameterSpec, video_template
from custom_components.ha_govee_led_ble.models.vocab import BlankScreenPolicy, EffectKind, resolve
from custom_components.ha_govee_led_ble.runtime.intents import (
    BlankScreen,
    MusicIntent,
    SegmentColour,
    VideoIntent,
    complete,
)
from custom_components.ha_govee_led_ble.studio import projection
from tests.lamps import HRGBIC as MODEL
from tests.lamps import HVIDEO as VIDEO_MODEL

FIXED_CODE = 7

ADVANCED = "template:native-diy:501"


@pytest.mark.parametrize("field", ["brightness_algorithm", "unknown_type_high", "unknown_type_low"])
def test_named_layer_flags_are_range_checked(field: str) -> None:
    content = copy.deepcopy(projection.templates(MODEL)[ADVANCED])
    content["layers"][0][field] = 16

    with pytest.raises(EffectError):
        compile_content(MODEL, content, diy_code=0)


MOVIE = video_template(VIDEO_MODEL, "movie")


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
        pytest.param({"blank_screen": None, "blank_screen_detection": 1}, "needs blank_screen", id="orphan-policy"),
        pytest.param({"sound_effects": 1}, "true or false", id="not-a-flag"),
    ],
)
def test_a_video_profile_outside_the_model_is_refused(change: dict[str, object], refusal: str) -> None:
    with pytest.raises(EffectError, match=refusal):
        compile_content(VIDEO_MODEL, {**MOVIE, **change})


def test_a_video_profile_keeps_its_own_blank_screen_policy() -> None:
    policy = {
        "blank_screen_detection": 1,
        "blank_screen_low_brightness_duration_seconds": 5,
        "blank_screen_same_tone_duration_seconds": 60,
    }
    intent = compile_content(VIDEO_MODEL, {**MOVIE, "blank_screen": True, **policy}).intent
    assert isinstance(intent, VideoIntent)
    assert BlankScreen(True, BlankScreenPolicy(1, 5, 60)) in intent.settings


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


def test_static_rgb_groups_scaled_segments_from_one() -> None:
    content = {
        "kind": "static_rgb",
        "segments": [[255, 0, 0], [255, 0, 0], *([None] * (MODEL.commands.segments - 2))],
        "rgb_scale": 50,
    }
    compiled = compile_content(MODEL, content)
    assert compiled.mode == ("static", None)
    assert compiled.signature == "static"
    assert compiled.intent == SegmentColour((((1, 2), (128, 0, 0)),))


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
    model = replace(MODEL, music=replace(MODEL.music, modes=(replace(mode, parameters={"value": spec}),)))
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
    model = replace(MODEL, music=replace(MODEL.music, modes=(replace(mode, parameters={"value": spec}),)))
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
