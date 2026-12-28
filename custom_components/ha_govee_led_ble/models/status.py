"""Connection reads, polling and reply layouts."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any

from ..protocol.converters import KelvinRange, brightness_percent
from ..protocol.frame import schema_root
from ..protocol.writers import standard_queries
from .section_colour import SectionColour, SectionsShown

if TYPE_CHECKING:
    from .music_replies import MusicReading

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


type ReadName = str  # a `Read`, or a name of the lamp's own
type BulkReads = tuple[str, ...]  # `Read`s and the lamp's own record names


@dataclass(frozen=True, slots=True)
class SectionsToRead:
    """Sections to read on a lamp whose light count reply can give their number."""

    reported: Callable[[Any], int]
    otherwise: int


@dataclass(frozen=True, slots=True)
class Pacing:
    """Timeouts and operation intervals in seconds."""

    reply: float = 6.0
    read: float = 3.0
    byte_index_upload_interval: float = 0.0
    identity_interval: float = 0.0
    idle_release: float = 3.0
    hold_poll: float = 2.0
    state_poll: float = 15.0
    segment_poll: float = 60.0
    handshake: float = 6.0


@dataclass(frozen=True, slots=True)
class Connection:
    # Section and part fields set the static baseline in any mode.
    section_pages_report_static_appearance_in_any_mode: bool
    pacing: Pacing = Pacing()
    power_refresh: Callable[[bool], tuple[ReadName, ...]] | None = None  # reads after the lamp was switched; None: all
    bulk_connect: BulkReads = ()
    optional_reads: tuple[ReadName, ...] = ()
    part_poll: Clock | None = None
    bulk_partial: bool = False
    fresh_only: frozenset[ReadName] = frozenset()  # settings an earlier reading says nothing about
    sections_to_read: SectionsToRead | None = None  # None: all that the lamp has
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
    optional: bool = False
    reply_interval: float | None = None  # wait for the opcode, not a usable identity value; repeat while connected
    unless_known: bool = False  # asked again only while an earlier read of the same value went unanswered


VERSION_READS = (ConnectRead(Read.FIRMWARE), ConnectRead(Read.HARDWARE))  # first on every connection
connection_reads = (ConnectRead(Read.POWER), ConnectRead(Read.BRIGHTNESS), ConnectRead(Read.COLOUR_MODE))
SEGMENT_READS = (ConnectRead(Read.SEGMENTS),)
STANDARD_READS = (*connection_reads, *SEGMENT_READS)


class Clock(StrEnum):
    """When a held connection's poll reads a value: the clocks are the model's pacing."""

    EVERY_POLL = "every_poll"
    STATE = "state"  # pacing.state_poll
    SEGMENTS = "segments"  # pacing.segment_poll


@dataclass(frozen=True)
class PolledRead:
    """A value kept up to date on a held connection by asking for it again."""

    read: ReadName
    clock: Clock


STANDARD_POLLED = (
    PolledRead(Read.POWER, Clock.EVERY_POLL),
    PolledRead(Read.BRIGHTNESS, Clock.STATE),
    PolledRead(Read.COLOUR_MODE, Clock.STATE),
    PolledRead(Read.SEGMENTS, Clock.SEGMENTS),
)


@dataclass(frozen=True)
class Queries:
    """The standalone query each read uses, standard unless named; a rule swaps any of them by version."""

    power: Callable[[], bytes] = standard_queries.power
    colour_mode: Callable[[], bytes] = standard_queries.colour_mode
    segments: Callable[[int], bytes] = standard_queries.segments
    gradual: Callable[[], bytes] = standard_queries.gradual
    power_on_behaviour: Callable[[], bytes] = standard_queries.power_on_behaviour


type _PartFields = Callable[[Any, Any], Mapping[Any, object] | None]


@dataclass(frozen=True, slots=True)
class PartStatus:
    """How a lamp reports and settles its part switches."""

    query: Callable[[], bytes] | None = None  # None: the shared standalone or combined read
    replies: Mapping[str, _PartFields] = field(default_factory=dict)  # by the domain that carries the switches
    combined: Mapping[str, _PartFields] = field(default_factory=dict)  # the same within the combined reply
    connect: tuple[ConnectRead, ...] = ()  # after the section pages
    bulk: frozenset[ReadName] = frozenset()
    individual: bool = False  # each switch settles on its acknowledgement, and whole power follows the switches
    refuses: Callable[[Sequence[bool], bool], str | None] | None = None  # why not, given the switches and the request
    remembers_appearance: bool = False  # chosen section colours survive a restart; put-back includes the switches
    put_back: Mapping[tuple[str, int], str] = field(default_factory=dict)  # more fields, each with its own setting
    lowest_section_level: int = 0
    restore_order: tuple[int, ...] = ()  # part numbers, in the order a put-back switches them; off always goes first


_TEMPERATURE_TABLE = KelvinRange(1000, 10000)


@dataclass(frozen=True)
class StandardStatus:
    """Status axis: standard "aa" queries; segment pages hold `segment_group_size` records."""

    read_music: Callable[[Any], MusicReading]
    brightness_reply: Callable[[int], int] = brightness_percent
    segment_group_size: int | None = None  # None: the lamp has no segment pages
    minimum_page_lights: int | None = None
    # Initial state after identity has been resolved.
    connect: tuple[ConnectRead, ...] = STANDARD_READS
    requires_blending: bool = True  # setup waits for the blending setting, where the lamp has one
    # Kept up to date afterwards by polling. The lamp's own reports and the reads after a write keep
    # values current too; a value may be read at connect, kept up to date, or both.
    polled: tuple[PolledRead, ...] = STANDARD_POLLED
    power_refresh: Callable[[bool], tuple[ReadName, ...]] | None = None  # reads after the lamp was switched; None: all
    # What the lamp's combined reply can carry beyond power, brightness and mode. Empty: no combined reply.
    bulk: frozenset[ReadName] = frozenset()
    bulk_connect: BulkReads = ()
    bulk_partial: bool = False  # a well-framed combined reply answers the read even when records are absent
    reports_light_count: bool = False
    reads_unasked: bool = True
    reported_kelvin: KelvinRange = _TEMPERATURE_TABLE
    unused_modes: frozenset[int] = frozenset()  # tags the lamp's schema describes that this controller does not use
    section_colour: SectionColour | None = None  # None: the section pages are always right
    sections_shown: SectionsShown | None = None  # None: each section shows the colour it last reported
    part_status: PartStatus = PartStatus()
    part_mask_reply: bool = False
    queries: Queries = Queries()

    @property
    def reads(self) -> frozenset[ReadName]:
        refreshed = (*self.power_refresh(True), *self.power_refresh(False)) if self.power_refresh else ()
        polled = frozenset(step.read for step in self.polled)
        return frozenset(step.read for step in self.connect) | polled | frozenset(refreshed)

    @property
    def page_size(self) -> int:
        """Records per segment page, on a lamp that has pages."""
        if self.segment_group_size is None:
            raise ValueError("the lamp has no segment pages")
        return self.segment_group_size
