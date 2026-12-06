"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from functools import cached_property
from itertools import product
from types import MappingProxyType
from typing import Any, Literal

from ..protocol.converters import KelvinTable, Rgb, brightness_percent, segment_mask_lsb
from ..protocol.transport import Transfer
from ..protocol.writers import parts, standard_commands
from ..protocol.writers.effect_bodies import SceneGeometry
from .catalogue import Catalogue, Scene, SceneType, catalogue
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
    VIDEO = "video"  # the lamp follows a screen through its camera


class EffectKind(StrEnum):
    """An effect the lamp takes as an upload."""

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

    transfer: Transfer
    start: Start
    code: int | None = None  # the code that starts every such effect, where the lamp fixes one; else the effect's own


DIY_ROUTE = EffectRoute(Transfer.A3, Start.DIY)
LAYERED_ROUTE = EffectRoute(Transfer.A3, Start.SCENE)
# Every uploaded effect of the standard language, each started by its own code.
STANDARD_EFFECTS: Mapping[EffectKind, EffectRoute] = MappingProxyType(
    {
        EffectKind.PAINTED: DIY_ROUTE,
        EffectKind.PALETTE: DIY_ROUTE,
        EffectKind.PALETTE_COMBINED: DIY_ROUTE,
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


class Register(StrEnum):
    """A setting the lamp keeps until told otherwise: one value, written and read back by the same code."""

    GRADUAL = "gradual"  # colours blend between sections
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"

    @property
    def read(self) -> Read:
        return Read(self.value)


class CameraControl(StrEnum):
    """How a camera lamp is installed; values are the controls' entity keys."""

    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    GRADIENT = "gradient"

    @property
    def register(self) -> Register:
        """The register the control writes and reads back: the gradient is the gradual register."""
        return Register.GRADUAL if self is CameraControl.GRADIENT else Register(self.value)


class Switch(StrEnum):
    """A register shown as an on/off switch; values are the switches' entity keys."""

    GRADUAL = "gradual"

    @property
    def register(self) -> Register:
        return Register(self.value)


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
CAMERA_READS = (*(control.register.read for control in CameraControl), Read.CAMERA_STATUS)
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
STANDARD_CONFIRM: Mapping[Cap | EffectKind, Evidence] = MappingProxyType(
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
        Cap.VIDEO: Read.COLOUR_MODE,
        **dict.fromkeys(EffectKind, Read.COLOUR_MODE),
    }
)
# What a standard lamp acknowledges once an upload lands: a scene, a music body and every uploaded effect.
STANDARD_UPLOAD_ACKS: frozenset[Cap | EffectKind] = frozenset({Cap.SCENE, Cap.MUSIC, *EffectKind})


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


@dataclass(frozen=True)
class Writers:
    """The writer each action uses, standard unless named; a rule swaps any of them by version."""

    brightness: Callable[[int], bytes] = standard_commands.brightness
    static_colour: Callable[[Rgb, int, Rgb, int], bytes] = standard_commands.static_colour
    music_selector: Callable[[int, int], bytes] = standard_commands.music_selector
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
    # Another model's catalogue whose scene names the lamp also accepts, where users know its scenes by them.
    compatible: str | None = None

    @property
    def by_name(self) -> Catalogue:
        return catalogue(self.catalogue, self.compatible)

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


class IdentityValue(StrEnum):
    """What a rule can depend on: the lamp's versions, read from it, and its advertised protocol ID."""

    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    WIFI_FIRMWARE = "wifi_firmware"
    WIFI_HARDWARE = "wifi_hardware"
    PROTOCOL_ID = "protocol_id"

    @property
    def described(self) -> str:
        if self is IdentityValue.PROTOCOL_ID:
            return "protocol ID"
        return f"{self.replace('wifi_', 'Wi-Fi ').replace('_', ' ')} version"


class IdentityUnknownError(ValueError):
    """A rule needs an identity value the lamp has not reported yet."""

    def __init__(self, value: IdentityValue) -> None:
        super().__init__(f"{value.described} unknown")
        self.value = value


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
        """Whether every condition holds; a condition already false decides it, whatever else is unknown."""
        unknown: IdentityValue | None = None
        if self.protocol_ids is not None:
            if not seen.advertised:
                unknown = IdentityValue.PROTOCOL_ID
            elif seen.protocol_id not in self.protocol_ids:
                return False
        for name, value, least, below, one_of in self._bounds(seen):
            if least is None and below is None and one_of is None:
                continue
            if value is None:
                unknown = unknown or name
                continue
            if least is not None and value < parse(least):  # type: ignore[operator]
                return False
            if below is not None and value >= parse(below):  # type: ignore[operator]
                return False
            if one_of is not None and value not in {parse(version) for version in one_of}:
                return False
        if unknown is not None:
            raise IdentityUnknownError(unknown)
        return True

    def versions(self) -> dict[IdentityValue, set[Version]]:
        """Each version this alternative compares, with the versions it compares it against."""
        unseen = Seen(None, None, None, advertised=False)
        named: dict[IdentityValue, set[Version]] = {}
        for name, _value, least, below, one_of in self._bounds(unseen):
            for version in (*filter(None, (least, below)), *(one_of or ())):
                named.setdefault(name, set()).add(parse(version))  # type: ignore[arg-type]
        return named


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

    def uses(self) -> frozenset[IdentityValue]:
        return frozenset().union(*(when.uses() for case in self.cases for when in case.when))

    def outcome(self, seen: Seen) -> Mapping[str, Any]:
        """The settings for this identity; IdentityUnknownError while a case before the one that holds is undecided."""
        for case in self.cases:
            unknown: IdentityUnknownError | None = None
            for when in case.when:
                try:
                    if when.holds(seen):
                        return case.then
                except IdentityUnknownError as error:
                    unknown = unknown or error
            if unknown is not None:
                raise unknown
        return self.otherwise

    def protocol_ids(self) -> frozenset[ProtocolId]:
        return frozenset().union(*(when.protocol_ids or () for case in self.cases for when in case.when))


@dataclass(frozen=True)
class Model:
    sku: str
    protocol_ids: frozenset[ProtocolId]  # every one the reference lists for this model
    caps: frozenset[Cap]
    commands: StandardCommands
    status: StandardStatus
    rules: tuple[Rule, ...] = ()
    confirm: Mapping[Cap | EffectKind, Evidence] = STANDARD_CONFIRM
    # Uploads the lamp acknowledges: a refused or unanswered one is never started, since the slot holds what it held.
    upload_acks: frozenset[Cap | EffectKind] = STANDARD_UPLOAD_ACKS
    parts: tuple[Part, ...] = ()  # physically separate lights, each its own entity; none: the main light only
    # The identity values setup waits for; None: every value a rule uses. A value only some actions need may be
    # left out: until the lamp reports it, those actions are refused and the rest of the device works.
    setup_needs: frozenset[IdentityValue] | None = None
    scenes: Scenes | None = None
    music: Music | None = None
    effects: Mapping[EffectKind, EffectRoute] = field(default_factory=dict)  # the uploaded effects it takes
    video: Video | None = None
    video_sound_effects: bool = False  # the video mode command's sound effects take effect
    video_registers: frozenset[VideoSetting] = frozenset()  # white balance, relative brightness, blank screen
    camera_controls: bool = False  # strip direction, camera position, gradient and camera status
    switches: frozenset[Switch] = frozenset()  # registers shown as switches, whatever else shows them
    dreamview: bool = False  # leads a DreamView group of member lamps
    dreamview_same_brightness: bool = False  # one brightness for the whole group
    dreamview_members: int = 0  # how many member lamps a group holds
    # Effect families (scenes, music, video) an entry lists when its options name none; None: every supported one.
    default_effect_families: frozenset[str] | None = None
    pacing: Pacing = Pacing()
    experimental: bool = False
    confirmation_issue: int | None = None  # the model's support request, linked from setup and Studio

    @property
    def studio_categories(self) -> frozenset[str]:
        """Effect Studio's categories for the uploaded effects the lamp takes, besides scenes and music."""
        return frozenset(STUDIO_CATEGORIES[kind] for kind in self.effects)

    @property
    def transfers(self) -> frozenset[Transfer]:
        """The transfers its uploads may travel in."""
        return frozenset({Transfer.A3, *(route.transfer for route in self.effects.values())})

    def evidence(self, cap: Cap | EffectKind) -> Evidence | None:
        """What confirms a capability. Colour-only segment pages carry no brightness, so it trusts the ACK there."""
        if cap is Cap.SEGMENT_BRIGHTNESS and self.status.segment_query == "colour_segments":
            return ACK
        return self.confirm.get(cap)

    @property
    def registers(self) -> frozenset[Register]:
        """The registers something on the lamp writes: its camera controls and its switches."""
        camera = {control.register for control in CameraControl} if self.camera_controls else set()
        return frozenset(camera | {switch.register for switch in self.switches})

    @property
    def setting_reads(self) -> tuple[Read, ...]:
        camera = CAMERA_READS if self.camera_controls else ()
        switches = tuple(switch.register.read for switch in Switch if switch in self.switches)
        video = tuple(read for setting, read in VIDEO_SETTING_READS.items() if setting in self.video_registers)
        dreamview = tuple(
            read
            for read in DREAMVIEW_READS
            if self.dreamview and (read is not Read.DREAMVIEW_SAME_BRIGHTNESS or self.dreamview_same_brightness)
        )
        return tuple(dict.fromkeys((*camera, *switches, *video, *dreamview)))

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


@dataclass(frozen=True)
class Resolution:
    """A model as far as the lamp's identity is known."""

    known: Model  # every decided rule applied; an undecided rule leaves its settings as the model declares them
    pending: tuple[tuple[Rule, IdentityValue], ...]  # each undecided rule, with the value it waits for
    model: Model  # as declared, before any rule
    seen: Seen
    settings: Mapping[str, Any]  # what identity gives before any rule: an unlisted protocol ID is experimental

    @cached_property
    def candidates(self) -> list[Model]:
        """The model under each identity the lamp may still turn out to have, once per distinct outcome."""
        waiting = frozenset().union(*(rule.uses() for rule, _value in self.pending))
        axes = [_possible(self.model, self.seen, value) for value in IdentityValue if value in waiting]
        found: list[Model] = []
        for combo in product(*axes):
            seen = replace(self.seen, **{k: v for change in combo for k, v in change.items()})
            model = _resolve(self.model, seen, self.settings).known
            if model not in found:
                found.append(model)
        return found


_LOWEST: Version = (0, 0, 0)


def _possible(model: Model, seen: Seen, value: IdentityValue) -> list[dict[str, Any]]:
    """One identity value set to each version, or protocol ID, the rules can tell apart: each version a rule
    names, the next one up, and the lowest; each protocol ID a rule or the model names, and none."""
    if value is IdentityValue.PROTOCOL_ID:
        if seen.advertised:
            return [{}]
        ids = model.protocol_ids.union(*(rule.protocol_ids() for rule in model.rules))
        return [{"advertised": True, "protocol_id": protocol_id} for protocol_id in (None, *sorted(ids))]
    if getattr(seen, value) is not None:
        return [{}]
    named = set().union(
        *(when.versions().get(value, set()) for rule in model.rules for case in rule.cases for when in case.when)
    )
    points = {_LOWEST, *named, *((major, minor, patch + 1) for major, minor, patch in named)}
    return [{value.value: point} for point in sorted(points)]


def resolve(
    model: Model,
    firmware: str | None,
    hardware: str | None,
    protocol_id: ProtocolId | None = None,
    *,
    advertised: bool = True,
    wifi_firmware: str | None = None,
    wifi_hardware: str | None = None,
) -> Resolution:
    """Each rule's outcome for this identity, where what it needs is known.

    An unlisted protocol ID is our miss: the lamp is treated like the model's newest listed one and marked experimental.
    """
    unlisted = protocol_id is not None and protocol_id not in model.protocol_ids
    protocol = max(model.protocol_ids) if unlisted else protocol_id
    seen = Seen(parse(firmware), parse(hardware), protocol, advertised, parse(wifi_firmware), parse(wifi_hardware))
    return _resolve(model, seen, {"experimental": True} if unlisted else {})


def _resolve(model: Model, seen: Seen, base: Mapping[str, Any]) -> Resolution:
    settings = dict(base)
    pending: list[tuple[Rule, IdentityValue]] = []
    for rule in model.rules:
        try:
            settings.update(rule.outcome(seen))
        except IdentityUnknownError as error:
            pending.append((rule, error.value))
    return Resolution(replace(model, **settings), tuple(pending), model, seen, base)


def setup_needs(model: Model) -> frozenset[IdentityValue]:
    """The identity values setup waits for."""
    if model.setup_needs is not None:
        return model.setup_needs
    return frozenset().union(*(rule.uses() for rule in model.rules))


def every_part(model: Model) -> dict[str, Part]:
    """Every part some identity of the model has, by key: each is an entity whatever this lamp's identity."""
    return {part.key: part for outcome in outcomes(model) for part in outcome.parts}


def outcomes(model: Model) -> list[Model]:
    """The model under every combination of rule outcomes, for whatever must cover any identity."""
    choices = [(*(case.then for case in rule.cases), rule.otherwise) for rule in model.rules]
    return [replace(model, **{k: v for then in combo for k, v in then.items()}) for combo in product(*choices)]
