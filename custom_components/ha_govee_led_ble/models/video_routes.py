"""Bind resolved video operations to the runtime video profile."""

from typing import TYPE_CHECKING

from . import vocab
from .vocab import VideoSetting

if TYPE_CHECKING:
    from .product import Resolved

_THREE_REGIONS = 3
_MODES = {mode.slug: mode for mode in (vocab.MOVIE, vocab.GAME)}


def bind_video(model: Resolved) -> vocab.Video | None:
    """Keep profile defaults separate from the registers enabled on this unit."""
    spec = model.video_spec
    reports = {source.name for source in model.reports}
    if ("video" in reports) != (spec is not None):
        raise ValueError("Video controls and mode reports must be declared together")
    if spec is None:
        return None

    if spec.edit is not None and spec.edit.name != "edit_fresh_video":
        raise ValueError(f"Unknown video edit operation: {spec.edit.name}")
    read_only_balance = bool(spec.white_balance_gains) and not spec.white_balance
    registers = {
        setting
        for setting, offered in (
            (VideoSetting.WHITE_BALANCE, spec.white_balance or read_only_balance),
            (VideoSetting.RELATIVE_BRIGHTNESS, spec.edges),
            (VideoSetting.WHOLE_RELATIVE_BRIGHTNESS, spec.brightness),
            (VideoSetting.BLANK_SCREEN, spec.blank_screen),
            (VideoSetting.BLACK_BORDER, spec.border),
            (VideoSetting.HDR_CONTRAST, spec.contrast),
            (VideoSetting.VIDEO_SENSITIVITY, spec.sensitivity),
            (VideoSetting.COLOUR_CALIBRATION, spec.calibration),
            (VideoSetting.HDMI_INPUT, spec.hdmi),
            (VideoSetting.HDMI_BOX_LIGHT, spec.enclosure),
        )
        if offered
    }
    if spec.enclosure and (not spec.hdmi or spec.enclosure.fallback not in spec.enclosure.selections):
        raise ValueError("Enclosure light requires HDMI and a valid fallback colour")
    direct = spec.white_balance and not spec.white_balance_gains

    return vocab.Video(
        modes=tuple(_MODES[slug] for slug in spec.modes),
        contract=spec.contract,
        authoring_defaults=spec.defaults,
        white_balance=vocab.WhiteBalanceScale.DIRECT_POSITION if direct else spec.white_balance_gains,
        white_balance_read_only=read_only_balance,
        brightness_zones=vocab.INLINE_VIDEO_ZONES,
        blank_screen=spec.blank_screen,
        sound_effects=spec.sound,
        registers=frozenset(registers),
        preserve_edge_pair=bool(spec.edges and spec.edges.options.get("preserve_pair")),
        inline_zones=spec.regions is not None,
        fresh_mode=spec.edit is not None,
        retain_picture=bool(spec.edit and spec.edit.options.get("retain_picture")),
        mode_brightness=spec.inline_brightness,
        hdmi=spec.hdmi,
        enclosure=spec.enclosure,
        hdmi_hdr=spec.hdmi and spec.saturation,
        three_submodes=spec.regions == _THREE_REGIONS,
        layout=spec.layout,
        blank_screen_timer_choices=spec.blank_screen_timers,
    )
