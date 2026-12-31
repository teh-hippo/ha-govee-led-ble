"""Connection reads, polling and reply layouts."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, Final, Literal

from ..protocol.converters import KelvinRange
from ..protocol.frame import schema_root
from .section_colour import SectionColour, SectionsShown

if TYPE_CHECKING:
    from .music_replies import MusicReading
    from .vocab import Evidence

ColourMode = schema_root("standard_status").ColourMode


class Read(StrEnum):
    """Readable status that shared code names, each named as the reply field it fills."""

    POWER = "power"
    BRIGHTNESS = "brightness"
    COLOUR_MODE = "colour_mode"
    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    PROTOCOL_ID = "protocol_id"
    WIFI_FIRMWARE = "wifi_firmware"  # the Wi-Fi chip's own versions
    WIFI_HARDWARE = "wifi_hardware"
    PHYSICAL_IC_COUNT = "physical_ic_count"  # the lights the lamp counts installed
    CONFIGURED_STRINGS = "configured_strings"
    SEGMENTS = "segments"
    BULK_STATUS = "bulk_status"
    LAMP_PRESETS = "lamp_presets"
    APPEARANCE = "appearance"
    PARTS = "parts"
    SCENE_GROUPS = "scene_groups"
    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    STRIP_DIRECTION = "strip_direction"
    CAMERA_POSITION = "camera_position"
    CAMERA_STATUS = "camera_status"
    GRADUAL = "gradual"
    CURRENT_LIMIT = "current_limit"
    WHITE_BALANCE = "white_balance"
    BLANK_SCREEN = "blank_screen"
    WHOLE_RELATIVE_BRIGHTNESS = "whole_relative_brightness"
    BLACK_BORDER = "black_border"
    RELATIVE_BRIGHTNESS = "relative_brightness"
    DREAMVIEW = "dreamview"
    DREAMVIEW_SATURATION = "dreamview_saturation"
    DREAMVIEW_SAMPLE = "dreamview_sample"
    DREAMVIEW_SAME_BRIGHTNESS = "dreamview_same_brightness"
    DREAMVIEW_SOUND = "dreamview_sound"
    DREAMVIEW_MEMBERS = "dreamview_members"  # each member's connection
    DREAMVIEW_BRIGHTNESS = "dreamview_brightness"  # the lamp's then each member's
    REMOTE_PAIRING = "remote_pairing"  # whether the lamp has a remote of its own paired


type ReadName = str  # a `Read`, or a name of the lamp's own
type BulkReads = tuple[str, ...]  # `Read`s and the lamp's own record names


REREAD_EVERYTHING: Final = "everything"  # all the state is read again
EVERY_SECTION: Final = "every section"  # every section the lamp has is read
READ_BY_NAME: Final = "by read name"  # asked with the standard read of the same name

type OnReading = Callable[[int], bool]  # whether a value the lamp reports means on


def exactly_one(value: int) -> bool:
    return value == 1


def not_zero(value: int) -> bool:
    return value != 0


def one_or_zero(value: int) -> bool | None:
    """One for on, zero for off; any other value says neither."""
    return {0: False, 1: True}.get(value)


@dataclass(frozen=True, slots=True)
class SectionsToRead:
    """Sections to read on a lamp whose light count reply can give their number."""

    reported: Callable[[Any], int]
    otherwise: int


type PowerRefresh = Callable[[bool], tuple[ReadName, ...]] | Literal["everything"]
type SectionsRead = SectionsToRead | Literal["every section"]


@dataclass(frozen=True, slots=True)
class Pacing:
    """Timeouts and operation intervals in seconds."""

    identity_interval: float  # before each identity read; the lamp says how long
    reply: float
    read: float
    poll: float
    state_poll: float
    segment_poll: float
    handshake: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Addresses:
    """The Bluetooth service that controls the lamp, and where in it to write and to listen."""

    service: str
    write: str
    read: str


@dataclass(frozen=True, slots=True)
class Connection:
    # Section and part fields set the static baseline in any mode.
    section_pages_report_static_appearance_in_any_mode: bool
    pacing: Pacing
    addresses: Addresses = field(kw_only=True)
    power_refresh: PowerRefresh = field(kw_only=True)  # what is read after the lamp was switched
    bulk_connect: BulkReads = ()
    optional_reads: tuple[ReadName, ...] = ()
    fresh_only: frozenset[ReadName] = frozenset()  # settings an earlier reading says nothing about
    sections_to_read: SectionsRead = field(kw_only=True)
    after_connect: tuple[bytes, ...] = ()  # commands sent once per connection, after its state reads


COUNT_READS = (Read.PHYSICAL_IC_COUNT, Read.CONFIGURED_STRINGS)
# Every lamp asks and answers these alike, so they need no rules chosen for the lamp.
SCHEMA_READS = (Read.FIRMWARE, Read.HARDWARE, Read.PROTOCOL_ID, Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE)
IDENTITY_READS = (*SCHEMA_READS, *COUNT_READS)


@dataclass(frozen=True)
class ConnectRead:
    """One read a new connection makes, in our standard order (architecture §3.1). A required read is asked until it
    is answered, and the device is ready after the last one; an optional one is asked once, as the reference goes on
    without it."""

    read: ReadName
    optional: bool
    reply_interval: float | None = None  # wait for the opcode, not a usable identity value; repeat while connected
    unless_known: bool = field(kw_only=True)  # asked again only while an earlier read of the same value went unanswered
    only_in: str | None = None  # the mode the lamp must report first


class Clock(StrEnum):
    """When the poll reads a value: the clocks are the model's pacing."""

    EVERY_POLL = "every_poll"
    STATE = "state"  # pacing.state_poll
    SEGMENTS = "segments"  # pacing.segment_poll


@dataclass(frozen=True)
class PolledRead:
    """A value kept up to date by asking for it again."""

    read: ReadName
    clock: Clock


@dataclass(frozen=True)
class Queries:
    """The reads that differ between lamps, each as the lamp's own reports and settings name it."""

    colour_mode: Callable[[], bytes] | None  # None: no mode report
    segments: Callable[[int], bytes] | None  # None: no section report
    gradual: Callable[[], bytes] | None  # None: no such setting
    power_on_behaviour: Callable[[], bytes] | None  # None: no such setting


type _PartFields = Callable[[Any, Any], Mapping[Any, object] | None]


@dataclass(frozen=True, slots=True)
class PartStatus:
    """How a lamp reports and settles its part switches."""

    # None: no switched parts; READ_BY_NAME: the standard read of `parts`
    query: Callable[[], bytes] | Literal["by read name"] | None = field(kw_only=True)
    replies: Mapping[str, _PartFields] = field(default_factory=dict)  # by the domain that carries the switches
    combined: Mapping[str, _PartFields] = field(default_factory=dict)  # the same within the combined reply
    connect: tuple[ConnectRead, ...] = ()  # after the section pages
    individual: bool = field(
        kw_only=True
    )  # each switch settles on its acknowledgement, and whole power follows the switches
    wakes_alone: bool = field(
        kw_only=True
    )  # switching a part on wakes a lamp that is off with that part alone; whole power would light every part
    refuses: Callable[[Sequence[bool], bool], str | None] | None = None  # why not, given the switches and the request
    remembers_appearance: bool = field(
        kw_only=True
    )  # chosen section colours survive a restart; put-back includes the switches
    # More fields of the steady look, each with the setting of the lamp's own that confirms it.
    put_back: Mapping[tuple[str, int], str] = field(default_factory=dict)
    confirm: Evidence | None = field(kw_only=True)  # a part switch's; None: no parts


NO_PART_STATUS = PartStatus(
    query=None,
    individual=False,
    wakes_alone=False,
    remembers_appearance=False,
    confirm=None,
)  # no switched parts


@dataclass(frozen=True)
class StandardStatus:
    """Status axis: standard "aa" queries; segment pages hold `segment_group_size` records."""

    read_music: Callable[[Any], MusicReading] | None  # None: the lamp has no music
    brightness_reply: Callable[[int], int]
    segment_group_size: int | None  # None: the lamp has no segment pages
    segment_group_grows_to: int | None  # None: the size above is known
    # Initial state after identity has been resolved.
    connect: tuple[ConnectRead, ...]
    # Kept up to date afterwards by polling. The lamp's own reports and the reads after a write keep
    # values current too; a value may be read at connect, kept up to date, or both.
    polled: tuple[PolledRead, ...]
    power_refresh: PowerRefresh
    # What the lamp's combined reply can carry beyond power, brightness and mode. Empty: no combined reply.
    bulk: tuple[ReadName, ...]
    bulk_connect: BulkReads
    bulk_partial: bool  # a well-framed combined reply answers the read even when records are absent
    reports_light_count: bool
    reads_unasked: bool
    level_zero_shows: int | None  # what a section reported at level 0 shows as; None: as reported
    reported_whites: KelvinRange | None  # None: it has no white control
    unused_modes: frozenset[int]  # tags the lamp's schema describes that this controller does not use
    section_colour: SectionColour | None  # None: the section pages are always right
    sections_shown: SectionsShown | None  # None: each section shows the colour it last reported
    part_status: PartStatus
    part_mask_reply: bool
    queries: Queries

    @property
    def reads(self) -> frozenset[ReadName]:
        refresh = self.power_refresh
        refreshed = () if refresh == REREAD_EVERYTHING else (*refresh(True), *refresh(False))
        polled = frozenset(step.read for step in self.polled)
        return frozenset(step.read for step in self.connect) | polled | frozenset(refreshed)

    @property
    def page_size(self) -> int:
        """Records per segment page, on a lamp that has pages."""
        if self.segment_group_size is None:
            raise ValueError("the lamp has no segment pages")
        return self.segment_group_size

    @property
    def reported_kelvin(self) -> KelvinRange:
        if self.reported_whites is None:
            raise ValueError("the lamp has no white control")
        return self.reported_whites
