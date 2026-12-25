"""Native effects and painting on the ceiling light."""

from ..vocab import (
    MUSIC_PALETTE,
    NATIVE_BODIES,
    NATIVE_BODY_SUBTYPE,
    EffectKind,
    NativeEffects,
    NativeFamily,
    NativePreset,
    PaintSpec,
    PaintStyle,
    Transfer,
)

_BLUE_BACKGROUND = ((0, 0, 255),)

_PRESETS = (
    NativePreset(
        1,
        "Native preset 1",
        797,
        NATIVE_BODIES.DiyBody(
            (
                NATIVE_BODIES.AreaFlowLayer(50, MUSIC_PALETTE, -50, 0, 50, 50, 4, 0, 0, 0, 0),
                NATIVE_BODIES.AreaFlowLayer(50, MUSIC_PALETTE, -100, 0, 50, 50, 4, 0, 0, 0, 0),
            ),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        2,
        "Native preset 2",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 8, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        3,
        "Native preset 3",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 9, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        4,
        "Native preset 4",
        797,
        NATIVE_BODIES.DiyBody(
            (NATIVE_BODIES.LineFlowLayer(50, MUSIC_PALETTE, 10, 1, (1, 61)),),
            _BLUE_BACKGROUND,
            15,
        ),
    ),
    NativePreset(
        5,
        "Native preset 5",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 6),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        6,
        "Native preset 6",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SpreadGatherLayer(50, MUSIC_PALETTE, 1, 5, 5),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        7,
        "Native preset 7",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RotationLayer(50, MUSIC_PALETTE, 8, 90, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        8,
        "Native preset 8",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RotationLayer(50, MUSIC_PALETTE, 8, 90, 1),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        9,
        "Native preset 9",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomBreathingLayer(100, MUSIC_PALETTE, 10, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        10,
        "Native preset 10",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomBreathingLayer(50, MUSIC_PALETTE, 10, 0),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        11,
        "Native preset 11",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 1),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        12,
        "Native preset 12",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.MeteorLayer(100, MUSIC_PALETTE, 8, 5, 3, 5, 0),), _BLUE_BACKGROUND, 5),
    ),
    NativePreset(
        13,
        "Native preset 13",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.RandomGradientLayer(50, MUSIC_PALETTE, 1, 12),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        14,
        "Native preset 14",
        797,
        NATIVE_BODIES.DiyBody((NATIVE_BODIES.SingleParameterLayer(8, 50, MUSIC_PALETTE),), _BLUE_BACKGROUND, 15),
    ),
    NativePreset(
        15,
        "Color Painting",
        798,
        NATIVE_BODIES.PaintBody((NATIVE_BODIES.PaintLayer((), 1, 50, 100, 1, 0),), (0, 0, 0), 100, 1),
    ),
)

PAINT = PaintSpec(
    addressing="lights",
    background=(255, 255, 255),
    default_style="flash",
    styles=(
        PaintStyle(1, "flash", "Flash"),
        PaintStyle(2, "breathe", "Breathe"),
        PaintStyle(3, "clockwise", "Clockwise"),
        PaintStyle(4, "counter_clockwise", "Counterclockwise"),
        PaintStyle(5, "contract", "Contract"),
        PaintStyle(6, "expand", "Expand"),
        PaintStyle(7, "cross", "Cross"),
    ),
    # Centre, then five rings from the inside out, each in editor order.
    wire_indices=(
        132,
        *range(125, 119, -1),
        *range(131, 125, -1),
        *range(106, 95, -1),
        *range(119, 106, -1),
        *range(76, 59, -1),
        *range(95, 76, -1),
        *range(34, 11, -1),
        *range(59, 34, -1),
        *range(5, -1, -1),
        *range(11, 5, -1),
    ),
)

_FAMILIES = {
    797: NativeFamily(
        EffectKind.NATIVE_DIY,
        Transfer.BYTE_INDEX,
        NATIVE_BODY_SUBTYPE,
        spatial_variants=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 14),
        marked=True,
    ),
    798: NativeFamily(EffectKind.NATIVE_PAINT, Transfer.WORD_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
}

NATIVE = NativeEffects(_FAMILIES, _PRESETS)
