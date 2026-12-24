"""Resolve video settings and build camera and HDMI commands."""

from dataclasses import dataclass, replace
from functools import partial
from typing import cast

from ...models.product import Resolved
from ...models.vocab import (
    HDMI_INPUTS,
    HDR_POSITIONS,
    INLINE_VIDEO_ZONES,
    BlankScreenPolicy,
    Capability,
    InlineVideoState,
    PictureStyle,
    Read,
    Video,
    VideoLayout,
    VideoSetting,
    VideoSubmode,
    WhiteBalanceScale,
)
from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import guard
from ...protocol.writers import (
    standard_commands,
    video_settings,
)
from .requests import (
    VIDEO_MODE_FIELDS,
    BlackBorder,
    BlankScreen,
    EdgeBrightness,
    HdmiSetting,
    HdrContrast,
    VideoIntent,
    VideoSettingIntent,
    WhiteBalance,
    WholeRelativeBrightness,
    _require,
)


def _video_setting(m: Resolved, intent: VideoSettingIntent) -> bytes:
    match intent:
        case WhiteBalance(position):
            assert m.video is not None
            _require(m, VideoSetting.WHITE_BALANCE)
            positions = m.video.white_balance_positions
            if not isinstance(position, int) or isinstance(position, bool) or position not in positions:
                raise ValueError(f"white balance must be a position from {positions.start} to {positions.stop - 1}")
            if isinstance(m.video.white_balance, WhiteBalanceScale):
                return video_settings.white_balance_position(position)
            return video_settings.white_balance(*m.video.white_balance[position - 1])
        case BlankScreen(enabled, policy):
            _require(m, VideoSetting.BLANK_SCREEN)
            policy = policy or _blank_policy(m)
            if m.video and m.video.hdmi:
                if policy.detection != 1 or policy.same_tone_seconds != 0:
                    raise ValueError("HDMI blank screen takes a single delay")
                return video_settings.hdmi_blank_screen(enabled, policy.low_brightness_seconds)
            return video_settings.blank_screen(
                enabled, policy.detection, policy.low_brightness_seconds, policy.same_tone_seconds
            )
        case WholeRelativeBrightness(level):
            if m.video is None or VideoSetting.WHOLE_RELATIVE_BRIGHTNESS not in m.video.registers:
                raise ValueError(f"{m.sku} with this firmware does not support video whole_relative_brightness")
            if type(level) is not int or not 1 <= level <= PERCENT_MAX:
                raise ValueError("whole-strip video brightness must be 1 to 100")
            return video_settings.whole_relative_brightness(level)
        case HdrContrast(position):
            _require(m, VideoSetting.HDR_CONTRAST)
            if type(position) is not int or position not in HDR_POSITIONS:
                raise ValueError("HDR contrast position must be 1 to 4")
            return video_settings.hdr_contrast(position)
        case BlackBorder(enabled):
            _require(m, VideoSetting.BLACK_BORDER)
            if not isinstance(enabled, bool):
                raise ValueError("black border must be true or false")
            return video_settings.black_border(enabled)
    raise ValueError(f"unknown video setting {intent!r}")


def video_source(m: Resolved, slug: str) -> int:
    mode = next((mode for mode in m.video.modes if mode.slug == slug), None) if m.video is not None else None
    if mode is None:
        raise ValueError(f"{m.sku} has no video mode {slug}")
    return mode.source


def _blank_policy(m: Resolved) -> BlankScreenPolicy:
    assert m.video is not None and m.video.blank_screen is not None
    return m.video.blank_screen


def _hdmi_setting(m: Resolved, intent: HdmiSetting) -> bytes:
    read, value = intent.read, intent.value
    if not m.video or not m.video.hdmi or read not in m.reads:
        raise ValueError("unsupported HDMI setting")
    match read, value:
        case Read.HDMI_BOX_LIGHT, (bool() as enabled, int() as brightness, bool() as automatic, int() as selection) if (
            (enclosure := m.video.enclosure) is not None
            and type(brightness) is int
            and brightness in enclosure.brightness
            and type(selection) is int
            and (selection in enclosure.selections or (automatic and selection == 0))
        ):
            return video_settings.hdmi_box_light(enabled, brightness, automatic, selection)
    if (
        read is Read.COLOUR_CALIBRATION
        and isinstance(value, tuple)
        and len(value) == (4 if m.video.hdmi_hdr else 3)
        and all(type(v) is int and 1 <= v <= PERCENT_MAX for v in value)
    ):
        return video_settings.colour_calibration(value)
    if type(value) is int and 1 <= value <= PERCENT_MAX:
        if read is Read.HDMI_INPUT and value in HDMI_INPUTS:
            return video_settings.hdmi_input(value)
        if read is Read.VIDEO_SENSITIVITY:
            return video_settings.sensitivity(value)
        if read is Read.VIDEO_SATURATION:
            return video_settings.saturation(value)
    raise ValueError("invalid HDMI setting")


def _hdmi_mode(m: Resolved, intent: VideoIntent) -> list[bytes]:
    assert m.video is not None
    video_source(m, intent.mode)
    if intent.submode is not None or intent.inline_zones is not None or intent.picture_style is not None:
        raise ValueError("HDMI video has no inline zones or picture styles")
    _check_requested(m.video, intent)
    settings = replace(
        m.video.defaults, **{name: value for name in VIDEO_MODE_FIELDS if (value := getattr(intent, name)) is not None}
    )
    level = settings.saturation
    if m.video.hdmi_hdr:
        level = m.video.defaults.saturation if intent.mode_saturation is None else intent.mode_saturation
    mode = video_settings.hdmi_mode(
        whole_screen=bool(settings.whole_screen),
        level=level,
        sound_effects=settings.sound_effects,
        softness=settings.softness,
    )
    if m.video.hdmi_hdr and intent.saturation is not None:
        return [mode, _hdmi_setting(m, HdmiSetting(Read.VIDEO_SATURATION, intent.saturation))]
    return [mode]


def _check_requested(video: Video, intent: VideoIntent) -> None:
    """Limit what was asked for. A value repeated from the lamp was not."""
    for name in ("whole_screen", "sound_effects"):
        if name not in intent.reported and (value := getattr(intent, name)) is not None and type(value) is not bool:
            raise ValueError(f"video {name} must be Boolean")
    limits = {"saturation": video.saturation_bounds, "softness": video.softness_bounds}
    if video.contract is not None:
        limits["brightness"] = video.contract.brightness
    for name, (low, high) in limits.items():
        value = getattr(intent, name)
        if name not in intent.reported and value is not None and (type(value) is not int or not low <= value <= high):
            raise ValueError(f"video {name} must be between {low} and {high}")


def _video(m: Resolved, intent: VideoIntent) -> bytes:
    assert m.video is not None
    if m.video.fresh_mode:
        raise ValueError("this video layout requires a fresh mode reply")
    if intent.submode is not None or intent.inline_zones is not None or intent.picture_style is not None:
        raise ValueError("this video layout does not support inline settings")
    if m.video.contract is not None:
        _check_requested(m.video, intent)
    defaults = m.video.defaults
    settings = replace(
        defaults, **{name: value for name in VIDEO_MODE_FIELDS if (value := getattr(intent, name)) is not None}
    )
    if (settings.sound_effects and "sound_effects" not in intent.reported) or (
        settings.softness != defaults.softness and "softness" not in intent.reported
    ):
        _require(m, VideoSetting.SOUND_EFFECTS)
    if m.video.contract is not None:
        return m.video.contract.compose(video_source(m, intent.mode), settings)
    return standard_commands.video_selector(
        video_source(m, intent.mode),
        whole_screen=bool(settings.whole_screen),
        saturation=settings.saturation,
        sound_effects=settings.sound_effects,
        softness=settings.softness,
        brightness=settings.brightness,
    )


PICTURE_PARAMETERS = ("saturation", "sound_effects", "softness")


@dataclass(frozen=True)
class PictureSettings:
    capture: bool | PictureStyle
    saturation: int
    sound_effects: bool
    softness: int


def initial_video(m: Resolved, intent: VideoIntent) -> InlineVideoState | PictureSettings:
    """Supply the entry settings for first use."""
    assert m.video is not None
    defaults = m.video.defaults
    if m.video.inline_zones:
        return InlineVideoState(
            VideoSubmode.ZERO,
            video_source(m, intent.mode),
            defaults.saturation,
            defaults.sound_effects,
            defaults.softness,
            (0, 0, 0, 0),
        )
    capture = PictureStyle.VIVID if m.video.layout is VideoLayout.FOUR_STYLE else bool(defaults.whole_screen)
    return PictureSettings(capture, defaults.saturation, defaults.sound_effects, defaults.softness)


def check_video(m: Resolved, intent: VideoIntent) -> tuple[VideoSettingIntent, ...]:
    """Validate supplied fresh-layout fields, without filling omissions or constructing a frame."""
    if m.video is None or not m.video.fresh_mode or Capability.VIDEO not in m.capabilities:
        raise ValueError(f"{m.sku} does not support fresh-layout video")
    if Read.COLOUR_MODE not in m.reads or video_source(m, intent.mode) not in standard_commands.Selectors.VideoSource:
        raise ValueError("fresh-layout video needs a mode read and a supported picture source")
    if intent.brightness is not None:
        raise ValueError("this video layout has no whole-strip brightness field")
    for name in ("whole_screen", "sound_effects"):
        if (value := getattr(intent, name)) is not None and type(value) is not bool:
            raise ValueError(f"video {name} must be Boolean")
    for name, low, high in (
        ("saturation", *m.video.saturation_bounds),
        ("softness", *m.video.softness_bounds),
    ):
        if (value := getattr(intent, name)) is not None and (type(value) is not int or not low <= value <= high):
            raise ValueError(f"video {name} must be between {low} and {high}")
    if intent.sound_effects:
        _require(m, VideoSetting.SOUND_EFFECTS)
    if m.video.layout is VideoLayout.FOUR_STYLE:
        if intent.whole_screen is not None:
            raise ValueError("four-style video does not support Boolean capture area")
        if intent.picture_style is not None and not isinstance(intent.picture_style, PictureStyle):
            raise ValueError("invalid picture style")
    elif intent.picture_style is not None:
        raise ValueError("this video layout does not support picture style")
    if m.video.inline_zones:
        return _check_inline_video(m, intent)
    if m.video.layout is VideoLayout.STANDARD:
        raise ValueError(f"{m.sku} does not support picture/capture video")
    if intent.submode is not None or intent.inline_zones is not None:
        raise ValueError("picture/capture video has no brightness or inline-zone field")
    return intent.settings


def _check_inline_video(m: Resolved, intent: VideoIntent) -> tuple[VideoSettingIntent, ...]:
    assert m.video is not None
    if m.video.brightness_zones != INLINE_VIDEO_ZONES:
        raise ValueError("inline video must identify its four zones in wire order")
    if intent.submode is not None and not isinstance(intent.submode, VideoSubmode):
        raise ValueError("invalid video submode")
    if intent.whole_screen is not None and (m.video.three_submodes or intent.submode is not None):
        raise ValueError("Boolean capture area is not valid for this video layout")
    if intent.submode is VideoSubmode.TWO and not m.video.three_submodes:
        raise ValueError("this identity does not support the third video submode")
    zones: tuple[int | None, ...] | None = intent.inline_zones
    remaining = []
    for setting in intent.settings:
        if isinstance(setting, EdgeBrightness):
            if zones is not None or len(setting.levels) != len(INLINE_VIDEO_ZONES):
                raise ValueError("inline video needs one value for each of four zones")
            zones = setting.levels
        else:
            remaining.append(setting)
    if zones is not None:
        _require(m, VideoSetting.RELATIVE_BRIGHTNESS)
        if len(zones) != len(INLINE_VIDEO_ZONES):
            raise ValueError("inline video needs four zone positions")
        if any(value is not None and (type(value) is not int or not 1 <= value <= PERCENT_MAX) for value in zones):
            raise ValueError("inline video zone levels must be between 1 and 100")
    return tuple(remaining)


def picture_video_settings(
    capture: object, saturation: object, sound_effects: object, softness: object
) -> PictureSettings | None:
    if not isinstance(capture, (bool, PictureStyle)) or type(sound_effects) is not bool:
        return None
    if type(saturation) is not int or type(softness) is not int:
        return None
    if not 1 <= saturation <= PERCENT_MAX or not 1 <= softness <= PERCENT_MAX:
        return None
    return PictureSettings(capture, saturation, sound_effects, softness)


def picture_capture_video(
    m: Resolved, intent: VideoIntent, observed: PictureSettings | None
) -> tuple[PictureSettings, list[bytes], tuple[VideoSettingIntent, ...]]:
    remaining = check_video(m, intent)
    assert m.video is not None
    if m.video.inline_zones:
        raise ValueError(f"{m.sku} does not support picture/capture video")
    values = {
        name: getattr(intent, name) if getattr(intent, name) is not None else getattr(observed, name, None)
        for name in PICTURE_PARAMETERS
    }
    capture = getattr(intent, m.video.picture_field)
    if capture is None and observed is not None:
        capture = observed.capture
    if capture is None or any(value is None for value in values.values()):
        raise ValueError("partial video settings need a fresh usable current mode")
    target = picture_video_settings(capture, **values)
    if target is None:
        raise ValueError(
            "video needs a supported capture setting, Boolean sound and saturation/softness between 1 and 100"
        )
    if target.sound_effects:
        _require(m, VideoSetting.SOUND_EFFECTS)
    source = video_source(m, intent.mode)
    selector = (
        partial(standard_commands.four_style_video_selector, source, picture_style=target.capture)
        if isinstance(target.capture, PictureStyle)
        else partial(standard_commands.picture_capture_video_selector, source, whole_screen=target.capture)
    )
    frame = selector(saturation=target.saturation, sound_effects=target.sound_effects, softness=target.softness)
    return target, guard(m.schema, [frame], m.transfers), remaining


def inline_video(
    m: Resolved, intent: VideoIntent, observed: InlineVideoState | None
) -> tuple[InlineVideoState, list[bytes], tuple[VideoSettingIntent, ...]]:
    """Merge observed state, or build a complete entry after a recognised non-video reply."""
    remaining = check_video(m, intent)
    assert m.video is not None
    if not m.video.inline_zones:
        raise ValueError(f"{m.sku} does not support inline video")
    requested_zones: tuple[int | None, ...] | None = intent.inline_zones
    if requested_zones is None:
        requested_zones = next(
            (setting.levels for setting in intent.settings if isinstance(setting, EdgeBrightness)), None
        )
    submode: VideoSubmode | None
    if intent.whole_screen is not None:
        submode = VideoSubmode(int(intent.whole_screen))
    else:
        submode = intent.submode if intent.submode is not None else observed.submode if observed is not None else None
    if observed is None:
        if requested_zones is None and VideoSetting.RELATIVE_BRIGHTNESS not in m.video.registers:
            requested_zones = (0, 0, 0, 0)
        if (
            submode is None
            or intent.saturation is None
            or intent.sound_effects is None
            or intent.softness is None
            or requested_zones is None
            or any(value is None for value in requested_zones)
        ):
            raise ValueError("inline video needs a fresh complete video reply for partial settings")
        observed = InlineVideoState(
            submode,
            video_source(m, intent.mode),
            intent.saturation,
            intent.sound_effects,
            intent.softness,
            cast(tuple[int, int, int, int], requested_zones),
        )
    assert submode is not None
    if requested_zones is not None:
        zones = tuple(
            old if value is None else value for old, value in zip(observed.zones, requested_zones, strict=True)
        )
    else:
        zones = observed.zones
    target = replace(
        observed,
        source=video_source(m, intent.mode),
        submode=submode,
        saturation=observed.saturation if intent.saturation is None else intent.saturation,
        sound_effects=observed.sound_effects if intent.sound_effects is None else intent.sound_effects,
        softness=observed.softness if intent.softness is None else intent.softness,
        zones=(zones[0], zones[1], zones[2], zones[3]),
    )
    if target.sound_effects:
        _require(m, VideoSetting.SOUND_EFFECTS)
    frame = standard_commands.inline_zone_video_selector(
        target.source,
        submode=target.submode,
        saturation=target.saturation,
        sound_effects=target.sound_effects,
        softness=target.softness,
        zones=target.zones,
    )
    return target, guard(m.schema, [frame], m.transfers), remaining
