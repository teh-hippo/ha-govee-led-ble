"""H607C Floor Lamp 2."""

from ..vocab import (
    DIY_ROUTE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    NO_COLOUR,
    PHYSICAL_IC_PAINT,
    STANDARD_READS,
    Capability,
    ConnectRead,
    Control,
    CountedPaletteMusic,
    DreamView,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    Part,
    PartDialect,
    ProtocolId,
    Queries,
    Read,
    SceneOperation,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
    replace,
)

_PALETTE = MusicPreset(MUSIC_PALETTE, {})
_PART_MODES = ("touching", "rhythm", "hopping", "fusion", "luminous", "fantasy", "stippling", "splash", "spring")
_PART_CODES = tuple(CountedPaletteMusic.PoleMode[slug] for slug in _PART_MODES)
_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)
_VARIANTS = (PaletteSubstyle(89, "first", "1"), PaletteSubstyle(88, "second", "2"))
_STREAM = (PaletteSubstyle(13, "first", "1"), PaletteSubstyle(14, "second", "2"))
_LAVA = PaletteFamily(114, "lava", "Lava", _DEFAULT, palette_min=3)
_WALL = PaletteFamily(109, "colour_wall", "Colour Wall", _DEFAULT, palette_min=2)
_GLOW = PaletteFamily(110, "glow", "Glow", _DEFAULT, secondary_bounds=(1, 1))
_CHASE = PaletteFamily(111, "chase", "Chase", _DEFAULT, palette_min=2)

MODEL = Model(
    sku="H607C",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1), ProtocolId(2, 2)})),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    geometry=Geometry(sections=13, lights=144),
    parts=(Part("pole", (), 0), Part("base", (), 1)),
    commands=StandardCommands(kelvin=KelvinRange(2200, 6500)),
    status=StandardStatus(
        connect=(*STANDARD_READS, ConnectRead(Read.PARTS)),
        part_dialect=PartDialect.DEVICE_INFO,
        segment_group_size=4,
        section_colour=SectionColour.TINT,
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes("h607c", operations=frozenset({SceneOperation.PLAIN, SceneOperation.COMPOSE})),
    dreamview=DreamView(max_members=None, enabled=True, same_brightness=True, module_addressed=True, music_group=True),
    effects={
        EffectKind.PAINTED: replace(DIY_ROUTE, fixed_code=800),
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
    },
    palette=PaletteSpec(
        families=(
            PaletteFamily(106, "fade", "Fade", _VARIANTS, palette_min=2),
            PaletteFamily(107, "breathe", "Breathe", _VARIANTS, palette_min=2),
            PaletteFamily(108, "stream", "Stream", _STREAM, palette_min=2),
            _LAVA,
            _WALL,
            PaletteFamily(112, "shock", "Shock", _VARIANTS, supports_multi=False),
            _GLOW,
            PaletteFamily(
                113,
                "drip",
                "Drip",
                _DEFAULT,
                supports_multi=False,
                palette_min=2,
                secondary_bounds=(2, 8),
                fixed_speed=50,
            ),
            _CHASE,
        ),
        combined_speed_min=1,
        section_families=(
            PaletteFamily(106, "fade", "Fade", (PaletteSubstyle(89, "initial", "Initial"), *_DEFAULT), palette_min=2),
            PaletteFamily(107, "breathe", "Breathe", _DEFAULT, palette_min=2),
            PaletteFamily(
                108,
                "stream",
                "Stream",
                (*_STREAM, PaletteSubstyle(108, "third", "3"), PaletteSubstyle(107, "fourth", "4")),
                palette_min=2,
            ),
            _LAVA,
            _WALL,
            _GLOW,
            _CHASE,
        ),
    ),
    paint=PHYSICAL_IC_PAINT,
    music=Music(
        body_format="counted_palette",
        modes=(
            MusicMode(
                "paired",
                CountedPaletteMusic.PoleMode.paired,
                MusicPreset(
                    MUSIC_PALETTE,
                    {"pole": CountedPaletteMusic.PoleMode.hopping, "base": CountedPaletteMusic.PoleMode.rhythm},
                ),
                paired=True,
                parameters={
                    "pole": MusicParameterSpec.choice(CountedPaletteMusic.PoleMode.hopping, *_PART_CODES),
                    "base": MusicParameterSpec.choice(CountedPaletteMusic.PoleMode.rhythm, *_PART_CODES),
                },
            ),
            MusicMode(
                "touching",
                CountedPaletteMusic.PoleMode.touching,
                MusicPreset(MUSIC_PALETTE, {"style": 1}),
                palette_range=(2, 8),
            ),
            MusicMode(
                "rhythm",
                CountedPaletteMusic.PoleMode.rhythm,
                MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 1, "colour": 0}),
                paired_preset=MusicPreset(MUSIC_PALETTE, {"style": 0, "gradient": 0, "colour": 0}),
                palette_range=(2, 8),
            ),
            MusicMode(
                "hopping",
                CountedPaletteMusic.PoleMode.hopping,
                MusicPreset(
                    MUSIC_PALETTE,
                    {
                        "base_colour": NO_COLOUR,
                        "relative_brightness": 25,
                        "speed": 98,
                        "length_min": 1,
                        "length_max": 3,
                        "count_min": 18,
                        "count_max": 58,
                    },
                ),
                parameters={
                    "base_colour": MusicParameterSpec("colour", NO_COLOUR),
                    "relative_brightness": MusicParameterSpec("number", 25, minimum=0, maximum=50),
                },
            ),
            MusicMode("fusion", CountedPaletteMusic.PoleMode.fusion, _PALETTE, palette_range=(2, 8)),
            MusicMode(
                "luminous",
                CountedPaletteMusic.PoleMode.luminous,
                MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0}),
                palette_range=(4, 8),
            ),
            MusicMode("fantasy", CountedPaletteMusic.PoleMode.fantasy, _PALETTE),
            MusicMode("stippling", CountedPaletteMusic.PoleMode.stippling, _PALETTE),
            MusicMode("splash", CountedPaletteMusic.PoleMode.splash, _PALETTE),
            MusicMode("spring", CountedPaletteMusic.PoleMode.spring, _PALETTE, palette_range=(2, 8)),
        ),
    ),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL}),
)
