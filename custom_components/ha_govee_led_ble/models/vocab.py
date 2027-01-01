"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Mapping
from dataclasses import KW_ONLY, dataclass, field, replace
from enum import StrEnum
from typing import Literal, NamedTuple, Protocol

from ..protocol.advertisement import ProtocolId
from ..protocol.converters import (
    RGB_WHITE,
    BarMask,
    KelvinRange,
)
from ..protocol.transport import Transfer
from ..protocol.writers.counted_palette_music import CountedPaletteMusic
from ..protocol.writers.cut_length import CutLength
from ..protocol.writers.effect_bodies import (
    QuantitySelection,
    RandomSelection,
    Subtype,
)
from .authoring import (
    PAINT_BREATHE,
    PAINT_CLOCKWISE,
    PAINT_COUNTER_CLOCKWISE,
    PAINT_CYCLE,
    PAINT_GRADIENT,
    PAINT_TWINKLE,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    OwnPaletteFamily,
    PaintSpec,
    PaintStyle,
    PaletteDesign,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
    Slider,
)
from .capabilities import Capability
from .effects import (
    EffectKind,
    EffectName,
    EffectRoute,
    NativeEffects,
    NativeFamily,
    NativePreset,
    SceneDirections,
    Start,
)
from .geometry import Geometry, SectionLayout
from .layered_presets import (
    LayeredAreaSpec,
    LayeredMovementSpec,
    LayeredPreset,
    brightness_block,
    preset_layer,
)
from .music import (
    BLACK,
    BLUE,
    CYAN,
    EVERY_EFFECT,
    GREEN,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    ORANGE,
    RED,
    VIOLET,
    YELLOW,
    CarryOver,
    FloorMusicCode,
    Mode0cMusicCode,
    Music,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Repeated,
    Rgb,
    Span,
    calm_by_default,
)
from .music_effects import (
    PianoKeyCount,
    SeparationGradient,
    counted_palette,
    day_and_night,
    fountain,
    hopping,
    panel_effect,
    piano_keys,
    separation,
)
from .music_replies import (
    BarColours,
    described_music,
    every_colour_inline,
    single_music,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
)
from .part_status import individual_switches
from .scenes import Scenes
from .static_colour import (
    StaticColour,
    colour_from_mode_reply,
    colour_from_mode_reply_not_mode_0b,
    colour_from_section_pages,
    colour_from_section_pages_not_mode_0b,
    exactly,
    flagged,
    flagged_or_lowest,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    send_whole,
    send_whole_preview_in_direct,
    send_whole_temperature_flag,
    signed,
    white_by_bar,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
    white_swatch_sent_with_kelvin,
)
from .status import (
    COUNT_READS,
    IDENTITY_READS,
    READ_BY_NAME,
    Clock,
    ConnectRead,
    Pacing,
    PolledRead,
    Read,
    ReadName,
)
from .upload_terms import LayeredReply, UploadTerms

NATIVE_BODY_SUBTYPE = Subtype.native_layers


class VideoSetting(StrEnum):
    """What a video profile may set besides its mode; values are Studio's control names."""

    CAPTURE_REGION = "capture_region"
    SATURATION = "saturation"
    SOUND_EFFECTS = "sound_effects"
    WHITE_BALANCE = "white_balance"
    RELATIVE_BRIGHTNESS = "relative_brightness"
    BLANK_SCREEN = "blank_screen"
    WHOLE_RELATIVE_BRIGHTNESS = "whole_relative_brightness"
    BLACK_BORDER = "black_border"


class Register(StrEnum):
    """A one-value setting that shared code names."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    GRADUAL = "gradual"  # colours blend between sections
    CURRENT_LIMIT = "current_limit"
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    CONFIGURED_STRINGS = "configured_strings"


class Control(StrEnum):
    """A configuration or diagnostic control that shared code names."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    GRADUAL = "gradual"
    CURRENT_LIMIT = "current_limit"
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    CAMERA_STATUS = "camera_status"
    LIGHT_COUNT = "light_count"
    CONFIGURED_STRINGS = "configured_strings"
    BULB_COUNT = "bulb_count"  # configured strings of one bulb each, for sets of mixed-length strings


STRING_COUNTS = frozenset({Control.CONFIGURED_STRINGS, Control.BULB_COUNT})

type RegisterName = str  # a setting the lamp keeps, written and read back by the same code
type ControlName = str  # an entity's translation key and unique-ID suffix


@dataclass(frozen=True)
class SwitchSpec:
    register: RegisterName
    visible_default: bool = field(kw_only=True)
    reported_in: ReadName = field(kw_only=True)  # the reply that carries it
    registered_as: str | None = None  # the entity's lasting ID, where it is not the control's name

    @property
    def read(self) -> ReadName:
        return self.reported_in


@dataclass(frozen=True)
class SelectSpec:
    register: RegisterName
    options: tuple[tuple[str, int], ...]
    _: KW_ONLY
    title: str  # the translation key of its name and options
    visible_default: bool
    enabled_default: bool
    reported_in: ReadName = field(kw_only=True)  # the reply that carries it
    unlisted: Callable[[int], str] | None = None  # names a reported value with no option; None: shown as unknown

    @property
    def read(self) -> ReadName:
        return self.reported_in


@dataclass(frozen=True)
class SensorSpec:
    read: ReadName
    options: tuple[str, ...]
    enabled_default: bool = field(kw_only=True)
    state: Callable[..., str | None] | None = None  # the option a value stands for, where it is not one itself
    held: tuple[str, ...] = ()  # further held values the option depends on, passed to `state` after the value
    attributes: Callable[[object], Mapping[str, object] | None] | None = None
    unread: str | None = None  # the option shown until a reply names one, and for a status it does not name


@dataclass(frozen=True)
class NumberSpec:
    read: ReadName
    _: KW_ONLY
    enabled_default: bool
    register: RegisterName | None = None
    bounds: tuple[int, int] | None = None


@dataclass(frozen=True)
class LevelSwitchSpec:
    """A switch and its level, in one setting that takes `enabled` and `level`."""

    read: ReadName
    enabled_field: str
    level_field: str
    bounds: tuple[int, int]


type ControlSpec = SwitchSpec | SelectSpec | SensorSpec | NumberSpec | LevelSwitchSpec


DISPLAY_SETTING_READS = frozenset(
    {
        Read.WHITE_BALANCE,
        Read.BLANK_SCREEN,
        Read.BLACK_BORDER,
        Read.WHOLE_RELATIVE_BRIGHTNESS,
    }
)
VIDEO_SETTING_READS = {
    VideoSetting.WHITE_BALANCE: Read.WHITE_BALANCE,
    VideoSetting.RELATIVE_BRIGHTNESS: Read.RELATIVE_BRIGHTNESS,
    VideoSetting.BLANK_SCREEN: Read.BLANK_SCREEN,
    VideoSetting.WHOLE_RELATIVE_BRIGHTNESS: Read.WHOLE_RELATIVE_BRIGHTNESS,
    VideoSetting.BLACK_BORDER: Read.BLACK_BORDER,
}


ACK: Literal["ack"] = "ack"
# What confirms a capability: an acknowledged write (write-only capabilities), or a fresh reply to a read.
type Evidence = Literal["ack"] | ReadName


@dataclass(frozen=True)
class Writers:
    """Writers selected by the resolved product."""

    power: Callable[[bool], bytes]
    brightness: Callable[[int], bytes]
    music_selector: Callable[..., bytes] | None  # None: it has no music
    part_enable: Callable[[int, bool], bytes] | None  # None: no switch of its own for each part
    part_mask: Callable[[int], bytes] | None  # None: no command that switches the parts together


@dataclass(frozen=True)
class StandardCommands:
    """Command axis: the standard "33" frame and its selectors."""

    whites: KelvinRange | None  # None: it has no white control
    brightness: Callable[[int], int]  # a percentage to what the frame carries
    writers: Writers
    direct_rgb: Rgb | None
    brightness_groups: tuple[tuple[int, ...], ...]  # selecting one section dims its entire group
    kelvin_groups: tuple[tuple[int, ...], ...]

    @property
    def kelvin(self) -> KelvinRange:
        if self.whites is None:
            raise ValueError("the lamp has no white control")
        return self.whites

    @property
    def kelvin_direct_rgb(self) -> Rgb:
        if self.direct_rgb is None:
            raise ValueError("the lamp has no white control")
        return self.direct_rgb


_PART_MASK_WIDTH = 8


class _SwitchPosition(Protocol):
    @property
    def enable(self) -> int: ...


def part_mask_bits(parts: tuple[_SwitchPosition, ...]) -> int:
    indices = [part.enable for part in parts]
    if not indices or len(set(indices)) != len(indices) or any(not 0 <= index < _PART_MASK_WIDTH for index in indices):
        raise ValueError("combined parts need distinct bit positions in one byte")
    return sum(1 << index for index in indices)


@dataclass(frozen=True)
class VideoMode:
    slug: str
    source: int
    label: str  # what the lamp's camera picture is treated as


@dataclass(frozen=True)
class VideoSettings:
    """What a video mode command carries besides its source."""

    whole_screen: bool | int  # a number only where the lamp reported something other than 0 or 1
    saturation: int
    sound_effects: bool
    softness: int
    brightness: int


@dataclass(frozen=True)
class BlankScreenPolicy:
    """When the lamp treats the screen as blank: by low brightness (1) or a single tone (2), each after its delay."""

    detection: int
    low_brightness_seconds: int
    same_tone_seconds: int


class SentDelay(NamedTuple):
    """The delays in seconds a lamp is sent; any other is replaced on the way out."""

    low: int
    high: int
    otherwise: int

    def of(self, seconds: int) -> int:
        return seconds if self.low <= seconds <= self.high else self.otherwise


class BlankDetection(NamedTuple):
    """One way of telling that the screen is blank: its number in the policy, its name and its delay's name."""

    code: int
    label: str
    delay_label: str


class BlankScreenTimerChoices(NamedTuple):
    """What an explicit edit offers: the detections, and the delays in seconds, which are not limits on the register."""

    detections: tuple[BlankDetection, ...]
    low_brightness: tuple[int, ...]
    same_tone: tuple[int, ...]
    low_brightness_sent: SentDelay
    same_tone_sent: SentDelay


class WhiteBalanceGains(NamedTuple):
    """One position on a camera lamp's cool-to-warm white-balance calibration scale."""

    red: int
    blue: int


__all__ = [
    "ACK",
    "BLACK",
    "BLUE",
    "COUNT_READS",
    "CYAN",
    "DISPLAY_SETTING_READS",
    "EVERY_EFFECT",
    "GREEN",
    "IDENTITY_READS",
    "KEPT",
    "NATIVE_BODY_SUBTYPE",
    "NO_COLOUR",
    "NO_EFFECT",
    "ORANGE",
    "PAINT_BREATHE",
    "PAINT_CLOCKWISE",
    "PAINT_COUNTER_CLOCKWISE",
    "PAINT_CYCLE",
    "PAINT_GRADIENT",
    "PAINT_TWINKLE",
    "PALETTE_BLINKING",
    "PALETTE_CHASE",
    "PALETTE_FADE",
    "PALETTE_FLOW",
    "PALETTE_JUMPING",
    "PALETTE_MARQUEE",
    "PALETTE_STREAM",
    "READ_BY_NAME",
    "RED",
    "RGB_WHITE",
    "STRING_COUNTS",
    "VIOLET",
    "YELLOW",
    "BarColours",
    "BarMask",
    "BlankDetection",
    "BlankScreenTimerChoices",
    "Capability",
    "CarryOver",
    "Clock",
    "ConnectRead",
    "Control",
    "ControlName",
    "ControlSpec",
    "CountedPaletteMusic",
    "CutLength",
    "EffectKind",
    "EffectName",
    "EffectRoute",
    "Evidence",
    "FloorMusicCode",
    "Geometry",
    "KelvinRange",
    "LayeredAreaSpec",
    "LayeredMovementSpec",
    "LayeredPreset",
    "LayeredReply",
    "Mode0cMusicCode",
    "Music",
    "MusicCode",
    "MusicMode",
    "MusicParameterSpec",
    "MusicPreset",
    "NativeEffects",
    "NativeFamily",
    "NativePreset",
    "NumberSpec",
    "OwnPaletteFamily",
    "Pacing",
    "PaintSpec",
    "PaintStyle",
    "PaletteDesign",
    "PaletteFamily",
    "PaletteSpec",
    "PaletteSubstyle",
    "PianoKeyCount",
    "PolledRead",
    "ProtocolId",
    "QuantitySelection",
    "RandomSelection",
    "Read",
    "ReadName",
    "Register",
    "RegisterName",
    "Repeated",
    "Rgb",
    "SceneDirections",
    "Scenes",
    "SectionLayout",
    "SelectSpec",
    "SensorSpec",
    "SentDelay",
    "SeparationGradient",
    "Slider",
    "Span",
    "StandardCommands",
    "Start",
    "StaticColour",
    "SwitchSpec",
    "Transfer",
    "UploadTerms",
    "VideoSetting",
    "VideoSettings",
    "WhiteBalanceGains",
    "Writers",
    "brightness_block",
    "calm_by_default",
    "colour_from_mode_reply",
    "colour_from_mode_reply_not_mode_0b",
    "colour_from_section_pages",
    "colour_from_section_pages_not_mode_0b",
    "counted_palette",
    "day_and_night",
    "described_music",
    "every_colour_inline",
    "exactly",
    "flagged",
    "flagged_or_lowest",
    "fountain",
    "hopping",
    "individual_switches",
    "panel_effect",
    "piano_keys",
    "preset_layer",
    "replace",
    "send_section_rgb",
    "send_section_rgb_and_kelvin",
    "send_whole",
    "send_whole_preview_in_direct",
    "send_whole_temperature_flag",
    "separation",
    "signed",
    "single_music",
    "style_and_sensitivity",
    "style_by_code",
    "style_by_flag",
    "styled_music",
    "white_by_bar",
    "white_or_its_reported_rgb",
    "white_swatch_sent_as_kelvin",
    "white_swatch_sent_with_kelvin",
]
