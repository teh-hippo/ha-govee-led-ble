"""Accumulation, layered and palette effects."""

from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    ORANGE,
    PAINT_BREATHE,
    PAINT_CLOCKWISE,
    PAINT_COUNTER_CLOCKWISE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    VIOLET,
    EffectKind,
    LayeredAreaSpec,
    LayeredMovementSpec,
    LayeredPreset,
    NativeEffects,
    NativeFamily,
    NativePreset,
    PaintSpec,
    PaletteSpec,
    QuantitySelection,
    RandomSelection,
    Slider,
    Transfer,
    brightness_block,
    preset_layer,
    replace,
)
from .accumulation import AccumulationBody, read

_STILL = LayeredMovementSpec(0, 0, False, False, 128)

_SHOWER = preset_layer(
    area=(0, 2),
    palette=MUSIC_PALETTE[0::3],
    selection=QuantitySelection(1),
    brightness_blocks=brightness_block(1, 0, 1, 2, 255, 10),
    brightness_gradient=True,
    colour_speed=200,
    colour_retention=100,
    selected_movement=_STILL,
    overall_movement=LayeredMovementSpec(0, 0, True, False, 252),
)

_SPIN = preset_layer(
    area=(0, 2),
    palette=MUSIC_PALETTE,
    selection=QuantitySelection(1),
    brightness_blocks=brightness_block(10, 128, 10, 3, 255, 0),
    brightness_gradient=True,
    colour_speed=243,
    colour_retention=20,
    selected_movement=LayeredMovementSpec(3, 0, True, True, 252),
    overall_movement=_STILL,
)

_REVERSE = replace(_SPIN.selected_movement, direction=1)

PAINT = PaintSpec(
    addressing="lights",
    background=(255, 255, 255),
    styles=(PAINT_CLOCKWISE, PAINT_COUNTER_CLOCKWISE, PAINT_CYCLE, PAINT_GRADIENT, PAINT_TWINKLE, PAINT_BREATHE),
    default_style="clockwise",
    speed=Slider(0, 100, 50),
    brightness=Slider(1, 100, 100),
    background_brightness=None,
    wire_indices=(),
    body=None,
    counts_wrap=True,
)

PALETTE = PaletteSpec(
    families=(
        PALETTE_FADE.offer("whole", "sections", "cycle", colours=(1, 8), combines=True),
        PALETTE_JUMPING.offer("whole", "cycle", colours=(1, 8), combines=True),
        PALETTE_BLINKING.offer("whole", "cycle", colours=(1, 8), combines=True),
        PALETTE_MARQUEE.offer("all", "gathered", "dispersive", colours=(1, 8), combines=True),
        PALETTE_STREAM.offer("clockwise", "counter_clockwise", colours=(1, 8), combines=True),
        PALETTE_FLOW.offer("clockwise", "counter_clockwise", colours=(1, 8), combines=True),
    ),
    basic_speed_min=1,
    combined_speed_min=0,
    combined_max=4,
    default_colours=MUSIC_PALETTE,
)

LAYERS = (
    LayeredPreset(
        15,
        "Sparkle",
        "advanced",
        (
            preset_layer(
                palette=MUSIC_PALETTE,
                selection=RandomSelection(10, 5),
                brightness_blocks=brightness_block(1, 200, 1, 3, 255, 0),
                colour_speed=200,
                colour_retention=1,
                distribution=(False, 1),
                brightness_gradient=True,
                selected_movement=replace(_STILL, speed=200),
                overall_movement=LayeredMovementSpec(0, 0, False, False, 239),
            ),
            preset_layer(
                palette=(BLUE,),
                selection=QuantitySelection(1),
                brightness_blocks=brightness_block(20, 0, 20, 0, 20, 20),
                colour_speed=0,
                colour_retention=20,
                selected_movement=_STILL,
                overall_movement=_STILL,
            ),
        ),
        scene_code=505,
        editor_scene_code=2002,
    ),
    LayeredPreset(
        16,
        "Colorful meteor shower",
        "advanced",
        (
            _SHOWER,
            replace(_SHOWER, area=LayeredAreaSpec(2, 2), palette=MUSIC_PALETTE[1::3]),
            replace(_SHOWER, area=LayeredAreaSpec(4, 2), palette=MUSIC_PALETTE[2::3]),
            replace(_SHOWER, area=LayeredAreaSpec(6, 2), palette=(GREEN, ORANGE)),
            replace(_SHOWER, area=LayeredAreaSpec(8, 2), palette=(BLUE, VIOLET)),
        ),
        scene_code=504,
        editor_scene_code=2002,
    ),
    LayeredPreset(
        17,
        "Spin",
        "advanced",
        (
            _SPIN,
            replace(_SPIN, area=LayeredAreaSpec(2, 2), selected_movement=_REVERSE),
            replace(_SPIN, area=LayeredAreaSpec(4, 2), colour_speed=242),
            replace(_SPIN, area=LayeredAreaSpec(6, 2), selected_movement=_REVERSE),
            replace(_SPIN, area=LayeredAreaSpec(8, 2)),
        ),
        scene_code=508,
    ),
)

_FAMILIES = {948: NativeFamily(EffectKind.ACCUMULATION, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, read=read)}

_PRESETS = (
    NativePreset(0, "Stacking1", 948, AccumulationBody(50, 1, False, MUSIC_PALETTE)),
    NativePreset(1, "Stacking2", 948, AccumulationBody(50, 1, True, MUSIC_PALETTE)),
)

NATIVE = NativeEffects(_FAMILIES, _PRESETS)
