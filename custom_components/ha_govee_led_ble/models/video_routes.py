"""Bind resolved video operations to the runtime video profile."""

from typing import TYPE_CHECKING

from . import vocab
from .vocab import (
    BlankScreenTimerChoices,
    VideoLayout,
    VideoSetting,
    VideoSettings,
    WhiteBalanceGains,
)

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
_CAMERA_GAINS = tuple(
    WhiteBalanceGains(red, blue)
    for red, blue in (
        (7, 10),
        (8, 8),
        (9, 5),
        (10, 8),
        (10, 6),
        (11, 6),
        (12, 7),
        (12, 6),
        (13, 5),
        (13, 3),
        (14, 5),
        (14, 3),
        (15, 4),
        (15, 3),
        (16, 5),
        (16, 4),
        (16, 3),
        (18, 6),
        (18, 4),
        (21, 5),
    )
)
_CAPTURE_GAINS = (
    WhiteBalanceGains(5, 21),
    WhiteBalanceGains(5, 18),
    WhiteBalanceGains(6, 18),
    WhiteBalanceGains(6, 15),
    WhiteBalanceGains(7, 13),
    *_CAMERA_GAINS,
)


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

    contract = None
    defaults = VideoSettings()
    balance: tuple[WhiteBalanceGains, ...] | vocab.WhiteBalanceScale = ()
    timers = None
    match route:
        case "camera":
            from .h6199.video import VIDEO  # noqa: PLC0415 - the package imports product during initialisation

            contract = VIDEO
            defaults = VideoSettings(whole_screen=True)
            balance = _CAMERA_GAINS
        case "capture":
            balance = _CAPTURE_GAINS
        case "clamped_capture" | "normalised_capture":
            balance = vocab.WhiteBalanceScale.DIRECT_POSITION
            timers = BlankScreenTimerChoices()
        case "four_style":
            timers = BlankScreenTimerChoices(low_brightness=(*range(10, 60), *range(60, 301, 60)))
        case "hdmi":
            defaults = VideoSettings(whole_screen=True, saturation=100)

    return vocab.Video(
        modes=tuple(_MODES[slug] for slug in spec.modes),
        contract=contract,
        authoring_defaults=defaults,
        white_balance=balance,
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
        blank_screen_timer_choices=timers,
    )
