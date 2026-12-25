"""Music modes with their heavy bass switch."""

from collections.abc import Mapping

from ...protocol.converters import Rgb
from ...protocol.frame import child, schema_root, serialize_frame
from ..vocab import (
    BLUE,
    GREEN,
    MUSIC_PALETTE,
    RED,
    Music,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
)

_WIRE = schema_root("h6042")

_BASS = {"heavy_bass": MusicParameterSpec("switch", False)}

_PALETTE = MusicPreset(MUSIC_PALETTE, {"heavy_bass": 0})

_DYNAMIC = _WIRE.MusicStyle.dynamic

_MODES = _WIRE.BarMode

MUSIC = Music(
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
)


def selector(code: int, sensitivity: int, settings: Mapping[str, int | str | Rgb]) -> bytes:
    """Starting a mode repeats its style and heavy bass."""
    root = _WIRE.BarSelector()
    body = root.body = child(_WIRE.BarBody, root)
    body.sensitivity = sensitivity
    body.mode_id = code
    body.style = _WIRE.MusicStyle(settings.get("style", _DYNAMIC))
    body.heavy_bass = settings["heavy_bass"]
    return serialize_frame(root)
