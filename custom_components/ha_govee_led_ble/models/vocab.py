"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import KW_ONLY, dataclass, field, replace
from enum import IntEnum, StrEnum
from types import MappingProxyType
from typing import Any, Literal, NamedTuple, Protocol

from ..protocol.advertisement import ProtocolId
from ..protocol.converters import (
    PERCENT_MAX,
    RGB_WHITE,
    BarMask,
    BrightnessRegister,
    KelvinRange,
    brightness_percent,
    segment_mask_lsb,
    segment_mask_pair,
)
from ..protocol.transport import Transfer
from ..protocol.writers import (
    early_commands,
    native_bodies,
    paired_colour,
    parts,
    projector,
    standard_commands,
    standard_queries,
    video_settings,
    whole_colour,
)
from ..protocol.writers import light_count as _light_count
from ..protocol.writers.big_endian_colour import direct_colour as BIG_ENDIAN_DIRECT_COLOUR  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.compact_music import CompactMusic
from ..protocol.writers.counted_palette_music import BulbMusic, ChromaticMusic, CountedPaletteMusic
from ..protocol.writers.early_whole_colour import static_colour as FLAGGED_WHOLE_COLOUR  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.effect_bodies import (
    FIXED_DIY_DESTINATION,
    ChromaticPalette,
    QuantitySelection,
    RandomSelection,
    Subtype,
)
from ..protocol.writers.effect_bodies import curtain_scene as CURTAIN_SCENE  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.effect_bodies import matrix_scene as MATRIX_SCENE  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.masked_colour import static_colour as MASKED_COLOUR  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.masked_music import music_selector as MASKED_MUSIC  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.masked_music import short_energetic_selector as SHORT_ENERGETIC_MUSIC  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.plain_music import music_selector as PLAIN_MUSIC  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.single_palette_diy import Sized
from ..protocol.writers.whole_colour import companion_static_colour as COMPANION_WHOLE_COLOUR  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.whole_music import music_selector as WHOLE_MUSIC  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.whole_music import single_music_selector as SINGLE_WHOLE_MUSIC  # noqa: N812 - model data names the selected callable.
from .authoring import (
    EARLY_STRIP_FOUR_COLOURS,
    EARLY_STRIP_PALETTE,
    FLOOR_LAMP_PALETTE,
    PALETTE_BLINKING,
    PALETTE_CHASE,
    PALETTE_FADE,
    PALETTE_FLOW,
    PALETTE_JUMPING,
    PALETTE_MARQUEE,
    PALETTE_MUSIC,
    PALETTE_STREAM,
    PHYSICAL_IC_PAINT,
    STANDARD_PAINT,
    STANDARD_PALETTE,
    STRIP_NON_MUSIC_FAMILIES,
    WHOLE_BASIC_PALETTE,
    WHOLE_LIGHT_PALETTE,
    ChromaticFamily,
    PaintSpec,
    PaintStyle,
    PaletteFamily,
    PaletteSpec,
    PaletteSubstyle,
)
from .capabilities import Capability
from .catalogue import Scene, SceneOperation, SceneType
from .effects import (
    DIY_ROUTE,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FIXED_WORKSHOP_ROUTE,
    WORKSHOP_ROUTE,
    EffectKind,
    EffectRoute,
    NativeEffects,
    NativeFamily,
    NativePreset,
    SizedPaletteVariant,
    Start,
    native_body_kind,
)
from .geometry import ConfiguredStrings, Geometry, Recipe, SectionLayout
from .identity import IdentityPolicy, ProtocolConflictError
from .layer_patterns import BULB_RIBBON, bloom_layers, bulb_spin_layers, meteor_layers, shower_layers, stack_layers
from .layered_presets import (
    DEFAULT_BLANK_LAYER,
    LayeredAreaSpec,
    LayeredBrightnessBlock,
    LayeredDistributionSpec,
    LayeredLayerSpec,
    LayeredMovementSpec,
    LayeredPreset,
    LayeredReply,
    rgbic_layered_presets,
)
from .layered_presets import _brightness as brightness_block
from .layered_presets import _layer as preset_layer
from .music import (
    BLUE,
    CYAN,
    FLOOR_LAMP_MUSIC,
    GRAFFITI_MUSIC_MODE,
    GREEN,
    MASKED_MUSIC_MODES,
    MUSIC_PALETTE,
    MUSIC_PALETTE_MAX,
    NO_COLOUR,
    ORANGE,
    PANEL_MUSIC,
    PLAIN_MUSIC_MODES,
    RED,
    RGB_MUSIC,
    RGB_MUSIC_WITH_PALETTE,
    RGBIC_SLUGS,
    SPRAWL_MUSIC_MODE,
    STANDARD_MUSIC_MODES,
    VIOLET,
    YELLOW,
    EarlyBarCode,
    EarlyMusicCode,
    Music,
    MusicCode,
    MusicMode,
    MusicModeOverride,
    MusicParameterSpec,
    MusicPreset,
    Rgb,
    RgbicMusicOptions,
    floor_lamp_music_with_presets,
    rgbic_music,
)
from .normal_presets import normal_presets
from .scenes import RGB_LOCAL_SCENES, RGB_SCENE_OPERATIONS, RGBIC_LOCAL_SCENES, Scenes
from .status import (
    COUNT_READS,
    IDENTITY_READS,
    SEGMENT_READS,
    STANDARD_POLLED,
    STANDARD_READS,
    VERSION_READS,
    WIFI_VERSION_READS,
    Clock,
    ConnectRead,
    Pacing,
    PartDialect,
    PolledRead,
    Queries,
    Read,
    Reread,
    SectionColour,
    StandardStatus,
    WholeColourLayout,
)
from .versions import Version, parse

NATIVE_BODIES = native_bodies
NATIVE_BODY_SUBTYPE = native_bodies.SUBTYPE
GROUPED_BODY_SUBTYPE = Subtype.grouped_effect
SizedEffect = Sized.Effect
PAIRED_MUSIC = paired_colour.music
COMBINED_PARTS = parts.combined
SWAP_PARTS = parts.swap
WHOLE_COLOUR = whole_colour.static_colour
PROJECTOR_POWER = projector.power
PROJECTOR_POWER_QUERY = standard_queries.projection
PROJECTOR_SCENE = projector.scene
PICKER_WHOLE_COLOUR = whole_colour.picker_static_colour
EARLY_COMMANDS = early_commands
PAIRED_COLOUR = paired_colour
PART_COMMANDS = parts
RHYTHM_FLAG_MUSIC_SELECTOR = standard_commands.rhythm_flag_music_selector
FLAGGED_COLOUR_QUERY = standard_queries.flagged_colour_mode
COLOUR_SEGMENTS = standard_queries.colour_segments
EARLY_GRADUAL_QUERY = standard_queries.gradual_early
POWER_ON_STATE_QUERY = standard_queries.power_on_state
BRANDED_AND_GBK_NAMES = ("ihoment_", "Govee_", "Minger_", "GBK_")  # GVH and GV names carry no ID for type 0


HDMI_INPUTS = range(1, 5)
HDMI_BLANK_DELAYS = range(15, 301)  # seconds
HDR_POSITIONS = range(
    int(video_settings.Video.HdrPositionLimit.minimum), int(video_settings.Video.HdrPositionLimit.maximum) + 1
)


class VideoSetting(StrEnum):
    """What a video profile may set besides its mode; values are Studio's control names."""

    CAPTURE_REGION = "capture_region"
    SATURATION = "saturation"
    SOUND_EFFECTS = "sound_effects"
    WHITE_BALANCE = "white_balance"
    RELATIVE_BRIGHTNESS = "relative_brightness"
    BLANK_SCREEN = "blank_screen"
    HDR_CONTRAST = "hdr_contrast"
    WHOLE_RELATIVE_BRIGHTNESS = "whole_relative_brightness"
    BLACK_BORDER = "black_border"
    HDMI_INPUT = "hdmi_input"
    HDMI_BOX_LIGHT = "hdmi_box_light"
    VIDEO_SENSITIVITY = "video_sensitivity"
    COLOUR_CALIBRATION = "colour_calibration"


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
            return Read.POWER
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
            Read.POWER, enabled_default=True, register=Register.LOCAL_VOLUME, bounds=(0, 100)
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
        Read.HDR_CONTRAST,
        Read.BLACK_BORDER,
        Read.HDMI_INPUT,
        Read.VIDEO_SENSITIVITY,
        Read.COLOUR_CALIBRATION,
        Read.VIDEO_SATURATION,
        Read.HDR_CALIBRATION,
        Read.WHITE_BALANCE_CALIBRATED,
        Read.WHOLE_RELATIVE_BRIGHTNESS,
    }
)
VIDEO_SETTING_READS = {
    VideoSetting.HDMI_INPUT: Read.HDMI_INPUT,
    VideoSetting.HDMI_BOX_LIGHT: Read.HDMI_BOX_LIGHT,
    VideoSetting.VIDEO_SENSITIVITY: Read.VIDEO_SENSITIVITY,
    VideoSetting.COLOUR_CALIBRATION: Read.COLOUR_CALIBRATION,
    VideoSetting.WHITE_BALANCE: Read.WHITE_BALANCE,
    VideoSetting.RELATIVE_BRIGHTNESS: Read.RELATIVE_BRIGHTNESS,
    VideoSetting.BLANK_SCREEN: Read.BLANK_SCREEN,
    VideoSetting.HDR_CONTRAST: Read.HDR_CONTRAST,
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
    static_colour: Callable[[Rgb, int, Rgb, int], bytes] = standard_commands.static_colour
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
    mask: Callable[[Iterable[int], int], int] = segment_mask_lsb
    writers: Writers = Writers()
    boolean_power_on: bool = False
    kelvin_direct_rgb: Rgb = RGB_WHITE
    swatch_kelvin: Callable[[Rgb], int | None] | None = None
    bulb_colours: bool = False  # a segment takes three colours, top first, as well as one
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


_VIDEO_START = 50  # the reference's saturation, softness and brightness before a lamp reports its own


@dataclass(frozen=True)
class VideoSettings:
    """What a video mode command carries besides its source: the reference's values until the lamp reports its own."""

    whole_screen: bool | int = False  # a number only where the lamp reported something other than 0 or 1
    saturation: int = _VIDEO_START
    sound_effects: bool = False
    softness: int = _VIDEO_START
    brightness: int = _VIDEO_START


@dataclass(frozen=True)
class VideoContract:
    """How a model reads its video mode, writes it, and which values a user may ask for."""

    observe: Callable[[Any], Mapping[str, object]]  # its schema's video reply to `VideoSettings` fields
    compose: Callable[[int, VideoSettings], bytes]  # a source and complete settings to a command frame
    saturation: tuple[int, int]
    softness: tuple[int, int]
    brightness: tuple[int, int]


class VideoSubmode(IntEnum):
    """Raw inline-video submode; its labels depend on the resolved layout."""

    ZERO = 0
    ONE = 1
    TWO = 2


class VideoLayout(StrEnum):
    STANDARD = "standard"
    PICTURE_CAPTURE = "picture_capture"
    PICTURE_CAPTURE_CLAMPED = "picture_capture_clamped"
    PICTURE_CAPTURE_NORMALISED = "picture_capture_normalised"
    FOUR_STYLE = "four_style"


class PictureStyle(IntEnum):
    SOLID = 9
    VIVID = 8
    SMOOTH = 10
    DELICATE = 11


INLINE_VIDEO_ZONES = ("left", "top", "right", "bottom")


@dataclass(frozen=True)
class InlineVideoState:
    """A complete video-mode reply in the inline four-zone layout."""

    submode: VideoSubmode
    source: int
    saturation: int
    sound_effects: bool
    softness: int
    zones: tuple[int, int, int, int]


@dataclass(frozen=True, slots=True)
class EnclosureLight:
    brightness: range
    selections: range
    fallback: int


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


class WhiteBalanceScale(StrEnum):
    DIRECT_POSITION = "direct_position"


@dataclass(frozen=True)
class Video:
    modes: tuple[VideoMode, ...]
    contract: VideoContract | None = None
    defaults: VideoSettings = VideoSettings()
    authoring_defaults: VideoSettings = VideoSettings()
    white_balance: tuple[WhiteBalanceGains, ...] | WhiteBalanceScale = ()
    white_balance_read_only: bool = False
    brightness_zones: tuple[str, ...] = ()  # relative-brightness zones in wire order; count and names vary by model
    blank_screen: BlankScreenPolicy | None = None  # the policy sent when a profile names none
    sound_effects: bool = False
    registers: frozenset[VideoSetting] = frozenset()  # white balance, relative brightness, blank screen
    preserve_edge_pair: bool = False
    inline_zones: bool = False  # four brightness values travel in the mode selector, not 0xae
    fresh_mode: bool = False
    retain_picture: bool = False
    mode_brightness: bool = False  # editable whole-strip level in the standard mode selector
    independent_zone_register: bool = False
    hdmi: bool = False
    enclosure: EnclosureLight | None = None
    hdmi_hdr: bool = False
    three_submodes: bool = False  # the resolved inline layout offers value 2 as well as 0 and 1
    layout: VideoLayout = VideoLayout.STANDARD
    blank_screen_timer_choices: BlankScreenTimerChoices = field(default_factory=BlankScreenTimerChoices)

    @property
    def saturation_bounds(self) -> tuple[int, int]:
        if self.contract is not None:
            return self.contract.saturation
        return (1, PERCENT_MAX)

    @property
    def softness_bounds(self) -> tuple[int, int]:
        if self.contract is not None:
            return self.contract.softness
        return (1, PERCENT_MAX)

    @property
    def picture_field(self) -> str:
        return "picture_style" if self.layout is VideoLayout.FOUR_STYLE else "whole_screen"

    @property
    def capture_modes(self) -> Mapping[str, VideoSubmode | PictureStyle]:
        if self.layout is VideoLayout.FOUR_STYLE:
            return {style.name.lower(): style for style in PictureStyle}
        if self.inline_zones:
            if self.three_submodes:
                return {"smooth": VideoSubmode.TWO, "vivid": VideoSubmode.ZERO, "solid": VideoSubmode.ONE}
            return {"part": VideoSubmode.ZERO, "all": VideoSubmode.ONE}
        return {}

    @property
    def white_balance_positions(self) -> range:
        if self.white_balance is WhiteBalanceScale.DIRECT_POSITION:
            return video_settings.WHITE_BALANCE_POSITIONS
        return range(1, len(self.white_balance) + 1)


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
    "BIG_ENDIAN_DIRECT_COLOUR",
    "BLUE",
    "BRANDED_AND_GBK_NAMES",
    "BULB_RIBBON",
    "COLOUR_SEGMENTS",
    "COMBINED_PARTS",
    "COMPANION_WHOLE_COLOUR",
    "CONTROL_SPECS",
    "COUNT_READS",
    "CURTAIN_SCENE",
    "CYAN",
    "DEFAULT_BLANK_LAYER",
    "DISPLAY_SETTING_READS",
    "DIY_ROUTE",
    "DREAMVIEW_READS",
    "EARLY_COMMANDS",
    "EARLY_EDITOR_ROUTE",
    "EARLY_GRADUAL_QUERY",
    "EARLY_STRIP_FOUR_COLOURS",
    "EARLY_STRIP_PALETTE",
    "EDITOR_ROUTE",
    "FIXED_DIY_DESTINATION",
    "FIXED_WORKSHOP_ROUTE",
    "FLAGGED_COLOUR_QUERY",
    "FLAGGED_WHOLE_COLOUR",
    "FLOOR_LAMP_MUSIC",
    "FLOOR_LAMP_PALETTE",
    "GAME",
    "GRAFFITI_MUSIC_MODE",
    "GREEN",
    "GROUPED_BODY_SUBTYPE",
    "IDENTITY_READS",
    "INLINE_VIDEO_ZONES",
    "INSTALLATION_DIAGRAMS",
    "MASKED_COLOUR",
    "MASKED_MUSIC",
    "MASKED_MUSIC_MODES",
    "MATRIX_SCENE",
    "MOVIE",
    "MUSIC_PALETTE",
    "MUSIC_PALETTE_MAX",
    "NATIVE_BODIES",
    "NATIVE_BODY_SUBTYPE",
    "NO_COLOUR",
    "ORANGE",
    "PAIRED_COLOUR",
    "PAIRED_MUSIC",
    "PALETTE_BLINKING",
    "PALETTE_CHASE",
    "PALETTE_FADE",
    "PALETTE_FLOW",
    "PALETTE_JUMPING",
    "PALETTE_MARQUEE",
    "PALETTE_MUSIC",
    "PALETTE_STREAM",
    "PANEL_MUSIC",
    "PART_COMMANDS",
    "PHYSICAL_IC_PAINT",
    "PICKER_WHOLE_COLOUR",
    "PLAIN_MUSIC",
    "PLAIN_MUSIC_MODES",
    "POWER_ON_STATE_QUERY",
    "PROJECTOR_POWER",
    "PROJECTOR_POWER_QUERY",
    "PROJECTOR_SCENE",
    "RED",
    "RGBIC_LOCAL_SCENES",
    "RGBIC_SLUGS",
    "RGB_LOCAL_SCENES",
    "RGB_MUSIC",
    "RGB_MUSIC_WITH_PALETTE",
    "RGB_SCENE_OPERATIONS",
    "RHYTHM_FLAG_MUSIC_SELECTOR",
    "SEGMENT_READS",
    "SHORT_ENERGETIC_MUSIC",
    "SINGLE_WHOLE_MUSIC",
    "SPRAWL_MUSIC_MODE",
    "STANDARD_CONFIRM",
    "STANDARD_MUSIC_MODES",
    "STANDARD_PAINT",
    "STANDARD_PALETTE",
    "STANDARD_POLLED",
    "STANDARD_READS",
    "STRIP_NON_MUSIC_FAMILIES",
    "SWAP_PARTS",
    "VERSION_READS",
    "VIOLET",
    "WHOLE_BASIC_PALETTE",
    "WHOLE_COLOUR",
    "WHOLE_LIGHT_PALETTE",
    "WHOLE_MUSIC",
    "WIFI_VERSION_READS",
    "WORKSHOP_ROUTE",
    "YELLOW",
    "BarMask",
    "BlankScreenTimerChoices",
    "BrightnessRegister",
    "BulbMusic",
    "Capability",
    "ChromaticFamily",
    "ChromaticMusic",
    "ChromaticPalette",
    "Clock",
    "CompactMusic",
    "ConfiguredStrings",
    "ConnectRead",
    "Control",
    "ControlSpec",
    "CountedPaletteMusic",
    "DreamView",
    "EarlyBarCode",
    "EarlyMusicCode",
    "EffectKind",
    "EffectRoute",
    "Evidence",
    "Geometry",
    "IdentityPolicy",
    "InlineVideoState",
    "KelvinRange",
    "LayeredAreaSpec",
    "LayeredBrightnessBlock",
    "LayeredDistributionSpec",
    "LayeredLayerSpec",
    "LayeredMovementSpec",
    "LayeredPreset",
    "LayeredReply",
    "Music",
    "MusicCode",
    "MusicMode",
    "MusicModeOverride",
    "MusicParameterSpec",
    "MusicPreset",
    "NativeEffects",
    "NativeFamily",
    "NativePreset",
    "NumberSpec",
    "Pacing",
    "PaintSpec",
    "PaintStyle",
    "PaletteFamily",
    "PaletteSpec",
    "PaletteSubstyle",
    "PartDialect",
    "PolledRead",
    "ProtocolConflictError",
    "ProtocolId",
    "QuantitySelection",
    "Queries",
    "RandomSelection",
    "Read",
    "Recipe",
    "Register",
    "Reread",
    "Rgb",
    "RgbicMusicOptions",
    "Scene",
    "SceneOperation",
    "SceneType",
    "Scenes",
    "SectionColour",
    "SectionLayout",
    "SelectSpec",
    "SensorSpec",
    "SizedEffect",
    "SizedPaletteVariant",
    "StandardCommands",
    "StandardStatus",
    "Start",
    "SwitchSpec",
    "Transfer",
    "Version",
    "Video",
    "VideoContract",
    "VideoLayout",
    "VideoMode",
    "VideoSetting",
    "VideoSettings",
    "VideoSubmode",
    "WhiteBalanceGains",
    "WholeColourLayout",
    "Writers",
    "bloom_layers",
    "brightness_block",
    "brightness_percent",
    "bulb_spin_layers",
    "floor_lamp_music_with_presets",
    "meteor_layers",
    "native_body_kind",
    "normal_presets",
    "parse",
    "preset_layer",
    "replace",
    "rgbic_layered_presets",
    "rgbic_music",
    "segment_mask_lsb",
    "segment_mask_pair",
    "shower_layers",
    "stack_layers",
]
