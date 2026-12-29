"""What a lamp states for Studio is what Studio offers and the compiler takes."""

import pytest

from custom_components.ha_govee_led_ble.models.authoring import PaletteFamily
from custom_components.ha_govee_led_ble.models.drawing import Canvas, Drawing, Slider, TextRules
from custom_components.ha_govee_led_ble.models.layered_presets import Choice
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import Subtype


def _drawing(*, action_names: dict[int, str], start_action: int, start_mode: str = "overlay") -> Drawing:
    off = Slider(0, 1, 0)
    return Drawing(
        Canvas(1, 1, 1, speed_min=0),
        lambda *_: b"",
        duration=off,
        actions={"all": (0, 1)},
        start_action=start_action,
        action_names=action_names,
        speed=0,
        slowest=0,
        modes=("overlay", "animation"),
        start_mode=start_mode,
        colour=(0, 0, 0),
        background=(0, 0, 0),
        brightness=off,
        moving_speed=None,
        subtype=Subtype.native_layers,
        pictures=False,
    )


def test_every_offered_drawing_action_needs_a_name() -> None:
    with pytest.raises(ValueError, match="have no name"):
        _drawing(action_names={}, start_action=0)


def test_a_new_drawing_layer_starts_with_the_action_the_lamp_states() -> None:
    names = {0: "one", 1: "two"}
    layer = _drawing(action_names=names, start_action=1).studio()["drawing"]["content"]["layers"][0]
    assert layer["action"] == 1
    with pytest.raises(ValueError, match="not offered"):
        _drawing(action_names=names, start_action=2)


def test_a_new_drawing_starts_in_the_mode_the_lamp_states() -> None:
    content = _drawing(action_names={0: "one", 1: "two"}, start_action=0, start_mode="animation").studio()
    assert content["drawing"]["content"]["mode"] == "animation"
    assert content["drawing"]["content"]["layers"][0]["role"] == "frame"
    with pytest.raises(ValueError, match="not offered"):
        _drawing(action_names={0: "one", 1: "two"}, start_action=0, start_mode="mixed")


def test_a_single_secondary_colour_states_where_it_starts() -> None:
    with pytest.raises(ValueError, match="where that starts"):
        PaletteFamily(
            1,
            "one",
            "One",
            palette_max=8,
            palette_min=1,
            supports_multi=False,
            secondary_bounds=(1, 1),
            speed_default=50,
            rate="speed",
        )


def test_a_named_choice_starts_where_the_lamp_states() -> None:
    assert Choice("Direction", ("one", "two"), start="two").read({"Direction": "one"}) == "one"
    with pytest.raises(ValueError, match="not offered"):
        Choice("Direction", ("one", "two"), start="three")


@pytest.mark.parametrize("field", ["size", "position"])
def test_new_drawing_text_starts_where_the_lamp_states(field: str) -> None:
    stated = {"size": "small", "position": "top"}
    rules = {"characters": "0", "hint": "digits", "max_length": 1, "sizes": ("small",), "positions": ("top",)}
    TextRules(**rules, **stated, actions=(0,), action=0, colour=(0, 0, 0))
    with pytest.raises(ValueError, match="not offered"):
        TextRules(**rules, **{**stated, field: "other"}, actions=(0,), action=0, colour=(0, 0, 0))
