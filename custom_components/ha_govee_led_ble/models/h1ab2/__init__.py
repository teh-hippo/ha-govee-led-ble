"""H1AB2 strip light."""

from .. import status
from ..vocab import (
    BLUE,
    CYAN,
    EDITOR_ROUTE,
    FIXED_DIY_DESTINATION,
    FIXED_WORKSHOP_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GREEN,
    MUSIC_PALETTE,
    NATIVE_BODIES,
    NATIVE_BODY_SUBTYPE,
    ORANGE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    RED,
    SEGMENT_READS,
    VERSION_READS,
    VIOLET,
    YELLOW,
    Capability,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    EffectKind,
    EffectRoute,
    Geometry,
    KelvinRange,
    LayeredAreaSpec,
    LayeredMovementSpec,
    LayeredPreset,
    Model,
    Music,
    MusicCode,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
    NativeFamily,
    NativePreset,
    PaintSpec,
    PaletteSpec,
    ProtocolId,
    QuantitySelection,
    Queries,
    RandomSelection,
    Read,
    Recipe,
    RgbicMusicOptions,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    brightness_block,
    preset_layer,
    replace,
)

_STILL = LayeredMovementSpec(0, 0, False, False, 128)
_SHOWER = preset_layer(
    area=(0, 2),
    palette=(ORANGE, CYAN),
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

MODEL = Model(
    sku="H1AB2",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_COLOUR_TEMP,
            Capability.SEGMENT_BRIGHTNESS,
        }
    ),
    geometry=Geometry(SectionLayout(per_section=1, max_sections=10), lights=50),
    commands=StandardCommands(kelvin=KelvinRange(1000, 10000)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(
        modes=(
            MusicMode(
                "splash", CountedPaletteMusic.PanelMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "orbit", CountedPaletteMusic.PanelMode.orbit, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "ripple", CountedPaletteMusic.PanelMode.ripple, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "spring", CountedPaletteMusic.PanelMode.spring, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "meteor", CountedPaletteMusic.PanelMode.meteor, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
        ),
        recipe=Recipe.RGBIC,
        mode_overrides={"piano_keys": MusicModeOverride(code=MusicCode.piano_keys_alternate)},
        rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True, zero_fountain_pieces=True),
    ),
    scenes=Scenes("h1ab2", scene_formats=frozenset({0, 1})),
    effects={
        EffectKind.ACCUMULATION: EffectRoute(Transfer.BYTE_INDEX, Start.DIY, fixed_code=FIXED_DIY_DESTINATION),
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
        EffectKind.PAINTED: EDITOR_ROUTE,
        EffectKind.LAYERED: FIXED_WORKSHOP_ROUTE,
    },
    paint=PaintSpec(addressing="lights"),
    palette=PaletteSpec(
        families=(
            PALETTE_FADE,
            PALETTE_JUMPING,
            replace(PALETTE_BLINKING, substyles=PALETTE_JUMPING.substyles),
            PALETTE_MARQUEE,
            PALETTE_STREAM,
            PALETTE_FLOW,
        )
    ),
    layered_presets=(
        LayeredPreset(
            15,
            "Shine",
            "advanced",
            (
                preset_layer(
                    palette=(RED, ORANGE, YELLOW, GREEN, CYAN, BLUE),
                    selection=RandomSelection(10, 5),
                    brightness_blocks=brightness_block(1, 200, 1, 3, 255, 0),
                    colour_speed=0,
                    colour_retention=1,
                    distribution=(False, 1),
                    brightness_gradient=True,
                    selected_movement=_STILL,
                    overall_movement=LayeredMovementSpec(0, 0, False, False, 239),
                ),
                preset_layer(
                    palette=(BLUE,),
                    selection=QuantitySelection(1),
                    brightness_blocks=brightness_block(20, 0, 20, 0, 51, 51),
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
            "Meteor Shower",
            "advanced",
            (
                _SHOWER,
                replace(_SHOWER, area=LayeredAreaSpec(2, 2), palette=(RED, GREEN)),
                replace(_SHOWER, area=LayeredAreaSpec(4, 2), palette=(YELLOW, VIOLET)),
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
    ),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL}),
    native_families={948: NativeFamily(EffectKind.ACCUMULATION, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE)},
    native_presets=(
        NativePreset(0, "Accumulation", 948, NATIVE_BODIES.AccumulationBody(50, 1, False, MUSIC_PALETTE)),
        NativePreset(1, "Accumulation Return", 948, NATIVE_BODIES.AccumulationBody(50, 1, True, MUSIC_PALETTE)),
    ),
)
