"""H60B0 top, side and independent white light."""

from .. import status
from ..vocab import (
    EDITOR_ROUTE,
    MUSIC_PALETTE,
    STANDARD_CONFIRM,
    STANDARD_POLLED,
    WHOLE_COLOUR,
    Capability,
    Case,
    Clock,
    Control,
    CountedPaletteMusic,
    EffectKind,
    EffectRoute,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Outcome,
    Part,
    PartDialect,
    PolledRead,
    ProtocolId,
    Read,
    Rule,
    SceneOperation,
    Scenes,
    StandardCommands,
    StandardStatus,
    Start,
    Transfer,
    When,
    Writers,
)

_WHITE = frozenset({Capability.COLOUR_TEMP, Capability.SEGMENT_BRIGHTNESS})
_COLOUR = _WHITE | {Capability.RGB}
_IDS = frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)})
_BASIC = frozenset({Capability.POWER, Capability.BRIGHTNESS})
_SOURCES = _BASIC | {
    Capability.SCENE,
    Capability.MUSIC,
    Capability.RGB,
    Capability.COLOUR_TEMP,
    Capability.SEGMENT_RGB,
    Capability.SEGMENT_COLOUR_TEMP,
    Capability.SEGMENT_BRIGHTNESS,
}
_PALETTE = MusicPreset(MUSIC_PALETTE, {})
_CALM = MusicPreset(MUSIC_PALETTE, {"style": CountedPaletteMusic.MusicStyle.soft})
_STYLE = {"style": MusicParameterSpec.choice(CountedPaletteMusic.MusicStyle.soft)}
_MUSIC = Music(
    body_format="counted_palette",
    modes=(
        MusicMode("stippling", CountedPaletteMusic.SideMode.stippling, _PALETTE),
        MusicMode("bloom", CountedPaletteMusic.SideMode.bloom, _CALM, parameters=_STYLE, palette_range=(2, 8)),
        MusicMode("shiny", CountedPaletteMusic.SideMode.shiny, _CALM, parameters=_STYLE),
        MusicMode("rhythm", CountedPaletteMusic.SideMode.rhythm, MusicPreset(MUSIC_PALETTE, {"gradient": 1})),
        MusicMode("flowing_light", CountedPaletteMusic.SideMode.flowing_light, _PALETTE, palette_range=(2, 8)),
        MusicMode("luminous", CountedPaletteMusic.SideMode.luminous, _PALETTE, palette_range=(4, 8)),
        MusicMode(
            "hopping",
            CountedPaletteMusic.SideMode.hopping,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "base_colour": (0, 0, 0),
                    "relative_brightness": 25,
                    "speed": 98,
                    "length_min": 1,
                    "length_max": 3,
                    "count_min": 2,
                    "count_max": 4,
                },
            ),
        ),
        MusicMode(
            "combined",
            CountedPaletteMusic.SideMode.combined,
            MusicPreset(
                MUSIC_PALETTE,
                {"side": CountedPaletteMusic.SideMode.bloom, "top": CountedPaletteMusic.SideMode.stippling},
            ),
            paired=True,
        ),
    ),
)
_PARTS = (
    Part("top", (9,), 1, _COLOUR),
    Part("side", (1, 2, 3, 4, 5, 6, 7, 8), 2, _COLOUR),
    Part("bottom", (), 3, _WHITE),
)
_BULK_CONNECT: status.BulkReads = (Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS, "source_parts", "source_mode")
_STATUS = StandardStatus(
    connect=(),
    bulk_connect=_BULK_CONNECT,
    polled=(*STANDARD_POLLED, PolledRead(Read.PARTS, Clock.STATE)),
    segment_group_size=4,
    part_dialect=PartDialect.SOURCE,
    source_kelvin_bounds=(2700, 6500),
    reported_kelvin=KelvinRange(2700, 6500),
)

MODEL = Model(
    sku="H60B0",
    identity=IdentityPolicy(
        protocol_ids=_IDS,
        reads=(),
    ),
    capabilities=_SOURCES,
    geometry=Geometry(sections=9),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500), writers=Writers(static_colour=WHOLE_COLOUR)),
    status=_STATUS,
    confirm={**STANDARD_CONFIRM, Capability.RGB: Read.SEGMENTS, Capability.COLOUR_TEMP: Read.SEGMENTS},
    rules=(
        Rule(
            "Protocol 1/3 replaces whole and dual-source DIY with three length-prefixed sections",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 3)})),),
                    Outcome(effects={EffectKind.SECTION_FADE: EDITOR_ROUTE}),
                ),
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2)})),),
                    Outcome(
                        effects={
                            EffectKind.SOURCE_FADE: EDITOR_ROUTE,
                            EffectKind.RIPPLE_COMPOSE: EffectRoute(Transfer.BYTE_INDEX, Start.SCENE, fixed_code=510),
                        }
                    ),
                ),
            ),
            otherwise=Outcome(effects={}),
        ),
        Rule(
            "The source controller registers only the three type-one protocol pairs",
            cases=(
                Case(
                    (When(protocol_ids=_IDS),),
                    Outcome(
                        capabilities=_SOURCES,
                        controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
                        parts=_PARTS,
                        status=_STATUS,
                        music=_MUSIC,
                        scenes=Scenes("h60b0", operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE})),
                    ),
                ),
            ),
            otherwise=Outcome(
                capabilities=_BASIC,
                controls=frozenset(),
                parts=(),
                music=None,
                scenes=None,
                status=StandardStatus(
                    connect=(), bulk_connect=_BULK_CONNECT, polled=STANDARD_POLLED[:2], segment_group_size=4
                ),
            ),
        ),
    ),
)
