"""H60B2 three-head floor lamp."""

from .. import scenes
from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    NO_COLOUR,
    PART_COMMANDS,
    Capability,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    NativeFamily,
    Part,
    PartDialect,
    ProtocolId,
    Queries,
    Read,
    Scenes,
    SectionColour,
    SizedEffect,
    SizedPaletteVariant,
    StandardCommands,
    StandardStatus,
    Transfer,
    Writers,
)

_PALETTE = MusicPreset(MUSIC_PALETTE, {})
_HEAD = frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.SEGMENT_BRIGHTNESS})
_STYLE = MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.MusicStyle.dynamic})
_STYLE_PARAMETERS = {"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.dynamic)}

MODEL = Model(
    sku="H60B2",
    identity=IdentityPolicy(
        protocol_ids=frozenset({ProtocolId(1, 1)}),
        reads=(ConnectRead(Read.FIRMWARE), ConnectRead(Read.HARDWARE, reply_interval=6)),
    ),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
            Capability.MUSIC,
            Capability.SCENE,
        }
    ),
    geometry=Geometry(sections=3),
    parts=(Part("bottom", (1,), 0, _HEAD), Part("middle", (2,), 1, _HEAD), Part("top", (3,), 2, _HEAD)),
    commands=StandardCommands(
        kelvin=KelvinRange(2700, 6500), writers=Writers(part_enable=PART_COMMANDS.indexed_enable)
    ),
    status=StandardStatus(
        connect=(
            ConnectRead(Read.POWER),
            ConnectRead(Read.BRIGHTNESS),
            ConnectRead(Read.COLOUR_MODE),
            ConnectRead(Read.PARTS, optional=True),
            ConnectRead(Read.SEGMENTS),
        ),
        segment_group_size=3,
        section_colour=SectionColour.TINT,
        retained_palette=True,
        part_dialect=PartDialect.INDEXED,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h60b2", operations=scenes.operations_with_all_layered_formats),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    music=Music(
        body_format="counted_palette",
        modes=(
            MusicMode("stippling", CountedPaletteMusic.HeadsMode.stippling, _PALETTE),
            MusicMode("rhythm", CountedPaletteMusic.HeadsMode.rhythm, _STYLE, parameters=_STYLE_PARAMETERS),
            MusicMode(
                "hopping",
                CountedPaletteMusic.HeadsMode.hopping,
                MusicPreset(MUSIC_PALETTE, {"base_colour": NO_COLOUR, "relative_brightness": 25}),
                parameters={
                    "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                    "relative_brightness": MusicParameterSpec("number", 25, minimum=1, maximum=100),
                },
            ),
            MusicMode("colourful", CountedPaletteMusic.HeadsMode.colourful, _PALETTE, palette_range=(2, 8)),
            MusicMode("luminous", CountedPaletteMusic.HeadsMode.luminous, _PALETTE, palette_range=(4, 8)),
            MusicMode("rolling", CountedPaletteMusic.HeadsMode.rolling, _PALETTE),
            MusicMode(
                "bloom", CountedPaletteMusic.HeadsMode.bloom, _STYLE, parameters=_STYLE_PARAMETERS, palette_range=(2, 8)
            ),
        ),
    ),
    effects={EffectKind.SIZED_PALETTE: EDITOR_ROUTE},
    native_families={
        0: NativeFamily(
            EffectKind.SIZED_PALETTE,
            Transfer.BYTE_INDEX,
            NATIVE_BODY_SUBTYPE,
            (
                SizedPaletteVariant(SizedEffect.gradient, "Gradient", 2),
                SizedPaletteVariant(SizedEffect.breathe, "Breathe", 1),
                SizedPaletteVariant(SizedEffect.jumping, "Jumping", 2),
                SizedPaletteVariant(SizedEffect.twinkle, "Twinkle", 1),
                SizedPaletteVariant(SizedEffect.marquee, "Marquee", 2),
                SizedPaletteVariant(SizedEffect.gleam, "Gleam", 2),
                SizedPaletteVariant(SizedEffect.bloom, "Bloom", 2),
                SizedPaletteVariant(SizedEffect.rainbow, "Rainbow", 2),
                SizedPaletteVariant(SizedEffect.graffiti, "Graffiti", 2),
                SizedPaletteVariant(SizedEffect.dripping, "Dripping", 1),
            ),
        )
    },
)
