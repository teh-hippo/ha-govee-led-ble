"""Lamps that play a separate music effect on each part."""

import pytest
from kaitaistruct import KaitaiStructError

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.templates import music_template
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.protocol.writers import counted_palette_music
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, frames
from tests.identified import resolve_for

_STANDARD = bytes.fromhex("07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff")
_SOFT = bytes.fromhex("07 ff6464 ff7d0a ffff0a 1eff1e 0affff 050aff c814ff")
_H607C_HOPPING = "01010119620103123a"
_H60B0_HOPPING = "00000019620103 0204"
_H607C_SHARED = {
    "touching": (0x73, _STANDARD, "01", 2),
    "rhythm": (0x72, _STANDARD, "000000", 2),
    "hopping": (0x33, _STANDARD, _H607C_HOPPING, 1),
    "fusion": (0x4F, _STANDARD, "", 2),
    "luminous": (0x51, _STANDARD, "0300", 4),
    "fantasy": (0x74, _STANDARD, "", 1),
    "stippling": (0x83, _SOFT, "", 1),
    "spring": (0x85, _STANDARD, "", 2),
    "strike": (0x08, _STANDARD, "", 2),
    "none": (0x00, _STANDARD, "", 1),
}
_H60B0_TOP = {
    "bloom": (0x30, _STANDARD, "01", 2),
    "rhythm": (0x72, _STANDARD, "01", 1),
    "shiny": (0x31, _STANDARD, "01", 1),
    "none": (0x00, _STANDARD, "", 1),
}
PARTS = {
    "H607C": {
        "pole": {**_H607C_SHARED, "torch": (0x50, _SOFT, "", 1), "splash": (0x84, _SOFT, "", 1)},
        "base": {**_H607C_SHARED, "whirlwind": (0x50, _SOFT, "", 1), "splash": (0x84, _STANDARD, "", 1)},
    },
    "H60B0": {
        "top": _H60B0_TOP,
        "side": {
            **_H60B0_TOP,
            "stippling": (0x83, _STANDARD, "", 1),
            "hopping": (0x33, _STANDARD, _H60B0_HOPPING, 1),
            "flowing_light": (0x53, _STANDARD, "", 2),
            "luminous": (0x51, _STANDARD, "", 4),
            "whirlwind": (0x50, _STANDARD, "", 1),
        },
    },
}
SLUGS = {"H607C": "paired", "H60B0": "combined"}
DEFAULTS = {"H607C": {"pole": "hopping", "base": "rhythm"}, "H60B0": {"top": "bloom", "side": "stippling"}}
CHOICES = [(sku, part, slug) for sku, parts in PARTS.items() for part, choices in parts.items() for slug in choices]


def _mode(sku: str):
    model = resolve_for(MODELS[sku], protocol="1/1")
    assert model.music is not None
    return model, next(mode for mode in model.music.modes if mode.slug == SLUGS[sku])


def _part(sku: str, part: str, slug: str) -> bytes:
    code, palette, tail, _ = PARTS[sku][part][slug]
    body = palette + bytes.fromhex(tail)
    return bytes((code, len(body))) + body


@pytest.mark.parametrize("sku", PARTS)
def test_each_part_offers_its_own_effects(sku: str) -> None:
    _, mode = _mode(sku)
    assert {part: set(spec.options) for part, spec in mode.parameters.items()} == {
        part: set(choices) for part, choices in PARTS[sku].items()
    }
    assert {part: spec.default for part, spec in mode.parameters.items()} == DEFAULTS[sku]


@pytest.mark.parametrize(("sku", "part", "slug"), CHOICES)
def test_each_part_effect_starts_with_its_own_colours(sku: str, part: str, slug: str) -> None:
    model, mode = _mode(sku)
    chosen = {**DEFAULTS[sku], part: slug}
    expected = bytes((0x41, mode.code)) + b"".join(_part(sku, name, chosen[name]) for name in PARTS[sku])
    content = {**music_template(model, mode.slug), "parameters": chosen}
    for intent in (MusicIntent(mode.slug, parameters=((part, slug),)), compile_content(model, content).intent):
        [(_, envelope)] = uploads(frames(model, intent))
        assert envelope[2:] == expected.ljust(len(envelope) - 2, b"\0")


@pytest.mark.parametrize(("sku", "part", "slug"), CHOICES)
def test_each_part_effect_keeps_its_own_colour_minimum(sku: str, part: str, slug: str) -> None:
    model, mode = _mode(sku)
    minimum = PARTS[sku][part][slug][3]
    colours = ((1, 2, 3),)
    frames(model, MusicIntent(mode.slug, parameters=((part, slug),), part_palettes=((part, colours * minimum),)))
    if minimum > 1:
        with pytest.raises(ValueError, match=f"{minimum} to 8 colours"):
            frames(
                model,
                MusicIntent(mode.slug, parameters=((part, slug),), part_palettes=((part, colours * (minimum - 1)),)),
            )


@pytest.mark.parametrize("sku", PARTS)
def test_one_part_must_play_an_effect(sku: str) -> None:
    model, mode = _mode(sku)
    with pytest.raises(ValueError, match="at least one part"):
        frames(model, MusicIntent(mode.slug, parameters=tuple((part, "none") for part in PARTS[sku])))


@pytest.mark.parametrize(("sku", "pair", "code"), [("H607C", "PolePair", 0x73), ("H60B0", "SidePair", 0x30)])
def test_part_layout_refuses_unknown_effects_and_inexact_lengths(sku: str, pair: str, code: int) -> None:
    layout = getattr(schema_root(sku.lower()), pair)
    palette = b"\x01\x01\x02\x03"
    valid = bytes((code, 5)) + palette + b"\x01"
    parse(layout, b"\x82" + valid * 2)
    for part in (
        b"\xff\x05" + valid[2:],
        bytes((code, 4)) + palette,
        bytes((code, 6)) + palette + b"\x01\x00",
    ):
        with pytest.raises((KaitaiStructError, EOFError)):
            parse(layout, b"\x82" + part + valid)


def test_part_order_is_independent_of_input_order() -> None:
    mode = schema_root("h607c").PoleMode
    parts = {"base": (mode.fusion, ((1, 2, 3),), {}), "pole": (mode.touching, ((1, 2, 3),), {"style": 1})}
    [(_, envelope)] = uploads(counted_palette_music.dual_body(mode.paired, parts))
    assert envelope[2:6] == b"\x41\x82\x73\x05"
    with pytest.raises(ValueError, match="targets"):
        counted_palette_music.dual_body(mode.paired, {"base": parts["base"]})
    with pytest.raises(ValueError, match="no music layout"):
        counted_palette_music.music_body(mode.paired, ((1, 2, 3),), {})
