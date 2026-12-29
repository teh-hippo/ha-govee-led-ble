"""Resolve video settings and build their commands."""

from dataclasses import replace
from typing import Any

from ...models.product import Resolved
from ...models.video import BlankScreenControl, FreshVideo, Video, VideoControl
from ...models.vocab import Capability, ReadName, VideoSetting
from ...protocol.frame import guard
from ...protocol.writers import video_settings
from ..status import FieldKey
from .requests import (
    VIDEO_MODE_FIELDS,
    BlackBorder,
    BlankScreen,
    VideoIntent,
    VideoRegister,
    VideoSettingIntent,
    WhiteBalance,
    WholeRelativeBrightness,
    _require,
)


def _video_setting(m: Resolved, intent: VideoSettingIntent) -> bytes:
    match intent:
        case WhiteBalance(position):
            _require(m, VideoSetting.WHITE_BALANCE)
            assert m.video is not None and m.video.white_balance is not None
            positions = m.video.white_balance.positions
            if type(position) is not int or position not in positions:
                raise ValueError(f"white balance must be a position from {positions.start} to {positions.stop - 1}")
            return m.video.white_balance.encode(position)
        case BlankScreen(enabled, policy):
            _require(m, VideoSetting.BLANK_SCREEN)
            blank = blank_screen(m)
            return blank.encode(enabled, policy or blank.policy)
        case WholeRelativeBrightness(level):
            if m.video is None or (limits := m.video.whole_brightness) is None:
                raise ValueError(f"{m.sku} with this firmware does not support video whole_relative_brightness")
            if type(level) is not int or not limits.low <= level <= limits.high:
                raise ValueError(f"whole-strip video brightness must be {limits.low} to {limits.high}")
            return video_settings.whole_relative_brightness(level)
        case BlackBorder(enabled):
            _require(m, VideoSetting.BLACK_BORDER)
            if not isinstance(enabled, bool):
                raise ValueError("black border must be true or false")
            return video_settings.black_border(enabled)
        case VideoRegister(read, value):
            control = _control(m, read)
            if not control.accepts(value):
                raise ValueError(f"invalid video {read} {value!r}")
            return control.encode(value)
    raise ValueError(f"unknown video setting {intent!r}")


def _control(m: Resolved, read: ReadName) -> VideoControl:
    offered = (*m.video.controls, *m.video.contract.apart) if m.video is not None else ()
    control = next((item for item in offered if item.read == read), None)
    if control is None:
        raise ValueError(f"{m.sku} with this firmware does not support video {read}")
    return control


def video_source(m: Resolved, slug: str) -> int:
    mode = next((mode for mode in m.video.modes if mode.slug == slug), None) if m.video is not None else None
    if mode is None:
        raise ValueError(f"{m.sku} has no video mode {slug}")
    return mode.source


def blank_screen(m: Resolved) -> BlankScreenControl:
    assert m.video is not None and m.video.blank_screen is not None
    return m.video.blank_screen


def _check_requested(intent: VideoIntent, video: Video) -> None:
    """Limit what was asked for. A value repeated from the lamp was not."""
    for name in ("whole_screen", "sound_effects"):
        if name not in intent.reported and (value := getattr(intent, name)) is not None and type(value) is not bool:
            raise ValueError(f"video {name} must be Boolean")
    brightness = video.contract.brightness
    ranges = dict.fromkeys(("saturation", "softness", "brightness"), video.contract.levels)
    if brightness is not None:
        ranges["brightness"] = (brightness.low, brightness.high)
    for name, (low, high) in ranges.items():
        value = getattr(intent, name)
        if name not in intent.reported and value is not None and (type(value) is not int or not low <= value <= high):
            raise ValueError(f"video {name} must be between {low} and {high}")


def _video(m: Resolved, intent: VideoIntent) -> bytes:
    assert m.video is not None
    if m.video.contract.compose is None or m.video.contract.unsaid is None:
        raise ValueError("this video layout requires a fresh mode reply")
    if intent.capture is not None or intent.zones is not None:
        raise ValueError("this video layout does not support inline settings")
    _check_requested(intent, m.video)
    defaults = m.video.contract.unsaid
    settings = replace(
        defaults, **{name: value for name in VIDEO_MODE_FIELDS if (value := getattr(intent, name)) is not None}
    )
    if (settings.sound_effects and "sound_effects" not in intent.reported) or (
        settings.softness != defaults.softness and "softness" not in intent.reported
    ):
        _require(m, VideoSetting.SOUND_EFFECTS)
    return m.video.contract.compose(video_source(m, intent.mode), settings, dict(intent.carried))


def fresh_video(m: Resolved) -> FreshVideo:
    if m.video is None or m.video.fresh is None or Capability.VIDEO not in m.capabilities:
        raise ValueError(f"{m.sku} does not support fresh-layout video")
    return m.video.fresh


def check_video(m: Resolved, intent: VideoIntent) -> tuple[VideoSettingIntent, ...]:
    """Validate supplied fresh-layout fields, without filling omissions or constructing a frame."""
    fresh = fresh_video(m)
    assert m.video is not None
    video_source(m, intent.mode)
    if intent.brightness is not None:
        raise ValueError("this video layout has no whole-strip brightness field")
    _check_requested(intent, m.video)
    if intent.sound_effects:
        _require(m, VideoSetting.SOUND_EFFECTS)
    if intent.zones is not None and fresh.takes_zones:
        _require(m, VideoSetting.RELATIVE_BRIGHTNESS)
    fresh.check(intent)
    return intent.settings


def edit_video(m: Resolved, intent: VideoIntent, current: Any | None) -> tuple[list[bytes], dict[FieldKey, object]]:
    """The frames for an edit of the settings the lamp shows now, and the fields its reply must then have."""
    fresh = fresh_video(m)
    check_video(m, intent)
    source = video_source(m, intent.mode)
    settings = fresh.edit(source, intent, current)
    if settings.sound_effects:
        _require(m, VideoSetting.SOUND_EFFECTS)
    frames = guard(m.schema, [fresh.compose(source, settings)], m.transfers)
    return frames, {f"video_{name}": value for name, value in fresh.fields(settings).items()}
