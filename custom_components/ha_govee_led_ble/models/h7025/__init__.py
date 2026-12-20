"""H7025 outdoor bulb strings."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    NO_COLOUR,
    PALETTE_BLINKING,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    SEGMENT_READS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    BulbMusic,
    Capability,
    ConfiguredStrings,
    ConnectRead,
    Control,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PaletteFamily,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Read,
    Recipe,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    replace,
)


def _bulb(code: int, key: str, label: str, *variants: int, second_min: int = 1) -> PaletteFamily:
    return PaletteFamily(
        code,
        key,
        label,
        tuple(
            PaletteSubstyle(value, str(index), str(index), 1 if index == 1 else second_min)
            for index, value in enumerate(variants, 1)
        ),
        supports_multi=False,
        layout="bulb",
    )


def _mode(slug: str, limits: tuple[int, int] = (1, 8), **settings: int | tuple[int, int, int]) -> MusicMode:
    return MusicMode(
        slug,
        BulbMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE[: limits[1]], settings),
        counted_palette=True,
        palette_range=limits,
        colour_modes=(),
        default_colour_mode=None,
    )


_ROLLING = MusicParameterSpec.choice(
    BulbMusic.Direction.spread, BulbMusic.Direction.left, BulbMusic.Direction.right, BulbMusic.Direction.spread
)
_SEPARATION = MusicParameterSpec.choice(BulbMusic.Direction.spread)

MODEL = Model(
    sku="H7025",
    protocol_ids=frozenset({ProtocolId(1, 1)}),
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
    geometry=Geometry(SectionLayout(1, 30, max_lights=30), lights=15, configured_strings=ConfiguredStrings(15, 2)),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        segment_group_size=4,
        connect=(
            ConnectRead(Read.FIRMWARE),
            ConnectRead(Read.HARDWARE, optional=True),
            ConnectRead(Read.CONFIGURED_STRINGS),
            *status.connection_reads,
            *SEGMENT_READS,
        ),
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h7025", scene_formats=frozenset({0, 1})),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.PALETTE_COMBINED: EDITOR_ROUTE},
    palette=replace(
        STANDARD_PALETTE,
        families=(
            PALETTE_FADE,
            PALETTE_JUMPING,
            PALETTE_BLINKING,
            PALETTE_MARQUEE,
            PALETTE_FLOW,
            PALETTE_STREAM,
            _bulb(12, "retrace", "Retrace", 5),
            _bulb(13, "spray", "Spray", 1, 2),
            _bulb(14, "streamer", "Streamer", 0, 1, second_min=2),
            _bulb(15, "glimmer", "Glimmer", 1),
            replace(_bulb(16, "star_flash", "Star Flash", 3), secondary_bounds=(1, 1), secondary_default=(0, 0, 255)),
            _bulb(17, "pile_up", "Pile Up", 0, 1, second_min=2),
        ),
    ),
    music=Music(
        modes=(
            *(mode for mode in STANDARD_MUSIC_MODES if mode.slug == "rhythm"),
            _mode("sway"),
            replace(
                _mode("flow", direction=BulbMusic.FlowDirection.forward, groups=2, lights_per_group=5),
                parameters={
                    "direction": MusicParameterSpec.choice(BulbMusic.FlowDirection.forward),
                    "groups": MusicParameterSpec("number", 2, 1, 3),
                },
            ),
            replace(
                _mode("star", base_colour=(0, 0, 255), distance=3),
                parameters={"base_colour": MusicParameterSpec("colour", (0, 0, 255))},
            ),
            _mode("twinkle"),
            replace(
                _mode("hopping", background=NO_COLOUR, brightness=3),
                parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
            ),
            replace(_mode("rolling", direction=BulbMusic.Direction.spread), parameters={"direction": _ROLLING}),
            replace(
                _mode("day_and_night", pieces=3, speed=10), parameters={"pieces": MusicParameterSpec("number", 3, 1, 3)}
            ),
            _mode("piano_keys", (1, 5), fade=0, pieces=5, speed=10, minimum_off=4, maximum_off=4),
            replace(
                _mode("separation", (2, 8), direction=BulbMusic.Direction.spread), parameters={"direction": _SEPARATION}
            ),
        ),
        recipe=Recipe.BULB,
    ),
)
