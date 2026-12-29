"""Music modes with their heavy bass switch."""

from collections.abc import Mapping

from ...protocol.converters import Rgb
from ...protocol.frame import child, schema_root, serialize_frame
from ...protocol.writers.counted_palette_music import music_body
from .. import music_labels
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    RED,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    counted_palette,
)

_WIRE = schema_root("h6042")

_BASS = {"heavy_bass": MusicParameterSpec("switch", False)}

_PALETTE = MusicPreset(MUSIC_PALETTE, {"heavy_bass": 0})

_DYNAMIC = _WIRE.MusicStyle.dynamic

_MODES = _WIRE.BarMode


def selector(code: int, sensitivity: int, settings: Mapping[str, int | str | Rgb]) -> bytes:
    """Starting a mode repeats its style and heavy bass."""
    root = _WIRE.BarSelector()
    body = root.body = child(_WIRE.BarBody, root)
    body.sensitivity = sensitivity
    body.mode_id = code
    body.style = _WIRE.MusicStyle(settings.get("style", _DYNAMIC))
    body.heavy_bass = settings["heavy_bass"]
    return serialize_frame(root)


MUSIC = counted_palette(
    MusicMode(
        "energetic",
        _MODES.energetic,
        _PALETTE,
        parameters=_BASS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.VIVID,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rhythm",
        _MODES.rhythm,
        MusicPreset(MUSIC_PALETTE, {"style": _DYNAMIC, "heavy_bass": 0}),
        parameters={
            "style": MusicParameterSpec.choice(_DYNAMIC, _WIRE.MusicStyle.dynamic, _WIRE.MusicStyle.soft),
            **_BASS,
        },
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.RHYTHM,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "jumping_ball",
        _MODES.jumping_ball,
        _PALETTE,
        parameters=_BASS,
        palette_range=(3, 8),
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label="Bouncing Ball",
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "luminous",
        _MODES.luminous,
        _PALETTE,
        parameters=_BASS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.LUMINOUS,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "beat",
        _MODES.beat,
        MusicPreset((RED, GREEN, BLUE), {"heavy_bass": 0}),
        parameters=_BASS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.BEAT,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "torch",
        _MODES.torch,
        _PALETTE,
        parameters=_BASS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.TORCH,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "rainbow_ring",
        _MODES.rainbow_ring,
        _PALETTE,
        parameters=_BASS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.RAINBOW_CIRCLE,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    MusicMode(
        "glitter",
        _MODES.glitter,
        _PALETTE,
        parameters=_BASS,
        colour_modes=(),
        default_colour_mode=None,
        supports_calm=False,
        label=music_labels.SHINY,
        palette_range=(1, 8),
        default_calm=False,
        sensitivity_alone=False,
    ),
    starts=selector,
    upload=music_body,
)
