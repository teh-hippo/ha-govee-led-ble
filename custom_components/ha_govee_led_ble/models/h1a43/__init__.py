"""H1A43 LED Strip Light 2."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FIXED_WORKSHOP_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    STANDARD_PALETTE,
    VERSION_READS,
    Capability,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicCode,
    MusicMode,
    MusicModeOverride,
    MusicPreset,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    RgbicMusicOptions,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
)

MODEL = Model(
    sku="H1A43",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)}),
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
    geometry=Geometry(SectionLayout(per_section=1, max_sections=15), lights=20, fit_layered=True),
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
                "spring",
                CountedPaletteMusic.PanelMode.spring,
                MusicPreset(MUSIC_PALETTE, {}),
                counted_palette=True,
                palette_range=(2, 8),
            ),
            MusicMode(
                "meteor",
                CountedPaletteMusic.PanelMode.meteor,
                MusicPreset(MUSIC_PALETTE, {}),
                counted_palette=True,
                palette_range=(4, 8),
            ),
        ),
        recipe=Recipe.RGBIC,
        mode_overrides={"piano_keys": MusicModeOverride(code=MusicCode.piano_keys_alternate)},
        rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True, zero_fountain_pieces=True),
    ),
    scenes=Scenes("h1a43", scene_formats=frozenset({0, 1})),
    effects={
        EffectKind.PAINTED: EDITOR_ROUTE,
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
        EffectKind.LAYERED: FIXED_WORKSHOP_ROUTE,
    },
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.NORMAL,
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL}),
)
