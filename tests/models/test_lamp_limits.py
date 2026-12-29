"""A limit, starting value or menu a lamp states is the one Studio offers and the one commands are held to."""

from dataclasses import replace
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.layers import preset_layer_content
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h70b1.drawing import DRAWING
from custom_components.ha_govee_led_ble.models.music import MusicParameterSpec
from custom_components.ha_govee_led_ble.models.product import Operations, Resolved, Specification
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.models.video import VIDEO_ZONES
from custom_components.ha_govee_led_ble.models.vocab import Control, Register, SelectSpec, Slider, VideoSetting
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for

OWN = Slider(20, 80, 60)


def _restated(model: Resolved, old: Any, new: Any) -> Resolved:
    assert any(each is old for each in model.declarations)
    return replace(model, declarations=tuple(new if each is old else each for each in model.declarations))


def _video_lamp(sku: str, wanted: tuple[bool, bool, bool]) -> Resolved:
    """A variant with these of edge levels, a level in the mode command and one in a register, each restated."""
    model = next(
        variant
        for variant in MODELS[sku].variants
        if variant.video
        and (
            VideoSetting.RELATIVE_BRIGHTNESS in variant.video_settings,
            variant.video.contract.brightness is not None,
            variant.video.contract.brightness is None and variant.video.whole_brightness is not None,
        )
        == wanted
    )
    spec = model.video_spec
    assert spec is not None
    edges, inline, register = wanted
    changes: dict[str, Any] = {}
    if edges:
        assert spec.edges is not None
        changes["edges"] = replace(spec.edges, editor=OWN)
    if inline:
        changes["contract"] = replace(spec.contract, brightness=OWN)
    if register:
        changes["whole_brightness"] = OWN
    return _restated(model, spec, replace(spec, **changes))


def _field(model: Resolved, setting: VideoSetting) -> dict[str, Any]:
    return next(item for item in catalogue(model)["video"]["settings"] if item["id"] == setting)


def test_a_lamp_states_its_edge_levels() -> None:
    model = _video_lamp("H6097", (True, False, False))
    edges = _field(model, VideoSetting.RELATIVE_BRIGHTNESS)
    assert (edges["min"], edges["max"], edges["default"]) == (20, 80, 60)
    for value in (19, 81):
        content = {"kind": "video", "mode": "movie", "relative_brightness": dict.fromkeys(VIDEO_ZONES, value)}
        with pytest.raises(EffectError, match="from 20 to 80"):
            compile_content(model, content)
        with pytest.raises(ValueError, match="one percentage per edge"):
            intents.frames(model, intents.EdgeBrightness((value,) * len(VIDEO_ZONES)), defer_edges=True)


@pytest.mark.parametrize("inline", [True, False])
def test_a_lamp_states_its_whole_strip_level(inline: bool) -> None:
    model = _video_lamp("H6199", (inline, inline, not inline))
    whole = _field(model, VideoSetting.WHOLE_RELATIVE_BRIGHTNESS)["fields"][0]["control"]
    assert (whole["min"], whole["max"], whole["default"]) == (20, 80, 60)
    for value in (19, 81):
        with pytest.raises(EffectError, match="from 20 to 80"):
            compile_content(model, {"kind": "video", "mode": "movie", "whole_relative_brightness": value})
        intent = intents.VideoIntent("movie", brightness=value) if inline else intents.WholeRelativeBrightness(value)
        with pytest.raises(ValueError, match=r"must be (between )?20"):
            intents.frames(model, intent)


def test_a_lamp_states_its_drawing_brightness_and_moving_speed() -> None:
    drawing = replace(DRAWING.studio.__self__, brightness=OWN, moving_speed=7)
    offered = drawing.studio()["drawing"]
    assert (offered["brightness_min"], offered["content"]["brightness"], offered["moving_speed"]) == (20, 60, 7)
    content = offered["content"]
    drawing.encode(content)
    for value in (19, 81):
        with pytest.raises(EffectError, match="brightness must be an integer from 20 to 80"):
            drawing.encode({**content, "brightness": value})


def test_a_lamp_states_its_blank_layer() -> None:
    model = resolve_for(MODELS["H617A"])
    limits = model.layer_limits
    assert limits is not None
    blank = replace(limits.blank, priority=3)
    offered = catalogue(_restated(model, limits, replace(limits, blank=blank)))
    assert offered["layer_limits"]["blank_layer"] == preset_layer_content(blank)
    assert offered["layered"]["default_layer"] == preset_layer_content(blank)


@pytest.mark.parametrize(
    "setting",
    [Operations.power_return("off", "on", readable=True), Operations.power_return_state("off", "on")],
)
def test_a_lamp_states_its_power_on_choices(setting) -> None:
    plain = resolve_for(MODELS["H7046"])
    stated = next(each for each in plain.declarations if type(each) is type(Specification.settings(setting)))
    spec = _restated(plain, stated, Specification.settings(setting)).control_spec(Control.POWER_ON_BEHAVIOUR)
    assert isinstance(spec, SelectSpec) and [name for name, _ in spec.options] == ["off", "on"]
    unstated = _restated(plain, stated, Specification.settings(replace(setting, arguments=())))
    with pytest.raises(ValueError, match="states no choices"):
        unstated.control_spec(Control.POWER_ON_BEHAVIOUR)


def test_blending_is_read_in_bulk_by_the_register_the_lamp_declares() -> None:
    model = resolve_for(MODELS["H60A4"])
    assert Read.GRADUAL not in model.status.bulk
    own = replace(
        Operations.gradual(recover=True),
        name="blend",
        spec=SelectSpec(Register.GRADUAL, (("off", 0), ("on", 1)), enabled_default=False, visible_default=True),
    )("off", "on")
    blending = replace(model, declarations=(*model.declarations, Specification.settings(own)))
    assert Read.GRADUAL in blending.status.bulk


def test_only_a_number_parameter_says_whether_it_is_a_count() -> None:
    with pytest.raises(ValueError, match="whether it is a count"):
        MusicParameterSpec("number", 1, 1, 3)
    with pytest.raises(ValueError, match="whether it is a count"):
        MusicParameterSpec("switch", False, counted=False)
    separation = catalogue(resolve_for(MODELS["H617A"]))["music"]["settings"]["separation"]
    assert separation["parameters"]["point"]["counted"] is True
    assert "counted" not in separation["parameters"]["gradient"]


def test_a_lamp_states_what_an_action_takes() -> None:
    action = resolve_for(MODELS["H607C"]).action("start_relaxing_breathing")
    assert action is not None
    own = replace(action, options=tuple(replace(o, bounds=(20, 80)) if o.bounds else o for o in action.options))
    own.frames({"breathing_duration": 80})
    with pytest.raises(ValueError, match="breathing_duration must be from 20 to 80"):
        own.frames({"breathing_duration": 81})
