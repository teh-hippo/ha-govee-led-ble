"""Native edits preserve unknown layers and refuse ambiguous targets."""

import pytest

from custom_components.ha_govee_led_ble.protocol.writers import dual_section, effect_bodies, projector, source_parts
from custom_components.ha_govee_led_ble.protocol.writers import native_bodies as native

PALETTE = ((1, 2, 3), (4, 5, 6))
UNKNOWN = native.OpaqueLayer(0xFE, b"\x03\x07\x00")


def test_grouped_effect_reassigns_bulbs_and_merges_identical_bodies() -> None:
    settings = effect_bodies.ChromaticSettings(effect_bodies.ChromaticPalette.Effect.dyeing)
    up = effect_bodies.bulb_body(10, 3, 50, PALETTE, settings)
    down = effect_bodies.bulb_body(10, 4, 50, PALETTE, settings)
    assert effect_bodies.grouped_body(20, [([1, 9], up), ([20], up), ([9], down)]) == bytes.fromhex(
        "000203 010008 0a0000 0b00 0a32030202010203040506 000100 0a0000 0b00 0a32040202010203040506"
    )
    for selection in ([], [0], [21]):
        with pytest.raises(ValueError, match="segment"):
            effect_bodies.grouped_body(20, [(selection, up)])


def test_native_diy_preserves_mixed_layers_but_cannot_retime_unknown_data() -> None:
    body = native.DiyBody(
        (
            native.SpreadGatherLayer(40, PALETTE, 1, 3, 1),
            native.RotationLayer(55, PALETTE, 1, 90),
            UNKNOWN,
            native.MeteorLayer(33, PALETTE, 1, 20, 4, 2, 1),
            native.RandomGradientLayer(20, PALETTE, 2, 7),
            native.SingleParameterLayer(8, 15, PALETTE),
        ),
        PALETTE,
        80,
    )
    data = native.encode(body)
    assert native.decode(data, body_type=native.DiyBody) == body
    with pytest.raises(ValueError, match="speeds do not match"):
        native.layer_speeds(data, (50,))
    with pytest.raises(ValueError, match="unknown layer"):
        native.layer_speeds(data, (50,) * len(body.layers))
    with pytest.raises(ValueError, match="matrix scene prefix"):
        native.matrix_speed(data, 50)


def test_native_paint_preserves_unknown_layers() -> None:
    body = native.PaintBody((UNKNOWN,), PALETTE[0], 50, 1)
    assert native.decode(native.encode(body), body_type=native.PaintBody) == body


def test_grouped_scene_merges_identical_effects_and_clears_the_unused_field() -> None:
    scene = bytes.fromhex("000302 0400 0a6700 0200 0b01 0900 0a0000 0200 0a02 0200 0a4c00 0200 0b01")
    assert effect_bodies.grouped_scene(10, scene) == bytes.fromhex("000202 0900 0a0000 0200 0a02 0600 0a0000 0200 0b01")


def test_native_palette_refuses_empty_colours_and_out_of_range_speed() -> None:
    with pytest.raises(ValueError, match="colour count"):
        native.SizedPaletteBody(0, 50, ())
    with pytest.raises(ValueError, match="speed"):
        native.SizedPaletteBody(0, 101, PALETTE)


def test_rotation_cannot_be_encoded_as_a_single_parameter_effect() -> None:
    layer = native.SingleParameterLayer(4, 50, PALETTE)
    with pytest.raises(ValueError, match="invalid native body: single-parameter"):
        native.encode(native.DiyBody((layer,), (), 0))


def test_dual_section_requires_an_unambiguous_selection_and_background() -> None:
    section = dual_section.Section(8, palette=PALETTE)
    with pytest.raises(ValueError, match="at least one"):
        dual_section.DualBody(None, None)
    with pytest.raises(ValueError, match="derives its first"):
        dual_section.DualBody(section, section, basic=True)
    with pytest.raises(ValueError, match="needs a background"):
        dual_section.encode(dual_section.DualBody(None, section))


def test_source_selection_depends_on_fade_layout() -> None:
    with pytest.raises(ValueError, match="source positions"):
        source_parts.palette(0, 50)
    with pytest.raises(ValueError, match="section fades"):
        source_parts.fade("whole", 50, PALETTE, sections=True)
    with pytest.raises(ValueError, match="legacy fades"):
        source_parts.fade("top", 50, PALETTE, sections=False)


def test_projector_stars_require_brightness_not_colour() -> None:
    appearance = bytes.fromhex("0000 0032 0032 0100640400 010000ff")
    with pytest.raises(ValueError, match="no colour palette"):
        projector.edit(appearance, projector.SourceEdit(True, True, colour=PALETTE[0]))
    with pytest.raises(ValueError, match="explicit projector source brightness"):
        projector.edit(appearance, projector.SourceEdit(True, True))
    bright = b"\x01\x65" + appearance[2:]
    assert projector.observed(bright)["stars"] is True
    with pytest.raises(ValueError, match="invalid projector appearance"):
        projector.edit(bright, projector.SourceEdit(False, False))
    changed = projector.edit(appearance, projector.SourceEdit(True, True, brightness=50))
    assert changed == b"\x01\x32" + appearance[2:]


@pytest.mark.parametrize(
    ("palette", "rgb"),
    [
        (b"\x00", None),
        (b"\x09" + bytes.fromhex("010203") * 9, None),
        (bytes.fromhex("03 000000 040506 07"), (4, 5, 6)),
        (bytes.fromhex("ff 010203"), None),
    ],
)
def test_projector_observes_source_flags_independently_of_levels_and_palette(palette, rgb) -> None:
    appearance = bytes.fromhex("0200 0032 0032 01ff00feff") + palette
    observed = projector.observed(appearance)
    assert observed["stars"] and observed["aurora"]
    assert observed["star_brightness"] == observed["aurora_brightness"] == 0
    assert observed["aurora_rgb"] == rgb
    assert observed["projector_appearance"] == appearance
    assert not projector.observed(b"\xff" + appearance[1:])["stars"]
    with pytest.raises(ValueError, match="invalid projector appearance"):
        projector.edit(bytes.fromhex("0132 0032 0032 0100640400") + palette, projector.SourceEdit(True, False))
