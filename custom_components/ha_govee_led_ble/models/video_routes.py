"""Bind declared video controls to what the resolved lamp offers."""

from typing import TYPE_CHECKING

from ..protocol.writers import standard_commands
from .video import Video
from .vocab import VideoMode, VideoSetting

if TYPE_CHECKING:
    from .product import Resolved

_SOURCES = standard_commands.Selectors.VideoSource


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
    names = spec.names
    for named, offered in (
        ((names.sound_effects, names.softness), spec.sound),
        ((names.relative_brightness, names.edges), spec.edges),
        ((names.whole_relative_brightness,), spec.whole_brightness or spec.contract.brightness),
        ((names.white_balance,), spec.white_balance),
        ((names.blank_screen,), spec.blank_screen),
        ((names.black_border,), spec.border),
    ):
        if offered and None in named:
            raise ValueError("the lamp names each video setting it offers")
    return Video(
        names=names,
        modes=tuple(VideoMode(slug, _SOURCES[slug], label) for slug, label in spec.modes),
        contract=spec.contract,
        white_balance=spec.white_balance,
        blank_screen=spec.blank_screen,
        black_border=spec.border,
        sound_effects=spec.sound,
        registers=frozenset(registers),
        whole_brightness=spec.whole_brightness.editor if spec.whole_brightness else None,
        controls=spec.controls,
        mode_settings=spec.mode_settings,
        preserve_edge_pair=spec.edges.preserve_pair if spec.edges else False,
        edge_editor=spec.edges.editor if spec.edges else None,
    )
