"""H1771 main and back lights."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    NATIVE_BODIES,
    NATIVE_BODY_SUBTYPE,
    PART_COMMANDS,
    STANDARD_CONFIRM,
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
    NativePreset,
    Part,
    PartDialect,
    ProtocolId,
    Queries,
    Read,
    SceneOperation,
    Scenes,
    StandardCommands,
    StandardStatus,
    Transfer,
    Writers,
)

_SOURCE = frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.SEGMENT_BRIGHTNESS})
_PALETTE = MusicPreset(MUSIC_PALETTE, {})
_STYLE = {
    "style": MusicParameterSpec.choice(
        CountedPaletteMusic.BacklightStyle.soft,
        CountedPaletteMusic.BacklightStyle.dynamic,
        CountedPaletteMusic.BacklightStyle.soft,
    )
}
_COLOURS = ((255, 0, 0), (0, 255, 0))
_FIRST = (
    ("Temperature", NATIVE_BODIES.Section(1, parameter=100, kelvin=1700)),
    ("Fade", NATIVE_BODIES.Section(4, palette=_COLOURS)),
    ("Breathe", NATIVE_BODIES.Section(2, palette=_COLOURS)),
    ("Blink", NATIVE_BODIES.Section(3, palette=_COLOURS)),
)
_SECOND = (
    ("Temperature", NATIVE_BODIES.Section(15, parameter=100, kelvin=1700)),
    ("Fade 1", NATIVE_BODIES.Section(1, palette=_COLOURS, parameter=1)),
    ("Fade 2", NATIVE_BODIES.Section(1, palette=_COLOURS, parameter=2)),
    ("Jump 1", NATIVE_BODIES.Section(2, palette=_COLOURS, parameter=1)),
    ("Jump 2", NATIVE_BODIES.Section(2, palette=_COLOURS, parameter=2)),
    ("Breathe 1", NATIVE_BODIES.Section(11, palette=_COLOURS, parameter=255)),
    ("Breathe 2", NATIVE_BODIES.Section(11, palette=_COLOURS, parameter=3, flag=1)),
    ("Chase", NATIVE_BODIES.Section(3, palette=_COLOURS, parameter=1)),
    ("Flow", NATIVE_BODIES.Section(5, palette=_COLOURS, parameter=1)),
    ("Stream", NATIVE_BODIES.Section(4, palette=_COLOURS, parameter=2)),
    ("Swing", NATIVE_BODIES.Section(6, palette=_COLOURS)),
    ("Streamer", NATIVE_BODIES.Section(7, palette=_COLOURS, parameter=1, flag=1)),
    ("Background", NATIVE_BODIES.Section(8, palette=_COLOURS, background=(0, 0, 0))),
    ("Stack 1", NATIVE_BODIES.Section(10, palette=_COLOURS, parameter=2)),
    ("Stack 2", NATIVE_BODIES.Section(10, palette=_COLOURS, parameter=2, flag=1)),
    ("Refresh", NATIVE_BODIES.Section(14, palette=_COLOURS)),
)

MODEL = Model(
    sku="H1771",
    effects={EffectKind.DUAL_SECTION: EDITOR_ROUTE},
    native_families={957: NativeFamily(EffectKind.DUAL_SECTION, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True)},
    native_presets=(
        *(
            NativePreset(n, f"Section 1 {name}", 957, NATIVE_BODIES.DualBody(layer, None))
            for n, (name, layer) in enumerate(_FIRST)
        ),
        *(
            NativePreset(n, f"Section 2 {name}", 957, NATIVE_BODIES.DualBody(None, layer, basic=True))
            for n, (name, layer) in enumerate(_SECOND, 100)
        ),
    ),
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2)})),
    capabilities=_SOURCE
    | {
        Capability.POWER,
        Capability.BRIGHTNESS,
        Capability.SEGMENT_RGB,
        Capability.SEGMENT_COLOUR_TEMP,
        Capability.SCENE,
        Capability.MUSIC,
    },
    geometry=Geometry(sections=4),
    parts=(Part("source_0", (1, 2, 3), 0, _SOURCE), Part("source_1", (4,), 1, _SOURCE)),
    commands=StandardCommands(
        kelvin=KelvinRange(1000, 10000, palette_aliases=True), writers=Writers(part_enable=PART_COMMANDS.indexed_enable)
    ),
    status=StandardStatus(
        reported_kelvin=KelvinRange(1000, 10000, palette_aliases=True),
        connect=(*status.connection_reads, ConnectRead(Read.BULK_STATUS)),
        segment_group_size=4,
        part_dialect=PartDialect.INDEXED_PALETTE,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
        bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS, Read.GRADUAL, Read.SEGMENTS}),
    ),
    confirm={**STANDARD_CONFIRM, Capability.RGB: Read.SEGMENTS, Capability.COLOUR_TEMP: Read.SEGMENTS},
    controls=frozenset({Control.GRADUAL, Control.POWER_ON_BEHAVIOUR}),
    scenes=Scenes(
        "h1771",
        operations=frozenset(
            {
                SceneOperation.PLAIN,
                SceneOperation.LAYERED_ORIGINAL,
                SceneOperation.LAYERED_VERSIONED,
                SceneOperation.NATIVE,
            }
        ),
    ),
    music=Music(
        body_format="counted_palette",
        modes=(
            MusicMode(
                "rhythm",
                CountedPaletteMusic.BacklightMode.rhythm,
                MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.BacklightStyle.soft}),
                parameters=_STYLE,
            ),
            MusicMode("expansion", CountedPaletteMusic.BacklightMode.expansion, _PALETTE),
            MusicMode("piano", CountedPaletteMusic.BacklightMode.piano, _PALETTE, palette_range=(2, 8)),
            MusicMode("pulse", CountedPaletteMusic.BacklightMode.pulse, _PALETTE),
            MusicMode("flowing", CountedPaletteMusic.BacklightMode.flowing, _PALETTE, palette_range=(2, 8)),
            MusicMode("rolling", CountedPaletteMusic.BacklightMode.rolling, _PALETTE),
        ),
    ),
)
