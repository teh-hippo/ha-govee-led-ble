"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import product
from types import MappingProxyType
from typing import Any, Literal, Protocol

from ..protocol.converters import KelvinTable, Rgb, brightness_percent, segment_mask_lsb
from ..protocol.writers import effect_bodies, parts, standard_commands
from ..protocol.writers.effect_bodies import SceneGeometry
from .catalogue import Scene, SceneType
from .versions import Version, parse


class Cap(StrEnum):
    POWER = "power"
    BRIGHTNESS = "brightness"
    RGB = "rgb"
    COLOUR_TEMP = "colour_temp"
    SEGMENT_RGB = "segment_rgb"
    SEGMENT_BRIGHTNESS = "segment_brightness"
    SEGMENT_COLOUR_TEMP = "segment_colour_temp"
    SCENE = "scene"
    MUSIC = "music"
    DIY = "diy"  # uploaded paint or palette DIY bodies, activated by their DIY code
    LAYERED = "layered"  # uploaded authored layers, activated through a scene code
    VIDEO = "video"  # the lamp follows a screen through its camera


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
    SEGMENTS = "segments"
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


# Versions read when a connection opens, before anything else; a model reads those its status lists.
IDENTITY_READS = (Read.FIRMWARE, Read.HARDWARE, Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE)


class CameraControl(StrEnum):
    """How a camera lamp is installed; values are the controls' entity keys."""

    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    GRADIENT = "gradient"

    @property
    def register(self) -> Read:
        """The register the control writes and reads back: the gradient is the shared gradual register."""
        return Read.GRADUAL if self is CameraControl.GRADIENT else Read(self.value)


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
CAMERA_READS = (*(control.register for control in CameraControl), Read.CAMERA_STATUS)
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
STANDARD_CONFIRM: Mapping[Cap, Evidence] = MappingProxyType(
    {
        Cap.POWER: Read.POWER,
        Cap.BRIGHTNESS: Read.BRIGHTNESS,
        # Whole-strip colour trusts the ACK: page reads cost a second per change; the poll re-reads them.
        Cap.RGB: ACK,
        Cap.COLOUR_TEMP: ACK,
        Cap.SEGMENT_RGB: Read.SEGMENTS,
        Cap.SEGMENT_BRIGHTNESS: Read.SEGMENTS,
        Cap.SEGMENT_COLOUR_TEMP: Read.SEGMENTS,
        Cap.SCENE: Read.COLOUR_MODE,
        Cap.MUSIC: Read.COLOUR_MODE,
        Cap.DIY: Read.COLOUR_MODE,
        Cap.LAYERED: Read.COLOUR_MODE,
        Cap.VIDEO: Read.COLOUR_MODE,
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


class PaletteDiyWriter(Protocol):
    def __call__(
        self, pairs: Sequence[tuple[int, int]], speed: int, palette: Sequence[Rgb], *, combined: bool
    ) -> list[bytes]: ...


@dataclass(frozen=True)
class Writers:
    """The writer each action uses, standard unless named; a rule swaps any of them by version."""

    brightness: Callable[[int], bytes] = standard_commands.brightness
    static_colour: Callable[[Rgb, int, Rgb, int], bytes] = standard_commands.static_colour
    music_selector: Callable[[int, int], bytes] = standard_commands.music_selector
    palette_diy: PaletteDiyWriter = effect_bodies.palette_diy
    part_enable: Callable[[int, bool], bytes] = parts.enable


@dataclass(frozen=True)
class StandardCommands:
    """Command axis: the standard "33" frame and its selectors."""

    segments: int
    kelvin: KelvinTable
    brightness: Callable[[int], int] = brightness_percent  # a percentage to what the frame carries
    brightness_reply: Callable[[int], int] = brightness_percent  # what a reply carries to a percentage
    mask: Callable[[Iterable[int], int], int] = segment_mask_lsb
    writers: Writers = Writers()


# What a part's light can take: its colour and Kelvin are its own segments'; its brightness is its own segments'
# (SEGMENT_BRIGHTNESS) or the whole lamp's (BRIGHTNESS).
PART_CAPS = frozenset({Cap.RGB, Cap.COLOUR_TEMP, Cap.BRIGHTNESS, Cap.SEGMENT_BRIGHTNESS})


@dataclass(frozen=True)
class Part:
    """A physically separate light of the lamp, shown as its own light entity beside the main light."""

    key: str  # its entity's translation key and unique ID suffix
    segments: tuple[int, ...]  # the lamp's segments it is made of, from 1
    enable: int  # its number in the part enable command and in the light status report
    caps: frozenset[Cap] = frozenset()  # from PART_CAPS; none: on and off only

    def __post_init__(self) -> None:
        if not self.caps <= PART_CAPS:
            raise ValueError(f"part {self.key} names caps a part cannot take: {sorted(self.caps - PART_CAPS)}")


@dataclass(frozen=True)
class StandardStatus:
    """Status axis: standard "aa" queries; segment pages hold `segment_group_size` records."""

    reads: frozenset[Read]
    segment_group_size: int
    retained_palette: bool = False  # segment pages read during an effect report the retained static colours
    # Which query reads segments: "segments" pages carry brightness and colour, "colour_segments" pages colour only.
    segment_query: Literal["segments", "colour_segments"] = "segments"
    colour_mode_selector: Literal[0, 1] = 0  # the byte the colour mode query carries; its meaning is not established


@dataclass(frozen=True)
class Scenes:
    catalogue: str  # the model folder whose scenes.json this is: normally the model's own
    scene_formats: frozenset[int]  # scene formats the lamp accepts for type-2 catalogue scenes
    geometry: SceneGeometry | None = None
    # Firmware that takes no scene uploads runs only these built-in scene codes, by their selector alone.
    selector_codes: frozenset[int] | None = None
    # Lamps that run uploaded scenes of a type through one selector, whichever scene it is.
    type_selectors: Mapping[SceneType, int] = field(default_factory=dict)

    def selector(self, scene: Scene) -> int:
        return self.type_selectors.get(scene.scene_type, scene.code)

    def accepts(self, scene: Scene) -> bool:
        if self.selector_codes is not None and scene.code not in self.selector_codes:
            return False
        return scene.runs_with(self.scene_formats)


@dataclass(frozen=True)
class VideoMode:
    slug: str
    source: int  # what the lamp's camera picture is treated as


_VIDEO_START = 50  # the reference's saturation, softness and brightness before a lamp reports its own


@dataclass(frozen=True)
class VideoSettings:
    """What a video mode command carries besides its source: the reference's values until the lamp reports its own."""

    whole_screen: bool = False  # sample the whole picture, not a part of it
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


@dataclass(frozen=True)
class Video:
    modes: tuple[VideoMode, ...]
    defaults: VideoSettings = VideoSettings()
    white_balance: tuple[tuple[int, int], ...] = ()  # (red, blue) for each position, from position 1
    edges: tuple[str, ...] = ()  # the screen edges relative brightness sets, in wire order
    blank_screen: BlankScreenPolicy | None = None  # the policy sent when a profile names none


RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET = (
    (0xFF, 0x00, 0x00),
    (0xFF, 0x7F, 0x00),
    (0xFF, 0xFF, 0x00),
    (0x00, 0xFF, 0x00),
    (0x00, 0x00, 0xFF),
    (0x00, 0xFF, 0xFF),
    (0x8B, 0x00, 0xFF),
)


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


# The music modes of the standard language, and the palette most presets carry.
STANDARD_MUSIC_MODES = (
    MusicMode("energetic", 0x05),
    MusicMode("rhythm", 0x03),
    MusicMode("spectrum", 0x04),
    MusicMode("rolling", 0x06),
)
MUSIC_PALETTE = (RED, ORANGE, YELLOW, GREEN, BLUE, CYAN, VIOLET)


@dataclass(frozen=True)
class Music:
    modes: tuple[MusicMode, ...]
    sensitivity_max: int = 99
    sensitivity_default: int | None = None  # what a mode starts with when none is asked for; None: the maximum

    @property
    def sensitivity(self) -> int:
        return self.sensitivity_max if self.sensitivity_default is None else self.sensitivity_default


type ProtocolId = tuple[int, int]  # protocol type, protocol code; always compared whole


class IdentityUnknownError(ValueError):
    """A rule needs an identity value the lamp has not reported yet."""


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
    hardware_below: str | None = None  # with hardware_at_least, one hardware family
    protocol_ids: frozenset[ProtocolId] | None = None  # the protocol ID is one of these
    firmware_one_of: frozenset[str] | None = None
    hardware_one_of: frozenset[str] | None = None
    wifi_firmware_at_least: str | None = None
    wifi_hardware_at_least: str | None = None
    wifi_hardware_one_of: frozenset[str] | None = None

    def _bounds(
        self, seen: Seen
    ) -> tuple[tuple[str, Version | None, str | None, str | None, frozenset[str] | None], ...]:
        """Each version with its lower bound, upper bound and allowed values."""
        return (
            ("firmware", seen.firmware, self.firmware_at_least, None, self.firmware_one_of),
            ("hardware", seen.hardware, self.hardware_at_least, self.hardware_below, self.hardware_one_of),
            ("Wi-Fi firmware", seen.wifi_firmware, self.wifi_firmware_at_least, None, None),
            ("Wi-Fi hardware", seen.wifi_hardware, self.wifi_hardware_at_least, None, self.wifi_hardware_one_of),
        )

    def __post_init__(self) -> None:
        unseen = Seen(None, None, None, advertised=False)
        for _name, _value, least, below, one_of in self._bounds(unseen):
            for version in (*filter(None, (least, below)), *(one_of or ())):
                if parse(version) is None:
                    raise ValueError(f"a rule names version {version!r}, which does not parse")

    def holds(self, seen: Seen) -> bool:
        if self.protocol_ids is not None:
            if not seen.advertised:
                raise IdentityUnknownError("protocol ID unknown")
            if seen.protocol_id not in self.protocol_ids:
                return False
        for name, value, least, below, one_of in self._bounds(seen):
            if least is None and below is None and one_of is None:
                continue
            if value is None:
                raise IdentityUnknownError(f"{name} version unknown")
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
    then: Mapping[str, Any]  # the Model settings this case gives; check.py proves the names


@dataclass(frozen=True)
class Rule:
    """Model settings that depend on identity: the first case that holds applies, else `otherwise`."""

    mirrors: str  # the reference check this copies, or the evidence for a labelled deviation
    cases: tuple[Case, ...]
    otherwise: Mapping[str, Any]


@dataclass(frozen=True)
class Model:
    sku: str
    protocol_ids: frozenset[ProtocolId]  # every one the reference lists for this model
    caps: frozenset[Cap]
    commands: StandardCommands
    status: StandardStatus
    # Effect Studio categories the model accepts besides scenes and music: effects, multi_layered, advanced.
    studio_categories: frozenset[str]
    rules: tuple[Rule, ...] = ()
    confirm: Mapping[Cap, Evidence] = STANDARD_CONFIRM
    parts: tuple[Part, ...] = ()  # physically separate lights, each its own entity; none: the main light only
    scenes: Scenes | None = None
    music: Music | None = None
    video: Video | None = None
    video_sound_effects: bool = False  # the video mode command's sound effects take effect
    video_registers: frozenset[VideoSetting] = frozenset()  # white balance, relative brightness, blank screen
    camera_controls: bool = False  # strip direction, camera position, gradient and camera status
    dreamview: bool = False  # leads a DreamView group of member lamps
    dreamview_same_brightness: bool = False  # one brightness for the whole group
    dreamview_members: int = 0  # how many member lamps a group holds
    # Effect families (scenes, music, video) an entry lists when its options name none; None: every supported one.
    default_effect_families: frozenset[str] | None = None
    pacing: Pacing = Pacing()
    experimental: bool = False
    confirmation_issue: int | None = None  # the model's support request, linked from setup and Studio

    def evidence(self, cap: Cap) -> Evidence | None:
        """What confirms a capability. Colour-only segment pages carry no brightness, so it trusts the ACK there."""
        if cap is Cap.SEGMENT_BRIGHTNESS and self.status.segment_query == "colour_segments":
            return ACK
        return self.confirm.get(cap)

    @property
    def setting_reads(self) -> tuple[Read, ...]:
        camera = CAMERA_READS if self.camera_controls else ()
        video = tuple(read for setting, read in VIDEO_SETTING_READS.items() if setting in self.video_registers)
        dreamview = tuple(
            read
            for read in DREAMVIEW_READS
            if self.dreamview and (read is not Read.DREAMVIEW_SAME_BRIGHTNESS or self.dreamview_same_brightness)
        )
        return (*camera, *video, *dreamview)

    @property
    def reads(self) -> frozenset[Read]:
        return self.status.reads | frozenset(self.setting_reads)

    @property
    def video_settings(self) -> frozenset[VideoSetting]:
        if self.video is None:
            return frozenset()
        sound = {VideoSetting.SOUND_EFFECTS} if self.video_sound_effects else set()
        return VIDEO_MODE_SETTINGS | sound | self.video_registers

    @property
    def folder(self) -> str:
        """models/<folder>/ holds the model's schema, scenes and Studio facts; it is named for the model."""
        return self.sku.lower()

    @property
    def schema(self) -> str:
        """The generated Kaitai module of models/<folder>/<folder>.ksy."""
        return self.folder


def apply_rules(
    model: Model,
    firmware: str | None,
    hardware: str | None,
    protocol_id: ProtocolId | None = None,
    *,
    advertised: bool = True,
    wifi_firmware: str | None = None,
    wifi_hardware: str | None = None,
) -> Model:
    """The model with each rule's outcome for this identity; ValueError when a value a rule needs is unknown.

    An unlisted protocol ID is our miss: the lamp is treated like the model's newest listed one and marked experimental.
    """
    unlisted = protocol_id is not None and protocol_id not in model.protocol_ids
    protocol = max(model.protocol_ids) if unlisted else protocol_id
    seen = Seen(parse(firmware), parse(hardware), protocol, advertised, parse(wifi_firmware), parse(wifi_hardware))
    settings: dict[str, Any] = {"experimental": True} if unlisted else {}
    for rule in model.rules:
        case = next((case for case in rule.cases if any(when.holds(seen) for when in case.when)), None)
        settings.update(rule.otherwise if case is None else case.then)
    return replace(model, **settings)


def uses_protocol_id(model: Model) -> bool:
    """Whether a rule needs the protocol ID, so the device waits for an advertisement."""
    return any(when.protocol_ids is not None for rule in model.rules for case in rule.cases for when in case.when)


def outcomes(model: Model) -> list[Model]:
    """The model under every combination of rule outcomes, for whatever must cover any identity."""
    choices = [(*(case.then for case in rule.cases), rule.otherwise) for rule in model.rules]
    return [replace(model, **{k: v for then in combo for k, v in then.items()}) for combo in product(*choices)]
