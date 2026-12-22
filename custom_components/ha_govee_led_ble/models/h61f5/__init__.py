"""H61F5 Strip Light 2 Pro."""

from .. import effects, status
from ..vocab import (
    FIXED_WORKSHOP_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    STANDARD_PALETTE,
    VERSION_READS,
    Capability,
    Case,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    Outcome,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    RgbicMusicOptions,
    Rule,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    When,
)

MODEL = Model(
    sku="H61F5",
    protocol_ids=frozenset({ProtocolId(2, 2), ProtocolId(3, 1), ProtocolId(4, 1)}),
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
    geometry=Geometry(SectionLayout(per_section=5, max_sections=56, max_lights=100), lights=50, fit_layered=True),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    music=Music(
        modes=(
            MusicMode(
                "splash", CountedPaletteMusic.StripMode.splash, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "orbit", CountedPaletteMusic.StripMode.orbit, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "ripple", CountedPaletteMusic.StripMode.ripple, MusicPreset(MUSIC_PALETTE, {}), counted_palette=True
            ),
            MusicMode(
                "spring",
                CountedPaletteMusic.StripMode.spring,
                MusicPreset(MUSIC_PALETTE, {}),
                counted_palette=True,
                palette_range=(2, 8),
            ),
            MusicMode(
                "meteor",
                CountedPaletteMusic.StripMode.meteor,
                MusicPreset(MUSIC_PALETTE, {}),
                counted_palette=True,
                palette_range=(4, 8),
            ),
        ),
        recipe=Recipe.RGBIC,
        rgbic=RgbicMusicOptions(scaled_piano=True, scaled_day_and_night=True),
        companion_sensitivity_only=True,
    ),
    scenes=Scenes("h61f5", scene_formats=frozenset({0, 1})),
    effects={**effects.editor_routes, EffectKind.LAYERED: FIXED_WORKSHOP_ROUTE},
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_recipe=Recipe.NORMAL,
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL}),
    rules=(
        Rule(
            "colour temperature range by protocol ID",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(4, 1)})),),
                    Outcome(commands_kelvin=KelvinRange(1000, 10000)),
                ),
            ),
            otherwise=Outcome(commands_kelvin=KelvinRange(2700, 6500)),
        ),
    ),
)
