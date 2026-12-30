"""A lamp that leaves out something it uses is refused, never given a value."""

from dataclasses import MISSING, fields, replace
from inspect import Parameter, signature
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.models.actions import Action
from custom_components.ha_govee_led_ble.models.appearance import Appearance
from custom_components.ha_govee_led_ble.models.authoring import PaletteFamily, PaletteSpec, resolve_palette
from custom_components.ha_govee_led_ble.models.breathing import start_action
from custom_components.ha_govee_led_ble.models.design_routes import bind_designs
from custom_components.ha_govee_led_ble.models.h6093 import projection
from custom_components.ha_govee_led_ble.models.music import (
    MusicMode,
    MusicParameterSpec,
    check_music_palette,
)
from custom_components.ha_govee_led_ble.models.preset_list import paged_presets, preset_list
from custom_components.ha_govee_led_ble.models.product import Observation, Observations, Resolved, Video
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.report_routes import bind_reports
from custom_components.ha_govee_led_ble.models.scene_groups import SceneGrouping
from custom_components.ha_govee_led_ble.models.scenes import SceneOffer
from custom_components.ha_govee_led_ble.models.video import BlackBorderControl, VideoControl, WholeBrightness
from custom_components.ha_govee_led_ble.models.video_routes import bind_video
from custom_components.ha_govee_led_ble.models.vocab import Read, Register, VideoSetting
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.intents import controls
from tests.identified import resolve_for
from tests.models.variants import variants


def _modes() -> list[MusicMode]:
    return [mode for _sku, model in variants() if model.music for mode in model.music.modes]


def _mode(*, preset: bool) -> MusicMode:
    return next(mode for mode in _modes() if (mode.preset is not None) is preset)


@pytest.mark.parametrize(
    ("changes", "problem"),
    [
        ({"counted": None}, "whether it is a count"),
        ({"maximum": None}, "states its bounds"),
        ({"minimum": None}, "states its bounds"),
    ],
)
def test_a_music_number_states_everything(changes: dict[str, Any], problem: str) -> None:
    number = MusicParameterSpec(
        "number",
        5,
        2,
        8,
        counted=False,
        allow_none=False,
        label="Setting",
    )
    with pytest.raises(ValueError, match=problem):
        replace(number, **changes)


def test_a_music_mode_states_everything_it_uses() -> None:
    preset, plain = _mode(preset=True), _mode(preset=False)
    fixed = next(mode for mode in _modes() if "specified" in mode.colour_modes)
    named = next(
        (mode, name, spec)
        for mode in _modes()
        for name, spec in mode.parameters.items()
        if spec.kind == "select" and name not in mode.parts
    )
    targeted = next(mode for mode in _modes() if mode.colour_targets)
    broken: list[tuple[MusicMode, dict[str, Any], str]] = [
        (preset, {"palette_range": None}, "palette range when it has a preset"),
        (preset, {"upload": None}, "how its preset is uploaded"),
        (plain, {"palette_range": (1, 8)}, "palette range when it has a preset"),
        (fixed, {"default_colour": None}, "default colour when it takes a fixed colour"),
        (named[0], {"parameters": {named[1]: replace(named[2], labels={})}}, "a name for each option"),
        (targeted, {"colour_target_labels": {}}, "names each of its colour targets"),
    ]
    for mode, changes, problem in broken:
        with pytest.raises(ValueError, match=problem):
            replace(mode, **changes)
    with pytest.raises(ValueError, match="no editable palette"):
        check_music_palette(plain, [(1, 2, 3)])


def test_a_lamps_music_states_a_start_it_offers() -> None:
    model = next(model for _sku, model in variants() if model.music and model.music.modes)
    music, spec = model.music, model.music_spec
    assert music is not None and spec is not None
    with pytest.raises(ValueError, match="starting music sensitivity"):
        replace(music, sensitivity_start=music.sensitivity_max + 1)
    with pytest.raises(ValueError, match="fit in a byte"):
        replace(music, kept_sensitivity=256)


def _with_reports(model: Resolved, **changed: Observation | None) -> Resolved:
    """The lamp with these reports replaced, or left out where None."""
    kept = tuple(source for source in model.reports if source.name not in changed)
    sources = (*kept, *(source for source in changed.values() if source is not None))
    others = tuple(item for item in model.declarations if not isinstance(item, Observations))
    return replace(model, declarations=(*others, Observations(sources)))


def test_a_lamp_states_what_it_reads() -> None:
    model = resolve_for(MODELS["H617A"])
    for name in ("on_connect", "polled"):
        with pytest.raises(ValueError, match="does not state what it reads"):
            bind_reports(_with_reports(model, **{name: None}))
    for name, problem in (("music", "music report"), ("bulk", "combined read report"), ("sections", "section report")):
        with pytest.raises(TypeError, match=problem):
            bind_reports(_with_reports(model, **{name: Observation(name)}))
    twice = replace(model, declarations=(*model.declarations, Observations(model.reports[:1])))
    with pytest.raises(ValueError, match="Duplicate report"):
        bind_reports(twice)


def test_a_lamp_that_edits_scene_layers_states_how_an_edited_scene_starts() -> None:
    model = next(
        model
        for _sku, model in variants()
        if model.scenes is not None
        and model.scenes.edited_start is not None
        and any(preset.scene_code is not None for preset in model.layered_presets)
    )
    declarations = tuple(replace(d, edited_start=None) if isinstance(d, SceneOffer) else d for d in model.declarations)
    with pytest.raises(ValueError, match="how an edited scene starts"):
        bind_designs(replace(model, declarations=declarations))


def test_a_distribution_with_one_direction_name_is_refused() -> None:
    limits = resolve_for(MODELS["H617A"]).layer_limits
    assert limits is not None
    with pytest.raises(ValueError, match="names forward and backward"):
        replace(limits, distributions=(("By IC", ("Forward",)),))


def test_every_lamp_names_each_movement_by_the_number_the_reference_sends() -> None:
    limits = [model.layer_limits for _sku, model in variants() if model.layer_limits is not None]
    assert limits
    for limit in limits:
        assert dict(enumerate(limit.movement_directions)) == {
            0: "Forward",
            1: "Forward and Backward",
            2: "Backward",
            3: "Backward and Forward",
        }


def test_a_read_without_a_command_is_refused() -> None:
    fields = {Read.SEGMENTS: "segments", Read.COLOUR_MODE: "colour_mode", Read.GRADUAL: "gradual"}
    for read, name in fields.items():
        query = intents.Query(read, group=1, standalone=True)
        model = next(model for _sku, model in variants() if _reads(model, query))
        changed = replace(model)  # a copy, as every resolved lamp is shared
        queries = replace(model.status.queries, **{name: None})
        vars(changed)["status"] = replace(model.status, queries=queries)
        with pytest.raises(ValueError, match="without saying how"):
            intents.frames(changed, query)


def _reads(model: Resolved, query: intents.Query) -> bool:
    try:
        return bool(intents.frames(model, query)) and model.own.queries.get(query.read) is None
    except ValueError:
        return False


def test_a_setting_or_part_the_lamp_does_not_have_is_refused() -> None:
    model = resolve_for(MODELS["H617A"])
    with pytest.raises(ValueError, match="setting"):
        intents.frames(model, intents.SetOwn("absent", {}))
    with pytest.raises(ValueError, match="no part absent"):
        controls.lamp_part(model, "absent")
    refused = next(name for name in Register if name not in model.registers)
    with pytest.raises(ValueError, match="setting"):
        intents.frames(model, intents.SetRegister(refused, 1))


@pytest.mark.parametrize(
    "name",
    [
        "sound_effects",
        "softness",
        "relative_brightness",
        "whole_relative_brightness",
        "white_balance",
        "blank_screen",
        "black_border",
        "edges",
    ],
)
def test_a_camera_lamp_names_each_video_setting_it_offers(name: str) -> None:
    model = resolve_for(MODELS["H6097"])
    if name == "whole_relative_brightness":  # H6097 has none for the whole strip
        model = next(each for _, each in variants() if VideoSetting.WHOLE_RELATIVE_BRIGHTNESS in each.video_settings)
    declarations = tuple(
        replace(d, names=replace(d.names, **{name: None})) if isinstance(d, Video) else d for d in model.declarations
    )
    with pytest.raises(ValueError, match="names each video setting it offers"):
        bind_video(replace(model, declarations=declarations))


@pytest.mark.parametrize(
    ("labels", "headings"), [("fine", None), (None, "movement"), ("advanced", None), ("change_speed", None)]
)
def test_the_projection_editor_names_everything_it_shows(labels: str | None, headings: str | None) -> None:
    said = projection.SHOWN_NAMES
    with pytest.raises(ValueError, match=f"no name for {labels or headings}"):
        projection.names(
            {key: value for key, value in said["labels"].items() if key != labels},
            {key: value for key, value in said["headings"].items() if key != headings},
        )


@pytest.mark.parametrize(
    ("statement", "name"),
    [
        (PaletteFamily, "speed_max"),
        (PaletteSpec, "combined_speed_max"),
        (Action, "confirm_start"),
        (Appearance, "confirm_start"),
        (VideoControl, "evidence"),
        (BlackBorderControl, "evidence"),
        (WholeBrightness, "evidence"),
        (SceneGrouping, "uploaded_types"),
    ],
)
def test_a_lamp_cannot_leave_out(statement: type, name: str) -> None:
    field = next(field for field in fields(statement) if field.name == name)
    assert field.default is MISSING and field.default_factory is MISSING


def test_dependent_statements_are_refused_when_missing() -> None:
    models = [model for _sku, model in variants()]
    sections = next(m.sections for m in models if m.sections and m.sections.brightness)
    with pytest.raises(ValueError, match="lowest brightness"):
        replace(sections, lowest_brightness=None)
    paint = next(m.paint for m in models if m.paint and m.paint.body)
    with pytest.raises(ValueError, match="what it travels as"):
        replace(paint, own_subtype=None)
    palette = next(m.palette for m in models if m.palette and m.palette.own_subtype is not None)
    with pytest.raises(ValueError, match="travels as"):
        resolve_palette(replace(palette, own_subtype=None))
    route = next(route for m in models for route in m.effects.values() if route.body_destination is not None)
    with pytest.raises(ValueError, match="names a slot"):
        replace(route, body_destination=None)


@pytest.mark.parametrize(
    ("verb", "name"),
    [(start_action, "confirm_start"), (preset_list, "scene_sound"), (paged_presets, "scene_sound")],
)
def test_a_verb_is_given(verb: Any, name: str) -> None:
    assert signature(verb).parameters[name].default is Parameter.empty
