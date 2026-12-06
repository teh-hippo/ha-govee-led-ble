"""H617E LED Strip."""

from dataclasses import replace
from types import MappingProxyType

from ...protocol.converters import KelvinTable
from ...protocol.writers.effect_bodies import SceneGeometry
from ..vocab import (
    ACK,
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    NO_COLOUR,
    ORANGE,
    RED,
    STANDARD_CONFIRM,
    STANDARD_EFFECTS,
    STANDARD_MUSIC_MODES,
    STANDARD_POLLED,
    STATE_READS,
    VERSION_READS,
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
# Older identities: the reference never reads the section pages, so neither setup, the poll nor a write relies on them.
_STATUS_UNREAD_SECTIONS = replace(
    _STATUS,
    connect=(*VERSION_READS, *STATE_READS),
    polled=tuple(step for step in STANDARD_POLLED if step.read is not Read.SEGMENTS),
)
_CONFIRM_UNREAD_SECTIONS = MappingProxyType(
    {
        **STANDARD_CONFIRM,
        **dict.fromkeys((Cap.SEGMENT_RGB, Cap.SEGMENT_BRIGHTNESS, Cap.SEGMENT_COLOUR_TEMP), ACK),
    }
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

_SCENES = Scenes(
    "h617e", frozenset({0, 1}), SceneGeometry(physical_ic_count=_LIGHTS, full_layer_options=True), compatible="h617a"
)

_SCENES_OLDER_LAYER_OPTIONS = replace(
    _SCENES, geometry=SceneGeometry(physical_ic_count=_LIGHTS, full_layer_options=False)
)
_SCENES_FORMAT_0 = replace(_SCENES_OLDER_LAYER_OPTIONS, scene_formats=frozenset({0}))


MODEL = Model(
    sku="H617E",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    effects=STANDARD_EFFECTS,
    switches=frozenset({Switch.GRADUAL}),
    rules=(
        Rule(
            "scene format 1: firmware at least 1.06.00 and hardware at least 1.00.02, the reference's scene admission "
            "check, which gives this product type no exemption; full scene layer options: firmware at least 1.06.00 "
            "and hardware at least 1.00.03, the reference's older layer options check, which lists this product type "
            "with the H617A's",
            cases=(
                Case((When("1.06.00", "1.00.03"),), {"scenes": _SCENES}),
                Case((When("1.06.00", "1.00.02"),), {"scenes": _SCENES_OLDER_LAYER_OPTIONS}),
            ),
            otherwise={"scenes": _SCENES_FORMAT_0},
        ),
        Rule(
            "section reads: firmware at least 1.06.00 and hardware at least 1.00.03, the reference's section "
            "brightness check, which gates only reading the section pages; below it the section writes stay",
            cases=(Case((When("1.06.00", "1.00.03"),), {"status": _STATUS, "confirm": STANDARD_CONFIRM}),),
            otherwise={"status": _STATUS_UNREAD_SECTIONS, "confirm": _CONFIRM_UNREAD_SECTIONS},
        ),
    ),
)
