"""Video mode as the H6199 reports and accepts it."""

from collections.abc import Mapping
from typing import Any

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ..authoring import Slider
from ..video import AreaNames, VideoContract, VideoNames, WhiteBalanceSteps
from ..vocab import (
    ACK,
    BlankDetection,
    BlankScreenTimerChoices,
    SentDelay,
    VideoSettings,
    WhiteBalanceGains,
)


def _observe(reply: Any) -> Mapping[str, object]:
    """Only saturation and sound are normalised; the rest is kept as reported, because a later write repeats it."""
    capture = reply.capture
    return {
        "whole_screen": bool(capture) if capture in (0, 1) else capture,
        "saturation": min(PERCENT_MAX, max(1, reply.saturation)),
        "sound_effects": reply.sound_effects == 1,
        "softness": reply.softness,
        "brightness": reply.brightness,
    }


def _compose(source: int, settings: VideoSettings, _carried: Mapping[str, object]) -> bytes:
    wire = schema_root("h6199")
    commands = schema_root("standard_commands")
    root = wire.Write()
    root.header = schema_root("framing").Prefix.command
    root.body = child(wire.CommandWrite, root)
    root.body.opcode = commands.CommandOp.multi
    multi = root.body.body = child(wire.Multi, root.body)
    multi.sub = commands.MultiSub.video
    video = multi.sub_body = child(wire.VideoCommand, multi)
    video.capture = int(settings.whole_screen)
    video.source = schema_root("selectors").VideoSource(source)
    video.saturation = settings.saturation
    video.sound_effects = int(settings.sound_effects)
    video.softness = settings.softness & 0xFF
    video.brightness = settings.brightness & 0xFF
    return serialize_frame(root)


def video(*, brightness: Slider | None) -> VideoContract:
    return VideoContract(
        observe=_observe,
        compose=_compose,
        levels=(1, 100),
        authoring=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
        areas=AreaNames("Capture region", "Capture area", "All", "Part"),
        brightness=brightness,
        confirms=("brightness",) if brightness is not None else (),
        partial_edits=False,
    )


_GAINS = tuple(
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


def white_balance(*, adjustable: bool) -> WhiteBalanceSteps:
    return WhiteBalanceSteps(
        _GAINS,
        adjustable,
        start=10,
        end_labels=("Cool", "Warm"),
        evidence=ACK,
    )


LOW_BRIGHTNESS_DETECTION = BlankDetection(1, "Low Brightness", "Duration")
SAME_TONE_DETECTION = BlankDetection(2, "Same Hue", "Duration")
BLANK_SCREEN_TIMERS = BlankScreenTimerChoices(
    detections=(LOW_BRIGHTNESS_DETECTION, SAME_TONE_DETECTION),
    low_brightness=(*range(5, 60), *range(60, 301, 60)),
    same_tone=tuple(range(120, 1801, 60)),
    low_brightness_sent=SentDelay(5, 300, 10),
    same_tone_sent=SentDelay(120, 1800, 300),
)

NAMES = VideoNames(
    saturation="Saturation",
    sound_effects="Sound Effects",
    softness="Softness",
    relative_brightness="Relative brightness",
    whole_relative_brightness="Relative brightness",
    white_balance="White Balance",
    blank_screen="Blank Screen Settings",
    black_border=None,
    edges=("Left", "Top", "Right", "Bottom"),
)
