"""H705A permanent outdoor lights."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FIXED_WORKSHOP_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    PHYSICAL_IC_PAINT,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    VERSION_READS,
    Capability,
    Case,
    ConfiguredStrings,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    KelvinRange,
    LayeredPreset,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Outcome,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    When,
    bulb_spin_layers,
    replace,
)

_REFRESH = ProtocolId(1, 1)
_MANUAL = ProtocolId(1, 2)
_DIRECTION = MusicParameterSpec.choice(CountedPaletteMusic.Rotation.clockwise)

MODEL = Model(
    sku="H705A",
    protocol_ids=frozenset({_REFRESH, _MANUAL}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    geometry=Geometry(
        SectionLayout(4, 27, round_up=False, max_lights=108),
        lights=36,
    ),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000), kelvin_direct_rgb=(0, 0, 0)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, ConnectRead(Read.PHYSICAL_IC_COUNT), *status.connection_reads, *SEGMENT_READS),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    controls=frozenset({Control.GRADUAL}),
    rules=(
        Rule(
            "The installation report listener checks the protocol code separately from the settings screen",
            cases=(Case((When(protocol_ids=frozenset({_REFRESH})),), Outcome(status_reports_light_count=True)),),
            otherwise=Outcome(status_reports_light_count=False),
        ),
        Rule(
            "Installation refresh requires protocol 1/1",
            cases=(Case((When(protocol_ids=frozenset({_REFRESH})),), Outcome(refresh_installation=True)),),
            otherwise=Outcome(refresh_installation=False),
        ),
        Rule(
            "The manual string selector requires the registered non-refresh protocol",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({_MANUAL})),),
                    Outcome(geometry_configured_strings=ConfiguredStrings(12, 9), controls_configured_strings=True),
                ),
            ),
            otherwise=Outcome(geometry_configured_strings=None, controls_configured_strings=False),
        ),
    ),
    scenes=Scenes("h705a", scene_formats=frozenset({0, 1})),
    effects={
        EffectKind.PAINTED: EDITOR_ROUTE,
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
        EffectKind.LAYERED: FIXED_WORKSHOP_ROUTE,
    },
    paint=PHYSICAL_IC_PAINT,
    palette=replace(
        STANDARD_PALETTE,
        families=(PALETTE_FADE, PALETTE_JUMPING, PALETTE_BLINKING, PALETTE_MARQUEE, PALETTE_STREAM, PALETTE_FLOW),
        basic_speed_min=0,
    ),
    layered_presets=(
        LayeredPreset(17, "Spin 1", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
        LayeredPreset(18, "Spin 2", "advanced", bulb_spin_layers((1, 3, 1, 3, 1)), scene_code=508),
    ),
    music=Music(
        body_format="counted_palette",
        modes=(
            *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "energetic"),
            MusicMode(
                "shiny",
                CountedPaletteMusic.OutdoorMode.shiny,
                MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 10, "maximum_brightness": 100, "speed": 8}),
            ),
            MusicMode(
                "jumping",
                CountedPaletteMusic.OutdoorMode.jumping,
                MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
                palette_range=(2, 8),
                parameters={"direction": _DIRECTION},
            ),
            MusicMode(
                "hopping",
                CountedPaletteMusic.OutdoorMode.hopping,
                MusicPreset(MUSIC_PALETTE, {"background": (0, 0, 0), "relative_brightness": 15}),
                parameters={
                    "background": MusicParameterSpec("colour", (0, 0, 0)),
                    "relative_brightness": MusicParameterSpec("number", 15, minimum=0, maximum=50),
                },
            ),
            MusicMode(
                "firefly", CountedPaletteMusic.OutdoorMode.firefly, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)
            ),
            MusicMode(
                "rolling",
                CountedPaletteMusic.OutdoorMode.rolling,
                MusicPreset(MUSIC_PALETTE, {"direction": CountedPaletteMusic.Rotation.clockwise}),
                parameters={"direction": _DIRECTION},
            ),
        ),
    ),
    experimental=True,
    confirmation_issue=596,
)
