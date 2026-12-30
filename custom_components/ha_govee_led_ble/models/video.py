"""What a lamp supplies for its video mode and the settings beside it, with tools that several lamps use."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from functools import partial
from typing import Any, ClassVar, cast

from ..protocol.writers import standard_commands, video_settings
from .authoring import Slider
from .status import OnReading, ReadName
from .vocab import (
    BlankDetection,
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Evidence,
    VideoMode,
    VideoSetting,
    VideoSettings,
    WhiteBalanceGains,
)

VIDEO_ZONES = ("left", "top", "right", "bottom")  # in wire order


@dataclass(frozen=True)
class VideoRequest:
    """What a video mode is asked to change; a setting left None is not."""

    mode: str
    whole_screen: bool | int | None = None
    saturation: int | None = None
    sound_effects: bool | None = None
    softness: int | None = None
    brightness: int | None = None
    capture: object | None = None  # one of the lamp's own capture choices
    zones: tuple[int | None, ...] | None = None  # levels its mode command carries


class FreshVideo(ABC):
    """For a command that repeats every setting: an edit starts from the mode the lamp reports now."""

    takes_zones: ClassVar[bool]  # its mode command carries the zone levels

    @abstractmethod
    def read(self, source: int, fields: Mapping[str, object]) -> Any | None:
        """The settings a command may repeat from a reply, if it is usable."""

    @abstractmethod
    def first(self, source: int) -> Any:
        """What the mode starts with when the lamp has not shown its settings."""

    @abstractmethod
    def first_capture(self) -> object:
        """The capture choice that `first` sends."""

    def enter(self, source: int, last: Any | None, *, same_lamp: bool, draft: bool) -> Any | None:
        """What a request starts from while another mode runs; it fills the settings the request leaves out.
        None for a draft, which must bring every setting."""
        return None if draft else self.first(source)

    @abstractmethod
    def check(self, asked: VideoRequest) -> None:
        """Refuse what this lamp's mode command cannot carry."""

    @abstractmethod
    def edit(self, source: int, asked: VideoRequest, current: Any | None) -> Any:
        """The settings to send, or ValueError when an omitted one is unknown."""

    @abstractmethod
    def compose(self, source: int, settings: Any) -> bytes: ...

    @abstractmethod
    def fields(self, settings: Any) -> Mapping[str, object]:
        """What the reply must show afterwards."""


@dataclass(frozen=True)
class Captures:
    """The picture areas or styles a lamp offers in place of a full or part screen."""

    choices: tuple[tuple[str, object], ...]
    title: str
    label: str
    partial: bool
    start: str = field(kw_only=True)  # the choice Studio starts from
    labels: Mapping[str, str] = field(kw_only=True)  # the name of each choice

    def __post_init__(self) -> None:
        names = {name for name, _value in self.choices}
        if self.labels.keys() != names:
            raise ValueError("captures name each choice")
        if self.start not in names:
            raise ValueError(f"the starting capture choice {self.start!r} is not offered")

    @property
    def start_value(self) -> object:
        return dict(self.choices)[self.start]


@dataclass(frozen=True)
class AreaNames:
    """The names of the full or part screen choice, on a lamp with no captures of its own."""

    title: str
    label: str
    whole: str
    part: str


@dataclass(frozen=True, kw_only=True)
class VideoNames:
    """What the lamp calls each video setting; None for one it does not offer."""

    saturation: str
    sound_effects: str | None
    softness: str | None
    relative_brightness: str | None  # the edges' levels
    whole_relative_brightness: str | None  # the one level for the whole strip
    white_balance: str | None
    blank_screen: str | None
    black_border: str | None
    edges: tuple[str, str, str, str] | None  # each edge, in wire order, where they are set apart


@dataclass(frozen=True)
class VideoNumber:
    key: str
    label: str
    default: int
    minimum: int
    maximum: int
    choices: tuple[int, ...] = ()  # the only values offered between the limits

    @property
    def control(self) -> dict[str, Any]:
        if self.choices:
            options = [{"value": value, "label": str(value)} for value in self.choices]
            return {"kind": "select", "default": self.default, "options": options}
        return {"kind": "number", "min": self.minimum, "max": self.maximum, "default": self.default}

    def accepts(self, value: object) -> bool:
        return type(value) is int and self.minimum <= value <= self.maximum and value in (self.choices or (value,))


@dataclass(frozen=True)
class VideoSwitch:
    key: str
    label: str
    default: bool

    @property
    def control(self) -> dict[str, Any]:
        return {"kind": "switch", "default": self.default}

    def accepts(self, value: object) -> bool:
        return type(value) is bool


@dataclass(frozen=True)
class VideoControl:
    """A display register a lamp adds to its profiles.  Its value is one setting, or a tuple in field order."""

    read: ReadName
    label: str
    fields: tuple[VideoNumber | VideoSwitch, ...]
    encode: Callable[[Any], bytes]
    partial: bool  # a profile may leave it alone
    evidence: Evidence = field(kw_only=True)

    def accepts(self, value: object) -> bool:
        values = value if isinstance(value, tuple) else (value,)
        return len(values) == len(self.fields) and all(
            item.accepts(given) for item, given in zip(self.fields, values, strict=True)
        )


@dataclass(frozen=True)
class VideoContract:
    """How a lamp reads its video mode, writes it, and which values a user may ask for."""

    observe: Callable[[Any], Mapping[str, object]]  # its schema's video reply to fields
    levels: tuple[int, int]  # the saturation, softness and brightness a user may ask for
    authoring: VideoSettings  # what Studio starts from, and what `compose` is given where a request is silent
    compose: Callable[[int, VideoSettings, Mapping[str, object]], bytes] | None = None
    fresh: FreshVideo | None = None
    partial_edits: bool = field(kw_only=True)  # an edit may bring only some settings
    captures: Captures | None = None
    areas: AreaNames | None = field(kw_only=True)  # the full and part screen, where there are no captures
    brightness: Slider | None = field(kw_only=True)  # the whole-strip level in the mode command, where it has one
    confirms: tuple[str, ...] = ()  # settings the mode reply must match
    carried: tuple[str, ...] = ()  # further reported fields the command repeats
    apart: tuple[VideoControl, ...] = ()  # settings kept in a register of their own, named by its field

    def __post_init__(self) -> None:
        if (self.captures is None) != (self.areas is not None):
            raise ValueError("a video contract names its capture areas, or the captures it offers in their place")
        if self.captures and self.fresh and self.fresh.first_capture() != self.captures.start_value:
            raise ValueError("Studio and the mode command start on different captures")

    @property
    def moved(self) -> dict[str, ReadName]:
        return {item.key: control.read for control in self.apart for item in control.fields}


class WhiteBalance(ABC):
    """A lamp's cool-to-warm calibration scale."""

    setting: ClassVar[str]  # the display setting that holds it
    evidence: Evidence
    adjustable: bool

    @property
    @abstractmethod
    def positions(self) -> range: ...

    @property
    @abstractmethod
    def control(self) -> dict[str, Any]: ...

    @abstractmethod
    def encode(self, position: int) -> bytes: ...

    @abstractmethod
    def observe(self, payload: Any) -> int | None: ...


@dataclass(frozen=True)
class WhiteBalanceSteps(WhiteBalance):
    """Positions the lamp keeps as red and blue gains."""

    setting: ClassVar[str] = "white_balance"
    gains: tuple[WhiteBalanceGains, ...]
    adjustable: bool
    evidence: Evidence = field(kw_only=True)
    start: int = field(kw_only=True)  # the position Studio starts from
    end_labels: tuple[str, str] = field(kw_only=True)  # the first and last position

    def __post_init__(self) -> None:
        if self.start not in self.positions:
            raise ValueError("the starting white balance is off the scale")

    @property
    def positions(self) -> range:
        return range(1, len(self.gains) + 1)

    @property
    def control(self) -> dict[str, Any]:
        return {"default": self.start, "endpoints": list(self.end_labels)}

    def encode(self, position: int) -> bytes:
        return video_settings.white_balance(*self.gains[position - 1])

    def observe(self, payload: Any) -> int | None:
        """Gains the lamp chose itself, or off its scale, have no position."""
        gains = (payload.current.red, payload.current.blue)
        return self.gains.index(gains) + 1 if payload.current.manual and gains in self.gains else None


@dataclass(frozen=True)
class WhiteBalanceScale(WhiteBalance):
    """A position the lamp takes and reports itself."""

    setting: ClassVar[str] = "white_balance_position"
    scale: range
    adjustable: bool
    evidence: Evidence = field(kw_only=True)
    start: int | None = field(kw_only=True)  # the position Studio starts from; None: it starts with none chosen

    def __post_init__(self) -> None:
        if self.start is not None and self.start not in self.positions:
            raise ValueError("the starting white balance is off the scale")

    @property
    def positions(self) -> range:
        return self.scale

    @property
    def control(self) -> dict[str, Any]:
        return {"default": self.start}

    def encode(self, position: int) -> bytes:
        return video_settings.white_balance_position(position)

    def observe(self, payload: Any) -> int | None:
        return payload.position if payload.position in self.positions else None


@dataclass(frozen=True)
class _TimedBlankScreen:
    """A class, not a partial, so that two identities with the same timers compare equal."""

    timers: BlankScreenTimerChoices

    def __call__(self, enabled: bool, policy: BlankScreenPolicy) -> bytes:
        return video_settings.blank_screen(
            enabled,
            policy.detection,
            self.timers.low_brightness_sent.of(policy.low_brightness_seconds),
            self.timers.same_tone_sent.of(policy.same_tone_seconds),
        )


@dataclass(frozen=True)
class BlankScreenControl:
    policy: BlankScreenPolicy  # sent when a profile names none
    timers: BlankScreenTimerChoices | None = None  # None: it takes one delay instead
    delay: VideoNumber | None = None  # one delay in place of a detection and its timers
    encode: Callable[[bool, BlankScreenPolicy], bytes] = field(kw_only=True)
    is_on: OnReading = field(kw_only=True)
    evidence: Evidence = field(kw_only=True)
    start: bool = field(kw_only=True)  # whether Studio starts with it on


@dataclass(frozen=True)
class BlackBorderControl:
    is_on: OnReading = field(kw_only=True)
    evidence: Evidence = field(kw_only=True)
    start: bool = field(kw_only=True)  # whether Studio starts with it on


@dataclass(frozen=True)
class WholeBrightness:
    """The one level for the whole strip, kept in a register."""

    editor: Slider
    evidence: Evidence = field(kw_only=True)


def timed_blank_screen(
    detection: BlankDetection,
    low_brightness: int,
    same_tone: int,
    timers: BlankScreenTimerChoices,
    *,
    is_on: OnReading,
    evidence: Evidence,
    start: bool,
) -> BlankScreenControl:
    """The blank-screen policy the lamp starts with, and the delay for each detection."""
    policy = BlankScreenPolicy(detection.code, low_brightness, same_tone)
    if policy.detection not in {detection.code for detection in timers.detections}:
        raise ValueError("the default blank-screen detection is not offered")
    encode = _TimedBlankScreen(timers)
    return BlankScreenControl(policy, timers, encode=encode, is_on=is_on, evidence=evidence, start=start)


@dataclass(frozen=True)
class Video:
    """The video settings one resolved lamp offers."""

    modes: tuple[VideoMode, ...]
    contract: VideoContract
    names: VideoNames = field(kw_only=True)
    white_balance: WhiteBalance | None = None
    blank_screen: BlankScreenControl | None = None
    black_border: BlackBorderControl | None = field(kw_only=True)
    sound_effects: bool = field(kw_only=True)
    mode_settings: frozenset[VideoSetting] = field(kw_only=True)
    registers: frozenset[VideoSetting] = frozenset()
    whole_brightness: Slider | None = None  # the whole-strip level kept in a register
    controls: tuple[VideoControl, ...] = ()
    preserve_edge_pair: bool = field(kw_only=True)
    edge_editor: Slider | None = None

    @property
    def fresh(self) -> FreshVideo | None:
        return self.contract.fresh

    @property
    def inline_zones(self) -> bool:
        return self.fresh is not None and self.fresh.takes_zones


@dataclass(frozen=True)
class PictureSettings:
    capture: object
    saturation: int
    sound_effects: bool
    softness: int


@dataclass(frozen=True)
class PictureVideo(FreshVideo):
    """A mode command that repeats one capture setting, saturation and sound."""

    takes_zones: ClassVar[bool] = False
    capture: str  # the request field that names it
    reported: str  # the reply field that shows it
    start: object
    start_level: int  # saturation and softness before the lamp has shown its own
    start_sound: bool  # sound effects, likewise
    levels: tuple[int, int]
    writer: Callable[[int, PictureSettings], bytes]
    remembers: bool  # returning to video resumes the settings the lamp last showed

    def _usable(self, *values: object) -> PictureSettings | None:
        capture, saturation, sound_effects, softness = values
        if type(capture) is not type(self.start) or type(sound_effects) is not bool:
            return None
        low, high = self.levels
        if any(type(value) is not int or not low <= value <= high for value in (saturation, softness)):
            return None
        return PictureSettings(capture, cast(int, saturation), sound_effects, cast(int, softness))

    def read(self, source: int, fields: Mapping[str, object]) -> PictureSettings | None:
        return self._usable(*(fields.get(key) for key in (self.reported, "saturation", "sound_effects", "softness")))

    def first_capture(self) -> object:
        return self.start

    def first(self, source: int) -> PictureSettings:
        return PictureSettings(self.start, self.start_level, self.start_sound, self.start_level)

    def enter(self, source: int, last: Any | None, *, same_lamp: bool, draft: bool) -> PictureSettings | None:
        if draft:
            return None
        return last if self.remembers and last is not None and same_lamp else self.first(source)

    def check(self, asked: VideoRequest) -> None:
        other = {"whole_screen", "capture"} - {self.capture}
        if asked.zones is not None or any(getattr(asked, name) is not None for name in other):
            raise ValueError("this video layout does not support that capture area or inline-zone field")
        capture = getattr(asked, self.capture)
        if capture is not None and type(capture) is not type(self.start):
            raise ValueError("invalid picture style")

    def edit(self, source: int, asked: VideoRequest, current: PictureSettings | None) -> PictureSettings:
        given = {
            "capture": getattr(asked, self.capture),
            "saturation": asked.saturation,
            "sound_effects": asked.sound_effects,
            "softness": asked.softness,
        }
        given = {name: value for name, value in given.items() if value is not None}
        if current is not None:
            return replace(current, **given)
        if len(given) < len(PictureSettings.__dataclass_fields__):
            raise ValueError("partial video settings need a fresh usable current mode")
        return PictureSettings(**given)

    def compose(self, source: int, settings: PictureSettings) -> bytes:
        return self.writer(source, settings)

    def fields(self, settings: PictureSettings) -> Mapping[str, object]:
        return {
            self.reported: settings.capture,
            "saturation": settings.saturation,
            "sound_effects": settings.sound_effects,
            "softness": settings.softness,
        }


def observe_picture(reply: Any, levels: tuple[int, int], sound_is_on: OnReading) -> dict[str, object]:
    """The settings every picture reply shares, its saturation held within the lamp's levels."""
    low, high = levels
    return {
        "saturation": min(high, max(low, int(reply.saturation))),
        "sound_effects": sound_is_on(reply.sound_effects),
        "softness": int(reply.softness),
    }


def _observe_region(levels: tuple[int, int], sound_is_on: OnReading, reply: Any) -> Mapping[str, object]:
    return {
        **observe_picture(reply, levels, sound_is_on),
        "capture_raw": int(reply.capture_region),
        "whole_screen": bool(reply.whole_screen),
    }


def _region(source: int, settings: PictureSettings) -> bytes:
    return standard_commands.picture_capture_video_selector(
        source,
        whole_screen=bool(settings.capture),
        saturation=settings.saturation,
        sound_effects=settings.sound_effects,
        softness=settings.softness,
    )


def capture_region_video(
    *,
    levels: tuple[int, int],
    start: VideoSettings,
    whole_screen: bool,
    start_level: int,
    start_sound: bool,
    remembers: bool,
    areas: AreaNames,
    partial_edits: bool,
    sound_is_on: OnReading,
) -> VideoContract:
    """Movie or Game, with a separate full or part capture region."""
    return VideoContract(
        observe=partial(_observe_region, levels, sound_is_on),
        levels=levels,
        authoring=start,
        fresh=PictureVideo(
            "whole_screen", "whole_screen", whole_screen, start_level, start_sound, levels, _region, remembers
        ),
        areas=areas,
        brightness=None,
        partial_edits=partial_edits,
    )
