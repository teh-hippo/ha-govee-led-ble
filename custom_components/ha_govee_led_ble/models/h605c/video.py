"""The H605C's video mode, whose command repeats a capture mode and four zone levels, and its white balance."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import IntEnum
from typing import Any, ClassVar, cast

from ...protocol.converters import PERCENT_MAX
from ...protocol.frame import child, schema_root, serialize_frame
from ..authoring import Slider
from ..video import VIDEO_ZONES, Captures, FreshVideo, VideoContract, VideoNames, VideoRequest, WhiteBalanceSteps
from ..vocab import (
    ACK,
    BlankDetection,
    BlankScreenTimerChoices,
    SentDelay,
    VideoSettings,
    WhiteBalanceGains,
)


class CaptureStyle(IntEnum):
    VIVID = 0
    SOLID = 1
    SMOOTH = 2


class CaptureRegion(IntEnum):
    PART = 0
    ALL = 1


THREE_STYLES = Captures(
    (("smooth", CaptureStyle.SMOOTH), ("vivid", CaptureStyle.VIVID), ("solid", CaptureStyle.SOLID)),
    "Capture region",
    "Capture mode",
    partial=False,
    start="vivid",
    labels={"smooth": "Smooth", "vivid": "Vivid", "solid": "Solid"},
)
TWO_REGIONS = Captures(
    (("part", CaptureRegion.PART), ("all", CaptureRegion.ALL)),
    "Capture region",
    "Capture mode",
    partial=False,
    start="part",
    labels={"part": "Part", "all": "All"},
)
_FIELD = "inline"
EDGE_LEVELS = Slider(1, 100, 50)
_START_LEVEL = 50  # saturation and softness before the lamp has shown its own


@dataclass(frozen=True)
class InlineVideoState:
    """A complete video-mode reply."""

    submode: int
    source: int
    saturation: int
    sound_effects: bool
    softness: int
    zones: tuple[int, ...]

    @property
    def as_read(self) -> InlineVideoState:
        """How the reference reads these values back: the top softness it sends comes back one lower."""
        return replace(
            self,
            saturation=min(PERCENT_MAX, max(1, self.saturation)),
            softness=min(PERCENT_MAX - 1, max(0, self.softness)),
        )


@dataclass(frozen=True)
class InlineVideo(FreshVideo):
    takes_zones: ClassVar[bool] = True
    captures: Captures
    offers_zones: bool

    def read(self, source: int, fields: Mapping[str, object]) -> InlineVideoState | None:
        return cast(InlineVideoState | None, fields.get(_FIELD))

    def first_capture(self) -> object:
        return self.captures.start_value

    def first(self, source: int) -> InlineVideoState:
        start = cast(int, self.first_capture())
        return InlineVideoState(start, source, _START_LEVEL, False, _START_LEVEL, (0, 0, 0, 0))

    def enter(self, source: int, last: Any | None, *, same_lamp: bool, draft: bool) -> InlineVideoState | None:
        if draft or (last is not None and not same_lamp):
            return None
        return last or self.first(source)

    def check(self, asked: VideoRequest) -> None:
        offered = [value for _name, value in self.captures.choices]
        if asked.capture is not None and asked.capture not in offered:
            raise ValueError("this identity does not support that video submode")
        if asked.whole_screen is not None and (self.captures is THREE_STYLES or asked.capture is not None):
            raise ValueError("Boolean capture area is not valid for this video layout")
        if asked.zones is None:
            return
        if len(asked.zones) != len(VIDEO_ZONES):
            raise ValueError("inline video needs four zone positions")
        levels = [value for value in asked.zones if value is not None]
        if any(type(value) is not int or not EDGE_LEVELS.low <= value <= EDGE_LEVELS.high for value in levels):
            raise ValueError(f"inline video zone levels must be between {EDGE_LEVELS.low} and {EDGE_LEVELS.high}")

    def edit(self, source: int, asked: VideoRequest, current: InlineVideoState | None) -> InlineVideoState:
        given: dict[str, Any] = {
            "submode": asked.capture if asked.whole_screen is None else CaptureRegion(int(asked.whole_screen)),
            "saturation": asked.saturation,
            "sound_effects": asked.sound_effects,
            "softness": asked.softness,
        }
        given = {name: value for name, value in given.items() if value is not None}
        zones: tuple[int | None, ...] = asked.zones or (None,) * len(VIDEO_ZONES)
        if current is None:
            if asked.zones is None and not self.offers_zones:
                zones = (0, 0, 0, 0)
            if len(given) < len(InlineVideoState.__dataclass_fields__) - len(("source", "zones")) or None in zones:
                raise ValueError("inline video needs a fresh complete video reply for partial settings")
            return InlineVideoState(source=source, zones=cast(tuple[int, ...], zones), **given)
        kept = tuple(
            stored if requested is None else requested for stored, requested in zip(current.zones, zones, strict=True)
        )
        return replace(current, source=source, zones=kept, **given)

    def compose(self, source: int, settings: InlineVideoState) -> bytes:
        wire, commands = schema_root("h605c"), schema_root("standard_commands")
        root = wire.Write()
        root.header = schema_root("framing").Prefix.command
        root.body = child(wire.CommandWrite, root)
        root.body.opcode = wire.CommandOp.multi
        multi = root.body.body = child(wire.Multi, root.body)
        multi.sub = commands.MultiSub.video
        video = multi.sub_body = child(wire.InlineZoneVideoSelector, multi)
        video.submode = settings.submode
        video.source = schema_root("selectors").VideoSource(source)
        video.saturation = settings.saturation
        video.sound_effects = int(settings.sound_effects)
        video.softness = settings.softness
        video.zones = list(settings.zones)
        return serialize_frame(root)

    def fields(self, settings: InlineVideoState) -> Mapping[str, object]:
        return {_FIELD: settings.as_read}


def _observe(reply: Any) -> Mapping[str, object]:
    state = InlineVideoState(
        reply.submode, int(reply.source), reply.saturation, reply.sound_effects == 1, reply.softness, tuple(reply.zones)
    )
    return {_FIELD: state.as_read}


def video(*, three_styles: bool, zones: bool) -> VideoContract:
    captures = THREE_STYLES if three_styles else TWO_REGIONS
    return VideoContract(
        observe=_observe,
        levels=(1, 100),
        authoring=VideoSettings(whole_screen=False, saturation=50, sound_effects=False, softness=50, brightness=50),
        fresh=InlineVideo(captures, zones),
        captures=captures,
        areas=None,
        brightness=None,
        partial_edits=True,
    )


_GAINS = tuple(
    WhiteBalanceGains(red, blue)
    for red, blue in (
        (5, 21),
        (5, 18),
        (6, 18),
        (6, 15),
        (7, 13),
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
WHITE_BALANCE = WhiteBalanceSteps(
    _GAINS,
    adjustable=True,
    start=13,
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
