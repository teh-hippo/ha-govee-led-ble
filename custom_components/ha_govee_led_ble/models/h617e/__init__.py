"""H617E LED Strip."""

from ...protocol.converters import KelvinTable
from ...protocol.writers.effect_bodies import SceneGeometry
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    NO_COLOUR,
    ORANGE,
    RED,
    STANDARD_EFFECTS,
    STANDARD_MUSIC_MODES,
    YELLOW,
    Cap,
    Case,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    Switch,
    When,
)

_PROTOCOL_IDS = frozenset({(10, 1)})
_SEGMENTS = 15
_LIGHTS = 30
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

# The reference's own defaults for 30 lights, each mode's default parameters at this light count.
_MUSIC = Music(
    modes=(
        *STANDARD_MUSIC_MODES,
        MusicMode(
            "separation",
            0x32,
            MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0, "speed": 99}),
        ),
        MusicMode(
            "hopping",
            0x33,
            MusicPreset(
                MUSIC_PALETTE,
                {
                    "background": NO_COLOUR,
                    "rel_brightness": 25,
                    "speed": 98,
                    "piece_length_min": 1,
                    "piece_length_max": 3,
                    "piece_count_min": 4,
                    "piece_count_max": 12,
                },
            ),
        ),
        MusicMode(
            "piano_keys",
            0x34,
            MusicPreset(
                MUSIC_PALETTE, {"gradient": 0, "key_count": 9, "speed": 35, "off_minimum": 1, "off_maximum": 10}
            ),
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 1, "piece_len": 2, "piece_num": 3, "speed": 85}),
        ),
        MusicMode("day_and_night", 0x37, MusicPreset(MUSIC_PALETTE, {"piece_count": 5, "speed": 20, "gradient": 0})),
        MusicMode("bloom", 0x30, MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80})),
        MusicMode(
            "shiny",
            0x31,
            MusicPreset(
                (RED, ORANGE, YELLOW, GREEN, BLUE), {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}
            ),
        ),
    )
)

_SCENES = Scenes("h617e", frozenset({0, 1}), SceneGeometry(physical_ic_count=_LIGHTS), compatible="h617a")


MODEL = Model(
    sku="H617E",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    scenes=_SCENES,
    effects=STANDARD_EFFECTS,
    switches=frozenset({Switch.GRADUAL}),
    rules=(
        Rule(
            "scene format 1: firmware at least 1.06.00 and hardware at least 1.00.03, the reference's scene admission "
            "check for this product type",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": _SCENES.scene_formats}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)
