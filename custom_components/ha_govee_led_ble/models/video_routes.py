"""Bind resolved video operations to the runtime video profile."""

from typing import TYPE_CHECKING

from . import vocab
from .vocab import VideoLayout, VideoSetting

if TYPE_CHECKING:
    from .product import Resolved

_THREE_REGIONS = 3
_MODES = {mode.slug: mode for mode in (vocab.MOVIE, vocab.GAME)}
_LAYOUTS = {
    "camera": VideoLayout.STANDARD,
    "capture": VideoLayout.STANDARD,
    "clamped_capture": VideoLayout.PICTURE_CAPTURE_CLAMPED,
    "normalised_capture": VideoLayout.PICTURE_CAPTURE_NORMALISED,
    "four_style": VideoLayout.FOUR_STYLE,
    "hdmi": VideoLayout.STANDARD,
}


def bind_video(model: Resolved) -> vocab.Video | None:
    """Keep profile defaults separate from the registers enabled on this unit."""
    spec = model.video_spec
    reports = {source.name for source in model.reports}
    if ("video" in reports) != (spec is not None):
        raise ValueError("Video controls and mode reports must be declared together")
    if spec is None:
        return None

    route = spec.start.name
    if spec.edit is not None and spec.edit.name != "edit_fresh_video":
        raise ValueError(f"Unknown video edit operation: {spec.edit.name}")
    hdmi = route == "hdmi"
    registers = {
        setting
        for setting, operation in (
            (VideoSetting.WHITE_BALANCE, spec.white_balance),
            (VideoSetting.RELATIVE_BRIGHTNESS, spec.edges),
            (VideoSetting.WHOLE_RELATIVE_BRIGHTNESS, spec.brightness),
            (VideoSetting.BLANK_SCREEN, spec.blank_screen),
            (VideoSetting.BLACK_BORDER, spec.border),
            (VideoSetting.HDR_CONTRAST, spec.contrast),
            (VideoSetting.VIDEO_SENSITIVITY, spec.sensitivity),
            (VideoSetting.COLOUR_CALIBRATION, spec.calibration),
        )
        if operation is not None
    }
    if "white_balance" in reports:
        registers.add(VideoSetting.WHITE_BALANCE)
    if hdmi and "hdmi_input" in reports and any(setting.name == "hdmi_input" for setting in model.setting_operations):
        registers.add(VideoSetting.HDMI_INPUT)
    if spec.enclosure:
        if not hdmi or "enclosure_light" not in reports or spec.enclosure.fallback not in spec.enclosure.selections:
            raise ValueError("Enclosure light requires HDMI readback and a valid fallback colour")
        registers.add(VideoSetting.HDMI_BOX_LIGHT)

    direct = spec.white_balance is not None and spec.white_balance.name == "position"

    return vocab.Video(
        modes=tuple(_MODES[slug] for slug in spec.modes),
        contract=spec.contract,
        authoring_defaults=spec.defaults,
        white_balance=vocab.WhiteBalanceScale.DIRECT_POSITION if direct else spec.white_balance_gains,
        white_balance_read_only="white_balance" in reports and spec.white_balance is None,
        brightness_zones=vocab.INLINE_VIDEO_ZONES,
        blank_screen=spec.blank_screen,
        sound_effects=spec.sound is not None,
        registers=frozenset(registers),
        preserve_edge_pair=bool(spec.edges and spec.edges.options.get("preserve_pair")),
        inline_zones=route == "capture",
        fresh_mode=spec.edit is not None,
        retain_picture=bool(spec.edit and spec.edit.options.get("retain_picture")),
        mode_brightness=spec.inline_brightness is not None,
        independent_zone_register="inline_edge_levels" in reports,
        hdmi=hdmi,
        enclosure=spec.enclosure,
        hdmi_hdr=hdmi and spec.saturation is not None,
        three_submodes=spec.regions == _THREE_REGIONS,
        layout=_LAYOUTS[route],
        blank_screen_timer_choices=spec.blank_screen_timers,
    )
