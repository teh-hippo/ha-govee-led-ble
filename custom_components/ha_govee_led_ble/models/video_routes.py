"""Bind declared video controls to what the resolved lamp offers."""

from typing import TYPE_CHECKING

from .video import Video
from .vocab import GAME, MOVIE, VideoSetting

if TYPE_CHECKING:
    from .product import Resolved

_MODES = {mode.slug: mode for mode in (MOVIE, GAME)}


def bind_video(model: Resolved) -> Video | None:
    spec = model.video_spec
    reports = {source.name for source in model.reports}
    if ("video" in reports) != (spec is not None):
        raise ValueError("Video controls and mode reports must be declared together")
    if spec is None:
        return None
    registers = {
        setting
        for setting, offered in (
            (VideoSetting.WHITE_BALANCE, spec.white_balance),
            (VideoSetting.RELATIVE_BRIGHTNESS, spec.edges),
            (VideoSetting.WHOLE_RELATIVE_BRIGHTNESS, spec.whole_brightness),
            (VideoSetting.BLANK_SCREEN, spec.blank_screen),
            (VideoSetting.BLACK_BORDER, spec.border),
        )
        if offered
    }
    return Video(
        modes=tuple(_MODES[slug] for slug in spec.modes),
        contract=spec.contract,
        white_balance=spec.white_balance,
        blank_screen=spec.blank_screen,
        sound_effects=spec.sound,
        registers=frozenset(registers),
        whole_brightness=spec.whole_brightness,
        controls=spec.controls,
        preserve_edge_pair=spec.edges.preserve_pair if spec.edges else False,
        edge_editor_start=spec.edges.editor_start if spec.edges else None,
        edge_start=spec.edges.start if spec.edges else None,
    )
