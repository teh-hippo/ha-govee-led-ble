"""H7046 Outdoor Chromatic String Lights."""

from .. import capabilities
from ..vocab import (
    BLUE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GREEN,
    GROUPED_BODY_SUBTYPE,
    MUSIC_PALETTE,
    NATIVE_BODY_SUBTYPE,
    NO_COLOUR,
    RED,
    BulbMusic,
    Case,
    ChromaticFamily,
    ChromaticMusic,
    ChromaticPalette,
    Control,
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
    Outcome,
    PaletteSpec,
    PaletteSubstyle,
    ProtocolId,
    Queries,
    Read,
    Rule,
    SceneOperation,
    Scenes,
    SectionLayout,
    StandardCommands,
    StandardStatus,
    Transfer,
    When,
    replace,
)

_PRIMARY = (RED, GREEN, BLUE)
_VERTICAL = MusicParameterSpec.choice(ChromaticMusic.Direction.down)
_EFFECT = ChromaticPalette.Effect
_UP = PaletteSubstyle(3, "up", "Up")
_DOWN = PaletteSubstyle(4, "down", "Down")
_CYCLE = PaletteSubstyle(9, "cycle", "Cycle")
_SPREAD = PaletteSubstyle(7, "spread", "Spread")
_GATHER = PaletteSubstyle(8, "gather", "Gather")
_MEDIUM = PaletteSubstyle(2, "medium", "Medium")


def _palette(
    code: int,
    label: str,
    effect: int,
    style: int = 0,
    *,
    variants: tuple[PaletteSubstyle, ...] = (PaletteSubstyle(0, "default", "Default"),),
    bounds: tuple[int, int] = (2, 8),
    speed_min: int = 0,
    speed_default: int = 50,
    grouped: bool = False,
    background: bool = False,
    switch: str | None = None,
    enabled: bool = False,
    width: int | None = None,
) -> ChromaticFamily:
    return ChromaticFamily(
        code,
        label.lower().replace(" ", "_"),
        label,
        variants,
        layout="bulb",
        effect=effect,
        style=style,
        speed_min=speed_min,
        speed_default=speed_default,
        grouped=grouped,
        switch=switch,
        enabled=enabled,
        width=width or 2,
        adjustable_width=effect == _EFFECT.dyeing and width is None,
        palette_min=bounds[0],
        palette_max=bounds[1],
        secondary_bounds=(1, 1) if background else None,
        secondary_default=BLUE if background else None,
        supports_multi=False,
    )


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
    identity=IdentityPolicy(
        protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(1, 2), ProtocolId(1, 3)}),
        require_listed_protocol_id=True,
        reads=(),
    ),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(SectionLayout(55, 20, round_up=False), lights=1100),
    commands=StandardCommands(kelvin=KelvinRange(2700, 6500), bulb_colours=True),
    status=StandardStatus(
        connect=(),
        bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.PHYSICAL_IC_COUNT, Read.SEGMENTS),
        segment_group_size=1,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR}),
    scenes=Scenes("h7046", operations=frozenset(SceneOperation) - {SceneOperation.COMPOSE}),
    native_families={
        891: NativeFamily(EffectKind.DRAWING, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
        892: NativeFamily(EffectKind.GROUPED, Transfer.WORD_INDEX, GROUPED_BODY_SUBTYPE, marked=True),
        894: NativeFamily(EffectKind.PALETTE, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
        895: NativeFamily(EffectKind.PALETTE, Transfer.BYTE_INDEX, NATIVE_BODY_SUBTYPE, marked=True),
    },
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
    effects={
        EffectKind.PALETTE: EDITOR_ROUTE,
        # Each of the ten positions is the matching bulb on both strings.
        EffectKind.GROUPED: replace(EDITOR_ROUTE, transfer=Transfer.WORD_INDEX, positions=10),
    },
    rules=(
        Rule(
            "colour temperature range",
            cases=(
                Case(
                    (When(protocol_ids=frozenset({ProtocolId(1, 3)})),),
                    Outcome(commands_kelvin=KelvinRange(1000, 10000)),
                ),
            ),
            otherwise=Outcome(commands_kelvin=KelvinRange(2700, 6500)),
        ),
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
            _palette(10, "Dyeing", _EFFECT.dyeing, variants=(_UP, _DOWN, _CYCLE), speed_min=1),
            # Keep saved editor IDs separate from other bulb strings' overlapping wire codes.
            _palette(101, "Fade 1", _EFFECT.fade, 1, grouped=True),
            _palette(102, "Fade 2", _EFFECT.fade, 2),
            _palette(
                103,
                "Rainbow 1",
                _EFFECT.rainbow,
                1,
                variants=(
                    PaletteSubstyle(1, "clockwise", "Clockwise"),
                    PaletteSubstyle(2, "counterclockwise", "Counterclockwise"),
                ),
            ),
            _palette(104, "Rainbow 2", _EFFECT.rainbow, 2, bounds=(2, 3), grouped=True, speed_default=70),
            _palette(118, "Rainbow 3", _EFFECT.rainbow, 3, bounds=(2, 5), grouped=True, speed_default=70),
            _palette(105, "Flowing 1", _EFFECT.flowing, variants=(_DOWN, _UP), enabled=True, grouped=True),
            _palette(106, "Flowing 2", _EFFECT.flowing, variants=(_CYCLE,), grouped=True),
            _palette(112, "Twinkle 1", _EFFECT.twinkle, variants=(_DOWN,), bounds=(1, 8), enabled=True, grouped=True),
            _palette(113, "Twinkle 2", _EFFECT.twinkle, variants=(_UP,), bounds=(1, 8)),
            _palette(110, "Dyeing 1", _EFFECT.dyeing, variants=(_DOWN, _UP), speed_min=1, width=2, grouped=True),
            _palette(111, "Dyeing 2", _EFFECT.dyeing, variants=(_CYCLE,), speed_min=1, width=3),
            _palette(
                107,
                "Star Flash 1",
                _EFFECT.star_flash,
                1,
                variants=(_MEDIUM, PaletteSubstyle(1, "low", "Low"), PaletteSubstyle(3, "high", "High")),
                bounds=(1, 8),
                speed_min=1,
                background=True,
            ),
            _palette(
                108,
                "Star Flash 2",
                _EFFECT.star_flash,
                2,
                variants=(_MEDIUM,),
                bounds=(1, 8),
                speed_min=1,
                background=True,
            ),
            _palette(109, "Firefly", _EFFECT.firefly, speed_default=70),
            _palette(116, "Fire", _EFFECT.fire, variants=(_UP, _DOWN), bounds=(1, 8), grouped=True),
            _palette(114, "Glow 1", _EFFECT.glow, 1, bounds=(2, 4), grouped=True),
            _palette(115, "Glow 2", _EFFECT.glow, 2),
            _palette(117, "Floating Mist", _EFFECT.mist, bounds=(1, 8), background=True),
            _palette(119, "Stretch", _EFFECT.stretch, speed_min=1),
            _palette(120, "Cover", _EFFECT.cover, speed_min=1, grouped=True),
            _palette(
                121,
                "Colour Wall",
                _EFFECT.colour_wall,
                variants=(
                    PaletteSubstyle(5, "both", "Both directions"),
                    _UP,
                    _DOWN,
                    PaletteSubstyle(6, "random", "Random"),
                ),
                bounds=(1, 5),
                speed_min=1,
                speed_default=100,
                grouped=True,
            ),
            _palette(
                122, "Separation 1", _EFFECT.separation, variants=(_SPREAD,), bounds=(1, 8), speed_min=1, enabled=True
            ),
            _palette(123, "Separation 2", _EFFECT.separation, variants=(_GATHER,), bounds=(1, 8), speed_min=1),
            _palette(
                50,
                "Separation",
                _EFFECT.separation,
                variants=(_SPREAD, _GATHER, PaletteSubstyle(10, "left", "Left"), PaletteSubstyle(11, "right", "Right")),
                bounds=(1, 8),
                speed_min=1,
                switch="Brightness change",
                enabled=True,
            ),
            _palette(51, "Flowing", _EFFECT.flowing, variants=(_DOWN, _UP, _CYCLE), switch="Colourful", enabled=True),
            _palette(53, "Mist", _EFFECT.mist, bounds=(1, 8), switch="Colourful", background=True),
            _palette(
                54,
                "Twinkle",
                _EFFECT.twinkle,
                variants=(_UP, _DOWN),
                bounds=(1, 8),
                switch="Synchronise",
                background=True,
            ),
        ),
    ),
)
