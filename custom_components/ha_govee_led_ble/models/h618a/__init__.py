"""H618A RGBIC Strip Lights."""

from ..vocab import (
    MUSIC_PALETTE,
    NO_COLOUR,
    PHYSICAL_IC_PAINT,
    STANDARD_EFFECTS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    Capability,
    Case,
    KelvinRange,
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

_LIGHTS = 15
_STATUS = StandardStatus(segment_group_size=3, retained_palette=True, colour_mode_selector=1)
_CHIP_3 = When(hardware_at_least="3.00.00", protocol_ids=frozenset({(3, 1)}))

MODEL = Model(
    sku="H618A",
    protocol_ids=frozenset({(2, 1), (3, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
            Capability.SEGMENT_RGB,
            Capability.SEGMENT_BRIGHTNESS,
            Capability.SEGMENT_COLOUR_TEMP,
        }
    ),
    commands=StandardCommands(segments=15, kelvin=KelvinRange(2000, 9000)),
    status=_STATUS,
    music=Music(
        modes=(
            *STANDARD_MUSIC_MODES,
            MusicMode(
                "separation",
                0x32,
                MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0, "speed": 97}),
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
            MusicMode(
                "day_and_night",
                0x37,
                MusicPreset(MUSIC_PALETTE, {"piece_count": 7, "speed": 10, "gradient": 0}),
            ),
            MusicMode(
                "bloom",
                0x30,
                MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
                supports_calm=True,
            ),
            MusicMode(
                "shiny",
                0x31,
                MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
                supports_calm=True,
            ),
        )
    ),
    scenes=Scenes("h618a", geometry=SceneGeometry(physical_ic_count=_LIGHTS)),
    effects=STANDARD_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(_LIGHTS),
    lights=_LIGHTS,
    rules=(
        Rule(
            "segment read-back. Deviation: four per page observed on 3/1 hardware 3.08.01, firmware 1.00.11; the "
            "reference reads three",
            cases=(Case((_CHIP_3,), {"status": replace(_STATUS, segment_group_size=4)}),),
            otherwise={"status": _STATUS},
        ),
        Rule(
            "scene format 1. Deviation: accepted on 3/1 hardware 3.08.01, firmware 1.00.11 despite 1.00.11 < 1.06.00",
            cases=(Case((When("1.06.00", "1.00.02"), _CHIP_3), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
    confirmation_issue=690,
)
