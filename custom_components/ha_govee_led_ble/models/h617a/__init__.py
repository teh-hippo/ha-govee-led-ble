"""H617A LED Strip."""

from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    ORANGE,
    PHYSICAL_IC_PAINT,
    RED,
    STANDARD_EFFECTS,
    STANDARD_MUSIC_MODES,
    STANDARD_PALETTE,
    YELLOW,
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
    rgbic_layered_presets,
)

_LIGHTS = 15

MODEL = Model(
    sku="H617A",
    protocol_ids=frozenset({(10, 1)}),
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
    # Segment writes do not publish pages unasked; during scenes and music the pages report static colours.
    status=StandardStatus(segment_group_size=3, retained_palette=True),
    music=Music(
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
            MusicMode(
                "day_and_night",
                0x37,
                MusicPreset(MUSIC_PALETTE, {"piece_count": 1, "speed": 10, "gradient": 0}),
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
                MusicPreset(
                    (RED, ORANGE, YELLOW, GREEN, BLUE),
                    {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10},
                ),
                supports_calm=True,
            ),
        )
    ),
    scenes=Scenes("h617a", geometry=SceneGeometry(physical_ic_count=_LIGHTS)),
    effects=STANDARD_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(_LIGHTS),
    lights=_LIGHTS,
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
    confirmation_issue=443,
)
