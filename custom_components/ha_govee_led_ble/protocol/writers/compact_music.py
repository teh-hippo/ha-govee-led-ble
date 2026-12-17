"""Writer for counted-palette music with compact mode parameters."""

from collections.abc import Mapping, Sequence

from .. import load_generated_class
from ..converters import Rgb
from ..frame import serialize_frame
from . import counted_palette_music

CompactMusic = load_generated_class("compact_music", "CompactMusic")
CompactMusicSelector = load_generated_class("compact_music_selector", "CompactMusicSelector")


def music_body(code: int, palette: Sequence[Rgb], settings: Mapping[str, int | str | Rgb]) -> list[bytes]:
    """Upload a compact music preset without changing the standard music dialect."""
    try:
        mode = CompactMusic.ModeCode(code)
    except (KeyError, ValueError) as error:
        raise ValueError(f"unknown compact music mode {code:#x}") from error
    return counted_palette_music.music_body(mode, palette, settings)


def selector(code: int, sensitivity: int) -> bytes:
    """Start a compact music preset or change its sensitivity."""
    root = CompactMusicSelector()
    root.mode = CompactMusic.ModeCode(code)
    root.sensitivity = sensitivity
    return serialize_frame(root)
