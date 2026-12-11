"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import KW_ONLY, dataclass, field
from dataclasses import replace as _replace
from enum import StrEnum
from itertools import product
from types import MappingProxyType
from typing import Any, Literal, NamedTuple, get_args, get_type_hints

from ..protocol.advertisement import ProtocolId as _ProtocolId
from ..protocol.converters import (
    BrightnessRegister as _BrightnessRegister,
)
from ..protocol.converters import (
    KelvinRange as _KelvinRange,
)
from ..protocol.converters import (
    brightness_percent,
    segment_mask_lsb,
)
from ..protocol.transport import Transfer as _Transfer
from ..protocol.writers import (
    early_commands,
    native_bodies,
    parts,
    standard_commands,
    standard_queries,
    whole_colour,
)
from ..protocol.writers import light_count as _light_count
from ..protocol.writers.effect_bodies import SceneGeometry as _SceneGeometry
from .authoring import (
    BLUE as _BLUE,
)
from .authoring import (
    CYAN as _CYAN,
)
from .authoring import (
    GREEN as _GREEN,
)
from .authoring import (
    MUSIC_PALETTE as _MUSIC_PALETTE,
)
from .authoring import (
    NO_COLOUR as _NO_COLOUR,
)
from .authoring import (
    ORANGE as _ORANGE,
)
from .authoring import (
    PHYSICAL_IC_PAINT as _PHYSICAL_IC_PAINT,
)
from .authoring import (
    RED as _RED,
)
from .authoring import (
    STANDARD_PAINT as _STANDARD_PAINT,
)
from .authoring import (
    STANDARD_PALETTE as _STANDARD_PALETTE,
)
from .authoring import (
    VIOLET as _VIOLET,
)
from .authoring import (
    WHOLE_LIGHT_PALETTE as _WHOLE_LIGHT_PALETTE,
)
from .authoring import (
    YELLOW as _YELLOW,
)
from .authoring import (
    MusicParameterSpec as _MusicParameterSpec,
)
from .authoring import (
    PaintSpec as _PaintSpec,
)
from .authoring import (
    PaletteFamily as _PaletteFamily,
)
from .authoring import (
    PaletteSpec as _PaletteSpec,
)
from .authoring import (
    PaletteSubstyle as _PaletteSubstyle,
)
from .authoring import (
    Rgb,
)
from .authoring import (
    music_parameter_specs as _music_parameter_specs,
)
from .authoring import (
    palette_families as _palette_families,
)
from .catalogue import Scene, scenes
from .catalogue import SceneType as _SceneType
from .layered_presets import DEFAULT_BLANK_LAYER as _DEFAULT_BLANK_LAYER
from .layered_presets import LayeredPreset
from .layered_presets import rgbic_layered_presets as _rgbic_layered_presets
from .versions import Version, parse

NATIVE_BODIES = native_bodies
NATIVE_BODY_SUBTYPE = native_bodies.SUBTYPE
DEFAULT_BLANK_LAYER = _DEFAULT_BLANK_LAYER
WHOLE_COLOUR = whole_colour.static_colour
EARLY_COMMANDS = early_commands
MUSIC_SELECTOR_0F = standard_commands.music_selector_0f
COLOUR_MODE_1 = standard_queries.colour_mode_1
COLOUR_SEGMENTS = standard_queries.colour_segments
EARLY_GRADUAL_QUERY = standard_queries.gradual_early
POWER_ON_QUERY_2 = standard_queries.power_on_behaviour_2
BLUE, CYAN, GREEN, ORANGE, RED, VIOLET, YELLOW = _BLUE, _CYAN, _GREEN, _ORANGE, _RED, _VIOLET, _YELLOW
MUSIC_PALETTE = _MUSIC_PALETTE
NO_COLOUR = _NO_COLOUR
BrightnessRegister = _BrightnessRegister
KelvinRange = _KelvinRange
MusicParameterSpec = _MusicParameterSpec
PaintSpec = _PaintSpec
PaletteFamily = _PaletteFamily
PaletteSpec = _PaletteSpec
PaletteSubstyle = _PaletteSubstyle
PHYSICAL_IC_PAINT = _PHYSICAL_IC_PAINT
ProtocolId = _ProtocolId
STANDARD_PAINT = _STANDARD_PAINT
STANDARD_PALETTE = _STANDARD_PALETTE
WHOLE_LIGHT_PALETTE = _WHOLE_LIGHT_PALETTE
SceneGeometry = _SceneGeometry
SceneType = _SceneType
Transfer = _Transfer
palette_families = _palette_families
replace = _replace
rgbic_layered_presets = _rgbic_layered_presets


@dataclass(frozen=True)
class NativePreset:
    preset_id: int
    name: str
    family: int
    body: native_bodies.DiyBody | native_bodies.PaintBody


class Capability(StrEnum):
    POWER = "power"
    BRIGHTNESS = "brightness"
    RGB = "rgb"
    COLOUR_TEMP = "colour_temp"
    SEGMENT_RGB = "segment_rgb"
    SEGMENT_BRIGHTNESS = "segment_brightness"
    SEGMENT_COLOUR_TEMP = "segment_colour_temp"
    SCENE = "scene"
    MUSIC = "music"
    VIDEO = "video"  # the lamp follows a screen through its camera


class EffectKind(StrEnum):
    """An effect the lamp takes as an upload."""

    NATIVE_DIY = "native_diy"
    NATIVE_PAINT = "native_paint"
    PAINTED = "painted"  # a colour for each segment
    PALETTE = "palette"  # one palette DIY effect
    PALETTE_COMBINED = "palette_combined"  # several palette DIY effects at once
    LAYERED = "layered"  # authored layers


class Start(StrEnum):
    """The selector that starts an uploaded effect; values are the colour mode the lamp then reports."""

    DIY = "diy"
    SCENE = "scene"


@dataclass(frozen=True)
class EffectRoute:
    """How a lamp takes one kind of uploaded effect: the transfer its body travels in, and what starts it."""

    transfer: _Transfer
    start: Start
    speed_max: int = field(default=100, kw_only=True)
    default_code: int | None = field(default=None, kw_only=True)
    fixed_code: int | None = field(default=None, kw_only=True)
    destination_range: tuple[int, int] | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class NativeFamily:
    """How one native effect family's body travels, for the lamp's own scenes and for content authored for it."""

    body: EffectKind  # the body format: NATIVE_DIY layers or NATIVE_PAINT point groups
    transfer: _Transfer
    subtype: int  # the upload subtype the body travels under


DIY_ROUTE = EffectRoute(Transfer.A3, Start.DIY)
LAYERED_ROUTE = EffectRoute(Transfer.A3, Start.SCENE, default_code=403)
# Every uploaded effect of the standard language, each started by its own code.
STANDARD_EFFECTS: Mapping[EffectKind, EffectRoute] = MappingProxyType(
    {
        EffectKind.PAINTED: replace(DIY_ROUTE, default_code=800),
        EffectKind.PALETTE: replace(DIY_ROUTE, default_code=24),
        EffectKind.PALETTE_COMBINED: replace(DIY_ROUTE, default_code=24),
        EffectKind.LAYERED: LAYERED_ROUTE,
    }
)
# Effect Studio's categories, each offered where the lamp takes one of its kinds.
STUDIO_CATEGORIES = {
    EffectKind.PAINTED: "effects",
    EffectKind.PALETTE: "effects",
    EffectKind.PALETTE_COMBINED: "multi_layered",
    EffectKind.LAYERED: "advanced",
}


class VideoSetting(StrEnum):
    """What a video profile may set besides its mode; values are Studio's control names."""

    CAPTURE_REGION = "capture_region"
    SATURATION = "saturation"
    SOUND_EFFECTS = "sound_effects"
    WHITE_BALANCE = "white_balance"
    RELATIVE_BRIGHTNESS = "relative_brightness"
    BLANK_SCREEN = "blank_screen"


# Every video lamp takes these in its mode command; the rest depend on identity.
VIDEO_MODE_SETTINGS = frozenset({VideoSetting.CAPTURE_REGION, VideoSetting.SATURATION})


class Read(StrEnum):
    """Readable status, named as the reply field it fills."""

    POWER = "power"
    BRIGHTNESS = "brightness"
    COLOUR_MODE = "colour_mode"
    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    WIFI_FIRMWARE = "wifi_firmware"  # the Wi-Fi chip's own versions
    WIFI_HARDWARE = "wifi_hardware"
    PHYSICAL_IC_COUNT = "physical_ic_count"  # the lights the lamp counts installed
    SEGMENTS = "segments"
    BULK_STATUS = "bulk_status"
    PARTS = "parts"
    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    CAMERA_STATUS = "camera_status"
    GRADUAL = "gradual"
    WHITE_BALANCE = "white_balance"
    BLANK_SCREEN = "blank_screen"
    RELATIVE_BRIGHTNESS = "relative_brightness"
    DREAMVIEW = "dreamview"
    DREAMVIEW_SATURATION = "dreamview_saturation"
    DREAMVIEW_SAMPLE = "dreamview_sample"
    DREAMVIEW_SAME_BRIGHTNESS = "dreamview_same_brightness"
    DREAMVIEW_SOUND = "dreamview_sound"
    DREAMVIEW_MEMBERS = "dreamview_members"  # each member's connection
    DREAMVIEW_BRIGHTNESS = "dreamview_brightness"  # the lamp's then each member's


IDENTITY_READS = (Read.FIRMWARE, Read.HARDWARE, Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE, Read.PHYSICAL_IC_COUNT)


@dataclass(frozen=True)
class ConnectRead:
    """One read a new connection makes, in our standard order (architecture §3.1). A required read is asked until it
    is answered, and the device is ready after the last one; an optional one is asked once, as the reference goes on
    without it."""

    read: Read
    optional: bool = False


VERSION_READS = (ConnectRead(Read.FIRMWARE), ConnectRead(Read.HARDWARE))  # first on every connection
WIFI_VERSION_READS = (ConnectRead(Read.WIFI_FIRMWARE, optional=True), ConnectRead(Read.WIFI_HARDWARE, optional=True))
STATE_READS = (ConnectRead(Read.POWER), ConnectRead(Read.BRIGHTNESS), ConnectRead(Read.COLOUR_MODE))
SEGMENT_READS = (ConnectRead(Read.SEGMENTS),)
STANDARD_READS = (*VERSION_READS, *STATE_READS, *SEGMENT_READS)


class Clock(StrEnum):
    """When a held connection's poll reads a value: the clocks are the model's pacing."""

    EVERY_POLL = "every_poll"
    STATE = "state"  # pacing.state_poll
    SEGMENTS = "segments"  # pacing.segment_poll


@dataclass(frozen=True)
class PolledRead:
    """A value kept up to date on a held connection by asking for it again."""

    read: Read
    clock: Clock


class Reread(StrEnum):
    """An event after which a held connection reads the connect reads again (identity aside) and the settings."""

    POWER_CHANGED_OUTSIDE = "power_changed_outside"  # a poll or a report shows power changed without a command


STANDARD_POLLED = (
    PolledRead(Read.POWER, Clock.EVERY_POLL),
    PolledRead(Read.BRIGHTNESS, Clock.STATE),
    PolledRead(Read.COLOUR_MODE, Clock.STATE),
    PolledRead(Read.SEGMENTS, Clock.SEGMENTS),
)


class Register(StrEnum):
    """A setting the lamp keeps until told otherwise: one value, written and read back by the same code."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    GRADUAL = "gradual"  # colours blend between sections
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"

    @property
    def read(self) -> Read:
        return Read(self.value)


class Control(StrEnum):
    """An approved configuration or diagnostic control; values are entity translation keys and unique-ID suffixes."""

    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    GRADUAL = "gradual"
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    GRADIENT = "gradient"
    CAMERA_STATUS = "camera_status"
    LIGHT_COUNT = "light_count"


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


type ControlSpec = SwitchSpec | SelectSpec | SensorSpec | NumberSpec

_POWER_ON_OFF = 2

CONTROL_SPECS: Mapping[Control, ControlSpec] = MappingProxyType(
    {
        Control.POWER_ON_BEHAVIOUR: SelectSpec(
            Register.POWER_ON_BEHAVIOUR,
            (("previous", 0), ("on", 1), ("off", _POWER_ON_OFF)),
            visible_default=False,
        ),
        Control.GRADUAL: SwitchSpec(Register.GRADUAL),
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
        Control.CAMERA_STATUS: SensorSpec(
            Read.CAMERA_STATUS,
            ("absent", "healthy", "incompatible", "unknown"),
        ),
        Control.LIGHT_COUNT: NumberSpec(Read.PHYSICAL_IC_COUNT, enabled_default=False),
    }
)
CAMERA_CONTROLS = frozenset({Control.STRIP_DIRECTION, Control.CAMERA_POSITION, Control.GRADIENT, Control.CAMERA_STATUS})


def _register_values() -> Mapping[Register, frozenset[int]]:
    values: dict[Register, set[int]] = {}
    for spec in CONTROL_SPECS.values():
        if isinstance(spec, SwitchSpec):
            values.setdefault(spec.register, set()).update((0, 1))
        elif isinstance(spec, SelectSpec):
            values.setdefault(spec.register, set()).update(wire for _, wire in spec.options)
    return MappingProxyType({register: frozenset(allowed) for register, allowed in values.items()})


REGISTER_VALUES: Mapping[Register, frozenset[int]] = _register_values()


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
DISPLAY_SETTING_READS = frozenset({Read.WHITE_BALANCE, Read.BLANK_SCREEN})
VIDEO_SETTING_READS = {
    VideoSetting.WHITE_BALANCE: Read.WHITE_BALANCE,
    VideoSetting.RELATIVE_BRIGHTNESS: Read.RELATIVE_BRIGHTNESS,
    VideoSetting.BLANK_SCREEN: Read.BLANK_SCREEN,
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
    """Seconds to wait for a write's acknowledgement, a read's reply, and between frames."""

    reply: float = 0.5
    read: float = 2.0
    write_delay: float = 0.0
    idle_release: float = 3.0  # release mode: disconnect after this long unused
    # Hold mode, as the reference checks a lamp: power every poll, which also keeps the link busy (lamps end an idle
    # link), and everything when power changed outside the integration. Brightness and mode,
    # then the segment pages, are read on slower clocks, since a lamp reports neither when they change.
    hold_poll: float = 2.0
    state_poll: float = 15.0
    segment_poll: float = 60.0
    handshake: float = 6.0


@dataclass(frozen=True)
class Writers:
    """The writer each action uses, standard unless named; a rule swaps any of them by version."""

    brightness: Callable[[int], bytes] = standard_commands.brightness
    static_colour: Callable[[Rgb, int, Rgb, int], bytes] = standard_commands.static_colour
    static_brightness: Callable[[int, int], bytes] = standard_commands.static_brightness
    gradual: Callable[[int], bytes] = standard_commands.gradual
    music_selector: Callable[..., bytes] = standard_commands.music_selector
    part_enable: Callable[[int, bool], bytes] = parts.enable
    light_count: Callable[[int], list[bytes]] = _light_count.direct_calibration
    light_count_cancel: Callable[[], bytes] = _light_count.direct_cancel


@dataclass(frozen=True)
class StandardCommands:
    """Command axis: the standard "33" frame and its selectors."""

    segments: int
    kelvin: _KelvinRange
    brightness: Callable[[int], int] = brightness_percent  # a percentage to what the frame carries
    brightness_reply: Callable[[int], int] = brightness_percent  # what a reply carries to a percentage
    mask: Callable[[Iterable[int], int], int] = segment_mask_lsb
    writers: Writers = Writers()


# What a part's light can take: its colour and Kelvin are its own segments'; its brightness is its own segments'
# (SEGMENT_BRIGHTNESS) or the whole lamp's (BRIGHTNESS).
PART_CAPABILITIES = frozenset(
    {Capability.RGB, Capability.COLOUR_TEMP, Capability.BRIGHTNESS, Capability.SEGMENT_BRIGHTNESS}
)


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


@dataclass(frozen=True)
class Queries:
    """The standalone query each read uses, standard unless named; a rule swaps any of them by version."""

    colour_mode: Callable[[], bytes] = standard_queries.colour_mode
    segments: Callable[[int], bytes] = standard_queries.segments
    gradual: Callable[[], bytes] = standard_queries.gradual
    power_on_behaviour: Callable[[], bytes] = standard_queries.power_on_behaviour


@dataclass(frozen=True)
class StandardStatus:
    """Status axis: standard "aa" queries; segment pages hold `segment_group_size` records."""

    segment_group_size: int | None = None  # None: the lamp has no segment pages
    # Read once when a connection opens, versions first, then the initial state (our order, architecture §3.1).
    connect: tuple[ConnectRead, ...] = STANDARD_READS
    # Kept up to date afterwards by polling. The lamp's own reports and the reads after a write (Model.confirm) keep
    # values current too; a value may be read at connect, kept up to date, or both.
    polled: tuple[PolledRead, ...] = STANDARD_POLLED
    reread_on: frozenset[Reread] = frozenset({Reread.POWER_CHANGED_OUTSIDE})
    # What the lamp's combined reply carries beyond power, brightness and mode, when asked for it: the mode read then
    # asks for these too, and is answered only when all of them came. Empty: no combined reply.
    bulk: frozenset[Read] = frozenset()
    retained_palette: bool = False  # segment writes publish no pages; during effects, pages report static colours
    mode_colour: bool = False  # the mode reply carries a one-segment lamp's static colour, which Cancel puts back
    queries: Queries = Queries()

    @property
    def reads(self) -> frozenset[Read]:
        return frozenset(step.read for step in self.connect) | frozenset(step.read for step in self.polled)

    @property
    def page_size(self) -> int:
        """Records per segment page, on a lamp that has pages."""
        if self.segment_group_size is None:
            raise ValueError("the lamp has no segment pages")
        return self.segment_group_size


@dataclass(frozen=True)
class Scenes:
    catalogue: str  # the model folder whose scenes.json this is: normally the model's own
    scene_formats: frozenset[int] = frozenset({0})  # scene formats the lamp accepts for type-2 catalogue scenes
    geometry: _SceneGeometry | None = None
    selector_codes: frozenset[int] = frozenset()  # built-in scenes it runs by their selector alone, uploading nothing
    uploads: bool = True  # it takes scene uploads, which every other scene needs
    # Lamps that run uploaded scenes of a type through one selector, whichever scene it is.
    type_selectors: Mapping[_SceneType, int] = field(default_factory=dict)

    @property
    def by_name(self) -> Mapping[str, Scene]:
        return scenes(self.catalogue)

    def selector(self, scene: Scene) -> int:
        return self.type_selectors.get(scene.scene_type, scene.code)

    def by_selector(self, scene: Scene) -> bool:
        return scene.code in self.selector_codes

    def accepts(self, scene: Scene) -> bool:
        return scene.runs_with(self.scene_formats) and (self.uploads or self.by_selector(scene))


@dataclass(frozen=True)
class VideoMode:
    slug: str
    source: int  # what the lamp's camera picture is treated as


_VIDEO_START = 50  # the reference's saturation, softness and brightness before a lamp reports its own


@dataclass(frozen=True)
class VideoSettings:
    """What a video mode command carries besides its source: the reference's values until the lamp reports its own."""

    whole_screen: bool = False
    saturation: int = _VIDEO_START
    sound_effects: bool = False
    softness: int = _VIDEO_START
    brightness: int = _VIDEO_START


@dataclass(frozen=True)
class BlankScreenPolicy:
    """When the lamp treats the screen as blank: by low brightness (1) or a single tone (2), each after its delay."""

    detection: int
    low_brightness_seconds: int
    same_tone_seconds: int


class WhiteBalanceGains(NamedTuple):
    """One position on a camera lamp's cool-to-warm white-balance calibration scale."""

    red: int
    blue: int


@dataclass(frozen=True)
class Video:
    modes: tuple[VideoMode, ...]
    defaults: VideoSettings = VideoSettings()
    authoring_defaults: VideoSettings = VideoSettings()
    white_balance: tuple[WhiteBalanceGains, ...] = ()  # cool-to-warm (red, blue) gains, from position 1
    brightness_zones: tuple[str, ...] = ()  # relative-brightness zones in wire order; count and names vary by model
    blank_screen: BlankScreenPolicy | None = None  # the policy sent when a profile names none
    sound_effects: bool = False
    registers: frozenset[VideoSetting] = frozenset()  # white balance, relative brightness, blank screen


@dataclass(frozen=True)
class DreamView:
    """DreamView sync-group leadership: member capacity and identity-gated capabilities."""

    max_members: int
    enabled: bool = False  # leads a DreamView group of member lamps
    same_brightness: bool = False


@dataclass(frozen=True)
class MusicPreset:
    """What a music mode is uploaded with before it starts: its palette and its settings, each named as the music
    body's schema names that mode's fields."""

    palette: tuple[Rgb, ...]
    settings: Mapping[str, int | Rgb]


@dataclass(frozen=True)
class MusicMode:
    slug: str
    code: int
    preset: MusicPreset | None = None
    default_sensitivity: int | None = None  # None: Music.sensitivity
    colour_modes: tuple[Literal["auto", "specified"], ...] = ("auto", "specified")
    default_colour_mode: Literal["auto", "specified"] | None = "auto"
    supports_calm: bool = False
    parameters: Mapping[str, MusicParameterSpec] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.preset is not None:
            object.__setattr__(self, "colour_modes", ())
            object.__setattr__(self, "default_colour_mode", None)


# The music modes of the standard language, and the unified RGBIC strip presets scaled to an IC count.
STANDARD_MUSIC_MODES = (
    MusicMode("energetic", 0x05, colour_modes=(), default_colour_mode=None),
    MusicMode("rhythm", 0x03, supports_calm=True),
    MusicMode("spectrum", 0x04),
    MusicMode("rolling", 0x06),
)
_RGBIC_LONG_STRIP_LIGHTS = 30


@dataclass(frozen=True)
class Music:
    modes: tuple[MusicMode, ...]
    sensitivity_max: int = 99
    sensitivity_default: int | None = None  # what a mode starts with when none is asked for; None: the maximum

    @property
    def sensitivity(self) -> int:
        return self.sensitivity_max if self.sensitivity_default is None else self.sensitivity_default


def rgbic_music(lights: int) -> Music:
    """The standard and companion music modes of the unified RGBIC strip screen, scaled to its IC count."""
    long = lights >= _RGBIC_LONG_STRIP_LIGHTS
    piano_keys = 15 if long else max(1, (lights * 3) // 4)
    piano_off_min = 1 if long else max(1, (lights + 3) // 4)
    return Music(
        modes=(
            *STANDARD_MUSIC_MODES,
            MusicMode(
                "separation",
                0x32,
                MusicPreset(MUSIC_PALETTE, {"point": 3, "gradient": 0, "speed": 99 if long else 97}),
            ),
            MusicMode(
                "hopping",
                0x33,
                MusicPreset(
                    MUSIC_PALETTE,
                    {
                        "background": NO_COLOUR,
                        "rel_brightness": 25,
                        "speed": 98,
                        "piece_length_min": 1,
                        "piece_length_max": 3,
                        "piece_count_min": max(1, (lights * 6 + 49) // 50),
                        "piece_count_max": max(1, (lights * 2 + 4) // 5),
                    },
                ),
            ),
            MusicMode(
                "piano_keys",
                0x34,
                MusicPreset(
                    MUSIC_PALETTE,
                    {
                        "gradient": 0,
                        "key_count": piano_keys,
                        "speed": 35 if lights > _RGBIC_LONG_STRIP_LIGHTS else 10,
                        "off_minimum": piano_off_min,
                        "off_maximum": max(piano_off_min, piano_keys // 2),
                    },
                ),
            ),
            MusicMode(
                "fountain",
                0x35,
                MusicPreset(
                    MUSIC_PALETTE,
                    {
                        "start_point": 1,
                        "piece_len": 2 if long else 1,
                        "piece_num": max(1, (lights + 9) // 10 if long else lights // 4),
                        "speed": 85 if long else 80,
                    },
                ),
            ),
            MusicMode(
                "day_and_night",
                0x37,
                MusicPreset(
                    MUSIC_PALETTE,
                    {"piece_count": 7 if long else max(1, lights // 2), "speed": 20, "gradient": 0},
                ),
            ),
            MusicMode(
                "bloom",
                0x30,
                MusicPreset(MUSIC_PALETTE, {"no_rhythm_speed": 10, "rhythm_speed": 80}),
                supports_calm=True,
            ),
            MusicMode(
                "shiny",
                0x31,
                MusicPreset(MUSIC_PALETTE, {"minimum_brightness": 5, "maximum_brightness": 100, "speed": 10}),
                supports_calm=True,
            ),
        )
    )


class IdentityValue(StrEnum):
    """What the lamp is: its versions, read from it, and its advertised protocol ID, which rules depend on; and the
    lights it counts installed, which set its segments (`SegmentLayout`)."""

    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    WIFI_FIRMWARE = "wifi_firmware"
    WIFI_HARDWARE = "wifi_hardware"
    PROTOCOL_ID = "protocol_id"
    PHYSICAL_IC_COUNT = "physical_ic_count"

    @property
    def described(self) -> str:
        if self is IdentityValue.PROTOCOL_ID:
            return "protocol ID"
        if self is IdentityValue.PHYSICAL_IC_COUNT:
            return "installed light count"
        return f"{self.replace('wifi_', 'Wi-Fi ').replace('_', ' ')} version"


_VERSIONS = (IdentityValue.FIRMWARE, IdentityValue.HARDWARE, IdentityValue.WIFI_FIRMWARE, IdentityValue.WIFI_HARDWARE)


@dataclass(frozen=True)
class Seen:
    """What the lamp reported: its versions, and its protocol ID once an advertisement has been seen."""

    firmware: Version | None
    hardware: Version | None
    protocol_id: ProtocolId | None  # None: the lamp advertises none
    advertised: bool  # whether an advertisement has been seen, so `protocol_id` is known
    wifi_firmware: Version | None = None
    wifi_hardware: Version | None = None


@dataclass(frozen=True)
class When:
    """One alternative of a case: every condition given must hold."""

    firmware_at_least: str | None = None
    hardware_at_least: str | None = None
    _: KW_ONLY
    hardware_below: str | None = None  # with hardware_at_least, one hardware family
    protocol_ids: frozenset[ProtocolId] | None = None  # the protocol ID is one of these
    firmware_one_of: frozenset[str] | None = None
    hardware_one_of: frozenset[str] | None = None
    wifi_firmware_at_least: str | None = None
    wifi_hardware_at_least: str | None = None
    wifi_hardware_one_of: frozenset[str] | None = None

    def _bounds(
        self, seen: Seen
    ) -> tuple[tuple[IdentityValue, Version | None, str | None, str | None, frozenset[str] | None], ...]:
        """Each version with its lower bound, upper bound and allowed values."""
        value = IdentityValue
        return (
            (value.FIRMWARE, seen.firmware, self.firmware_at_least, None, self.firmware_one_of),
            (value.HARDWARE, seen.hardware, self.hardware_at_least, self.hardware_below, self.hardware_one_of),
            (value.WIFI_FIRMWARE, seen.wifi_firmware, self.wifi_firmware_at_least, None, None),
            (value.WIFI_HARDWARE, seen.wifi_hardware, self.wifi_hardware_at_least, None, self.wifi_hardware_one_of),
        )

    def uses(self) -> frozenset[IdentityValue]:
        unseen = Seen(None, None, None, advertised=False)
        versions = {name for name, _value, *bounds in self._bounds(unseen) if bounds != [None, None, None]}
        return frozenset(versions | ({IdentityValue.PROTOCOL_ID} if self.protocol_ids is not None else set()))

    def __post_init__(self) -> None:
        unseen = Seen(None, None, None, advertised=False)
        for _name, _value, least, below, one_of in self._bounds(unseen):
            for version in (*filter(None, (least, below)), *(one_of or ())):
                if parse(version) is None:
                    raise ValueError(f"a rule names version {version!r}, which does not parse")

    def holds(self, seen: Seen) -> bool:
        """Whether every condition holds. A value the lamp has not reported holds none: setup waits for the required
        values, so only an optional one (the Wi-Fi versions) can be missing, and its feature is then not offered."""
        if self.protocol_ids is not None and (not seen.advertised or seen.protocol_id not in self.protocol_ids):
            return False
        for _name, value, least, below, one_of in self._bounds(seen):
            if least is None and below is None and one_of is None:
                continue
            if value is None:
                return False
            if least is not None and value < parse(least):  # type: ignore[operator]
                return False
            if below is not None and value >= parse(below):  # type: ignore[operator]
                return False
            if one_of is not None and value not in {parse(version) for version in one_of}:
                return False
        return True


@dataclass(frozen=True)
class Case:
    when: tuple[When, ...]  # any one alternative holding is enough
    then: Mapping[str, Any]  # each facet this case gives (see `facet`); check.py proves the paths


@dataclass(frozen=True)
class Rule:
    """The facets one reference check decides: the first case that holds applies, else `otherwise`."""

    mirrors: str  # the reference check this copies, or the evidence for a labelled deviation
    cases: tuple[Case, ...]
    otherwise: Mapping[str, Any]

    def uses(self) -> frozenset[IdentityValue]:
        return frozenset().union(*(when.uses() for case in self.cases for when in case.when))

    def outcome(self, seen: Seen) -> Mapping[str, Any]:
        case = next((case for case in self.cases if any(when.holds(seen) for when in case.when)), None)
        return self.otherwise if case is None else case.then


@dataclass(frozen=True)
class SegmentLayout:
    """How a lamp's segments follow from its reported physical light count: `lights_per_segment` lights each, rounded
    up unless `round_up` is false, at least one and up to `max_segments`. `factory_lights` preserves the uncut factory
    capacity when `resolve()` replaces `Model.lights` with the reported count."""

    lights_per_segment: int
    max_segments: int
    round_up: bool = True
    factory_lights: int | None = None


@dataclass(frozen=True)
class Model:
    sku: str
    protocol_ids: frozenset[ProtocolId]
    capabilities: frozenset[Capability]
    commands: StandardCommands
    status: StandardStatus
    rules: tuple[Rule, ...] = ()
    confirm: Mapping[Capability | EffectKind, Evidence] = STANDARD_CONFIRM
    # Bluetooth name prefixes under which the reference reads the advertised protocol ID; under any other name the lamp
    # counts as advertising none. None: under every name.
    protocol_id_names: tuple[str, ...] | None = None
    parts: tuple[Part, ...] = ()  # physically separate lights, each its own entity; none: the main light only
    scenes: Scenes | None = None
    music: Music | None = None
    effects: Mapping[EffectKind, EffectRoute] = field(default_factory=dict)
    paint: PaintSpec | None = None
    palette: PaletteSpec | None = None
    layered_presets: tuple[LayeredPreset, ...] = ()
    native_presets: tuple[NativePreset, ...] = ()
    lights: int | None = None  # physical lights, independent of logical segments
    segment_layout: SegmentLayout | None = None  # segments and lights from the lamp's own count, which it must report
    # Native effect families by ID: how each body travels. Its scenes need only this; authored content of a family also
    # needs the family's body format among `effects`.
    native_families: Mapping[int, NativeFamily] = field(default_factory=dict)
    video: Video | None = None
    controls: frozenset[Control] = frozenset()
    dreamview: DreamView | None = None  # DreamView sync-group leadership
    # Effect families (scenes, music, video) an entry lists when its options name none; None: every supported one.
    default_effect_families: frozenset[str] | None = None
    pacing: Pacing = Pacing()
    experimental: bool = False
    confirmation_issue: int | None = None  # the model's support request, linked from setup and Studio

    def __post_init__(self) -> None:
        if self.music is None or self.lights is None:
            return
        modes = tuple(
            replace(mode, parameters=_music_parameter_specs(mode.slug, self.lights, mode.preset.settings))
            if mode.preset is not None and not mode.parameters
            else mode
            for mode in self.music.modes
        )
        object.__setattr__(self, "music", replace(self.music, modes=modes))

    @property
    def studio_categories(self) -> frozenset[str]:
        """Effect Studio's categories for the uploaded effects the lamp takes, besides scenes, music and native content
        (whose categories come from the model's Studio templates)."""
        return frozenset(STUDIO_CATEGORIES[kind] for kind in self.effects if kind in STUDIO_CATEGORIES)

    @property
    def restorable(self) -> bool:
        """Whether leaving an effect can put the lamp back: a static colour write to leave the effect with, and a read
        of the colour it would put back (section pages, alone or in the combined reply, or the mode reply)."""
        colour_read = Read.SEGMENTS in self.reads or self.status.mode_colour
        return colour_read and bool(
            self.capabilities & {Capability.RGB, Capability.SEGMENT_RGB, Capability.COLOUR_TEMP}
        )

    @property
    def transfers(self) -> frozenset[_Transfer]:
        """The transfers its uploads may travel in."""
        effects = {route.transfer for route in self.effects.values()}
        return frozenset({Transfer.A3, *effects, *(family.transfer for family in self.native_families.values())})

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
            if control in self.controls and isinstance(spec := CONTROL_SPECS[control], SwitchSpec | SelectSpec)
        )

    @property
    def light_capacity(self) -> int | None:
        """The uncut factory light count, preserved when `segment_layout` resolves a reported count."""
        if self.segment_layout is not None and self.segment_layout.factory_lights is not None:
            return self.segment_layout.factory_lights
        return self.lights

    @property
    def setting_reads(self) -> tuple[Read, ...]:
        controls = tuple(
            read
            for control in Control
            if control in self.controls and (read := CONTROL_SPECS[control].read) not in IDENTITY_READS
        )
        video = (
            tuple(read for setting, read in VIDEO_SETTING_READS.items() if setting in self.video.registers)
            if self.video is not None
            else ()
        )
        dreamview = tuple(
            read
            for read in DREAMVIEW_READS
            if self.dreamview is not None
            and self.dreamview.enabled
            and (read is not Read.DREAMVIEW_SAME_BRIGHTNESS or self.dreamview.same_brightness)
        )
        parts = (Read.PARTS,) if self.parts and Read.PARTS in self.status.bulk else ()
        return tuple(dict.fromkeys((*controls, *video, *dreamview, *parts)))

    @property
    def reads(self) -> frozenset[Read]:
        bulk = {Read.BULK_STATUS, *self.bulk_domains} if self.status.bulk else set()
        return self.status.reads | frozenset(self.setting_reads) | bulk

    @property
    def bulk_domains(self) -> tuple[Read, ...]:
        """What the combined read asks for on this identity, in the reference's order: settings, then segments."""
        settings = tuple(read for read in self.setting_reads if read in self.status.bulk)
        return (*settings, *((Read.SEGMENTS,) if Read.SEGMENTS in self.status.bulk else ()))

    @property
    def video_settings(self) -> frozenset[VideoSetting]:
        if self.video is None:
            return frozenset()
        sound = {VideoSetting.SOUND_EFFECTS} if self.video.sound_effects else set()
        return VIDEO_MODE_SETTINGS | sound | self.video.registers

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
) -> Model:
    """The model with each rule's outcome for this identity, and the segments its installed lights give.

    An unlisted protocol ID is our miss: the lamp is treated like the model's newest listed one and marked experimental.
    """
    normalised = None if protocol_id is None else ProtocolId(*protocol_id)
    unlisted = normalised is not None and normalised not in model.protocol_ids
    protocol = max(model.protocol_ids) if unlisted else normalised
    seen = Seen(parse(firmware), parse(hardware), protocol, advertised, parse(wifi_firmware), parse(wifi_hardware))
    resolved = _given(model, [rule.outcome(seen) for rule in model.rules])
    if model.segment_layout is not None and lights is not None:
        resolved = _segment_layout(resolved, model.segment_layout, lights)
    return replace(resolved, experimental=True) if unlisted else resolved


def _segment_layout(model: Model, layout: SegmentLayout, lights: int) -> Model:
    raw = (
        (lights + layout.lights_per_segment - 1) // layout.lights_per_segment
        if layout.round_up
        else lights // layout.lights_per_segment
    )
    segments = min(max(1, raw), layout.max_segments)
    scenes = model.scenes
    if scenes is not None and scenes.geometry is not None:
        scenes = replace(scenes, geometry=replace(scenes.geometry, physical_ic_count=lights))
    music = model.music
    if music is not None and model.lights is not None:
        cleared = tuple(replace(m, parameters={}) if m.preset is not None else m for m in music.modes)
        if cleared == rgbic_music(model.lights).modes:
            music = replace(music, modes=rgbic_music(lights).modes)
        else:
            music = replace(
                music,
                modes=tuple(
                    replace(mode, parameters={})
                    if mode.preset is not None
                    and mode.parameters == _music_parameter_specs(mode.slug, model.lights, mode.preset.settings)
                    else mode
                    for mode in music.modes
                ),
            )
    layered = model.layered_presets
    if model.lights is not None and layered == rgbic_layered_presets(model.lights):
        layered = rgbic_layered_presets(lights)
    commands = replace(model.commands, segments=segments)
    return replace(
        model,
        lights=lights,
        segment_layout=replace(layout, factory_lights=model.light_capacity),
        commands=commands,
        scenes=scenes,
        music=music,
        layered_presets=layered,
    )


def facet(owner: Any, path: str) -> Any:
    """What a rule gives: a setting, a field of one (`scenes.scene_formats`), or whether a set holds a member or what
    a mapping holds for a key, named by its value (`capabilities.segment_brightness`, `effects.layered`; None: no
    entry)."""
    name, _, rest = path.partition(".")
    value = getattr(owner, name)
    if not rest:
        return value
    if isinstance(value, frozenset):
        return _member(owner, name, rest) in value
    if isinstance(value, Mapping):
        return value.get(_member(owner, name, rest))
    return facet(value, rest)


def _with(owner: Any, path: str, given: Any) -> Any:
    name, _, rest = path.partition(".")
    value = getattr(owner, name)
    if not rest:
        return replace(owner, **{name: given})
    if isinstance(value, frozenset | Mapping):
        member = _member(owner, name, rest)
        if isinstance(value, frozenset):
            return replace(owner, **{name: value | {member} if given else value - {member}})
        kept = {key: entry for key, entry in value.items() if key != member}
        return replace(owner, **{name: kept if given is None else kept | {member: given}})
    return replace(owner, **{name: _with(value, rest, given)})


def _member(owner: Any, name: str, value: str) -> Any:
    """A set's member or a mapping's key, by its enum value."""
    kind = get_args(get_type_hints(type(owner))[name])[0]
    return kind(value)


def _given(model: Model, outcomes: Iterable[Mapping[str, Any]]) -> Model:
    for outcome in outcomes:
        for path, value in outcome.items():
            model = _with(model, path, value)
    return model


def required(model: Model) -> frozenset[IdentityValue]:
    """The identity values setup waits for: the versions the model's connect reads require, and the protocol ID
    where a rule names it."""
    versions = {
        IdentityValue(step.read.value)
        for step in model.status.connect
        if step.read in IDENTITY_READS and not step.optional
    }
    advertised = {IdentityValue.PROTOCOL_ID} if IdentityValue.PROTOCOL_ID in _uses(model) else set()
    return frozenset(versions | advertised)


def _uses(model: Model) -> frozenset[IdentityValue]:
    return frozenset().union(*(rule.uses() for rule in model.rules))


def any_identity(model: Model) -> Model:
    """The model with what any of its identities shows: each control and part is an entity
    whatever this lamp's identity."""
    found = outcomes(model)
    return replace(
        model,
        controls=frozenset().union(*(m.controls for m in found)),
        parts=tuple({part.key: part for m in found for part in m.parts}.values()),
    )


_OUTCOMES: dict[int, tuple[Model, tuple[Model, ...]]] = {}  # each model held, so its id stays its own


def outcomes(model: Model) -> tuple[Model, ...]:
    """The model as each identity a lamp can have resolves it, once each, for whatever must cover any identity."""
    if (cached := _OUTCOMES.get(id(model))) is None:
        chosen: dict[tuple[int, ...], list[Mapping[str, Any]]] = {}
        for seen in _samples(model):
            picked = [rule.outcome(seen) for rule in model.rules]
            chosen.setdefault(tuple(map(id, picked)), picked)
        cached = _OUTCOMES[id(model)] = (model, tuple(_given(model, picked) for picked in chosen.values()))
    return cached[1]


def _samples(model: Model) -> Iterator[Seen]:
    """One identity for each way the rules tell lamps apart: each version a rule names, the one just above an exact
    one, the lowest, an optional version unreported, and each listed protocol ID or none."""
    unseen = Seen(None, None, None, advertised=False)
    points: dict[IdentityValue, set[Version | None]] = {value: {(0, 0, 0)} for value in _VERSIONS}
    for when in (when for rule in model.rules for case in rule.cases for when in case.when):
        for value, _seen, least, below, one_of in when._bounds(unseen):
            points[value] |= {parse(version) for version in filter(None, (least, below))}
            points[value] |= {
                (*version[:2], version[2] + bump) for version in map(parse, one_of or ()) if version for bump in (0, 1)
            }
    for value in set(_VERSIONS) - required(model):
        points[value].add(None)
    firmware, hardware, wifi_firmware, wifi_hardware = (points[value] for value in _VERSIONS)
    for found in product(firmware, hardware, (*model.protocol_ids, None), wifi_firmware, wifi_hardware):
        yield Seen(found[0], found[1], found[2], True, found[3], found[4])
