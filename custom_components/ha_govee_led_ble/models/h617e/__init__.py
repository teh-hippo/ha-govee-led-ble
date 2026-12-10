"""H617E LED Strip."""

from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    NO_COLOUR,
    ORANGE,
    PHYSICAL_IC_PAINT,
    RED,
    STANDARD_EFFECTS,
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
    Switch,
    When,
    rgbic_layered_presets,
)

_LIGHTS = 30

MODEL = Model(
    sku="H617E",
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
    # The reference's defaults at 30 lights.
    music=Music(
        modes=(
            MusicMode("energetic", 0x05, colour_modes=(), default_colour_mode=None),
            MusicMode("rhythm", 0x03, supports_calm=True),
            MusicMode("spectrum", 0x04, colour_modes=(), default_colour_mode=None),
            MusicMode("rolling", 0x06, colour_modes=(), default_colour_mode=None),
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
            MusicMode(
                "day_and_night",
                0x37,
                MusicPreset(MUSIC_PALETTE, {"piece_count": 5, "speed": 20, "gradient": 0}),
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
    scenes=Scenes("h617e", geometry=SceneGeometry(physical_ic_count=_LIGHTS)),
    effects=STANDARD_EFFECTS,
    paint=PHYSICAL_IC_PAINT,
    palette=STANDARD_PALETTE,
    layered_presets=rgbic_layered_presets(_LIGHTS),
    lights=_LIGHTS,
    switches=frozenset({Switch.GRADUAL}),
    rules=(
        Rule(
            "scene format 1",
            cases=(Case((When("1.06.00", "1.00.03"),), {"scenes.scene_formats": frozenset({0, 1})}),),
            otherwise={"scenes.scene_formats": frozenset({0})},
        ),
    ),
)
