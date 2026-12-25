"""Connection reads, polling and reply layouts."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Literal

from ..protocol.converters import KelvinRange, Rgb, brightness_percent
from ..protocol.writers import standard_queries


class Read(StrEnum):
    """Readable status, named as the reply field it fills."""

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
    TOUCH_KEY = "touch_key"
    PROJECTOR_APPEARANCE = "projector_appearance"
    PARTS = "parts"
    SCENE_GROUPS = "scene_groups"
    POWER_ON_BEHAVIOUR = "power_on_behaviour"
    BRIGHTNESS_MODE = "brightness_mode"
    STRIP_DIRECTION = "strip_direction"
    CURTAIN_DIRECTION = "curtain_direction"
    CAMERA_POSITION = "camera_position"
    WHITE_BALANCE_CALIBRATED = "white_balance_calibrated"
    CAMERA_STATUS = "camera_status"
    GRADUAL = "gradual"
    CURRENT_LIMIT = "current_limit"
    LOW_BLUE_LIGHT = "low_blue_light"
    LOGO = "logo"
    WHITE_BALANCE = "white_balance"
    BLANK_SCREEN = "blank_screen"
    HDR_CONTRAST = "hdr_contrast"
    WHOLE_RELATIVE_BRIGHTNESS = "whole_relative_brightness"
    BLACK_BORDER = "black_border"
    RELATIVE_BRIGHTNESS = "relative_brightness"
    HDMI_INPUT = "hdmi_input"
    HDMI_BOX_LIGHT = "hdmi_box_light"
    VIDEO_SENSITIVITY = "video_sensitivity"
    COLOUR_CALIBRATION = "colour_calibration"
    VIDEO_SATURATION = "video_saturation"
    HDR_CALIBRATION = "hdr_calibration"  # what the last HDR calibration chose
    DREAMVIEW = "dreamview"
    DREAMVIEW_SATURATION = "dreamview_saturation"
    DREAMVIEW_SAMPLE = "dreamview_sample"
    DREAMVIEW_SAME_BRIGHTNESS = "dreamview_same_brightness"
    DREAMVIEW_SOUND = "dreamview_sound"
    DREAMVIEW_MEMBERS = "dreamview_members"  # each member's connection
    DREAMVIEW_BRIGHTNESS = "dreamview_brightness"  # the lamp's then each member's


type BulkReads = tuple[Read | Literal["source_parts", "source_mode", "section_chunk"], ...]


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
    pacing: Pacing = Pacing()
    retained_palette: bool = False
    power_refresh: Literal["full", "mode_on", "mode_and_pages", "mode_brightness_pages"] = "full"
    bulk_connect: BulkReads = ()
    optional_reads: tuple[Read, ...] = ()
    part_poll: Clock | None = None
    bulk_partial: bool = False
    unreported_sections: int = 0  # sections to read when the light count reply does not give their number


COUNT_READS = (Read.PHYSICAL_IC_COUNT, Read.CONFIGURED_STRINGS)
IDENTITY_READS = (Read.FIRMWARE, Read.HARDWARE, Read.PROTOCOL_ID, Read.WIFI_FIRMWARE, Read.WIFI_HARDWARE, *COUNT_READS)


@dataclass(frozen=True)
class ConnectRead:
    """One read a new connection makes, in our standard order (architecture §3.1). A required read is asked until it
    is answered, and the device is ready after the last one; an optional one is asked once, as the reference goes on
    without it."""

    read: Read
    optional: bool = False
    reply_interval: float | None = None  # wait for the opcode, not a usable identity value; repeat while connected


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


@dataclass(frozen=True)
class Queries:
    """The standalone query each read uses, standard unless named; a rule swaps any of them by version."""

    power: Callable[[], bytes] = standard_queries.power
    colour_mode: Callable[[], bytes] = standard_queries.colour_mode
    segments: Callable[[int], bytes] = standard_queries.segments
    gradual: Callable[[], bytes] = standard_queries.gradual
    power_on_behaviour: Callable[[], bytes] = standard_queries.power_on_behaviour


class SectionColour(StrEnum):
    """Source of section RGB while the mode reports a positive colour temperature."""

    PAGE = "page"
    REFILL = "refill"  # each white report seeds tint and full levels until the next pages
    TINT = "tint"  # the tint takes precedence over standalone pages
    RETAIN = "retain"  # standalone pages update levels but keep established colours


class WholeColourLayout(StrEnum):
    FLAGGED = "flagged"
    SIGNED_KELVIN = "signed_kelvin"


class InlineMusic(StrEnum):
    """Settings available in a music observation, independent of playback commands."""

    SINGLE = "single"
    STYLED = "styled"
    STYLED_CAPPED = "styled_capped"
    STYLED_SENSITIVITY = "styled_sensitivity"
    DEVICE_STYLE = "device_style"
    STANDARD_PALETTE = "standard_palette"


type PairKelvin = Callable[[Rgb], int | None]
type _PartFields = Callable[[Any, Any], Mapping[Any, object] | None]


@dataclass(frozen=True, slots=True)
class PartStatus:
    """How a lamp reports and settles its part switches."""

    query: Callable[[], bytes] | None = None  # None: the shared standalone or combined read
    replies: Mapping[str, _PartFields] = field(default_factory=dict)  # by the domain that carries the switches
    combined: Mapping[str, _PartFields] = field(default_factory=dict)  # the same within the combined reply
    connect: tuple[ConnectRead, ...] = ()  # after the section pages
    bulk: frozenset[Read] = frozenset()
    combined_name: str = "parts"  # the combined record that carries the switches
    combined_only: bool = False  # settings, sections and switches come only in a combined reply without the mode
    individual: bool = False  # each switch settles on its acknowledgement, and whole power follows the switches
    accept_unanswered: bool = False  # an unanswered switch counts as sent without a confirming read
    keep_one_on: bool = False
    exchange_ends: bool = False  # turning on the last part that is off is allowed
    remembers_appearance: bool = False  # chosen section colours survive a restart; put-back includes the switches
    put_back: tuple[tuple[str, int], ...] = ()  # further values a put-back needs
    lowest_section_level: int = 0


_TEMPERATURE_TABLE = KelvinRange(1000, 10000)


@dataclass(frozen=True)
class StandardStatus:
    """Status axis: standard "aa" queries; segment pages hold `segment_group_size` records."""

    brightness_reply: Callable[[int], int] = brightness_percent
    segment_group_size: int | None = None  # None: the lamp has no segment pages
    minimum_page_lights: int | None = None
    replay_levels_through: int | None = None
    # Initial state after identity has been resolved.
    connect: tuple[ConnectRead, ...] = STANDARD_READS
    requires_blending: bool = True  # setup waits for the blending setting, where the lamp has one
    # Kept up to date afterwards by polling. The lamp's own reports and the reads after a write keep
    # values current too; a value may be read at connect, kept up to date, or both.
    polled: tuple[PolledRead, ...] = STANDARD_POLLED
    reread_on: frozenset[Reread] = frozenset({Reread.POWER_CHANGED_OUTSIDE})
    # What the lamp's combined reply can carry beyond power, brightness and mode. Empty: no combined reply.
    bulk: frozenset[Read] = frozenset()
    bulk_connect: BulkReads = ()
    bulk_partial: bool = False  # a well-framed combined reply answers the read even when records are absent
    retained_palette: bool = False  # segment writes publish no pages; during effects, pages report static colours
    reports_light_count: bool = False
    mode_colour: bool = False  # the mode reply carries a one-segment lamp's static colour
    mode_colour_layout: WholeColourLayout | None = None  # standalone replies whose tag does not determine the layout
    companion_kelvin: KelvinRange | None = None
    reported_kelvin: KelvinRange = _TEMPERATURE_TABLE
    legacy_scene_id: bool = False
    remapped_mode: bool = False  # the shared strip controller replaces the original mode reader
    inline_music: InlineMusic | None = None
    inline_all_music_colours: bool = False
    reuse_music_colour: bool = False
    pair_kelvin: PairKelvin | None = None  # the mode reply has a colour for each of two lights; the white it stores
    section_colour: SectionColour = SectionColour.PAGE
    kelvin_bars: tuple[tuple[int, ...], ...] = ()  # the sections each of two mode-reply Kelvin values covers
    require_numeric_kelvin: bool = False
    part_status: PartStatus = PartStatus()
    part_mask_reply: bool = False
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
