"""H617A LED Strip."""

from ..vocab import (
    BLUE,
    DIY_ROUTE,
    GREEN,
    MUSIC_PALETTE,
    ORANGE,
    PHYSICAL_IC_PAINT,
    RED,
    STANDARD_EFFECTS,
    STANDARD_PALETTE,
    YELLOW,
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

_PROTOCOL_IDS = frozenset({(10, 1)})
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

# Segment writes do not publish the pages unasked. During scenes and music the pages report the static colours.
_STATUS = StandardStatus(
    segment_group_size=3,
    retained_palette=True,
)

_MUSIC = Music(
    modes=(
        MusicMode(
            "energetic",
            0x05,
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "rhythm",
            0x03,
            default_sensitivity=99,
            supports_calm=True,
        ),
        MusicMode("spectrum", 0x04, default_sensitivity=99),
        MusicMode("rolling", 0x06, default_sensitivity=99),
        MusicMode(
            "separation",
            0x32,
            MusicPreset((ORANGE, RED, YELLOW, BLUE, GREEN), {"point": 1, "gradient": 1, "speed": 94}),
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
                    "background": RED,
                    "rel_brightness": 50,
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
                MUSIC_PALETTE, {"gradient": 0, "key_count": 15, "speed": 10, "off_minimum": 4, "off_maximum": 7}
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 0, "piece_len": 1, "piece_num": 5, "speed": 80}),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
        ),
        MusicMode(
            "day_and_night",
            0x37,
            MusicPreset(MUSIC_PALETTE, {"piece_count": 1, "speed": 10, "gradient": 0}),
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
            MusicPreset(
                (RED, ORANGE, YELLOW, GREEN, BLUE), {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}
            ),
            default_sensitivity=99,
            colour_modes=(),
            default_colour_mode=None,
            supports_calm=True,
        ),
    )
)

_SCENES = Scenes("h617a", frozenset({0, 1}), SceneGeometry(physical_ic_count=_LIGHTS))
_EFFECTS = {
    **STANDARD_EFFECTS,
    EffectKind.PAINTED: replace(DIY_ROUTE, default_code=800),
    EffectKind.PALETTE: replace(DIY_ROUTE, default_code=24),
    EffectKind.PALETTE_COMBINED: replace(DIY_ROUTE, default_code=24),
}


MODEL = Model(
    sku="H617A",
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
            "scene format 1: firmware at least 1.06.00 and hardware at least 1.00.03",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": _SCENES.scene_formats}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
    confirmation_issue=443,
)
