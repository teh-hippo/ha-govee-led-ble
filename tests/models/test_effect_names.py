"""Every effect name is the one the reference shows in English, and each effect list tells its effects apart."""

# ruff: noqa: E501  # one row of names per lamp group

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models import registry
from custom_components.ha_govee_led_ble.models.authoring import SAME_FAMILIES
from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime.intents import frames
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.identified import resolve_for

MUSIC = (
    ("H1771", "Flexing, Hopping, Luminous, Piano Keys, Rhythm, Rolling"),
    (
        "H1A42 H1A43 H1AB2 H61F5",
        "Bloom, Day and Night, Energic, Fountain, Hopping, Luminous, Orbit, Piano Keys, Rhythm, Rolling, Separation, Shiny, Spectrum, Splash, Spring, UFO",
    ),
    (
        "H6020",
        "Beat A, Beat B, Bloom, Color Painting, Dandelion, Drifting, Energic, Fire, Flexing, Gridding, Hopping, Kaleidoscope, Meteor shower, Rhythm, Ripple, Separation, Sky, Windmill",
    ),
    ("H6022", "Color Painting, Dandelion, Energic, Hopping, Light Waves, Meteor shower, Rhythm, Spectrum"),
    ("H6042", "Beat, Bouncing Ball, Luminous, Rainbow Circle, Rhythm, Shiny, Torch, Vivid"),
    ("H6046 H6053", "Beat, Rainbow Circle, Rhythm, Shiny, Strike, Torch, Vibrate, Vivid"),
    ("H605C H6199 H7020 H8604", "Energic, Rhythm, Rolling, Spectrum"),
    (
        "H6072 H6076",
        "Bounce, Candy Crush, Energic, Fusion, Hopping, Luminous, Rhythm, Separation, Skittles, Strike, Torch, Vibrate",
    ),
    ("H607C", "Custom, Fantasy, Fusion, Hopping, Luminous, Rhythm, Splash, Spring, Stippling, Touching"),
    (
        "H6097 H6099 H6102 H6117 H6125 H6127 H612A H6144 H617A H617C H617E H617F H618A H619A H61E5",
        "Bloom, Day and Night, Energic, Fountain, Hopping, Piano Keys, Rhythm, Rolling, Separation, Shiny, Spectrum",
    ),
    ("H60B0", "Bloom, Custom, Flowing Light, Hopping, Luminous, Rhythm, Shiny, Stippling"),
    ("H60B2", "Bloom, Colorful, Hopping, Luminous, Rhythm, Rolling, Stippling"),
    ("H6138 H6139 H613B H613C H613D H613E H6159 H6179 H6181 H6182 H6195", "Bloom, Dynamic, Shiny, Soft"),
    (
        "H66A0",
        "Beat, Bloom, Color Painting, Day and Night, Energic, Flowing Light, Fountain, Hopping, Piano Keys, Rhythm, Rolling, Separation, Spectrum, Splash, Spring, Windmill",
    ),
    ("H7025", "Day and Night, Flow, Hopping, Piano Keys, Rhythm, Rolling, Separation, Star, Sway, Twinkle"),
    (
        "H7046",
        "Color Painting, Cover, Fire, Flow, Flowing Light, Hopping, Light Waves, Luminous, Rhythm, Separation, Smudge, Sway",
    ),
    ("H705A H705F", "Energic, Heart Beating, Hopping, Luminous, Rolling, Shiny"),
    (
        "H70B1",
        "Christmas Night, Color Flip, Crossing, Dream color, Falling Sand, Floating Mist, Meteor shower, Spectrum",
    ),
    (
        "H70C2",
        "Bloom, Day and Night, Energic, Fountain, Graffiti, Hopping, Piano Keys, Rhythm, Rolling, Separation, Shiny, Spectrum, Sprawl",
    ),
)

MUSIC_PARTS = (
    (
        "H607C",
        "Fantasy, Fusion, Hopping, Luminous, None, Rhythm, Splash, Spring, Stippling, Strike, Torch, Touching, Whirlwind",
    ),
    ("H60B0", "Bloom, Flowing Light, Hopping, Luminous, None, Rhythm, Shiny, Stippling, Whirlwind"),
)

PALETTE_FAMILIES = (
    (
        "H1A42 H1A43 H605C H6097 H6099 H6102 H6117 H6125 H6127 H612A H6144 H617A H617C H617E H617F H618A H6199 H619A H61E5 H61F5 H8604",
        "Chasing, Crossing, Fade, Jumping, Marquee, Music, Rainbow, Twinkle",
    ),
    ("H1AB2", "Chasing, Fade, Jumping, Marquee, Rainbow, Twinkle"),
    ("H6006 H6008 H600A H600B H601C", "Breathe, Gradient, Jumping, Twinkle"),
    ("H6022", "Breathe, Dream, Fire, Gleam, Gradient, Graffiti, Rainbow"),
    ("H6042", "Aurora, Breathe, Chasing, Crossing, Gradient, Jumping, Rainbow, Snow Flake, Twinkle"),
    ("H6046 H6053", "Aurora, Breathe, Chasing, Crossing, Fade, Jumping, Rainbow, Snow Flake, Twinkle"),
    ("H6072 H6076", "Breathe, Crossing, Gradient, Jumping, Music, Rainbow, Stacking, Vibrate"),
    ("H607C", "Breathe, Crossing, Dripping, Gleam, Gradient, Graffiti, Lava, None, Rainbow, Strike"),
    ("H60A1 H7020 H7029", "Chasing, Crossing, Fade, Jumping, Marquee, Rainbow, Twinkle"),
    ("H60A4", "Chasing, Crossing, Fade, Flowing Light, Jumping, Marquee, Spin, Stacking, Starry Sky, Twinkle"),
    ("H60B2", "Bloom, Breathe, Dripping, Gleam, Gradient, Graffiti, Jumping, Marquee, Rainbow, Twinkle"),
    ("H6138 H6139 H613B H613C H613D H613E H6159 H6179 H6181 H6182 H6195", "Fade, Jumping, Twinkle"),
    ("H66A0", "Battle, Chasing, Crossing, Fade, Flexing, Jumping, Marquee, Padding, Rainbow, Smudge, Twinkle"),
    (
        "H7025",
        "Chasing, Fade, Flowing Light, Gleam, Jumping, Marquee, Rainbow, Reverse, Stacking, Star, Twinkle, Vibrate",
    ),
    (
        "H7046",
        "Cover, Dream, Dream 1, Dream 2, Fire, Firefly, Flexing, Floating Mist, Floating Mist (advanced), Flowing Light, Flowing Light 1, Flowing Light 2, Gleam 1, Gleam 2, Gradient 1, Gradient 2, Graffiti, Rainbow 1, Rainbow 2, Rainbow 3, Separation, Separation 1, Separation 2, Smudge, Smudge 1, Smudge 2, Star 1, Star 2",
    ),
    ("H705A H705F", "Chasing, Gradient, Jumping, Marquee, Rainbow, Twinkle"),
    ("H70B1", "Flow, Linearity, Random, Smudge, Spin, Stacking, Undulate"),
    ("H70C2", "Chasing, Colorful, Crossing, Fade, Jumping, Marquee, Music, Rainbow, Stacking, Strike, Twinkle"),
)

PALETTE_STYLES = (
    (
        "H1A42 H1A43 H605C H6097 H6099 H6102 H6117 H6125 H6127 H612A H6144 H617A H617C H617E H617F H618A H6199 H619A H61E5 H61F5 H70C2 H8604",
        "Clockwise, Counterclockwise, Cycle, Default, Disperse, Gather, Rhythm, Rolling, Spectrum, Straight, Subsection, Whole",
    ),
    ("H1AB2 H705A H705F", "Clockwise, Counterclockwise, Cycle, Disperse, Gather, Straight, Subsection, Whole"),
    ("H6006 H6008 H600A H600B H601C H6138 H6139 H613B H613C H613D H613E H6159 H6179 H6181 H6182 H6195", "Whole"),
    ("H6022", "1, 2, 3, 4, Default"),
    ("H6042 H6046 H6053", "Default"),
    (
        "H6072 H6076",
        "Breathe 1, Breathe 2, Breathe 3, Default, Gradient 1, Gradient 2, Jumping 1, Jumping 2, Music 1, Music 2, Music 3, Music 4, Music 5, Rainbow 1, Rainbow 2",
    ),
    ("H607C", "1, 2, 3, 4, Default, Initial"),
    ("H60A1 H7020 H7029", "Clockwise, Counterclockwise, Cycle, Default, Disperse, Gather, Straight, Subsection, Whole"),
    ("H60A4", "1, 2, 3, Default"),
    ("H60B2", "Default, Down, Up"),
    (
        "H66A0",
        "Battle1, Battle2, Clockwise, Counterclockwise, Cycle, Default, Disperse, Flexing, Gather, Padding, Smudge1, Smudge2, Straight, Subsection, Whole",
    ),
    ("H7025", "1, 2, Clockwise, Counterclockwise, Cycle, Disperse, Gather, Straight, Subsection, Whole"),
    (
        "H7046",
        "Clockwise, Counterclockwise, Cycle, Default, Diffuse, Down, Gather, Large, Left, Medium, Random, Right, Small, Two-way, Up",
    ),
    (
        "H70B1",
        "Alternate, Bloom, Bounce, Bouncing Ball, Candy Crush, Cover, Double Helix, Fade, Fill, Fireworks, Flame, Flexing, Graffiti, Greedy Snake, Layer, Lollipop, Mountain Peak, Padding, Pixel, Release, Ribbon, Rippling, Rise & Fall, Splice, Vibrate, Windmill",
    ),
)

PAINT_STYLES = (
    ("H6072 H6076 H607C", "Breathe, Cycle, Down, Gradient, Twinkle, Up"),
    ("H60A6", "Breathe, Clockwise, Counterclockwise, Cross Straightforward, Diffuse, Gather, Twinkle"),
    (
        "H1A42 H1A43 H1AB2 H605C H6097 H6099 H6102 H6117 H6125 H6127 H612A H6144 H617A H617C H617E H617F H618A H619A H61E5 H61F5 H66A0 H705A H705F H70C2",
        "Breathe, Clockwise, Counterclockwise, Cycle, Gradient, Twinkle",
    ),
)


def _variants(skus: str):
    return [variant for sku in skus.split() for variant in registry.MODELS[sku].variants]


def _music(variant: Resolved):
    return variant.music.modes if variant.music else ()


def _parts(variant: Resolved):
    return [choices for mode in _music(variant) for choices in mode.parts.values()]


def _paint_styles(variant: Resolved):
    return variant.paint.styles if variant.paint else ()


def _families(variant: Resolved):
    if (palette := variant.palette) is None:
        return ()
    combined = palette.combined_families
    return (palette.families,) if combined == SAME_FAMILIES else (palette.families, combined)


_SHOWN = {
    "music": (MUSIC, lambda variant: [mode.label for mode in _music(variant)]),
    "music parts": (MUSIC_PARTS, lambda variant: [mode.label for choices in _parts(variant) for mode in choices]),
    "palette families": (
        PALETTE_FAMILIES,
        lambda variant: [family.label for group in _families(variant) for family in group],
    ),
    "palette styles": (
        PALETTE_STYLES,
        lambda variant: [style.label for group in _families(variant) for family in group for style in family.substyles],
    ),
    "paint styles": (PAINT_STYLES, lambda variant: [style.label for style in _paint_styles(variant)]),
}


@pytest.mark.parametrize("kind", _SHOWN)
def test_each_lamp_group_shows_the_app_names(kind):
    table, shown = _SHOWN[kind]
    for skus, names in table:
        for sku in skus.split():
            assert {name for variant in _variants(sku) for name in shown(variant)} == set(names.split(", ")), sku
    listed = [sku for skus, _names in table for sku in skus.split()]
    with_names = [sku for sku in registry.MODELS if any(shown(variant) for variant in _variants(sku))]
    assert sorted(listed) == sorted(with_names)


_PAINT_NUMBERS = (
    ("H6072 H6076 H607C", {9: "Up", 10: "Down"}),
    (PAINT_STYLES[2][0], {9: "Clockwise", 10: "Counterclockwise"}),
    (
        "H60A6",
        {
            1: "Twinkle",
            2: "Breathe",
            3: "Clockwise",
            4: "Counterclockwise",
            5: "Gather",
            6: "Diffuse",
            7: "Cross Straightforward",
        },
    ),
)


@pytest.mark.parametrize(("skus", "names"), _PAINT_NUMBERS)
def test_each_paint_name_has_the_number_the_reference_sends(skus, names):
    for variant in _variants(skus):
        if variant.paint:
            shown = {style.code: style.label for style in _paint_styles(variant)}
            assert names.items() <= shown.items(), variant.sku


def _effect_lists(variant: Resolved):
    yield [mode.label for mode in _music(variant)]
    yield from ([mode.label for mode in choices] for choices in _parts(variant))
    yield [mode.label for mode in variant.video.modes] if variant.video else []
    for group in _families(variant):
        yield [family.label for family in group]
        yield from ([style.label for style in family.substyles] for family in group)
    yield [preset.name for preset in variant.layered_presets]
    yield [preset.name for preset in variant.native_presets]


@pytest.mark.parametrize("sku", registry.MODELS)
def test_no_effect_list_has_an_empty_or_repeated_name(sku):
    for variant in registry.MODELS[sku].variants:
        for names in _effect_lists(variant):
            assert all(names) and len(set(names)) == len(names), names


def _offered(entry) -> dict[str, object]:
    """Each word Studio shows for an effect, with the value choosing it gives."""
    words = {choice["label"]: choice["style"] for choice in entry.get("styles", ())}
    words |= {choice["label"]: choice["value"] for choice in entry.get("directions", ())}
    words |= {entry["switch_label"]: True} if "switch_label" in entry else {}
    for setting in entry.get("settings", ()):
        words[setting["label"]] = setting["name"]
        words |= {word: setting["min"] + index for index, word in enumerate(setting.get("options", ()))}
    return words


@pytest.mark.parametrize(
    ("sku", "family", "word", "change", "position", "number"),
    [
        ("H7025", 12, "Amount", lambda name: {name: 7}, 5, 7),
        ("H7025", 13, "Lights per interval", lambda name: {name: 4}, 6, 4),
        ("H7025", 13, "Number of intervals", lambda name: {name: 4}, 7, 4),
        ("H7025", 15, "Large", lambda value: {"density": value}, 5, 2),
        ("H7046", 107, "Small", lambda value: {"style": value}, 9, 1),
        ("H7046", 107, "Large", lambda value: {"style": value}, 9, 3),
        ("H7046", 50, "Diffuse", lambda value: {"style": value}, 5, 7),
        ("H7046", 50, "Progressive Brightness", lambda value: {"enabled": value}, 6, 1),
        ("H7046", 121, "Two-way", lambda value: {"style": value}, 6, 5),
        ("H1AB2", 948, "Clockwise", lambda value: {"direction": value}, 5, 1),
        ("H1AB2", 948, "Counterclockwise", lambda value: {"direction": value}, 5, 2),
    ],
)
def test_each_word_sends_the_number_the_reference_gives_it(sku, family, word, change, position, number) -> None:
    model = resolve_for(registry.MODELS[sku])
    shown = catalogue(model)
    accumulation = sku == "H1AB2"
    entries = shown["accumulations"] if accumulation else shown["palette"]["effects"]
    entry = next(item for item in entries if item.get("content", item)["family"] == family)
    base = entry["content"] if accumulation else {"kind": "palette", "family": family, "speed": 50}
    content = {"style": entry.get("start_style"), **base, "palette": [[9, 8, 7]]}
    if accumulation:
        del content["style"]
    content |= change(_offered(entry)[word])
    compiled = compile_content(model, content, diy_code=254 if accumulation else 37)
    [(_, envelope)] = uploads(frames(model, compiled.intent))
    assert envelope[position] == number
