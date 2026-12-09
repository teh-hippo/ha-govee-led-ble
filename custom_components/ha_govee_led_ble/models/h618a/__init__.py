"""H618A RGBIC Strip Lights."""

from ..vocab import (
    DIY_ROUTE,
    MUSIC_PALETTE,
    PHYSICAL_IC_PAINT,
    STANDARD_EFFECTS,
    STANDARD_PALETTE,
    Cap,
    Case,
    EffectKind,
    KelvinTable,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    Rule,
    SceneGeometry,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    replace,
    rgbic_layered_presets,
)

_PROTOCOL_IDS = frozenset({(2, 1), (3, 1)})  # spoken the same way
_SEGMENTS = 15
_LIGHTS = 15
_KELVIN = KelvinTable(2000, 9000)

_CAPS = frozenset(
    {
        *(Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SCENE, Cap.MUSIC),
        *(Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOUR_TEMP),
    }
)

_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=_KELVIN)

_STATUS = StandardStatus(
    segment_group_size=3,
    retained_palette=True,
    colour_mode_selector=1,
)

_HOPPING_BACKGROUND = (1, 1, 1)
_MUSIC = Music(
    modes=(
        MusicMode(
            "energetic",
            0x05,
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode("rhythm", 0x03, default_sensitivity=99, supports_calm=True),
        MusicMode("spectrum", 0x04, default_sensitivity=99),
        MusicMode("rolling", 0x06, default_sensitivity=99),
        MusicMode(
            "separation",
            0x32,
            MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0, "speed": 97}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "hopping",
            0x33,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "background": _HOPPING_BACKGROUND,
                    "rel_brightness": 25,
                    "speed": 98,
                    "piece_length_min": 1,
                    "piece_length_max": 3,
                    "piece_count_min": 2,
                    "piece_count_max": 6,
                },
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "piano_keys",
            0x34,
            MusicPreset(
                MUSIC_PALETTE, {"gradient": 0, "key_count": 11, "speed": 10, "off_minimum": 4, "off_maximum": 5}
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 1, "piece_len": 1, "piece_num": 3, "speed": 80}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "day_and_night",
            0x37,
            MusicPreset(MUSIC_PALETTE, {"piece_count": 7, "speed": 10, "gradient": 0}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "bloom",
            0x30,
            MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=True,
        ),
        MusicMode(
            "shiny",
            0x31,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=True,
        ),
    )
)

_SCENES = Scenes("h618a", frozenset({0, 1}), SceneGeometry(physical_ic_count=_LIGHTS))

_STATUS_FOUR_PER_PAGE = replace(_STATUS, segment_group_size=4)
_EFFECTS = {
    **STANDARD_EFFECTS,
    EffectKind.PAINTED: replace(DIY_ROUTE, default_code=800),
    EffectKind.PALETTE: replace(DIY_ROUTE, default_code=24),
    EffectKind.PALETTE_COMBINED: replace(DIY_ROUTE, default_code=24),
}


MODEL = Model(
    sku="H618A",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=_SCENES,
    effects=_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(_LIGHTS),
    lights=_LIGHTS,
    rules=(
        Rule(
            "segment read-back: the reference reads brightness and colour three per page on every H618A. Deviation: "
            "protocol 3/1 on hardware 3.00.00 or later gives four per page (an H618A on 3/1, hardware 3.08.01, "
            "firmware 1.00.11)",
            cases=(
                Case(
                    (When(hardware_at_least="3.00.00", protocol_ids=frozenset({(3, 1)})),),
                    {"status": _STATUS_FOUR_PER_PAGE},
                ),
            ),
            otherwise={"status": _STATUS},
        ),
        Rule(
            "scene format 1: firmware at least 1.06.00 and hardware at least 1.00.02",
            cases=(Case((When("1.06.00", "1.00.02"),), {"scenes.scene_formats": _SCENES.scene_formats}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
    confirmation_issue=690,
)
