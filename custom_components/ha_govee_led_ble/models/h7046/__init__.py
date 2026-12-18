"""H7046 Outdoor Chromatic String Lights."""

from .. import capabilities
from ..vocab import (
    BLUE,
    CHROMATIC_SCENE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GREEN,
    MUSIC_PALETTE,
    NO_COLOUR,
    RED,
    BulbMusic,
    Case,
    ChromaticMusic,
    Control,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Outcome,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Read,
    Rule,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    When,
    replace,
)

_PRIMARY = (RED, GREEN, BLUE)
_VERTICAL = MusicParameterSpec.choice(ChromaticMusic.Direction.down)


def _vertical(slug: str) -> MusicMode:
    return MusicMode(
        slug,
        ChromaticMusic.ModeCode[slug],
        MusicPreset(_PRIMARY, {"direction": ChromaticMusic.Direction.down}),
        palette_range=(2, 8),
        parameters={"direction": _VERTICAL},
    )


def _switched(slug: str, setting: str) -> MusicMode:
    return MusicMode(
        slug,
        ChromaticMusic.ModeCode[slug],
        MusicPreset(MUSIC_PALETTE, {setting: 0}),
        parameters={setting: MusicParameterSpec("switch", False)},
    )


MODEL = Model(
    sku="H7046",
    experimental=True,
    confirmation_issue=851,
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)}),
    require_listed_protocol_id=True,
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(SectionLayout(55, 20, round_up=False), lights=1100),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500)),
    status=StandardStatus(
        connect=(),
        bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.PHYSICAL_IC_COUNT, Read.SEGMENTS),
        segment_group_size=1,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    scenes=Scenes("h7046", native_upload=CHROMATIC_SCENE),
    music=Music(
        body_format="counted_palette",
        modes=(
            MusicMode("cover", ChromaticMusic.ModeCode.cover, MusicPreset(_PRIMARY, {}), palette_range=(2, 8)),
            _vertical("flowing_light"),
            _switched("color_painting", "scatter"),
            MusicMode("fire", ChromaticMusic.ModeCode.fire, MusicPreset(MUSIC_PALETTE, {})),
            _switched("light_waves", "sync"),
            _vertical("smudge"),
            _switched("rhythm", "soft"),
            MusicMode("sway", ChromaticMusic.ModeCode.sway, MusicPreset(MUSIC_PALETTE, {})),
            MusicMode(
                "hopping",
                ChromaticMusic.ModeCode.hopping,
                MusicPreset(MUSIC_PALETTE, {"background": NO_COLOUR}),
                palette_range=(4, 8),
                parameters={"background": MusicParameterSpec("colour", NO_COLOUR)},
            ),
            MusicMode(
                "flow",
                ChromaticMusic.ModeCode.flow,
                MusicPreset(MUSIC_PALETTE, {"direction": BulbMusic.FlowDirection.forward, "groups": 2}),
                parameters={
                    "direction": MusicParameterSpec.choice(BulbMusic.FlowDirection.forward),
                    "groups": MusicParameterSpec("number", 2, minimum=1, maximum=3),
                },
            ),
            MusicMode(
                "separation",
                ChromaticMusic.ModeCode.separation,
                MusicPreset(MUSIC_PALETTE, {"direction": BulbMusic.Direction.spread}),
                palette_range=(2, 8),
                parameters={"direction": MusicParameterSpec.choice(BulbMusic.Direction.spread)},
            ),
            MusicMode(
                "luminous", ChromaticMusic.ModeCode.luminous, MusicPreset(MUSIC_PALETTE, {}), palette_range=(4, 8)
            ),
        ),
    ),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.GROUPED: EDITOR_ROUTE},
    rules=(
        Rule(
            "bulb drawing",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 2), ProtocolId(1, 3)})),),
                    Outcome(effects_drawing=replace(EDITOR_ROUTE, encoding="bulb")),
                ),
            ),
            otherwise=Outcome(effects_drawing=None),
        ),
    ),
    palette=PaletteSpec(
        families=(
            PaletteFamily(
                10,
                "dyeing",
                "Dyeing",
                (
                    PaletteSubstyle(3, "up", "Up"),
                    PaletteSubstyle(4, "down", "Down"),
                    PaletteSubstyle(9, "cycle", "Cycle"),
                ),
                layout="bulb",
                palette_min=2,
                supports_multi=False,
            ),
        ),
    ),
)
