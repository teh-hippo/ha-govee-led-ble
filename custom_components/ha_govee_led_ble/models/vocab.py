"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import KW_ONLY, dataclass, field, replace
from enum import Enum, IntEnum, StrEnum, auto
from types import MappingProxyType
from typing import Any, Literal, NamedTuple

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
from ..protocol.writers.plain_music import retained_selector as RETAINED_MUSIC  # noqa: N812 - selected callable.
from ..protocol.writers.single_palette_diy import Sized
from ..protocol.writers.whole_colour import companion_static_colour as COMPANION_WHOLE_COLOUR  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.whole_music import music_selector as WHOLE_MUSIC  # noqa: N812 - model data names the selected callable.
from ..protocol.writers.whole_music import single_music_selector as SINGLE_WHOLE_MUSIC  # noqa: N812 - model data names the selected callable.
from .authoring import (
    BAR_PALETTE,
    PAIRED_BAR_PALETTE,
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
    WHOLE_BASIC_FAMILIES,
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
    NativeFamily,
    NativePreset,
    SizedPaletteVariant,
    Start,
    native_body_kind,
)
from .geometry import ConfiguredStrings, Geometry, Recipe, SceneGroupLayout, SectionLayout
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
from .rules import (
    Case,
    IdentityValue,
    Rule,
    Seen,
    When,
    _given,
    any_identity,
    build,
    facet,
    outcomes,
    raw_outcomes,
    required,
)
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
    InlineMusic,
    PartDialect,
    PolledRead,
    Queries,
    Read,
    Reread,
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
PROJECTOR_SCENE = projector.scene
PICKER_WHOLE_COLOUR = whole_colour.picker_static_colour
BOUNDED_PICKER_WHOLE_COLOUR = whole_colour.bounded_picker_static_colour
EARLY_COMMANDS = early_commands
PAIRED_COLOUR = paired_colour
PART_COMMANDS = parts
RHYTHM_FLAG_MUSIC_SELECTOR = standard_commands.rhythm_flag_music_selector
FLAGGED_COLOUR_QUERY = standard_queries.flagged_colour_mode
COLOUR_SEGMENTS = standard_queries.colour_segments
EARLY_GRADUAL_QUERY = standard_queries.gradual_early
POWER_ON_STATE_QUERY = standard_queries.power_on_state
BRANDED_AND_GBK_NAMES = ("ihoment_", "Govee_", "Minger_", "GBK_")  # GVH and GV names carry no ID for type 0


HDMI_BOX_SELECTIONS = range(1, 11)
HDMI_INPUTS = range(1, 5)
HDMI_BOX_FALLBACK = 9  # what the reference selects when the box reports a selection it does not list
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
    CURRENT_LIMIT = "current_limit"
    STRIP_DIRECTION = "strip_direction"
    CURTAIN_DIRECTION = "curtain_direction"
    CAMERA_POSITION = "camera_position"
    CONFIGURED_STRINGS = "configured_strings"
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
        return Read(self.value)


PROJECTOR_REGISTERS = frozenset(
    {
        Register.PAIRING_PROMPT,
        Register.QUIET_START,
        Register.LOCAL_SOUND_ENABLED,
        Register.DREAMVIEW_LASER,
        Register.LOCAL_SOUND,
        Register.LOCAL_SOUND_PLAYBACK,
        Register.LOCAL_VOLUME,
    }
)


class Control(StrEnum):
    """An approved configuration or diagnostic control; values are entity translation keys and unique-ID suffixes."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    BRIGHTNESS_MODE = "brightness_mode"
    GRADUAL = "gradual"
    TOUCH_KEY = "touch_key"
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
CAMERA_CONTROLS = frozenset({Control.STRIP_DIRECTION, Control.CAMERA_POSITION, Control.GRADIENT, Control.CAMERA_STATUS})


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
class Pacing:
    """Timeouts and operation intervals in seconds."""

    reply: float = 6.0  # the reference waits this long for a write's answer
    read: float = 3.0  # and this long for a read's
    byte_index_upload_interval: float = 0.0
    identity_interval: float = 0.0
    idle_release: float = 3.0  # release mode: disconnect after this long unused
    # Power queries keep the connection alive.  Brightness, mode and segments need less frequent polling.
    hold_poll: float = 2.0
    state_poll: float = 15.0
    segment_poll: float = 60.0
    handshake: float = 6.0


@dataclass(frozen=True)
class Writers:
    """The writer each action uses, standard unless named; a rule swaps any of them by version."""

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
    bulb_colours: bool = False  # a segment takes three colours, top first, as well as one
    brightness_groups: tuple[tuple[int, ...], ...] = ()  # selecting one section dims its entire group
    repeats_section_levels: bool = True  # the reference sends a reported section brightness back, even past 100


# What a part's light can take: its colour and Kelvin are its own segments'; its brightness is its own segments'
# (SEGMENT_BRIGHTNESS) or the whole lamp's (BRIGHTNESS).
PART_CAPABILITIES = frozenset(
    {Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS, Capability.SEGMENT_BRIGHTNESS}
)
_PART_MASK_WIDTH = 8


@dataclass(frozen=True)
class Part:
    """A physically separate light of the lamp, shown as its own light entity beside the main light."""

    key: str  # its entity's translation key and unique ID suffix
    segments: tuple[int, ...]  # the lamp's segments it is made of, from 1
    enable: int  # its number in the part enable command and in the light status report
    capabilities: frozenset[Capability] = frozenset()  # from PART_CAPABILITIES; none: on and off only

    def __post_init__(self) -> None:
        if not self.capabilities <= PART_CAPABILITIES:
            extra = sorted(self.capabilities - PART_CAPABILITIES)
            raise ValueError(f"part {self.key} names capabilities a part cannot take: {extra}")


def part_mask_bits(parts: tuple[Part, ...]) -> int:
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
    mode_brightness: bool = False  # editable whole-strip level in the standard mode selector
    independent_zone_register: bool = False
    hdmi: bool = False
    hdmi_hdr: bool = False
    three_submodes: bool = False  # the resolved inline layout offers value 2 as well as 0 and 1
    layout: VideoLayout = VideoLayout.STANDARD
    blank_screen_timer_choices: BlankScreenTimerChoices | None = None

    @property
    def fresh_mode(self) -> bool:
        return self.inline_zones or self.layout is not VideoLayout.STANDARD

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

    max_members: int | None  # None when no member roster or capacity is available
    enabled: bool = False  # leads a DreamView group of member lamps
    same_brightness: bool = False
    module_addressed: bool = False
    music_group: bool = False


class _Unset(Enum):
    VALUE = auto()


@dataclass(frozen=True, kw_only=True)
class Outcome:
    """Changes owned by one rule. An explicit None clears a value; omission leaves it alone."""

    calibrate_white_balance: bool | _Unset = _Unset.VALUE
    capabilities: frozenset[Capability] | _Unset = _Unset.VALUE
    capabilities_brightness: bool | _Unset = _Unset.VALUE
    capabilities_colour_temp: bool | _Unset = _Unset.VALUE
    capabilities_music: bool | _Unset = _Unset.VALUE
    capabilities_rgb: bool | _Unset = _Unset.VALUE
    capabilities_scene: bool | _Unset = _Unset.VALUE
    capabilities_segment_brightness: bool | _Unset = _Unset.VALUE
    capabilities_segment_colour_temp: bool | _Unset = _Unset.VALUE
    capabilities_segment_rgb: bool | _Unset = _Unset.VALUE
    commands: StandardCommands | _Unset = _Unset.VALUE
    commands_brightness: Callable[[int], int] | _Unset = _Unset.VALUE
    commands_kelvin: KelvinRange | _Unset = _Unset.VALUE
    commands_mask: Callable[[Iterable[int], int], int] | _Unset = _Unset.VALUE
    commands_writers: Writers | _Unset = _Unset.VALUE
    commands_writers_brightness: Callable[[int], bytes] | _Unset = _Unset.VALUE
    commands_writers_gradual: Callable[[int], bytes] | _Unset = _Unset.VALUE
    commands_writers_music_selector: Callable[..., bytes] | _Unset = _Unset.VALUE
    commands_writers_static_colour: Callable[[Rgb, int, Rgb, int], bytes] | _Unset = _Unset.VALUE
    confirm: Mapping[Capability | EffectKind, Evidence] | _Unset = _Unset.VALUE
    controls: frozenset[Control] | _Unset = _Unset.VALUE
    controls_configured_strings: bool | _Unset = _Unset.VALUE
    controls_current_limit: bool | _Unset = _Unset.VALUE
    controls_dreamview_laser: bool | _Unset = _Unset.VALUE
    controls_gradual: bool | _Unset = _Unset.VALUE
    controls_low_blue_light: bool | _Unset = _Unset.VALUE
    controls_power_on_behaviour: bool | _Unset = _Unset.VALUE
    controls_white_balance_calibrated: bool | _Unset = _Unset.VALUE
    dreamview_enabled: bool | _Unset = _Unset.VALUE
    dreamview_same_brightness: bool | _Unset = _Unset.VALUE
    effects: Mapping[EffectKind, EffectRoute] | _Unset = _Unset.VALUE
    effects_layered: EffectRoute | _Unset | None = _Unset.VALUE
    effects_painted: EffectRoute | _Unset | None = _Unset.VALUE
    effects_drawing: EffectRoute | _Unset | None = _Unset.VALUE
    effects_palette: EffectRoute | _Unset | None = _Unset.VALUE
    effects_palette_combined: EffectRoute | _Unset | None = _Unset.VALUE
    geometry_configured_strings: ConfiguredStrings | _Unset | None = _Unset.VALUE
    geometry_lights: int | _Unset | None = _Unset.VALUE
    geometry_sections: int | SectionLayout | _Unset = _Unset.VALUE
    layered_presets: tuple[LayeredPreset, ...] | _Unset = _Unset.VALUE
    layered_recipe: Recipe | _Unset | None = _Unset.VALUE
    music: Music | _Unset | None = _Unset.VALUE
    music_mode_overrides: Mapping[str, MusicModeOverride] | _Unset = _Unset.VALUE
    music_modes: tuple[MusicMode, ...] | _Unset = _Unset.VALUE
    music_recipe: Recipe | _Unset | None = _Unset.VALUE
    music_sensitivity_max: int | _Unset = _Unset.VALUE
    paint: PaintSpec | _Unset | None = _Unset.VALUE
    palette: PaletteSpec | _Unset | None = _Unset.VALUE
    palette_families: tuple[PaletteFamily, ...] | _Unset = _Unset.VALUE
    palette_multi_families: frozenset[int] | _Unset | None = _Unset.VALUE
    parts: tuple[Part, ...] | _Unset = _Unset.VALUE
    projector_split: bool | _Unset | None = _Unset.VALUE
    refresh_installation: bool | _Unset = _Unset.VALUE
    scene_groups: bool | _Unset = _Unset.VALUE
    scenes: Scenes | _Unset | None = _Unset.VALUE
    scenes_operations: frozenset[SceneOperation] | _Unset | None = _Unset.VALUE
    scenes_scene_formats: frozenset[int] | _Unset = _Unset.VALUE
    scenes_selector_codes: frozenset[int] | _Unset = _Unset.VALUE
    scenes_uploads: bool | _Unset = _Unset.VALUE
    status: StandardStatus | _Unset = _Unset.VALUE
    status_brightness_reply: Callable[[int], int] | _Unset = _Unset.VALUE
    status_connect: tuple[ConnectRead, ...] | _Unset = _Unset.VALUE
    status_kelvin_bars: tuple[tuple[int, ...], ...] | _Unset = _Unset.VALUE
    status_legacy_scene_id: bool | _Unset = _Unset.VALUE
    status_mode_colour: bool | _Unset = _Unset.VALUE
    status_inline_music: InlineMusic | _Unset | None = _Unset.VALUE
    status_mode_colour_layout: WholeColourLayout | _Unset | None = _Unset.VALUE
    status_mode_pair_colour: bool | _Unset = _Unset.VALUE
    status_polled: tuple[PolledRead, ...] | _Unset = _Unset.VALUE
    status_queries: Queries | _Unset = _Unset.VALUE
    status_queries_gradual: Callable[[], bytes] | _Unset = _Unset.VALUE
    status_queries_segments: Callable[[int], bytes] | _Unset = _Unset.VALUE
    status_reports_light_count: bool | _Unset = _Unset.VALUE
    status_segment_group_size: int | _Unset | None = _Unset.VALUE
    video_hdmi_hdr: bool | _Unset = _Unset.VALUE
    video_mode_brightness: bool | _Unset = _Unset.VALUE
    video_registers_black_border: bool | _Unset = _Unset.VALUE
    video_registers_blank_screen: bool | _Unset = _Unset.VALUE
    video_registers_relative_brightness: bool | _Unset = _Unset.VALUE
    video_registers_white_balance: bool | _Unset = _Unset.VALUE
    video_registers_whole_relative_brightness: bool | _Unset = _Unset.VALUE
    video_sound_effects: bool | _Unset = _Unset.VALUE
    video_three_submodes: bool | _Unset = _Unset.VALUE
    video_white_balance_read_only: bool | _Unset = _Unset.VALUE

    def facets(self) -> dict[tuple[str, ...], object]:
        values: tuple[tuple[tuple[str, ...], object], ...] = (
            (("calibrate_white_balance",), self.calibrate_white_balance),
            (("capabilities",), self.capabilities),
            (("capabilities", Capability.BRIGHTNESS), self.capabilities_brightness),
            (("capabilities", Capability.COLOUR_TEMP), self.capabilities_colour_temp),
            (("capabilities", Capability.MUSIC), self.capabilities_music),
            (("capabilities", Capability.RGB), self.capabilities_rgb),
            (("capabilities", Capability.SCENE), self.capabilities_scene),
            (("capabilities", Capability.SEGMENT_BRIGHTNESS), self.capabilities_segment_brightness),
            (("capabilities", Capability.SEGMENT_COLOUR_TEMP), self.capabilities_segment_colour_temp),
            (("capabilities", Capability.SEGMENT_RGB), self.capabilities_segment_rgb),
            (("commands",), self.commands),
            (("commands", "brightness"), self.commands_brightness),
            (("commands", "kelvin"), self.commands_kelvin),
            (("commands", "mask"), self.commands_mask),
            (("commands", "writers"), self.commands_writers),
            (("commands", "writers", "brightness"), self.commands_writers_brightness),
            (("commands", "writers", "gradual"), self.commands_writers_gradual),
            (("commands", "writers", "music_selector"), self.commands_writers_music_selector),
            (("commands", "writers", "static_colour"), self.commands_writers_static_colour),
            (("confirm",), self.confirm),
            (("controls",), self.controls),
            (("controls", Control.CONFIGURED_STRINGS), self.controls_configured_strings),
            (("controls", Control.CURRENT_LIMIT), self.controls_current_limit),
            (("controls", Control.DREAMVIEW_LASER), self.controls_dreamview_laser),
            (("controls", Control.GRADUAL), self.controls_gradual),
            (("controls", Control.LOW_BLUE_LIGHT), self.controls_low_blue_light),
            (("controls", Control.POWER_ON_BEHAVIOUR), self.controls_power_on_behaviour),
            (("controls", Control.WHITE_BALANCE_CALIBRATED), self.controls_white_balance_calibrated),
            (("dreamview", "enabled"), self.dreamview_enabled),
            (("dreamview", "same_brightness"), self.dreamview_same_brightness),
            (("effects",), self.effects),
            (("effects", EffectKind.LAYERED), self.effects_layered),
            (("effects", EffectKind.PAINTED), self.effects_painted),
            (("effects", EffectKind.DRAWING), self.effects_drawing),
            (("effects", EffectKind.PALETTE), self.effects_palette),
            (("effects", EffectKind.PALETTE_COMBINED), self.effects_palette_combined),
            (("geometry", "configured_strings"), self.geometry_configured_strings),
            (("geometry", "lights"), self.geometry_lights),
            (("geometry", "sections"), self.geometry_sections),
            (("layered_presets",), self.layered_presets),
            (("layered_recipe",), self.layered_recipe),
            (("music",), self.music),
            (("music", "mode_overrides"), self.music_mode_overrides),
            (("music", "modes"), self.music_modes),
            (("music", "recipe"), self.music_recipe),
            (("music", "sensitivity_max"), self.music_sensitivity_max),
            (("paint",), self.paint),
            (("palette",), self.palette),
            (("palette", "families"), self.palette_families),
            (("palette", "multi_families"), self.palette_multi_families),
            (("parts",), self.parts),
            (("projector_split",), self.projector_split),
            (("refresh_installation",), self.refresh_installation),
            (("scene_groups_enabled",), self.scene_groups),
            (("scenes",), self.scenes),
            (("scenes", "operations"), self.scenes_operations),
            (("scenes", "scene_formats"), self.scenes_scene_formats),
            (("scenes", "selector_codes"), self.scenes_selector_codes),
            (("scenes", "uploads"), self.scenes_uploads),
            (("status",), self.status),
            (("status", "brightness_reply"), self.status_brightness_reply),
            (("status", "connect"), self.status_connect),
            (("status", "kelvin_bars"), self.status_kelvin_bars),
            (("status", "legacy_scene_id"), self.status_legacy_scene_id),
            (("status", "mode_colour"), self.status_mode_colour),
            (("status", "mode_colour_layout"), self.status_mode_colour_layout),
            (("status", "mode_pair_colour"), self.status_mode_pair_colour),
            (("status", "inline_music"), self.status_inline_music),
            (("status", "polled"), self.status_polled),
            (("status", "queries"), self.status_queries),
            (("status", "queries", "gradual"), self.status_queries_gradual),
            (("status", "queries", "segments"), self.status_queries_segments),
            (("status", "reports_light_count"), self.status_reports_light_count),
            (("status", "segment_group_size"), self.status_segment_group_size),
            (("video", "hdmi_hdr"), self.video_hdmi_hdr),
            (("video", "mode_brightness"), self.video_mode_brightness),
            (("video", "registers", VideoSetting.BLACK_BORDER), self.video_registers_black_border),
            (("video", "registers", VideoSetting.BLANK_SCREEN), self.video_registers_blank_screen),
            (("video", "registers", VideoSetting.RELATIVE_BRIGHTNESS), self.video_registers_relative_brightness),
            (("video", "registers", VideoSetting.WHITE_BALANCE), self.video_registers_white_balance),
            (
                ("video", "registers", VideoSetting.WHOLE_RELATIVE_BRIGHTNESS),
                self.video_registers_whole_relative_brightness,
            ),
            (("video", "sound_effects"), self.video_sound_effects),
            (("video", "three_submodes"), self.video_three_submodes),
            (("video", "white_balance_read_only"), self.video_white_balance_read_only),
        )
        return {path: value for path, value in values if value is not _Unset.VALUE}


EARLY_GRADUAL_FACETS = Outcome(
    commands_writers_gradual=standard_commands.gradual_early, status_queries_gradual=EARLY_GRADUAL_QUERY
)
STANDARD_GRADUAL_FACETS = Outcome(
    commands_writers_gradual=standard_commands.gradual, status_queries_gradual=standard_queries.gradual
)


@dataclass(frozen=True)
class Model:
    sku: str
    protocol_ids: frozenset[ProtocolId]
    capabilities: frozenset[Capability]
    geometry: Geometry
    commands: StandardCommands
    status: StandardStatus
    rules: tuple[Rule, ...] = ()
    confirm: Mapping[Capability | EffectKind, Evidence] = STANDARD_CONFIRM
    # Bluetooth name prefixes under which the reference reads the advertised protocol ID; under any other name the lamp
    # counts as advertising none. None: under every name.
    protocol_id_names: tuple[str, ...] | None = None
    protocol_routes: tuple[tuple[tuple[str, ...], frozenset[ProtocolId]], ...] = ()
    original_controller_names: tuple[str, ...] = ()
    require_named_protocol_id: bool = False  # a pairless matching name cannot establish a fresh identity
    require_listed_protocol_id: bool = False  # with the named gate, only that naming route requires a pair
    unlisted_protocol_id_is_original: bool = False  # the reference runs an unlisted ID as the original controller
    # The reference runs an ID as the original controller when its type is below this ID's type or its code is below
    # this ID's code, compared separately (11/0 is below 10/1); other unlisted IDs follow the newest listed rules.
    original_controller_below: ProtocolId | None = None
    configured_identity_keys: tuple[str, str, str] | None = None
    synthetic_hardware_before: str | None = None
    parts: tuple[Part, ...] = ()  # physically separate lights, each its own entity; none: the main light only
    scenes: Scenes | None = None
    scene_groups_enabled: bool = False
    scene_groups: SceneGroupLayout = ()
    music: Music | None = None
    effects: Mapping[EffectKind, EffectRoute] = field(default_factory=dict)
    paint: PaintSpec | None = None
    palette: PaletteSpec | None = None
    layered_recipe: Recipe | None = None
    layered_presets: tuple[LayeredPreset, ...] = ()
    native_presets: tuple[NativePreset, ...] = ()
    # Native effect families by ID: how each body travels. Its scenes need only this; authored content of a family also
    # needs the family's body format among `effects`.
    native_families: Mapping[int, NativeFamily] = field(default_factory=dict)
    video: Video | None = None
    calibrate_white_balance: bool = False
    refresh_installation: bool = False
    projector_split: bool | None = None
    controls: frozenset[Control] = frozenset()
    write_only_registers: frozenset[Register] = frozenset()
    installation_diagrams: bool = False  # strip direction is an installation diagram rather than a rotation
    dreamview: DreamView | None = None  # DreamView sync-group leadership
    # Effect families (scenes, music, video) an entry lists when its options name none; None: every supported one.
    default_effect_families: frozenset[str] | None = None
    pacing: Pacing = Pacing()

    @property
    def newest_protocol_id(self) -> ProtocolId:
        return max(self.protocol_ids)

    def runs_original_controller(self, pair: ProtocolId) -> bool:
        """Whether the reference runs this unlisted ID as the original controller rather than as a later one we lack."""
        if pair in self.protocol_ids:
            return False
        below = self.original_controller_below
        return self.unlisted_protocol_id_is_original or (
            below is not None and (pair.protocol_type < below.protocol_type or pair.protocol_code < below.protocol_code)
        )

    def check_protocol(self, pair: ProtocolId | None) -> None:
        if (
            self.require_listed_protocol_id
            and (pair is not None or not self.require_named_protocol_id)
            and pair not in self.protocol_ids
        ):
            raise ProtocolConflictError(f"expected a listed protocol ID, got {pair}")

    @property
    def segments(self) -> int:
        sections = self.geometry.sections
        if isinstance(sections, SectionLayout):
            return sections.count(self.geometry.lights) if self.geometry.lights is not None else 0
        return sections

    @property
    def lights(self) -> int | None:
        return self.geometry.lights

    @property
    def restorable(self) -> bool:
        """Whether leaving an effect can put the lamp back: a static colour write to leave the effect with, and a read
        of the colour it would put back (section pages, alone or in the combined reply, or the mode reply)."""
        colour_read = Read.SEGMENTS in self.reads or self.status.mode_colour or self.status.mode_pair_colour
        return colour_read and bool(
            self.capabilities & {Capability.RGB, Capability.SEGMENT_RGB, Capability.COLOUR_TEMP}
        )

    @property
    def transfers(self) -> frozenset[Transfer]:
        """The transfers its uploads may travel in."""
        effects = {route.transfer for route in self.effects.values()}
        return frozenset(
            {Transfer.BYTE_INDEX, *effects, *(family.transfer for family in self.native_families.values())}
        )

    def evidence(self, capability: Capability | EffectKind) -> Evidence | None:
        """What confirms a capability. A section write trusts its ACK where the section pages are not read."""
        found = self.confirm.get(capability)
        if found == Read.SEGMENTS and Read.SEGMENTS not in self.reads:
            return ACK
        return found

    @property
    def registers(self) -> frozenset[Register]:
        """The registers something on the lamp writes."""
        return frozenset(
            spec.register
            for control in Control
            if control in self.controls
            and isinstance(spec := self.control_spec(control), SwitchSpec | SelectSpec | NumberSpec)
            and spec.register is not None
        )

    def control_spec(self, control: Control) -> ControlSpec:
        if control is Control.STRIP_DIRECTION and self.installation_diagrams:
            return INSTALLATION_DIAGRAMS
        if control is Control.POWER_ON_BEHAVIOUR and self.commands.boolean_power_on:
            return SwitchSpec(Register.POWER_ON_BEHAVIOUR)
        if control is Control.CONFIGURED_STRINGS and (layout := self.geometry.configured_strings) is not None:
            return SelectSpec(Register.CONFIGURED_STRINGS, layout.options)
        return CONTROL_SPECS[control]

    def register_values(self, register: Register) -> frozenset[int]:
        if register is Register.CONFIGURED_STRINGS and self.geometry.configured_strings is None:
            return frozenset()
        values: set[int] = set()
        for control in CONTROL_SPECS:
            spec = self.control_spec(control)
            if isinstance(spec, NumberSpec) and spec.register is register and spec.bounds:
                values.update(range(spec.bounds[0], spec.bounds[1] + 1))
            if isinstance(spec, SwitchSpec | SelectSpec) and spec.register is register:
                values.update((0, 1) if isinstance(spec, SwitchSpec) else (wire for _, wire in spec.options))
        return frozenset(values)

    @property
    def light_capacity(self) -> int | None:
        """The uncut factory light count, preserved when `SectionLayout` resolves a reported count."""
        sections = self.geometry.sections
        if isinstance(sections, SectionLayout):
            return sections.max_lights or self.geometry.lights
        return self.geometry.lights

    @property
    def setting_reads(self) -> tuple[Read, ...]:
        controls = tuple(
            read
            for control in Control
            if control in self.controls
            and (read := CONTROL_SPECS[control].read) not in (*IDENTITY_READS, Read.POWER)
            and not any(register.read is read for register in self.write_only_registers)
        )
        video = (
            tuple(
                read
                for setting, read in VIDEO_SETTING_READS.items()
                if setting in self.video.registers
                and not (
                    self.video.inline_zones
                    and not self.video.independent_zone_register
                    and setting is VideoSetting.RELATIVE_BRIGHTNESS
                )
            )
            if self.video is not None
            else ()
        )
        if self.video is not None and self.video.hdmi_hdr:
            video += (Read.VIDEO_SATURATION,)
        dreamview = tuple(
            read
            for read in DREAMVIEW_READS
            if self.dreamview is not None
            and self.dreamview.enabled
            and (
                not self.dreamview.music_group
                or read in {Read.DREAMVIEW, Read.DREAMVIEW_BRIGHTNESS, Read.DREAMVIEW_SAME_BRIGHTNESS}
            )
            and (read is not Read.DREAMVIEW_SAME_BRIGHTNESS or self.dreamview.same_brightness)
        )
        parts = (Read.PARTS,) if self.parts and Read.PARTS in self.status.bulk else ()
        return tuple(dict.fromkeys((*controls, *video, *dreamview, *parts)))

    @property
    def supplementary_zones(self) -> bool:
        """Inline video does not depend on the separate zone observation."""
        return (
            self.video is not None
            and self.video.inline_zones
            and self.video.independent_zone_register
            and VideoSetting.RELATIVE_BRIGHTNESS in self.video.registers
        )

    @property
    def recovery_settings(self) -> tuple[ConnectRead, ...]:
        return tuple(
            ConnectRead(read, optional=read is not Read.GRADUAL or not self.status.requires_blending)
            for read in self.setting_reads
        )

    @property
    def asked_once(self) -> frozenset[Read]:
        """The reads the lamp may leave unanswered."""
        return frozenset(step.read for step in (*self.status.connect, *self.recovery_settings) if step.optional)

    @property
    def reads(self) -> frozenset[Read]:
        bulk = {Read.BULK_STATUS, *self.bulk_domains} if self.status.bulk or self.status.bulk_connect else set()
        groups = {Read.SCENE_GROUPS} if self.scene_groups_enabled else set()
        return (self.status.reads - {Read.SCENE_GROUPS}) | frozenset(self.setting_reads) | bulk | groups

    @property
    def bulk_domains(self) -> tuple[Read, ...]:
        """What the combined read asks for on this identity, in the reference's order."""
        settings = tuple(read for read in self.setting_reads if read in self.status.bulk and read is not Read.GRADUAL)
        segments = (Read.SEGMENTS,) if Read.SEGMENTS in self.status.bulk else ()
        gradual = (Read.GRADUAL,) if Read.GRADUAL in self.setting_reads and Read.GRADUAL in self.status.bulk else ()
        if self.status.part_dialect is PartDialect.INDEXED_PALETTE:
            return (*settings, *gradual, *segments)
        return (*settings, *segments, *gradual)

    @property
    def edge_evidence(self) -> Evidence:
        return Read.RELATIVE_BRIGHTNESS if self.video is not None and self.video.preserve_edge_pair else ACK

    @property
    def video_settings(self) -> frozenset[VideoSetting]:
        if self.video is None:
            return frozenset()
        sound = {VideoSetting.SOUND_EFFECTS} if self.video.sound_effects else set()
        brightness = {VideoSetting.WHOLE_RELATIVE_BRIGHTNESS} if self.video.mode_brightness else set()
        settings = VIDEO_MODE_SETTINGS | sound | brightness | self.video.registers
        return settings - {VideoSetting.WHITE_BALANCE} if self.video.white_balance_read_only else settings

    @property
    def folder(self) -> str:
        """models/<folder>/ holds the model's schema, scenes and Studio facts; it is named for the model."""
        return self.sku.lower()

    @property
    def schema(self) -> str:
        """The generated Kaitai module of models/<folder>/<folder>.ksy."""
        return self.folder


def resolve(
    model: Model,
    firmware: str | None,
    hardware: str | None,
    protocol_id: ProtocolId | tuple[int, int] | None = None,
    *,
    advertised: bool = True,
    wifi_firmware: str | None = None,
    wifi_hardware: str | None = None,
    lights: int | None = None,
    configured_strings: int | None = None,
) -> Model:
    """The model with each rule's outcome for this identity, and the segments its installed lights give.

    An unlisted protocol ID is our miss: the lamp uses the newest listed rules, without projector split or laser,
    unless the model runs it as the original controller.
    """
    resolved = resolve_rules(
        model,
        firmware,
        hardware,
        protocol_id,
        advertised=advertised,
        wifi_firmware=wifi_firmware,
        wifi_hardware=wifi_hardware,
    )
    sections = resolved.geometry.sections
    if (strings := resolved.geometry.configured_strings) is not None and configured_strings is not None:
        if configured_strings not in strings.counts:
            raise ValueError(f"{model.sku} cannot configure {configured_strings} strings")
        lights = configured_strings * strings.per_string
    if lights is not None:
        layout = (
            replace(sections, max_lights=resolved.light_capacity) if isinstance(sections, SectionLayout) else sections
        )
        resolved = replace(resolved, geometry=replace(resolved.geometry, sections=layout, lights=lights))
    return build(resolved)


class ProtocolConflictError(ValueError):
    """No single admissible protocol ID can be selected."""


def resolve_rules(
    model: Model,
    firmware: str | None,
    hardware: str | None,
    protocol_id: ProtocolId | tuple[int, int] | None = None,
    *,
    advertised: bool = True,
    wifi_firmware: str | None = None,
    wifi_hardware: str | None = None,
) -> Model:
    """Apply identity rules before installed geometry and recipes are resolved."""
    normalised = None if protocol_id is None else ProtocolId(*protocol_id)
    model.check_protocol(normalised)
    unlisted = normalised is not None and normalised not in model.protocol_ids
    if normalised is not None and model.runs_original_controller(normalised):
        normalised, unlisted = None, False
    protocol = model.newest_protocol_id if unlisted else normalised
    seen = Seen(parse(firmware), parse(hardware), protocol, advertised, parse(wifi_firmware), parse(wifi_hardware))
    resolved = _given(model, [rule.outcome(seen) for rule in model.rules])
    if unlisted:
        return replace(resolved, projector_split=None, controls=resolved.controls - {Control.DREAMVIEW_LASER})
    return resolved


__all__ = [
    "ACK",
    "BAR_PALETTE",
    "BIG_ENDIAN_DIRECT_COLOUR",
    "BLUE",
    "BOUNDED_PICKER_WHOLE_COLOUR",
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
    "EARLY_GRADUAL_FACETS",
    "EARLY_GRADUAL_QUERY",
    "EDITOR_ROUTE",
    "FIXED_DIY_DESTINATION",
    "FIXED_WORKSHOP_ROUTE",
    "FLAGGED_COLOUR_QUERY",
    "FLAGGED_WHOLE_COLOUR",
    "FLOOR_LAMP_MUSIC",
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
    "PAIRED_BAR_PALETTE",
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
    "PART_COMMANDS",
    "PHYSICAL_IC_PAINT",
    "PICKER_WHOLE_COLOUR",
    "PLAIN_MUSIC",
    "PLAIN_MUSIC_MODES",
    "POWER_ON_STATE_QUERY",
    "PROJECTOR_POWER",
    "PROJECTOR_SCENE",
    "RED",
    "RETAINED_MUSIC",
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
    "STANDARD_GRADUAL_FACETS",
    "STANDARD_MUSIC_MODES",
    "STANDARD_PAINT",
    "STANDARD_PALETTE",
    "STANDARD_POLLED",
    "STANDARD_READS",
    "STRIP_NON_MUSIC_FAMILIES",
    "SWAP_PARTS",
    "VERSION_READS",
    "VIOLET",
    "WHOLE_BASIC_FAMILIES",
    "WHOLE_COLOUR",
    "WHOLE_LIGHT_PALETTE",
    "WHOLE_MUSIC",
    "WIFI_VERSION_READS",
    "WORKSHOP_ROUTE",
    "YELLOW",
    "BarMask",
    "BrightnessRegister",
    "BulbMusic",
    "Capability",
    "Case",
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
    "IdentityValue",
    "InlineVideoState",
    "KelvinRange",
    "LayeredAreaSpec",
    "LayeredBrightnessBlock",
    "LayeredDistributionSpec",
    "LayeredLayerSpec",
    "LayeredMovementSpec",
    "LayeredPreset",
    "LayeredReply",
    "Model",
    "Music",
    "MusicCode",
    "MusicMode",
    "MusicModeOverride",
    "MusicParameterSpec",
    "MusicPreset",
    "NativeFamily",
    "NativePreset",
    "NumberSpec",
    "Outcome",
    "Pacing",
    "PaintSpec",
    "PaintStyle",
    "PaletteFamily",
    "PaletteSpec",
    "PaletteSubstyle",
    "Part",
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
    "Rule",
    "Scene",
    "SceneOperation",
    "SceneType",
    "Scenes",
    "SectionLayout",
    "Seen",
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
    "When",
    "WhiteBalanceGains",
    "WholeColourLayout",
    "Writers",
    "any_identity",
    "bloom_layers",
    "brightness_block",
    "brightness_percent",
    "build",
    "bulb_spin_layers",
    "facet",
    "floor_lamp_music_with_presets",
    "meteor_layers",
    "native_body_kind",
    "normal_presets",
    "outcomes",
    "parse",
    "preset_layer",
    "raw_outcomes",
    "replace",
    "required",
    "resolve",
    "resolve_rules",
    "rgbic_layered_presets",
    "rgbic_music",
    "segment_mask_lsb",
    "segment_mask_pair",
    "shower_layers",
    "stack_layers",
]
