"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Mapping
from dataclasses import KW_ONLY, dataclass, replace
from enum import StrEnum
from types import MappingProxyType
from typing import Literal, NamedTuple, Protocol

from ..protocol.advertisement import ProtocolId
from ..protocol.converters import (
    RGB_WHITE,
    BarMask,
    KelvinRange,
    brightness_percent,
)
from ..protocol.transport import Transfer
from ..protocol.writers import (
    early_commands,
    parts,
    standard_commands,
    standard_queries,
)
from ..protocol.writers import light_count as _light_count
from ..protocol.writers.counted_palette_music import CountedPaletteMusic
from ..protocol.writers.effect_bodies import (
    QuantitySelection,
    RandomSelection,
    Subtype,
)
from .authoring import (
    BACKLIGHT_PALETTE,
    EARLY_STRIP_FOUR_COLOURS,
    EARLY_STRIP_PALETTE,
    FLOOR_LAMP_PALETTE,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_STREAM,
    STANDARD_PALETTE,
    STRIP_NON_MUSIC_FAMILIES,
    WHOLE_BASIC_PALETTE,
    WHOLE_LIGHT_PALETTE,
    OwnPaletteFamily,
    PaintSpec,
    PaintStyle,
    PaletteDesign,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from .capabilities import Capability
from .effects import (
    EffectKind,
    EffectRoute,
    NativeEffects,
    NativeFamily,
    NativePreset,
    Start,
    native_body_kind,
)
from .geometry import Geometry, SectionLayout
from .identity import ProtocolConflictError
from .layer_patterns import BULB_RIBBON, bulb_spin_layers, rgbic_layers_with_variants
from .layered_presets import (
    DEFAULT_BLANK_LAYER,
    LayeredAreaSpec,
    LayeredMovementSpec,
    LayeredPreset,
    LayeredReply,
    rgbic_layers,
)
from .layered_presets import _brightness as brightness_block
from .layered_presets import _layer as preset_layer
from .music import (
    BLUE,
    CYAN,
    DYNAMIC_AND_SOFT,
    GREEN,
    MASKED_MUSIC_MODES,
    MUSIC_PALETTE,
    MUSIC_PALETTE_MAX,
    NO_COLOUR,
    ORANGE,
    PLAIN_MUSIC_MODES,
    RED,
    STANDARD_MUSIC_MODES,
    VIOLET,
    YELLOW,
    EarlyMusicCode,
    FloorMusicCode,
    Music,
    MusicCode,
    MusicMode,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
)
from .music_effects import (
    BLOOM,
    ENERGETIC_WITH_PALETTE,
    GRAFFITI,
    SHINY,
    SPRAWL,
    SeparationGradient,
    capped_day_and_night,
    capped_piano_keys,
    counted_palette,
    day_and_night_by_speed,
    fountain,
    hopping,
    panel_effect,
    scaled_day_and_night,
    scaled_piano_keys,
    sensitivity_alone,
    separation,
)
from .music_replies import (
    described_music,
    every_colour_inline,
    single_music,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
)
from .normal_presets import normal_layers
from .part_status import INDIVIDUAL_SWITCHES
from .scenes import RGBIC_LOCAL_SCENES, Scenes
from .static_colour import (
    StaticColour,
    exactly,
    flagged,
    on_pages,
    on_pages_unless_early,
    or_as_tint,
    send_masked_sections,
    send_sections,
    send_three_per_bulb,
    send_whole,
    send_whole_early,
    send_whole_tinted,
    signed,
    swatch_as_white,
    swatch_with_temperature,
    white_by_bar,
    whole,
    whole_unless_early,
)
from .status import (
    COUNT_READS,
    IDENTITY_READS,
    VERSION_READS,
    Clock,
    ConnectRead,
    Pacing,
    PolledRead,
    Read,
    Reread,
    SectionColour,
)

NATIVE_BODY_SUBTYPE = Subtype.native_layers
EARLY_COMMANDS = early_commands
COLOUR_SEGMENTS = standard_queries.colour_segments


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


# Every video lamp takes these in its mode command; the rest depend on identity.
VIDEO_MODE_SETTINGS = frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION})


class Register(StrEnum):
    """A setting the lamp keeps until told otherwise: one value, written and read back by the same code."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    BRIGHTNESS_MODE = "brightness_mode"
    GRADUAL = "gradual"  # colours blend between sections
    TOUCH_KEY = "touch_key"
    BLUETOOTH_SPEAKER = "bluetooth_speaker"
    SPEAKER_PAIRING = "speaker_pairing"
    PAIRING_SOUND = "pairing_sound"
    PAIRING_EFFECT = "pairing_effect"
    ENERGY_SAVING = "energy_saving"
    INDICATOR_LIGHT = "indicator_light"
    TOUCH_WAKE = "touch_wake"
    CURRENT_LIMIT = "current_limit"
    STRIP_DIRECTION = "strip_direction"
    CURTAIN_DIRECTION = "curtain_direction"
    CAMERA_POSITION = "camera_position"
    CONFIGURED_STRINGS = "configured_strings"
    PROJECTOR_PAIRING = "projector_pairing"
    PAIRING_PROMPT = "pairing_prompt"
    QUIET_START = "quiet_start"
    LOCAL_SOUND_ENABLED = "local_sound_enabled"
    DREAMVIEW_LASER = "dreamview_laser"
    LOCAL_SOUND = "local_sound"
    LOCAL_SOUND_PLAYBACK = "local_sound_playback"
    LOCAL_VOLUME = "local_volume"

    @property
    def read(self) -> Read:
        if self in PROJECTOR_REGISTERS:
            return Read.PARTS
        if self in DEVICE_SWITCHES:
            return Read.TOUCH_KEY
        return Read(self.value)


PROJECTOR_REGISTERS = frozenset(
    {
        Register.PROJECTOR_PAIRING,
        Register.PAIRING_PROMPT,
        Register.QUIET_START,
        Register.LOCAL_SOUND_ENABLED,
        Register.DREAMVIEW_LASER,
        Register.LOCAL_SOUND,
        Register.LOCAL_SOUND_PLAYBACK,
        Register.LOCAL_VOLUME,
    }
)


DEVICE_SWITCHES = frozenset(
    {
        Register.TOUCH_KEY,
        Register.BLUETOOTH_SPEAKER,
        Register.SPEAKER_PAIRING,
        Register.PAIRING_SOUND,
        Register.PAIRING_EFFECT,
        Register.ENERGY_SAVING,
        Register.INDICATOR_LIGHT,
        Register.TOUCH_WAKE,
    }
)


class Control(StrEnum):
    """An approved configuration or diagnostic control; values are entity translation keys and unique-ID suffixes."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    BRIGHTNESS_MODE = "brightness_mode"
    GRADUAL = "gradual"
    TOUCH_KEY = "touch_key"
    BLUETOOTH_SPEAKER = "bluetooth_speaker"
    SPEAKER_PAIRING = "speaker_pairing"
    PAIRING_SOUND = "pairing_sound"
    PAIRING_EFFECT = "pairing_effect"
    ENERGY_SAVING = "energy_saving"
    INDICATOR_LIGHT = "indicator_light"
    TOUCH_WAKE = "touch_wake"
    CURRENT_LIMIT = "current_limit"
    STRIP_DIRECTION = "strip_direction"
    CURTAIN_DIRECTION = "curtain_direction"
    CAMERA_POSITION = "camera_position"
    WHITE_BALANCE_CALIBRATED = "white_balance_calibrated"
    GRADIENT = "gradient"
    CAMERA_STATUS = "camera_status"
    LIGHT_COUNT = "light_count"
    CONFIGURED_STRINGS = "configured_strings"
    LOW_BLUE_LIGHT = "low_blue_light"
    LOGO = "logo"
    PROJECTOR_PAIRING = "projector_pairing"
    PAIRING_PROMPT = "pairing_prompt"
    QUIET_START = "quiet_start"
    LOCAL_SOUND_ENABLED = "local_sound_enabled"
    DREAMVIEW_LASER = "dreamview_laser"
    LOCAL_SOUND = "local_sound"
    LOCAL_SOUND_PLAYBACK = "local_sound_playback"
    LOCAL_VOLUME = "local_volume"


@dataclass(frozen=True)
class SwitchSpec:
    register: Register
    visible_default: bool = True

    @property
    def read(self) -> Read:
        return self.register.read


@dataclass(frozen=True)
class SelectSpec:
    register: Register
    options: tuple[tuple[str, int], ...]
    _: KW_ONLY
    visible_default: bool = True
    enabled_default: bool = True

    @property
    def read(self) -> Read:
        return self.register.read


@dataclass(frozen=True)
class SensorSpec:
    read: Read
    options: tuple[str, ...]


@dataclass(frozen=True)
class NumberSpec:
    read: Read
    _: KW_ONLY
    visible_default: bool = True
    enabled_default: bool = False
    register: Register | None = None
    bounds: tuple[int, int] | None = None


@dataclass(frozen=True)
class LowBlueLightSpec:
    read: Read = Read.LOW_BLUE_LIGHT
    minimum: int = 1
    maximum: int = 100
    default_level: int = 100


type ControlSpec = SwitchSpec | SelectSpec | SensorSpec | NumberSpec | LowBlueLightSpec

_POWER_ON_OFF = 2

INSTALLATION_DIAGRAMS = SelectSpec(
    Register.STRIP_DIRECTION,
    (("diagram_1", 3), ("diagram_2", 4), ("diagram_3", 2), ("diagram_4", 5)),
    enabled_default=False,
)

CONTROL_SPECS: Mapping[Control, ControlSpec] = MappingProxyType(
    {
        Control.PROJECTOR_PAIRING: SwitchSpec(Register.PROJECTOR_PAIRING, visible_default=False),
        Control.PAIRING_PROMPT: SwitchSpec(Register.PAIRING_PROMPT),
        Control.QUIET_START: SwitchSpec(Register.QUIET_START),
        Control.LOCAL_SOUND_ENABLED: SwitchSpec(Register.LOCAL_SOUND_ENABLED),
        Control.DREAMVIEW_LASER: SwitchSpec(Register.DREAMVIEW_LASER),
        Control.LOCAL_SOUND_PLAYBACK: SwitchSpec(Register.LOCAL_SOUND_PLAYBACK),
        Control.LOCAL_VOLUME: NumberSpec(
            Read.PARTS, enabled_default=True, register=Register.LOCAL_VOLUME, bounds=(0, 100)
        ),
        Control.LOCAL_SOUND: SelectSpec(
            Register.LOCAL_SOUND,
            tuple(
                (name, code)
                for code, name in enumerate(
                    (
                        "deep_water",
                        "night_sky",
                        "lullaby",
                        "woodland_birds",
                        "summer_insects",
                        "light_rain",
                        "running_water",
                        "ocean_surf",
                        "fire",
                        "rain_drops",
                        "bird_calls",
                        "waterside_breeze",
                        "wind",
                        "calm",
                        "upbeat",
                        "night_music",
                        "clock",
                        "train",
                    ),
                    1,
                )
            ),
        ),
        Control.POWER_ON_BEHAVIOUR: SelectSpec(
            Register.POWER_ON_BEHAVIOUR,
            (("previous", 0), ("on", 1), ("off", _POWER_ON_OFF)),
            visible_default=False,
        ),
        Control.BRIGHTNESS_MODE: SelectSpec(Register.BRIGHTNESS_MODE, (("fixed", 1), ("smart", 2))),
        Control.GRADUAL: SwitchSpec(Register.GRADUAL),
        Control.TOUCH_KEY: SwitchSpec(Register.TOUCH_KEY),
        Control.BLUETOOTH_SPEAKER: SwitchSpec(Register.BLUETOOTH_SPEAKER),
        Control.SPEAKER_PAIRING: SwitchSpec(Register.SPEAKER_PAIRING, visible_default=False),
        Control.PAIRING_SOUND: SwitchSpec(Register.PAIRING_SOUND, visible_default=False),
        Control.PAIRING_EFFECT: SwitchSpec(Register.PAIRING_EFFECT, visible_default=False),
        Control.ENERGY_SAVING: SwitchSpec(Register.ENERGY_SAVING),
        Control.INDICATOR_LIGHT: SwitchSpec(Register.INDICATOR_LIGHT, visible_default=False),
        Control.TOUCH_WAKE: SwitchSpec(Register.TOUCH_WAKE, visible_default=False),
        Control.CURRENT_LIMIT: SwitchSpec(Register.CURRENT_LIMIT),
        Control.CURTAIN_DIRECTION: SelectSpec(
            Register.CURTAIN_DIRECTION,
            (("right", 0), ("left", 1)),
            enabled_default=False,
        ),
        Control.STRIP_DIRECTION: SelectSpec(
            Register.STRIP_DIRECTION,
            (("clockwise", 0), ("anticlockwise", 1)),
            enabled_default=False,
        ),
        Control.CAMERA_POSITION: SelectSpec(
            Register.CAMERA_POSITION,
            (("top", 0), ("bottom", 1)),
            enabled_default=False,
        ),
        Control.GRADIENT: SelectSpec(
            Register.GRADUAL,
            (("off", 0), ("on", 1)),
            enabled_default=False,
        ),
        Control.WHITE_BALANCE_CALIBRATED: SensorSpec(Read.WHITE_BALANCE_CALIBRATED, ("calibrated", "not_calibrated")),
        Control.CAMERA_STATUS: SensorSpec(
            Read.CAMERA_STATUS,
            ("absent", "healthy", "incompatible", "unknown"),
        ),
        Control.LIGHT_COUNT: NumberSpec(Read.PHYSICAL_IC_COUNT, enabled_default=False),
        Control.LOW_BLUE_LIGHT: LowBlueLightSpec(),
        Control.LOGO: SensorSpec(Read.LOGO, ("auto", "custom")),
        Control.CONFIGURED_STRINGS: SelectSpec(
            Register.CONFIGURED_STRINGS, tuple((str(count), count) for count in range(1, 10))
        ),
    }
)


# In the reference's order: settings, then the members' connections and brightness.
DREAMVIEW_READS = (
    Read.DREAMVIEW_SATURATION,
    Read.DREAMVIEW_SAMPLE,
    Read.DREAMVIEW_SAME_BRIGHTNESS,
    Read.DREAMVIEW_SOUND,
    Read.DREAMVIEW,
    Read.DREAMVIEW_MEMBERS,
    Read.DREAMVIEW_BRIGHTNESS,
)
DISPLAY_SETTING_READS = frozenset(
    {
        Read.WHITE_BALANCE,
        Read.BLANK_SCREEN,
        Read.BLACK_BORDER,
        Read.WHITE_BALANCE_CALIBRATED,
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
type Evidence = Literal["ack"] | Read

# How a standard lamp confirms each capability; a model names only where it differs.
STANDARD_CONFIRM: Mapping[Capability | EffectKind, Evidence] = MappingProxyType(
    {
        Capability.POWER: Read.POWER,
        Capability.BRIGHTNESS: Read.BRIGHTNESS,
        # Whole-strip colour trusts the ACK: page reads cost a second per change; the poll re-reads them.
        Capability.RGB: ACK,
        Capability.COLOUR_TEMP: ACK,
        Capability.SEGMENT_RGB: Read.SEGMENTS,
        Capability.SEGMENT_BRIGHTNESS: Read.SEGMENTS,
        Capability.SEGMENT_COLOUR_TEMP: Read.SEGMENTS,
        Capability.SCENE: Read.COLOUR_MODE,
        Capability.MUSIC: Read.COLOUR_MODE,
        Capability.VIDEO: Read.COLOUR_MODE,
        **dict.fromkeys(EffectKind, Read.COLOUR_MODE),
    }
)


@dataclass(frozen=True)
class Writers:
    """Writers selected by the resolved product."""

    power: Callable[[bool], bytes] = standard_commands.power
    brightness: Callable[[int], bytes] = standard_commands.brightness
    static_brightness: Callable[[int, int], bytes] = standard_commands.static_brightness
    gradual: Callable[[int], bytes] = standard_commands.gradual
    music_selector: Callable[..., bytes] = standard_commands.music_selector
    part_enable: Callable[[int, bool], bytes] = parts.enable
    part_mask: Callable[[int], bytes] | None = None
    swap_parts: Callable[[], bytes] | None = None
    light_count: Callable[[int], list[bytes]] = _light_count.direct_calibration
    light_count_cancel: Callable[[], bytes] = _light_count.direct_cancel


@dataclass(frozen=True)
class StandardCommands:
    """Command axis: the standard "33" frame and its selectors."""

    kelvin: KelvinRange
    brightness: Callable[[int], int] = brightness_percent  # a percentage to what the frame carries
    writers: Writers = Writers()
    boolean_power_on: bool = False
    kelvin_direct_rgb: Rgb = RGB_WHITE
    brightness_groups: tuple[tuple[int, ...], ...] = ()  # selecting one section dims its entire group
    kelvin_groups: tuple[tuple[int, ...], ...] = ()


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
    source: int  # what the lamp's camera picture is treated as


MOVIE = VideoMode("movie", standard_commands.Selectors.VideoSource.movie)
GAME = VideoMode("game", standard_commands.Selectors.VideoSource.game)


VIDEO_START = 50  # the reference's saturation, softness and brightness before a lamp reports its own


@dataclass(frozen=True)
class VideoSettings:
    """What a video mode command carries besides its source: the reference's values until the lamp reports its own."""

    whole_screen: bool | int = False  # a number only where the lamp reported something other than 0 or 1
    saturation: int = VIDEO_START
    sound_effects: bool = False
    softness: int = VIDEO_START
    brightness: int = VIDEO_START


@dataclass(frozen=True)
class BlankScreenPolicy:
    """When the lamp treats the screen as blank: by low brightness (1) or a single tone (2), each after its delay."""

    detection: int
    low_brightness_seconds: int
    same_tone_seconds: int


class BlankScreenTimerChoices(NamedTuple):
    """Delays offered for explicit edits, in seconds; not limits on register values."""

    low_brightness: tuple[int, ...] = (*range(5, 60), *range(60, 301, 60))
    same_tone: tuple[int, ...] = tuple(range(120, 1801, 60))


class WhiteBalanceGains(NamedTuple):
    """One position on a camera lamp's cool-to-warm white-balance calibration scale."""

    red: int
    blue: int


@dataclass(frozen=True)
class DreamView:
    """DreamView sync-group leadership: member capacity and identity-gated capabilities."""

    max_members: int
    enabled: bool = False  # leads a DreamView group of member lamps
    same_brightness: bool = False
    module_addressed: bool = False
    music_group: bool = False
    movie_first: bool = False  # picture sampling numbers Movie before Game


__all__ = [
    "ACK",
    "BACKLIGHT_PALETTE",
    "BLOOM",
    "BLUE",
    "BULB_RIBBON",
    "COLOUR_SEGMENTS",
    "CONTROL_SPECS",
    "COUNT_READS",
    "CYAN",
    "DEFAULT_BLANK_LAYER",
    "DISPLAY_SETTING_READS",
    "DREAMVIEW_READS",
    "DYNAMIC_AND_SOFT",
    "EARLY_COMMANDS",
    "EARLY_STRIP_FOUR_COLOURS",
    "EARLY_STRIP_PALETTE",
    "ENERGETIC_WITH_PALETTE",
    "FLOOR_LAMP_PALETTE",
    "GAME",
    "GRAFFITI",
    "GREEN",
    "IDENTITY_READS",
    "INDIVIDUAL_SWITCHES",
    "INSTALLATION_DIAGRAMS",
    "MASKED_MUSIC_MODES",
    "MOVIE",
    "MUSIC_PALETTE",
    "MUSIC_PALETTE_MAX",
    "NATIVE_BODY_SUBTYPE",
    "NO_COLOUR",
    "ORANGE",
    "PALETTE_BLINKING",
    "PALETTE_CHASE",
    "PALETTE_FADE",
    "PALETTE_FLOW",
    "PALETTE_JUMPING",
    "PALETTE_MARQUEE",
    "PALETTE_STREAM",
    "PLAIN_MUSIC_MODES",
    "RED",
    "RGBIC_LOCAL_SCENES",
    "SHINY",
    "SPRAWL",
    "STANDARD_CONFIRM",
    "STANDARD_MUSIC_MODES",
    "STANDARD_PALETTE",
    "STRIP_NON_MUSIC_FAMILIES",
    "VERSION_READS",
    "VIOLET",
    "WHOLE_BASIC_PALETTE",
    "WHOLE_LIGHT_PALETTE",
    "YELLOW",
    "BarMask",
    "BlankScreenTimerChoices",
    "Capability",
    "Clock",
    "ConnectRead",
    "Control",
    "ControlSpec",
    "CountedPaletteMusic",
    "DreamView",
    "EarlyMusicCode",
    "EffectKind",
    "EffectRoute",
    "Evidence",
    "FloorMusicCode",
    "Geometry",
    "KelvinRange",
    "LayeredAreaSpec",
    "LayeredMovementSpec",
    "LayeredPreset",
    "LayeredReply",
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
    "PolledRead",
    "ProtocolConflictError",
    "ProtocolId",
    "QuantitySelection",
    "RandomSelection",
    "Read",
    "Register",
    "Reread",
    "Scenes",
    "SectionColour",
    "SectionLayout",
    "SelectSpec",
    "SensorSpec",
    "SeparationGradient",
    "StandardCommands",
    "Start",
    "StaticColour",
    "SwitchSpec",
    "Transfer",
    "VideoSetting",
    "VideoSettings",
    "WhiteBalanceGains",
    "Writers",
    "brightness_block",
    "bulb_spin_layers",
    "capped_day_and_night",
    "capped_piano_keys",
    "counted_palette",
    "day_and_night_by_speed",
    "described_music",
    "every_colour_inline",
    "exactly",
    "flagged",
    "fountain",
    "hopping",
    "native_body_kind",
    "normal_layers",
    "on_pages",
    "on_pages_unless_early",
    "or_as_tint",
    "panel_effect",
    "preset_layer",
    "replace",
    "rgbic_layers",
    "rgbic_layers_with_variants",
    "scaled_day_and_night",
    "scaled_piano_keys",
    "send_masked_sections",
    "send_sections",
    "send_three_per_bulb",
    "send_whole",
    "send_whole_early",
    "send_whole_tinted",
    "sensitivity_alone",
    "separation",
    "signed",
    "single_music",
    "style_and_sensitivity",
    "style_by_code",
    "style_by_flag",
    "styled_music",
    "swatch_as_white",
    "swatch_with_temperature",
    "white_by_bar",
    "whole",
    "whole_unless_early",
]
