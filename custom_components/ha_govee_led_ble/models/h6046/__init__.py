"""H6046 TV light bars."""

from .. import capabilities, status
from ..vocab import (
    BLUE,
    COMBINED_PARTS,
    EDITOR_ROUTE,
    GREEN,
    MUSIC_PALETTE,
    PAIRED_MUSIC,
    RED,
    SEGMENT_READS,
    SWAP_PARTS,
    VERSION_READS,
    BarMask,
    Capability,
    ConnectRead,
    EffectKind,
    Geometry,
    KelvinRange,
    Model,
    Music,
    MusicCode,
    MusicMode,
    MusicPreset,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    Part,
    ProtocolId,
    Read,
    Scenes,
    StandardCommands,
    StandardStatus,
    Writers,
)

_LEFT = (1, 2, 3, 4, 5)
_RIGHT = (6, 7, 8, 9, 10)
_PART_CAPABILITIES = frozenset({Capability.RGB, Capability.COLOUR_TEMP, Capability.SEGMENT_BRIGHTNESS})
_TARGETS = {target.name: target for target in (BarMask.left_bar, BarMask.right_bar)}
_DEFAULT = (PaletteSubstyle(0, "default", "Default"),)

MODEL = Model(
    sku="H6046",
    protocol_ids=frozenset({ProtocolId(1, 1), ProtocolId(2, 1)}),
    capabilities=capabilities.segmented_rgbic,
    geometry=Geometry(sections=10),
    commands=StandardCommands(
        kelvin=KelvinRange(2000, 9000),
        writers=Writers(music_selector=PAIRED_MUSIC, part_mask=COMBINED_PARTS, swap_parts=SWAP_PARTS),
    ),
    status=StandardStatus(
        segment_group_size=4,
        connect=(*VERSION_READS, *status.connection_reads, ConnectRead(Read.PARTS), *SEGMENT_READS),
        retained_palette=True,
        kelvin_bars=(_LEFT, _RIGHT),
    ),
    parts=(Part("left_bar", _LEFT, 0, _PART_CAPABILITIES), Part("right_bar", _RIGHT, 4, _PART_CAPABILITIES)),
    scenes=Scenes("h6046", scene_formats=frozenset({0, 1})),
    music=Music(
        modes=(
            MusicMode("energetic", MusicCode.energetic, colour_targets=_TARGETS),
            MusicMode("rhythm", MusicCode.rhythm, supports_calm=True, colour_targets=_TARGETS),
            MusicMode("impact", MusicCode.impact, colour_targets=_TARGETS),
            MusicMode("spray", MusicCode.spray, colour_targets=_TARGETS),
            MusicMode("beat", MusicCode.beat_palette, MusicPreset((RED, GREEN, BLUE), {}), palette_range=(2, 8)),
            MusicMode("torch", MusicCode.torch, MusicPreset(MUSIC_PALETTE, {})),
            MusicMode("rainbow_ring", MusicCode.shiny_palette, MusicPreset(MUSIC_PALETTE, {}), palette_range=(6, 8)),
            MusicMode("glitter", MusicCode.glitter_palette, MusicPreset(MUSIC_PALETTE, {})),
        )
    ),
    effects={
        EffectKind.PALETTE: EDITOR_ROUTE,
        EffectKind.PALETTE_COMBINED: EDITOR_ROUTE,
    },
    palette=PaletteSpec(
        families=(
            PaletteFamily(0, "fade", "Fade", _DEFAULT),
            PaletteFamily(1, "jumping", "Jumping", _DEFAULT),
            PaletteFamily(5, "breathe", "Breathe", _DEFAULT),
            PaletteFamily(2, "blinking", "Blinking", _DEFAULT),
            PaletteFamily(13, "aurora", "Aurora", _DEFAULT),
            PaletteFamily(11, "snow", "Snow", _DEFAULT),
            PaletteFamily(8, "stream", "Stream", _DEFAULT),
            PaletteFamily(10, "chase", "Chase", _DEFAULT),
            PaletteFamily(9, "flow", "Flow", _DEFAULT),
        ),
        combined_speed_min=1,
    ),
)
