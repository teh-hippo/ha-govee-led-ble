"""H6042 TV Light Bar 2."""

from .. import capabilities, scenes
from ..vocab import (
    BAR_PALETTE,
    BLUE,
    EDITOR_ROUTE,
    FLAGGED_COLOUR_QUERY,
    GREEN,
    MUSIC_PALETTE,
    POWER_ON_STATE_QUERY,
    RED,
    Control,
    CountedPaletteMusic,
    EffectKind,
    Geometry,
    IdentityPolicy,
    KelvinRange,
    Model,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    ProtocolId,
    Queries,
    Scenes,
    SectionColour,
    StandardCommands,
    StandardStatus,
)

_BASS = {"heavy_bass": MusicParameterSpec("switch", False)}
_PALETTE = MusicPreset(MUSIC_PALETTE, {"heavy_bass": 0})
_DYNAMIC = CountedPaletteMusic.MusicStyle.dynamic
_MODES = CountedPaletteMusic.BarMode

MODEL = Model(
    sku="H6042",
    identity=IdentityPolicy(protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)})),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(sections=5, lights=14),
    commands=StandardCommands(kelvin=KelvinRange(2000, 9000)),
    status=StandardStatus(
        segment_group_size=4,
        section_colour=SectionColour.PREFILL,
        retained_palette=True,
        queries=Queries(colour_mode=FLAGGED_COLOUR_QUERY, power_on_behaviour=POWER_ON_STATE_QUERY),
    ),
    controls=frozenset({Control.POWER_ON_BEHAVIOUR, Control.GRADUAL, Control.LOGO}),
    scenes=Scenes("h6042", operations=scenes.operations_with_all_layered_formats),
    music=Music(
        body_format="counted_palette",
        modes=(
            MusicMode("energetic", _MODES.energetic, _PALETTE, parameters=_BASS),
            MusicMode(
                "rhythm",
                _MODES.rhythm,
                MusicPreset(MUSIC_PALETTE, {"style": _DYNAMIC, "heavy_bass": 0}),
                parameters={"style": MusicParameterSpec.choice(_DYNAMIC), **_BASS},
            ),
            MusicMode("jumping_ball", _MODES.jumping_ball, _PALETTE, parameters=_BASS, palette_range=(3, 8)),
            MusicMode("luminous", _MODES.luminous, _PALETTE, parameters=_BASS),
            MusicMode("beat", _MODES.beat, MusicPreset((RED, GREEN, BLUE), {"heavy_bass": 0}), parameters=_BASS),
            MusicMode("torch", _MODES.torch, _PALETTE, parameters=_BASS),
            MusicMode("rainbow_ring", _MODES.rainbow_ring, _PALETTE, parameters=_BASS),
            MusicMode("glitter", _MODES.glitter, _PALETTE, parameters=_BASS),
        ),
    ),
    effects={EffectKind.PALETTE: EDITOR_ROUTE, EffectKind.PALETTE_COMBINED: EDITOR_ROUTE},
    palette=BAR_PALETTE,
)
