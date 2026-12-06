"""H618A RGBIC Strip Lights."""

from dataclasses import replace

from ...protocol.converters import KelvinTable
from ...protocol.writers.effect_bodies import SceneGeometry
from ..vocab import (
    MUSIC_PALETTE,
    STANDARD_MUSIC_MODES,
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

_PROTOCOL_IDS = frozenset({(2, 1), (3, 1)})  # spoken the same way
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

_STATUS = StandardStatus(
    reads=frozenset({Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, Read.FIRMWARE, Read.HARDWARE, Read.SEGMENTS}),
    segment_group_size=3,
    retained_palette=True,
    colour_mode_selector=1,
)

_HOPPING_BACKGROUND = (1, 1, 1)
_MUSIC = Music(
    modes=(
        *STANDARD_MUSIC_MODES,
        MusicMode("separation", 0x32, MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0, "speed": 97})),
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
        ),
        MusicMode(
            "piano_keys",
            0x34,
            MusicPreset(
                MUSIC_PALETTE, {"gradient": 0, "key_count": 11, "speed": 10, "off_minimum": 4, "off_maximum": 5}
            ),
        ),
        MusicMode(
            "fountain",
            0x35,
            MusicPreset(MUSIC_PALETTE, {"start_point": 1, "piece_len": 1, "piece_num": 3, "speed": 80}),
        ),
        MusicMode("day_and_night", 0x37, MusicPreset(MUSIC_PALETTE, {"piece_count": 7, "speed": 10, "gradient": 0})),
        MusicMode("bloom", 0x30, MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80})),
        MusicMode(
            "shiny",
            0x31,
            MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
        ),
    )
)

_SCENES = Scenes("h618a", frozenset({0, 1}), SceneGeometry(physical_ic_count=_LIGHTS, full_layer_options=True))

_STATUS_FOUR_PER_PAGE = replace(_STATUS, segment_group_size=4)
# No brightness on these pages: segment brightness trusts the ACK.
_STATUS_COLOUR_ONLY = replace(_STATUS_FOUR_PER_PAGE, segment_query="colour_segments")
_SCENES_FORMAT_0 = replace(
    _SCENES, scene_formats=frozenset({0}), geometry=SceneGeometry(physical_ic_count=_LIGHTS, full_layer_options=False)
)


MODEL = Model(
    sku="H618A",
    protocol_ids=_PROTOCOL_IDS,
    caps=_CAPS,
    commands=_COMMANDS,
    status=_STATUS,
    music=_MUSIC,
    rules=(
        Rule(
            "segment read-back: brightness and colour three per page at firmware 1.06.00 and hardware 1.00.02 or "
            "later, else colour only four per page. Deviation: protocol 3/1 on hardware 3.00.00 or later gives "
            "brightness and colour four per page (an H618A on 3/1, hardware 3.08.01, firmware 1.00.11)",
            cases=(
                Case((When("1.06.00", "1.00.02"),), {"status": _STATUS}),
                Case(
                    (When(hardware_at_least="3.00.00", protocol_ids=frozenset({(3, 1)})),),
                    {"status": _STATUS_FOUR_PER_PAGE},
                ),
            ),
            otherwise={"status": _STATUS_COLOUR_ONLY},
        ),
        Rule(
            "scene format 1 and full scene layer options: firmware at least 1.06.00 and hardware at least 1.00.02",
            cases=(Case((When("1.06.00", "1.00.02"),), {"scenes": _SCENES}),),
            otherwise={"scenes": _SCENES_FORMAT_0},
        ),
    ),
    studio_categories=frozenset({"effects", "multi_layered", "advanced"}),
    confirmation_issue=690,
)
