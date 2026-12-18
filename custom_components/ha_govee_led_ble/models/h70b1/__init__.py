"""H70B1 RGBIC Curtain Lights."""

from .. import status
from ..vocab import (
    BLUE,
    CURTAIN_SCENE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    MUSIC_PALETTE,
    STANDARD_POLLED,
    VERSION_READS,
    WHOLE_COLOUR,
    Capability,
    Case,
    Control,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Outcome,
    ProtocolId,
    Queries,
    Rule,
    SceneOperation,
    Scenes,
    StandardCommands,
    StandardStatus,
    When,
    Writers,
    replace,
)

_MODE = CountedPaletteMusic.CurtainMode
_LEFT = CountedPaletteMusic.FlowDirection.left
_MIXED = CountedPaletteMusic.Outline.mixed
_RANDOM = CountedPaletteMusic.MistPosition.random
_UP = CountedPaletteMusic.VerticalDirection.up
_MUSIC = (
    MusicMode(
        "meteor_shower",
        _MODE.meteor_shower,
        MusicPreset(MUSIC_PALETTE, {"direction": _LEFT}),
        parameters={"direction": MusicParameterSpec.choice(_LEFT)},
    ),
    MusicMode("cross_star", _MODE.cross_star, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode(
        "dream_colour",
        _MODE.dream_colour,
        MusicPreset(MUSIC_PALETTE, {"shape": _MIXED}),
        parameters={"shape": MusicParameterSpec.choice(_MIXED)},
    ),
    MusicMode(
        "floating_mist",
        _MODE.floating_mist,
        MusicPreset(MUSIC_PALETTE, {"position": _RANDOM}),
        parameters={"position": MusicParameterSpec.choice(_RANDOM)},
    ),
    MusicMode(
        "spectrum",
        _MODE.spectrum,
        MusicPreset(MUSIC_PALETTE, {"ball_colour": (255, 255, 255), "direction": _UP, "colourful_effect": 1}),
        parameters={
            "direction": MusicParameterSpec.choice(_UP),
            "colourful_effect": MusicParameterSpec("switch", True),
            "ball_colour": MusicParameterSpec("colour", (255, 255, 255)),
        },
    ),
    MusicMode("falling_sand", _MODE.falling_sand, MusicPreset(MUSIC_PALETTE, {})),
)
_EXTENDED_MUSIC = (
    *_MUSIC,
    MusicMode("colour_flip", _MODE.colour_flip, MusicPreset(MUSIC_PALETTE, {})),
    MusicMode(
        "christmas_night",
        _MODE.christmas_night,
        MusicPreset(MUSIC_PALETTE, {"base_colour": BLUE}),
        parameters={"base_colour": MusicParameterSpec("colour", BLUE)},
    ),
)

MODEL = Model(
    sku="H70B1",
    experimental=True,
    confirmation_issue=846,
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)}),
    capabilities=frozenset(
        {
            Capability.POWER,
            Capability.BRIGHTNESS,
            Capability.RGB,
            Capability.COLOUR_TEMP,
            Capability.SCENE,
            Capability.MUSIC,
        }
    ),
    controls=frozenset({Control.CURTAIN_DIRECTION}),
    effects={EffectKind.DRAWING: replace(EDITOR_ROUTE, encoding="curtain")},
    music=Music(body_format="counted_palette"),
    rules=(
        Rule(
            "Extra device microphone modes",
            cases=(Case((When("1.00.23"),), Outcome(music_modes=_EXTENDED_MUSIC)),),
            otherwise=Outcome(music_modes=_MUSIC),
        ),
    ),
    geometry=Geometry(sections=1, lights=520),
    commands=StandardCommands(kelvin=KelvinRange(1000, 10000), writers=Writers(static_colour=WHOLE_COLOUR)),
    status=StandardStatus(
        connect=(*VERSION_READS, *status.connection_reads),
        polled=STANDARD_POLLED[:-1],
        mode_colour=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY),
    ),
    scenes=Scenes(
        "h70b1",
        operations=frozenset({SceneOperation.PLAIN, SceneOperation.PALETTE, SceneOperation.NATIVE}),
        native_upload=CURTAIN_SCENE,
    ),
)
