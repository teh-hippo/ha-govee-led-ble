"""What a lamp states for Studio is what Studio offers and the compiler takes."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.authoring import PaletteFamily, resolve_palette
from custom_components.ha_govee_led_ble.models.drawing import Canvas, Drawing, Gradient, Slider, TextRules
from custom_components.ha_govee_led_ble.models.h60a6 import spatial as h60a6_spatial
from custom_components.ha_govee_led_ble.models.h1771.effects import NATIVE
from custom_components.ha_govee_led_ble.models.h6020 import motion as h6020_motion
from custom_components.ha_govee_led_ble.models.layered_presets import Choice, Level, TemplateEditor
from custom_components.ha_govee_led_ble.models.music import MusicParameterSpec
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import exactly_one
from custom_components.ha_govee_led_ble.models.video import AreaNames, capture_region_video
from custom_components.ha_govee_led_ble.models.vocab import VideoSettings
from custom_components.ha_govee_led_ble.protocol.writers.effect_bodies import Subtype
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for
from tests.lamps import HRGBIC
from tests.lamps.choices import PALETTE


def _drawing(*, action_names: dict[int, str], start_action: int, start_mode: str = "overlay") -> Drawing:
    off = Slider(0, 1, 0)
    return Drawing(
        Canvas(1, 1, 1, speed_min=0),
        lambda *_: b"",
        duration=off,
        duration_step=10,
        actions={"all": (0, 1)},
        start_action=start_action,
        apply_to_all=False,
        gradient=Gradient(colours=((0, 0, 0), (0, 0, 0)), fewest=2, most=2, areas=()),
        action_names=action_names,
        speed=0,
        slowest=0,
        fastest=100,
        modes=("overlay", "animation"),
        start_mode=start_mode,
        mode_names={"overlay": "Picture", "animation": "Animation", "mixed": "Mixed"},
        role_names={"overlay": "Layer", "frame": "Frame"},
        target_names={"all": "All"},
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
    with pytest.raises(ValueError, match="secondary colours start"):
        PaletteFamily(
            1,
            "one",
            "One",
            palette_max=8,
            palette_min=1,
            supports_multi=False,
            secondary_bounds=(1, 1),
            speed_default=50,
            start_style=0,
            style_label="Style",
            rate="speed",
            speed_min=0,
            speed_max=100,
        )


def test_a_named_choice_starts_where_the_lamp_states() -> None:
    options = (("one", "First"), ("two", "Second"))
    assert Choice("Direction", "Direction", options, start="two").read({"Direction": "one"}) == "one"
    with pytest.raises(ValueError, match="not offered"):
        Choice("Direction", "Direction", options, start="three")


@pytest.mark.parametrize(("key", "label"), [("Speed", "Pace"), ("Pace", "Speed")])
def test_two_template_settings_may_not_share_a_key_or_a_title(key: str, label: str) -> None:
    speed = Level("Speed", "Speed", 0, 1, start=0)
    with pytest.raises(ValueError, match="share a"):
        TemplateEditor((), lambda layers: layers, (speed, Level(key, label, 0, 1, start=0)))


@pytest.mark.parametrize("field", ["size", "position"])
def test_new_drawing_text_starts_where_the_lamp_states(field: str) -> None:
    stated = {"size": "small", "position": "top"}
    rules = {"characters": "0", "hint": "digits", "max_length": 1, "sizes": ("small",), "positions": ("top",)}
    rules |= {"size_names": {"small": "Small"}, "position_names": {"top": "Top"}}
    TextRules(**rules, **stated, actions=(0,), action=0, colour=(0, 0, 0))
    with pytest.raises(ValueError, match="not offered"):
        TextRules(**rules, **{**stated, field: "other"}, actions=(0,), action=0, colour=(0, 0, 0))


def test_a_drawing_with_a_mixed_mode_states_its_roles() -> None:
    with pytest.raises(ValueError, match="states its roles"):
        replace(_drawing(action_names={0: "one", 1: "two"}, start_action=0), modes=("overlay", "mixed"))


def test_section_sources_are_presets_the_lamp_offers() -> None:
    assert NATIVE.sections
    for end in ("first", "second"):
        with pytest.raises(ValueError, match="not offered"):
            replace(NATIVE, sections=replace(NATIVE.sections, **{end: -1}))
    with pytest.raises(ValueError, match="need a section editor"):
        replace(NATIVE, sections=None)


@pytest.mark.parametrize("name", ["first_name", "second_name", "basic_name", "advanced_name", "none_name"])
def test_a_section_editor_states_every_name(name: str) -> None:
    assert NATIVE.sections
    with pytest.raises(ValueError, match="unnamed"):
        replace(NATIVE.sections, **{name: ""})


def test_two_section_studio_is_told_where_each_section_comes_from() -> None:
    sent = catalogue(resolve_for(MODELS["H1771"]))
    by_id = {preset["id"]: preset["content"] for preset in sent["dual_sections"]}
    assert by_id[sent["dual_section_first"]]["first"] and by_id[sent["dual_section_second"]]["second"]
    assert sent["dual_section_names"] == {
        "first": "Night Light",
        "second": "Wall-washing Light",
        "basic": "Basic",
        "advanced": "Advanced",
        "none": "None",
    }


def test_a_video_contract_names_its_capture_areas() -> None:
    contract = capture_region_video(
        levels=(1, 100),
        start=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
        whole_screen=False,
        start_level=50,
        start_sound=False,
        areas=AreaNames("Capture region", "Capture area", "All", "Some"),
        remembers=False,
        partial_edits=True,
        sound_is_on=exactly_one,
    )
    with pytest.raises(ValueError, match="names its capture areas"):
        replace(contract, areas=None)


def test_scene_speeds_take_the_names_the_lamp_states_for_that_count() -> None:
    scenes = resolve_for(MODELS["H6199"]).scenes
    assert scenes is not None
    named = replace(scenes, speed_names=(("Low", "High"),))
    assert named.speed_labels(2) == ["Low", "High"]
    with pytest.raises(ValueError, match="does not name 3"):
        named.speed_labels(3)
    with pytest.raises(ValueError, match="once per count"):
        replace(scenes, speed_names=(("Low", "High"), ("Slow", "Fast")))
    speeds = resolve_for(MODELS["H1771"]).scenes
    assert speeds is not None
    with pytest.raises(ValueError, match="does not name"):
        replace(speeds, speed_names=()).check_speed_names()


def test_a_music_setting_states_its_name() -> None:
    with pytest.raises(ValueError, match="states its name"):
        MusicParameterSpec("switch", True, allow_none=False, label="")


def test_the_palette_starts_are_ones_the_lamp_offers() -> None:
    palette = resolve_palette(PALETTE)
    with pytest.raises(ValueError, match="starting palette effect"):
        resolve_palette(replace(palette, start_effect=255))
    with pytest.raises(ValueError, match="starting effect"):
        resolve_palette(replace(palette, combined_start=palette.start_effect))
    with pytest.raises(ValueError, match="style"):
        replace(palette.families[0], start_style=255)


def test_the_music_start_is_a_mode_the_lamp_offers() -> None:
    music = resolve_for(HRGBIC).music
    assert music is not None
    with pytest.raises(ValueError, match="starting music mode"):
        replace(music, start_mode="unlisted")


@pytest.mark.parametrize("lamp", [h6020_motion, h60a6_spatial])
def test_every_motion_names_all_it_shows(lamp) -> None:
    presets = lamp.defaults()
    for motion, shown in lamp.controls().items():
        own = [preset for preset in presets if preset["motion"] == motion]
        keys = {*shown["options"], *shown["ranges"]}
        keys |= {value for values in shown["options"].values() for value in values if isinstance(value, str)}
        keys |= {key for preset in own for key, value in preset.items() if isinstance(value, bool)}
        assert shown["label"]
        assert keys <= shown["labels"].keys(), motion
