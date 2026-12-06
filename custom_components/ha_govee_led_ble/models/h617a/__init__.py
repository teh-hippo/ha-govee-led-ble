"""H617A LED Strip."""

from dataclasses import replace

from ...protocol.converters import KelvinTable
from ...protocol.writers.effect_bodies import SceneGeometry
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    ORANGE,
    RED,
    STANDARD_MUSIC_MODES,
    YELLOW,
    Cap,
    Case,
    Model,
    Music,
    MusicMode,
    MusicPreset,
    Read,
    Rule,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
)

_PROTOCOL_IDS = frozenset({(10, 1)})
_SEGMENTS = 15
_LIGHTS = 15
_KELVIN = KelvinTable(2000, 9000)

_CAPS = frozenset(
    {
        *(Cap.POWER, Cap.BRIGHTNESS, Cap.RGB, Cap.COLOUR_TEMP, Cap.SCENE, Cap.MUSIC, Cap.DIY, Cap.LAYERED),
        *(Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOUR_TEMP),
    }
)

_COMMANDS = StandardCommands(segments=_SEGMENTS, kelvin=_KELVIN)

# Segment writes do not publish the pages unasked. During scenes and music the pages report the static colours.
_STATUS = StandardStatus(
    reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.FIRMWARE, Read.HARDWARE, Read.SEGMENTS}),
    segment_group_size=3,
    retained_palette=True,
)

_MUSIC = Music(
    modes=(
        *STANDARD_MUSIC_MODES,
        MusicMode(
            "separation",
            0x32,
            MusicPreset((ORANGE, RED, YELLOW, BLUE, GREEN), {"point": 1, "gradient": 1, "speed": 94}),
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
        ),
        MusicMode(
            "piano_keys",
            0x34,
            MusicPreset(
                MUSIC_PALETTE, {"gradient": 0, "key_count": 15, "speed": 10, "off_minimum": 4, "off_maximum": 7}
            ),
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 0, "piece_len": 1, "piece_num": 5, "speed": 80}),
        ),
        MusicMode("day_and_night", 0x37, MusicPreset(MUSIC_PALETTE, {"piece_count": 1, "speed": 10, "gradient": 0})),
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

_SCENES = Scenes("h617a", frozenset({0, 1}), SceneGeometry(physical_ic_count=_LIGHTS, full_layer_options=True))

_SCENES_OLDER_LAYER_OPTIONS = replace(
    _SCENES, geometry=SceneGeometry(physical_ic_count=_LIGHTS, full_layer_options=False)
)
_SCENES_FORMAT_0 = replace(_SCENES_OLDER_LAYER_OPTIONS, scene_formats=frozenset({0}))


MODEL = Model(
    sku="H617A",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    rules=(
        Rule(
            "scene format 1: firmware at least 1.06.00 and hardware at least 1.00.02; "
            "full scene layer options: firmware at least 1.06.00 and hardware at least 1.00.03",
            cases=(
                Case((When("1.06.00", "1.00.03"),), {"scenes": _SCENES}),
                Case((When("1.06.00", "1.00.02"),), {"scenes": _SCENES_OLDER_LAYER_OPTIONS}),
            ),
            otherwise={"scenes": _SCENES_FORMAT_0},
        ),
    ),
    studio_categories=frozenset({"effects", "multi_layered", "advanced"}),
    confirmation_issue=443,
)
