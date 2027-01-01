"""Product declarations evaluated against a single observed lamp."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from functools import cached_property, partial
from itertools import product
from types import MappingProxyType
from typing import Any, Literal, get_args

from ..protocol.converters import PERCENT_SCALE, BrightnessRegister, BrightnessScale, KelvinRange, Rgb
from ..protocol.transport import Transfer
from ..protocol.writers import (
    camera_controls,
    cut_length,
    light_count,
    masked_music,
    parts,
    plain_music,
    power_on,
    register_brightness_commands,
    standard_commands,
    standard_queries,
    whole_music,
)
from ..protocol.writers.recolour import Recolour
from . import section_colour
from .actions import Action
from .appearance import Appearance
from .authoring import Slider
from .capabilities import Capability
from .catalogue import Scene, SceneType
from .design_routes import Choices, Editors, bind_designs
from .dreamview import MOVIE_FIRST_GROUP, MUSIC_GROUP, SEPARATE_GROUP, VIDEO_GROUP, DreamView
from .editing import Editor
from .effects import (
    EffectKind,
    EffectName,
    EffectRoute,
    SectionEditor,
    Start,
)
from .geometry import ConfiguredStrings, CountRule, Geometry, SceneGroupLayout, SectionLayout
from .identity import (
    Advertised,
    AwaitAdvertisement,
    Decision,
    IdentityUnresolvedError,
    NameChosen,
    ProtocolRules,
    Rejected,
)
from .lamp_presets import DevicePresets
from .layered_presets import LayerLimits
from .light_routes import bind_commands
from .music import CarryOver, Span, bind_music
from .music_replies import ReadMusic
from .own_protocol import OwnProtocol
from .painting import EverySection, GroupedColours, OneByOneWithWhites, SectionsUpload, in_section_order, one_by_one
from .preset_list import no_sound, paged_presets, preset_list
from .put_back import (
    BlackGoesBackAs,
    GroupsThenLevels,
    LevelsInGroups,
    LevelsTogether,
    OrdinaryLook,
    PackedLook,
    PutBack,
    SwitchEach,
    SwitchesTogether,
    UploadWithLevels,
    colour_alone,
    levels_one_by_one,
    no_switches,
)
from .refusals import Refusal
from .remote import Remote
from .report_routes import bind_reports
from .scene_groups import SceneGrouping
from .scenes import SceneMenu, SceneOffer, SceneRoutes, Scenes, bind_scenes
from .section_colour import SectionColour, SectionsShown
from .static_colour import StaticColour
from .status import (
    IDENTITY_READS,
    NO_PART_STATUS,
    Clock,
    Connection,
    ConnectRead,
    OnReading,
    Pacing,
    PartStatus,
    PolledRead,
    Read,
    ReadName,
    StandardStatus,
    exactly_one,
    not_zero,
)
from .upload_terms import AfterLastPacket, FromFirstPacket, LayeredReply, ReadsAnswered, UploadDeadline
from .versions import ReportedVersion
from .video import (
    BlackBorderControl,
    BlankScreenControl,
    VideoContract,
    VideoControl,
    VideoNames,
    WhiteBalance,
    WholeBrightness,
    timed_blank_screen,
)
from .video import Video as VideoOptions
from .video_routes import bind_video
from .vocab import (
    ACK,
    BLACK,
    VIDEO_SETTING_READS,
    Control,
    ControlName,
    ControlSpec,
    Evidence,
    LayeredPreset,
    MusicMode,
    NativeFamily,
    NativePreset,
    NumberSpec,
    PaintSpec,
    PaletteSpec,
    Register,
    RegisterName,
    SelectSpec,
    SensorSpec,
    StandardCommands,
    SwitchSpec,
    VideoSetting,
)
from .vocab import Music as MusicOptions

_WHOLE_LAMP = 1  # the sections of a lamp that declares none: all of it, as one


def _known(lights: int | None) -> int:
    """The light count of a lamp whose sections depend on it, which therefore always has one."""
    assert lights is not None
    return lights


@dataclass(frozen=True, slots=True)
class Operation:
    name: str
    writer: Callable[..., Any] | None = None  # the lamp's own command, where no shared writer fits
    recover: bool = field(kw_only=True)  # read again once the lamp is back
    readable: bool = field(kw_only=True)  # False: the lamp takes it and never reports it


@dataclass(frozen=True, slots=True)
class PartSwitch:
    writer: Callable[..., Any]
    combined: bool  # one command carries every part's switch
    indices: Mapping[str, int] = field(default_factory=dict)

    def __call__(self, **parts: int) -> PartSwitch:
        return replace(self, indices=MappingProxyType(parts))

    def __hash__(self) -> int:
        return hash((self.writer, self.combined, frozenset(self.indices.items())))


@dataclass(frozen=True, slots=True)
class Levels:
    groups: tuple[tuple[int, ...], ...] = ()

    def together(self, *groups: tuple[int, ...]) -> Levels:
        return replace(self, groups=groups)


@dataclass(frozen=True, slots=True)
class EdgeLevels:
    preserve_pair: bool
    editor: Slider  # each edge's level
    confirm: Evidence = field(kw_only=True)


@dataclass(frozen=True, slots=True)
class Prepared:
    frames: list[bytes]
    shows: Mapping[Any, object]


@dataclass(frozen=True, slots=True)
class Setting(Operation):
    query: Callable[[], bytes] | None = None  # for the register reads that have more than one form
    spec: ControlSpec = field(kw_only=True)  # its control
    shows: Callable[[int], Mapping[Any, object]] | None = None  # what replies then report; None: only its own value
    # What a write needs the lamp to report first, and the command built from that.  It refuses by raising
    # `ValueError`, and answers None where the reply is not enough.
    asks: ReadName | None = None
    prepare: Callable[[int, Mapping[Any, object]], Prepared | None] | None = None
    required: bool = field(kw_only=True)  # set-up fails when a returning lamp leaves its read unanswered
    trusts_ack: bool = field(kw_only=True)  # confirmed by the lamp accepting it, though it can be read
    ack_each: bool = field(kw_only=True)  # each frame waits for the one before it to be acknowledged
    is_on: OnReading | None = None  # for a switch that shared code reads

    def __post_init__(self) -> None:
        if getattr(self.spec, "register", None) in (Register.GRADUAL, Register.CURRENT_LIMIT) and not self.is_on:
            raise ValueError(f"{self.name} states which reported values mean on")


@dataclass(frozen=True, slots=True)
class Menu:
    name: str
    paint_count: int | None = None
    choices: Choices | None = None  # what this lamp's editor offers; None: the menu has no set of choices
    editor: Editor | None = None  # the lamp's own editor, where shared code has none

    def __call__(self, choices: Choices | None = None, /, *, editor: Editor | None = None) -> Menu:
        return replace(self, choices=choices, editor=editor)


@dataclass(frozen=True, slots=True, kw_only=True)
class PaletteMenu(Menu):
    name: str = "palettes"
    combined: bool  # one design can hold several effects
    listed_families: frozenset[str] | None  # the effect families listed until the user picks; None: all of them


@dataclass(frozen=True, slots=True)
class Observation:
    name: str
    arguments: tuple[object, ...] = ()


@dataclass(frozen=True, slots=True)
class Brightness:
    scale: BrightnessScale  # between a percentage and what the lamp's register holds
    write: Callable[[int], bytes]
    confirm: Observation


@dataclass(frozen=True, slots=True)
class White:
    kelvin: KelvinRange
    direct_rgb: tuple[int, int, int]  # what a temperature write carries as its picked colour
    groups: Parts | None = None

    def together(self, groups: Parts) -> White:
        return replace(self, groups=groups)


type ColourRead = Literal[Read.COLOUR_MODE, Read.SEGMENTS]


@dataclass(frozen=True, slots=True)
class Controls:
    power: Callable[[bool], bytes] = field(kw_only=True)
    brightness: Brightness = field(kw_only=True)
    confirm_power: Observation = field(kw_only=True)
    power_is_on: OnReading = field(kw_only=True)
    combined_power_is_on: OnReading | None = field(default=None, kw_only=True)  # None: no combined reply
    rgb: StaticColour | None = None
    white: White | None = None
    confirm_rgb: ColourRead | Observation | None = field(kw_only=True)  # None without the control
    confirm_white: ColourRead | Observation | None = field(kw_only=True)


# The sections a chosen white or brightness goes to, from those picked and the colour each section shows.
type Reach = Callable[[tuple[int, ...], Callable[[int], object]], tuple[int, ...]]


def as_picked(picked: tuple[int, ...], _shown: Callable[[int], object]) -> tuple[int, ...]:
    """Only the sections picked."""
    return picked


@dataclass(frozen=True, slots=True)
class Sections:
    count: int | SectionLayout
    rgb: StaticColour | None = None
    white: White | None = None
    brightness: Levels | None = None
    confirm: ColourRead | Observation = field(kw_only=True)
    confirm_brightness: Read | Observation | None = field(kw_only=True)  # None without the control
    lowest_brightness: int | None = field(kw_only=True)  # the least a user may ask of a section; None without it
    unlit: Rgb = field(kw_only=True)  # what a section picked black is sent as
    white_reach: Reach = field(kw_only=True)
    brightness_reach: Reach = field(kw_only=True)
    every_section: EverySection = field(kw_only=True)  # what painting every section in several colours sends

    def sent(self, colour: Rgb) -> Rgb:
        return self.unlit if colour == BLACK else colour

    def shown[Colour](self, colour: Colour) -> Colour | Rgb:
        """An unlit section is black, whether the lamp reports what it was sent or zeroes."""
        return BLACK if colour == self.unlit else colour

    def __post_init__(self) -> None:
        if (self.brightness is None) != (self.lowest_brightness is None):
            raise ValueError("sections state their lowest brightness exactly when they have that control")


@dataclass(frozen=True, slots=True)
class PartControls:
    power: PartSwitch | None = None
    brightness: Levels | None = None
    rgb: Operation | None = None
    white: White | None = None


@dataclass(frozen=True, slots=True)
class Part:
    key: str
    title: str  # the translation key of its light, and of its switch with `_enabled`
    enable: int
    segments: tuple[int, ...]
    controls: PartControls
    level_setting: str | None = None  # the lamp's own settings that hold the part's level and white, where it has
    white_setting: str | None = None  # no sections; each also names the field that reports it

    @property
    def capabilities(self) -> frozenset[Capability]:
        found = set[Capability]()
        if self.controls.rgb:
            found.add(Capability.RGB)
        if self.controls.white:
            found.add(Capability.COLOUR_TEMP)
        if self.controls.brightness:
            found.add(Capability.SEGMENT_BRIGHTNESS)
        return frozenset(found)


@dataclass(frozen=True, slots=True)
class Parts:
    members: Mapping[str, tuple[int, ...]]

    def controls(
        self,
        *,
        titles: Mapping[str, str],
        power: PartSwitch,
        brightness: Levels | None,
        rgb: Operation,
        white: White | None = None,
    ) -> tuple[Part, ...]:
        controls = PartControls(power, brightness, rgb, white)
        parts = []
        for index, (name, sections) in enumerate(self.members.items()):
            parts.append(Part(name, titles[name], power.indices.get(name, index), sections, controls))
        return tuple(parts)


@dataclass(frozen=True, slots=True)
class Upload:
    route: EffectRoute

    def sent_as(self, transfer: str) -> Upload:
        """The body travels in this transfer."""
        return Upload(replace(self.route, transfer=Transfer(transfer)))


@dataclass(frozen=True, slots=True)
class Uploader:
    """An upload the lamp keeps: in one of its DIY slots, under one code it names, or started as a scene."""

    transfer: Transfer
    start: Start

    def __call__(
        self,
        *,
        slots: tuple[int, int] | None = None,  # the first and last slot
        fixed: int | None = None,
        default: int | None = None,
        upload_reply: LayeredReply,
        before_write_interval: float,
        authored_before_write_interval: float | None = None,
        write_start: Callable[[int], bytes],
        numbered: bool,  # the upload repeats the slot it is saved in
        body_destination: int | None = None,  # what a counted body names where it repeats none
        confirm_start: bool,  # the lamp must accept the upload before it is asked to start
    ) -> Upload:
        if (slots, fixed, default) == (None, None, None) or (slots is not None and fixed is not None):
            raise ValueError("An upload names either the lamp's DIY slots or one code")
        return Upload(
            EffectRoute(
                self.transfer,
                self.start,
                write_start,
                default_code=default,
                fixed_code=fixed,
                destination_range=slots,
                upload_destination=numbered,
                body_destination=body_destination,
                upload_reply=upload_reply,
                before_write_interval=before_write_interval,
                authored_before_write_interval=authored_before_write_interval,
                confirm_start=confirm_start,
            )
        )


@dataclass(frozen=True, slots=True)
class Design:
    editor: Menu
    apply: Upload
    confirm: Observation = field(kw_only=True)

    def __post_init__(self) -> None:
        if self.editor.name == "layers" and self.apply.route.authored_before_write_interval is None:
            raise ValueError("a layers editor states the wait for layers authored without a template")

    @property
    def kinds(self) -> tuple[EffectName, ...]:
        match self.editor.name:
            case "paint":
                return (EffectKind.PAINTED,)
            case "palettes":
                if isinstance(self.editor, PaletteMenu) and self.editor.combined:
                    return EffectKind.PALETTE, EffectKind.PALETTE_COMBINED
                return (EffectKind.PALETTE,)
            case "layers":
                return (EffectKind.LAYERED,)
            case name:
                return (name,)

    @property
    def route(self) -> EffectRoute:
        route = self.apply.route
        if self.editor.editor is not None:
            return replace(route, editor=self.editor.editor)
        return route


@dataclass(frozen=True, slots=True)
class Music:
    programmes: tuple[MusicMode, ...] | Callable[[int], tuple[MusicMode, ...]]  # the last for a light count
    start: Callable[..., bytes] | None  # None: every effect brings its own
    sensitivity: Span = field(kw_only=True)  # an effect starts here when no level is asked for
    start_mode: str = field(kw_only=True)  # the effect Studio starts a new design with
    confirm: Observation = field(kw_only=True)
    carry: CarryOver = field(kw_only=True)
    upload_reply: LayeredReply | None = field(kw_only=True)  # an effect upload's acknowledgement; None: none uploads
    before_write_interval: float = field(kw_only=True)  # seconds before each write of a music request


@dataclass(frozen=True, slots=True)
class Video:
    modes: tuple[tuple[str, str], ...]  # each mode and the name it takes
    contract: VideoContract
    names: VideoNames = field(kw_only=True)
    confirm: Observation = field(kw_only=True)
    mode_settings: frozenset[VideoSetting] = field(kw_only=True)  # the settings its mode command takes
    blank_screen: BlankScreenControl | None = None
    border: BlackBorderControl | None = field(kw_only=True)
    whole_brightness: WholeBrightness | None = None  # on a lamp that has one
    controls: tuple[VideoControl, ...] = ()
    edges: EdgeLevels | None = None
    sound: bool = field(kw_only=True)
    white_balance: WhiteBalance | None = None


@dataclass(frozen=True, slots=True)
class Lights:
    count: int | None
    strings: ConfiguredStrings | None = None
    physical_limit: int | None = None  # the most lights the lamp takes
    odd_count: CountRule | None = None  # None: the lamp's page never reads a light count

    def __post_init__(self) -> None:
        if self.odd_count is not None and self.physical_limit is None:
            raise ValueError("a rule for an unusable light count needs the most the lamp takes")

    def groups(self, size: int, *, limit: int, round_up: bool, fewest: int) -> SectionLayout:
        return SectionLayout(size, limit, round_up, fewest)


@dataclass(frozen=True, slots=True)
class Installation:
    """How many lights are installed, the counts a user may choose and how the lamp is told."""

    lights: Lights
    counts: Sequence[int]
    per_string: int | None = None
    spec: ControlSpec = field(kw_only=True)  # the count's control
    writer: Callable[..., Any] | None = field(kw_only=True)  # None: the count is set by calibrating it
    calibrate: Callable[[int], list[bytes]] | None = None
    cancel: Callable[[], bytes] | None = None
    confirm: Evidence = field(kw_only=True)  # a new count's
    reread: tuple[ReadName, ...] = field(kw_only=True)  # what a new count may also change

    @property
    def control(self) -> ControlName:
        if not self.per_string:
            return Control.LIGHT_COUNT
        return Control.BULB_COUNT if self.per_string == 1 else Control.CONFIGURED_STRINGS


@dataclass(frozen=True, slots=True, kw_only=True)
class CameraReport(Observation):
    name: str = "camera_status"
    spec: SensorSpec  # the camera's sensor
    only_in: str  # the mode it is read in


@dataclass(frozen=True, slots=True, kw_only=True)
class BulkReport(Observation):
    name: str = "bulk"
    reads: tuple[ReadName, ...]
    partial: bool


@dataclass(frozen=True, slots=True)
class UntilMoreArrive:
    """Sections in each page, until the lamp's own pages prove it sends more."""

    size: int
    more: int


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionReport(Observation):
    name: str = "sections"
    size: int
    grows_to: int | None  # the size to read by once the pages prove it; None where the size is known
    colour_only: bool
    colour: SectionColour | None  # None: the pages are always right
    shown: SectionsShown | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class ModeReport(Observation):
    name: str = "mode"
    flagged: bool  # asked with the flagged query
    unused: frozenset[int]  # modes the schema describes that this controller does not use


@dataclass(frozen=True, slots=True, kw_only=True)
class MusicReport(Observation):
    name: str = "music"
    read: ReadMusic


@dataclass(frozen=True, slots=True)
class Reports:
    physical: int | None
    configured: int | None
    sends_more_sections: bool
    sections_show_white_rgb = section_colour.SECTIONS_SHOW_WHITE_RGB
    steady_reply_fills_sections_white = section_colour.STEADY_REPLY_FILLS_SECTIONS_WHITE
    ack = Observation("ack")
    brightness = Observation("brightness")

    @staticmethod
    def camera_status(spec: SensorSpec, *, only_in: str) -> CameraReport:
        return CameraReport(spec=spec, only_in=only_in)

    external_music = Observation("external_music")
    light_count = Observation("light_count")  # it says so itself when the count changes
    mode = ModeReport(flagged=True, unused=frozenset())
    mode_by_plain_query = ModeReport(flagged=False, unused=frozenset())
    nothing_unasked = Observation("nothing_unasked")  # the reference ignores every report the lamp sends unasked

    @staticmethod
    def mode_without(unused: frozenset[int]) -> ModeReport:
        return ModeReport(flagged=True, unused=unused)

    @staticmethod
    def music(reader: ReadMusic) -> MusicReport:
        return MusicReport(read=reader)

    @staticmethod
    def on_connect(*reads: ReadName) -> Observation:
        """The state reads on a new connection, in the lamp's order."""
        return Observation("on_connect", tuple(ConnectRead(each, optional=False, unless_known=False) for each in reads))

    @staticmethod
    def polled(
        *,
        every_poll: tuple[ReadName, ...],
        state: tuple[ReadName, ...],
        segments: tuple[ReadName, ...],
        then: tuple[PolledRead, ...] = (),  # further polls, asked after those
    ) -> Observation:
        """What keeps the state up to date, by the clock it is asked on."""
        clocks = ((Clock.EVERY_POLL, every_poll), (Clock.STATE, state), (Clock.SEGMENTS, segments))
        return Observation("polled", (*(PolledRead(each, clock) for clock, reads in clocks for each in reads), *then))

    @staticmethod
    def section_level_zero_shows(level: int) -> Observation:
        """A section the lamp reports at level 0 shows, and goes back, as `level`."""
        return Observation("section_level_zero_shows", (level,))

    @staticmethod
    def after_power_change(*reads: ReadName) -> Observation:
        """The reads after power changed outside the integration, whichever way it went."""
        return Observation("after_power_change", reads)

    exactly_one = staticmethod(exactly_one)
    not_zero = staticmethod(not_zero)
    power = Observation("power")
    scene = Observation("scene")

    @staticmethod
    def bulk(*reads: ReadName, partial: bool) -> BulkReport:
        """What one combined read asks for, in the lamp's order; `partial`: a reply missing records answers it."""
        return BulkReport(reads=reads, partial=partial)

    def sections(
        self,
        size: int | UntilMoreArrive,
        *,
        colour_only: bool,
        colour: SectionColour | None,
        shown: SectionsShown | None = None,
    ) -> SectionReport:
        grows_to = None
        if isinstance(size, UntilMoreArrive):
            size, grows_to = (size.more, None) if self.sends_more_sections else (size.size, size.more)
        return SectionReport(
            size=size,
            grows_to=grows_to,
            colour_only=colour_only,
            colour=colour,
            shown=shown,
        )

    static_mode = Observation("static_mode")
    switch_mask = Observation("switch_mask")
    video = Observation("video")

    @property
    def reported_lights(self) -> int:
        """The light count the lamp reported, or 0 before it reports one."""
        return self.physical or 0

    def installed_lights(self, *, nominal: int, physical_limit: int, odd_count: CountRule | None) -> Lights:
        # The rule was applied to the count as it arrived.
        counted = self.physical is not None and odd_count is not None
        return Lights(self.physical if counted else nominal, physical_limit=physical_limit, odd_count=odd_count)

    def strings(
        self,
        counts: Sequence[int],
        *,
        bulbs: int,
        nominal: int,
        reported: range,
        physical_limit: int,
        odd_count: CountRule | None,
    ) -> Lights:
        capacity = min(max(reported) * bulbs, physical_limit)
        value = self.configured
        length = min(value * bulbs, capacity) if value is not None and value in reported else nominal
        lights = self.installed_lights(nominal=length, physical_limit=physical_limit, odd_count=odd_count)
        return replace(lights, strings=ConfiguredStrings(bulbs, tuple(counts), max(reported)))


_strip_direction = partial(camera_controls.control, "strip_direction")
_current_limit = partial(standard_commands.flag, "current_limit")
_gradual_14 = partial(standard_commands.flag, "gradual_14")


def _setting(name: str, writer: Callable[..., Any], query: Callable[[], bytes] | None) -> Callable[..., Setting]:
    """A verb for one setting.  The lamp states its control and how the setting is read back and confirmed."""

    def declared(
        spec: ControlSpec,
        *,
        recover: bool,
        required: bool,
        readable: bool,
        trusts_ack: bool,
        ack_each: bool,
        is_on: OnReading | None = None,
    ) -> Setting:
        return Setting(
            name,
            writer=writer,
            query=query,
            spec=spec,
            recover=recover,
            required=required,
            readable=readable,
            trusts_ack=trusts_ack,
            ack_each=ack_each,
            is_on=is_on,
        )

    return declared


@dataclass(frozen=True, slots=True)
class Operations(SceneRoutes):
    reports: Reports

    one_by_one = staticmethod(one_by_one)
    in_section_order = staticmethod(in_section_order)
    grouped_colours = GroupedColours
    sections_upload = SectionsUpload
    one_by_one_with_whites = OneByOneWithWhites

    ordinary_look = OrdinaryLook
    packed_look = PackedLook
    colour_alone = staticmethod(colour_alone)
    black_goes_back_as = BlackGoesBackAs
    groups_then_levels = GroupsThenLevels
    upload_with_levels = UploadWithLevels
    levels_together = LevelsTogether
    levels_in_groups = LevelsInGroups
    levels_one_by_one = staticmethod(levels_one_by_one)
    switch_each = SwitchEach
    switches_together = SwitchesTogether
    no_switches = staticmethod(no_switches)

    bar_switch = PartSwitch(parts.combined, combined=True)

    black_border = BlackBorderControl
    whole_brightness = WholeBrightness
    no_sound = staticmethod(no_sound)  # the sound a preset keeps with a scene, on a lamp with none
    blank_screen = staticmethod(timed_blank_screen)

    camera_position = staticmethod(
        _setting("camera_position", partial(camera_controls.control, "camera_position"), None)
    )
    current_limit = staticmethod(_setting("current_limit", _current_limit, None))
    gradual_14 = staticmethod(_setting("gradual", _gradual_14, standard_queries.gradual_14))

    music_0c = staticmethod(register_brightness_commands.music_selector)
    counted_upload_then_start = Uploader(Transfer.COUNTED, Start.DIY)
    edge_levels = EdgeLevels
    fill_sections = Operation("fill_sections", recover=True, readable=True)

    gradual = staticmethod(_setting("gradual", standard_commands.gradual, standard_queries.gradual))
    indexed_switch = PartSwitch(parts.indexed_enable, combined=False)

    installation_diagram = staticmethod(_setting("strip_direction", _strip_direction, None))

    @staticmethod
    def kelvin(
        low: int,
        high: int,
        *,
        direct_rgb: tuple[int, int, int],
        palette_aliases: bool,
    ) -> White:
        return White(KelvinRange(low, high, palette_aliases=palette_aliases), direct_rgb)

    masked_music = staticmethod(masked_music.music_selector)
    diy_selector = staticmethod(standard_commands.diy_selector)
    scene_selector = staticmethod(standard_commands.scene_selector)
    configured_strings = staticmethod(standard_commands.configured_strings)
    movie_first_group = MOVIE_FIRST_GROUP
    music = staticmethod(standard_commands.music_selector)
    music_group = MUSIC_GROUP
    separate_group = SEPARATE_GROUP
    video_group = VIDEO_GROUP
    part_switch = PartSwitch(parts.enable, combined=False)

    @staticmethod
    def percent(*, confirm: Observation) -> Brightness:
        return Brightness(PERCENT_SCALE, standard_commands.brightness, confirm)

    plain_music = plain_music.Selector

    power = staticmethod(standard_commands.power)

    power_return = staticmethod(_setting("power_on_behaviour", power_on.setting, standard_queries.power_on_behaviour))
    power_return_state = staticmethod(_setting("power_on_behaviour", power_on.setting, standard_queries.power_on_state))

    rhythm_flag = staticmethod(standard_commands.rhythm_flag_music_selector)

    @staticmethod
    def scaled(low: int, high: int, *, confirm: Observation) -> Brightness:
        return Brightness(BrightnessRegister(low, high), register_brightness_commands.brightness, confirm)

    set_section_levels = Levels()
    single_music = staticmethod(whole_music.single_music_selector)
    styled_music = staticmethod(whole_music.music_selector)

    @staticmethod
    def swap_bars(*, then: tuple[ReadName, ...], rearranges: bool, button: bool, confirm_start: bool) -> Action:
        return Action(
            "swap_bars",
            parts.swap,
            then=then,
            rearranges=rearranges,
            button=button,
            upload=None,
            confirm_start=confirm_start,
        )

    upload_then_start = Uploader(Transfer.BYTE_INDEX, Start.DIY)

    upload_then_start_as_scene = Uploader(Transfer.BYTE_INDEX, Start.SCENE)

    def strings(
        self,
        counts: Sequence[int],
        *,
        bulbs: int,
        nominal: int,
        reported: range,
        physical_limit: int,
        odd_count: CountRule | None,
        title: str,
        visible_default: bool,
        enabled_default: bool,
        reported_in: ReadName,
        writer: Callable[..., Any],
        confirm: Evidence,
    ) -> Installation:
        lights = self.reports.strings(
            counts,
            bulbs=bulbs,
            nominal=nominal,
            reported=reported,
            physical_limit=physical_limit,
            odd_count=odd_count,
        )
        assert lights.strings is not None
        spec = SelectSpec(
            Register.CONFIGURED_STRINGS,
            lights.strings.options,
            title=title,
            visible_default=visible_default,
            enabled_default=enabled_default,
            reported_in=reported_in,
        )
        return Installation(lights, counts, bulbs, spec=spec, writer=writer, confirm=confirm, reread=())

    def locate_last_light(
        self,
        minimum: int,
        maximum: int,
        *,
        nominal: int,
        physical_limit: int,
        odd_count: CountRule,
        spec: ControlSpec,
        confirm: Evidence,
        reread: tuple[ReadName, ...],
    ) -> Installation:
        """Calibrate any count by locating the last light, which a cancel abandons."""
        counts = range(minimum, maximum + 1)
        lights = self.reports.installed_lights(nominal=nominal, physical_limit=physical_limit, odd_count=odd_count)
        return Installation(
            lights,
            counts,
            spec=spec,
            writer=None,
            calibrate=light_count.direct_calibration,
            cancel=light_count.direct_cancel,
            confirm=confirm,
            reread=reread,
        )

    @staticmethod
    def set_metres_or_locate(
        lights: Lights,
        whole_metres: range,
        form: IntEnum,
        *,
        spec: ControlSpec,
        confirm: Evidence,
        reread: tuple[ReadName, ...],
    ) -> Installation:
        """Set a whole-metre length directly, or any shorter one by showing those metres and locating the last light."""
        return Installation(
            lights,
            range(1, whole_metres[-1] + 1),
            spec=spec,
            writer=None,
            calibrate=cut_length.Calibrate(form, whole_metres),
            cancel=cut_length.Cancel(form),
            confirm=confirm,
            reread=reread,
        )


@dataclass(frozen=True, slots=True)
class Menus:
    """Choices and editors offered by a product."""

    accumulation = Menu("accumulation")
    drawing = Menu("drawing")
    dual_section = Menu("dual_section")
    grouped = Menu("grouped")

    layers = Menu("layers")

    native_diy = Menu("native_diy")
    native_paint = Menu("native_paint")

    @staticmethod
    def paint(lights: Lights | int, choices: PaintSpec) -> Menu:
        count = lights.count if isinstance(lights, Lights) else lights
        if count is None:
            raise ValueError("Paint requires a known light count")
        return Menu("paint", paint_count=count, choices=choices)

    @staticmethod
    def palettes(choices: PaletteSpec, *, combined: bool) -> Menu:
        return PaletteMenu(choices=choices, combined=combined, listed_families=None)

    projection = Menu("projection")
    scenes = SceneMenu()
    spatial = Menu("spatial")

    @staticmethod
    def narrowed_palettes(choices: PaletteSpec, *, combined: bool, listed_families: frozenset[str]) -> Menu:
        """Palettes on a lamp whose effect list starts with only some families."""
        return PaletteMenu(choices=choices, combined=combined, listed_families=listed_families)


@dataclass(frozen=True, slots=True)
class Settings:
    writable: tuple[Operation | Installation, ...]


@dataclass(frozen=True, slots=True)
class Observations:
    sources: tuple[Observation, ...]


@dataclass(frozen=True, slots=True)
class ColourPieces:
    """How many pieces the reference's whole-lamp colour fills."""

    count: int


@dataclass(frozen=True, slots=True)
class Brush:
    """The colour a new painting starts with."""

    colour: Rgb


type Declaration = (
    Lights
    | StaticColour
    | Controls
    | Sections
    | Part
    | tuple[Part, ...]
    | Settings
    | Operation
    | Action
    | SceneGrouping
    | Observations
    | Design
    | SceneOffer
    | Music
    | Video
    | DreamView
    | DevicePresets
    | Appearance
    | OwnProtocol
    | PartStatus
    | ColourPieces
    | LayerLimits
    | Brush
    | AfterLastPacket
    | FromFirstPacket
    | Refusal
    | ReadsAnswered
    | Remote
    | PutBack
)


class Specification:
    """Features declared independently of execution order."""

    design = Design
    device_presets = staticmethod(preset_list)
    layer_limits = LayerLimits
    paged_presets = staticmethod(paged_presets)
    light = Controls
    music = Music
    scenes = staticmethod(bind_scenes)
    sections = Sections
    put_back = PutBack
    brush = Brush
    reads_answered = ReadsAnswered
    upload_answered_after_last_packet = AfterLastPacket
    upload_answered_from_first_packet = FromFirstPacket
    sync = DreamView
    video = Video

    @staticmethod
    def layout(*, lights: Lights | int) -> Lights:
        return lights if isinstance(lights, Lights) else Lights(lights)

    @staticmethod
    def colour_pieces(count: int) -> ColourPieces:
        return ColourPieces(count)

    @staticmethod
    def actions[T: (Operation, Action)](offered: T) -> T:
        return offered

    @staticmethod
    def part(
        name: str,
        index: int,
        *,
        title: str,
        sections: tuple[int, ...] = (),
        power: PartSwitch,
        brightness: Levels | None = None,
        rgb: Operation | None = None,
        white: White | None = None,
        level_setting: str | None = None,
        white_setting: str | None = None,
    ) -> Part:
        controls = PartControls(power, brightness, rgb, white)
        return Part(name, title, index, sections, controls, level_setting, white_setting)

    @staticmethod
    def parts(**members: tuple[int, ...]) -> Parts:
        return Parts(MappingProxyType(members))

    @staticmethod
    def reports(*sources: Observation) -> Observations:
        return Observations(sources)

    @staticmethod
    def settings(*writable: Operation | Installation) -> Settings:
        return Settings(writable)


@dataclass(frozen=True, slots=True)
class Unit:
    sku: str
    _protocol: str | None
    firmware: ReportedVersion
    hardware: ReportedVersion
    wifi_firmware: ReportedVersion
    wifi_hardware: ReportedVersion
    menu: Menus
    _dependencies: set[ReadName] | None = field(default=None, compare=False, repr=False)

    @property
    def protocol(self) -> str:
        """The registered ID whose rules the lamp runs; a name-chosen controller has none."""
        if self._protocol is None:
            raise AttributeError(f"{self.sku} runs its name-chosen controller and has no protocol rules")
        return self._protocol

    @property
    def name_chosen(self) -> bool:
        return self._protocol is None

    @property
    def hardware_1x(self) -> bool:
        return self.hardware.seven_characters_with_major("1")


_CONFIRMING_REPORTS: Mapping[str, Evidence] = MappingProxyType(
    {"ack": ACK, "mode": Read.COLOUR_MODE, "power": Read.POWER, "brightness": Read.BRIGHTNESS}
)


def _confirming(source: Read | Observation | None) -> Evidence:
    if source is None:
        raise ValueError("a control needs what confirms it")
    if not isinstance(source, Observation):
        return source
    if (found := _CONFIRMING_REPORTS.get(source.name)) is None:
        raise ValueError(f"no write is confirmed by {source.name}")
    return found


@dataclass(frozen=True)
class Identified:
    """A product's decision on one set of advertisement evidence; only `Product.identified` makes one."""

    product: Product
    evidence: Advertised
    decision: Decision


@dataclass(frozen=True, kw_only=True)
class Product:
    sku: str = field(kw_only=False)
    protocols: tuple[str, ...]
    name_chosen: bool
    identify: Callable[[Advertised], Decision]
    describe: Callable[[Unit, Specification, Operations, Reports], Iterable[Declaration]]
    connection: Connection
    identity_reads: tuple[ConnectRead, ...]
    name_chosen_reads: tuple[ConnectRead, ...] | None = None  # None: no controller is chosen by name
    hardware: Callable[[str | None, str | None], str | None]  # the version its rules read, from firmware and hardware

    def __post_init__(self) -> None:
        if not self.protocols:
            raise ValueError(f"{self.sku} lists no protocol IDs")
        if self.name_chosen is (self.name_chosen_reads is None):
            raise ValueError(f"{self.sku} states the reads of a controller chosen by name, when it has one")

    def identified(self, evidence: Advertised) -> Identified:
        return Identified(self, evidence, self.identify(evidence))

    def reads_for(self, *, name_chosen: bool) -> tuple[ConnectRead, ...]:
        """The identity reads on a new connection for the controller the lamp runs."""
        if name_chosen and self.name_chosen_reads is not None:
            return self.name_chosen_reads
        return self.identity_reads

    def control_specs[T: ControlSpec](self, kind: type[T]) -> Iterator[tuple[ControlName, T]]:
        for control in dict.fromkeys((*Control, *(name for each in self.variants for name in each.listed_controls))):
            for variant in self.variants:
                if control in variant.controls and isinstance(spec := variant.control_spec(control), kind):
                    yield control, spec
                    break

    @cached_property
    def required_reads(self) -> frozenset[ReadName]:
        return self.required_reads_for(name_chosen=False)

    def required_reads_for(self, *, name_chosen: bool) -> frozenset[ReadName]:
        steps = self.reads_for(name_chosen=name_chosen)
        reads = {step.read for step in steps if not step.optional and step.reply_interval is None}
        reads.update(self._inventory[1])
        reads.difference_update(step.read for step in steps if step.optional)
        if Read.PHYSICAL_IC_COUNT in self.connection.bulk_connect:
            reads.add(Read.PHYSICAL_IC_COUNT)
        return frozenset(reads)

    @property
    def pacing(self) -> Pacing:
        return self.connection.pacing

    @property
    def folder(self) -> str:
        return self.sku.lower()

    @property
    def schema(self) -> str:
        return self.folder

    @property
    def scene_folder(self) -> str:
        """A lamp plays only its own scenes."""
        return self.folder

    @property
    def variants(self) -> tuple[Resolved, ...]:
        return self._inventory[0]

    @cached_property
    def _inventory(self) -> tuple[tuple[Resolved, ...], frozenset[ReadName]]:
        """Collect possible menus before setup, including predicates hidden behind earlier conditions."""
        found: list[Resolved] = []
        dependencies: set[ReadName] = set()
        protocols: list[str | None] = list(self.protocols)
        if self.name_chosen:
            protocols.append(None)
        for protocol in protocols:
            points: list[set[str | None]] = [{None, "0.00.00"} for _ in range(4)]
            visited: set[tuple[str | None, ...]] = set()
            while True:
                pending = set(product(*points)) - visited
                if not pending:
                    break
                visited.update(pending)
                for values in sorted(pending, key=str):
                    fw, hw, wifi_fw, wifi_hw = (
                        ReportedVersion(value, bounds) for value, bounds in zip(values, points, strict=True)
                    )
                    unit = Unit(self.sku, protocol, fw, hw, wifi_fw, wifi_hw, Menus(), dependencies)
                    variant = self._describe(unit, Reports(None, None, False), ())
                    if variant not in found:
                        found.append(variant)
        return tuple(found), frozenset(dependencies)

    def resolve(
        self,
        identified: Identified,
        *,
        firmware: str | None = None,
        hardware: str | None = None,
        wifi_firmware: str | None = None,
        wifi_hardware: str | None = None,
        lights: int | None = None,
        configured_strings: int | None = None,
        sends_more_sections: bool = False,
        scene_groups: SceneGroupLayout = (),
    ) -> Resolved:
        unit = Unit(
            self.sku,
            self._rules(identified),
            ReportedVersion(firmware),
            ReportedVersion(self.hardware(firmware, hardware)),
            ReportedVersion(wifi_firmware),
            ReportedVersion(wifi_hardware),
            Menus(),
        )
        return self._describe(unit, Reports(lights, configured_strings, sends_more_sections), scene_groups)

    def _rules(self, identified: Identified) -> str | None:
        """Admit only this product's own decision on the evidence it was made from."""
        if identified.product is not self or self.identify(identified.evidence) != identified.decision:
            raise IdentityUnresolvedError(f"{self.sku} did not make this decision")
        match identified.decision:
            case ProtocolRules(rules=rules) if rules in self.protocols:
                return rules
            case NameChosen() if self.name_chosen:
                return None
            case Rejected(reason=reason):
                raise IdentityUnresolvedError(f"{self.sku}: {reason.described}")
            case AwaitAdvertisement():
                raise IdentityUnresolvedError(f"{self.sku}: no protocol ID advertised yet")
        raise IdentityUnresolvedError(f"{self.sku} has no rules for {identified.decision}")

    def _describe(self, unit: Unit, reports: Reports, scene_groups: SceneGroupLayout) -> Resolved:
        declarations = self.describe(unit, Specification(), Operations(reports), reports)
        return Resolved(self, unit, tuple(declarations), scene_groups)


@dataclass(frozen=True)
class Resolved:
    product: Product
    unit: Unit = field(compare=False)
    declarations: tuple[Declaration, ...]
    scene_groups: SceneGroupLayout

    @property
    def identity_reads(self) -> tuple[ConnectRead, ...]:
        return self.product.reads_for(name_chosen=self.unit.name_chosen)

    @cached_property
    def music(self) -> MusicOptions | None:
        return bind_music(self)

    @cached_property
    def video(self) -> VideoOptions | None:
        return bind_video(self)

    @cached_property
    def editors(self) -> Editors:
        return bind_designs(self)

    @cached_property
    def commands(self) -> StandardCommands:
        return bind_commands(self)

    @cached_property
    def status(self) -> StandardStatus:
        return bind_reports(self)

    def scene_recolour(self, scene: Scene) -> Recolour | None:
        """How to shift this catalogue scene's colours, where the lamp offers that and the scene has any."""
        axis = self.scenes
        if axis is None or axis.recolouring is None or axis.by_selector(scene):
            return None
        if scene.scene_type is not SceneType.NATIVE:
            recolour = axis.recolouring.by_type.get(scene.scene_type)
        elif scene.native_family is None:
            return None
        elif axis.native_recolour is not None:
            recolour = axis.native_recolour.get(scene.native_family)
        else:
            family = self.native_families.get(scene.native_family)
            recolour = None if family is None else family.recolour
        return recolour if recolour is not None and recolour.colours(scene.param) else None

    @property
    def paint(self) -> PaintSpec | None:
        return self.editors.paint

    @property
    def paint_count(self) -> int:
        for design in self.designs:
            if design.editor.paint_count is not None:
                wraps = isinstance(design.editor.choices, PaintSpec) and design.editor.choices.counts_wrap
                if design.route.transfer is Transfer.BYTE_INDEX and not wraps:
                    return min(design.editor.paint_count, 256)
                return design.editor.paint_count
        raise ValueError("No paint editor declared")

    @property
    def palette(self) -> PaletteSpec | None:
        return self.editors.palette

    @property
    def layered_presets(self) -> tuple[LayeredPreset, ...]:
        return self.editors.layered_presets

    @property
    def native_presets(self) -> tuple[NativePreset, ...]:
        return self.editors.native_presets

    @property
    def native_starts(self) -> tuple[NativePreset, ...]:
        return self.editors.native_starts

    @property
    def section_editor(self) -> SectionEditor | None:
        return self.editors.section_editor

    @property
    def section_sources(self) -> Mapping[str, NativePreset]:
        return self.editors.section_sources

    @property
    def native_families(self) -> Mapping[int, NativeFamily]:
        return self.editors.native_families

    @property
    def default_effect_families(self) -> frozenset[str] | None:
        return self.editors.default_effect_families

    @property
    def sku(self) -> str:
        return self.product.sku

    @property
    def schema(self) -> str:
        return self.product.schema

    @property
    def pacing(self) -> Pacing:
        pacing, reads = self.product.pacing, self._one(ReadsAnswered)
        return replace(pacing, read=reads.seconds) if reads else pacing

    @property
    def scene_grouping(self) -> SceneGrouping | None:
        return self._one(SceneGrouping)

    @property
    def scene_groups_enabled(self) -> bool:
        return self.scene_grouping is not None

    @property
    def capabilities(self) -> frozenset[Capability]:
        light, sections = self.light, self.sections
        return frozenset(
            capability
            for capability, route in (
                (Capability.POWER, light.power),
                (Capability.BRIGHTNESS, light.brightness),
                (Capability.RGB, light.rgb),
                (Capability.COLOUR_TEMP, light.white),
                (Capability.SEGMENT_RGB, sections and sections.rgb),
                (Capability.SEGMENT_COLOUR_TEMP, sections and sections.white),
                (Capability.SEGMENT_BRIGHTNESS, sections and sections.brightness),
                (Capability.SCENE, self.scenes),
                (Capability.MUSIC, self.music_spec),
                (Capability.VIDEO, self.video_spec),
            )
            if route is not None
        )

    @property
    def geometry(self) -> Geometry:
        layout = self.layout
        count = self.sections.count if self.sections else _WHOLE_LAMP
        if layout is None:
            return Geometry(count)
        return Geometry(count, layout.count, layout.strings, layout.physical_limit, layout.odd_count)

    @property
    def segments(self) -> int:
        geometry = self.geometry
        if isinstance(geometry.sections, int):
            return geometry.sections
        return geometry.sections.count(_known(geometry.lights))

    def _one[T](self, kind: type[T]) -> T | None:
        matches = [item for item in self.declarations if isinstance(item, kind)]
        if len(matches) > 1:
            raise ValueError(f"{self.unit.sku}: multiple {kind.__name__} declarations")
        return matches[0] if matches else None

    @property
    def light(self) -> Controls:
        light = self._one(Controls)
        if light is None:
            raise ValueError(f"{self.unit.sku}: missing light controls")
        return light

    @property
    def upload_deadline(self) -> UploadDeadline:
        stated = [item for item in self.declarations if isinstance(item, AfterLastPacket | FromFirstPacket)]
        if len(stated) != 1:
            raise ValueError(f"{self.unit.sku}: state once how long an upload's answer may take")
        return stated[0]

    @property
    def layout(self) -> Lights | None:
        return self._one(Lights)

    @property
    def brush(self) -> Rgb | None:
        declared = self._one(Brush)
        return None if declared is None else declared.colour

    @property
    def remote(self) -> Remote | None:
        return self._one(Remote)

    @property
    def sections(self) -> Sections | None:
        return self._one(Sections)

    @property
    def put_back(self) -> PutBack | None:
        """How the look from before an effect goes back; None: this identity has no steady colour to go back to."""
        return self._one(PutBack)

    @property
    def static_colour(self) -> StaticColour | None:
        return self._one(StaticColour) or self.light.rgb or (self.sections.rgb if self.sections else None)

    @property
    def settable_colour(self) -> StaticColour:
        if self.static_colour is None:
            raise ValueError(f"{self.sku} with this identity has no steady colour")
        return self.static_colour

    @property
    def colour_pieces(self) -> int:
        if (declared := self._one(ColourPieces)) is None:
            raise ValueError(f"{self.sku}: missing colour pieces")
        return declared.count

    @property
    def layer_limits(self) -> LayerLimits | None:
        return self._one(LayerLimits)

    @property
    def white_bars(self) -> tuple[tuple[int, ...], ...]:
        return self.static_colour.white_bars if self.static_colour else ()

    @cached_property
    def kelvin(self) -> KelvinRange | None:
        sections = self.sections
        white = self.light.white or (sections.white if sections else None)
        return white.kelvin if white else None

    @property
    def parts(self) -> tuple[Part, ...]:
        return tuple(
            part
            for item in self.declarations
            if isinstance(item, (Part, tuple))
            for part in ((item,) if isinstance(item, Part) else item)
        )

    @property
    def refusals(self) -> tuple[Refusal, ...]:
        return tuple(item for item in self.declarations if isinstance(item, get_args(Refusal.__value__)))

    @property
    def designs(self) -> tuple[Design, ...]:
        return tuple(item for item in self.declarations if isinstance(item, Design))

    @cached_property
    def effects(self) -> Mapping[EffectName, EffectRoute]:
        routes: dict[EffectName, EffectRoute] = {}
        for design in self.designs:
            for kind in design.kinds:
                if kind in routes:
                    raise ValueError(f"Multiple editors for {kind}")
                routes[kind] = design.route
        return MappingProxyType(routes)

    @cached_property
    def scenes(self) -> Scenes | None:
        offered = self._one(SceneOffer)
        return None if offered is None else offered.from_folder(self.product.scene_folder)

    @property
    def music_spec(self) -> Music | None:
        return self._one(Music)

    @property
    def video_spec(self) -> Video | None:
        return self._one(Video)

    @property
    def dreamview(self) -> DreamView | None:
        return self._one(DreamView)

    @property
    def device_presets(self) -> DevicePresets | None:
        return self._one(DevicePresets)

    @property
    def reports(self) -> tuple[Observation, ...]:
        return tuple(source for item in self.declarations if isinstance(item, Observations) for source in item.sources)

    @property
    def settings(self) -> tuple[Operation | Installation, ...]:
        return tuple(route for item in self.declarations if isinstance(item, Settings) for route in item.writable)

    @property
    def installation(self) -> Installation | None:
        return next((route for route in self.settings if isinstance(route, Installation)), None)

    @property
    def setting_operations(self) -> tuple[Setting, ...]:
        return tuple(route for route in self.settings if isinstance(route, Setting))

    @property
    def actions(self) -> tuple[Action, ...]:
        return tuple(item for item in self.declarations if isinstance(item, Action))

    def action(self, name: str) -> Action | None:
        return next((item for item in self.actions if item.name == name), None)

    @property
    def controls(self) -> frozenset[ControlName]:
        controls = set[ControlName]()
        for route in self.settings:
            if isinstance(route, Installation):
                controls.add(route.control)
                continue
            controls.add(route.name)
        controls.update(name for name, setting in self.own.settings.items() if setting.spec)
        controls.update(self.own.sensors)
        if self._camera:
            controls.add(Control.CAMERA_STATUS)
        return frozenset(controls)

    @property
    def listed_controls(self) -> tuple[ControlName, ...]:
        """The controls in reading order: the shared ones, then the lamp's own as it lists them."""
        routes = (route.name for route in self.setting_operations)
        names = dict.fromkeys((*Control, *routes, *self.own.settings, *self.own.sensors))
        return tuple(name for name in names if name in self.controls)

    @property
    def write_only_registers(self) -> frozenset[RegisterName]:
        return frozenset(route.name for route in self.setting_operations if not route.readable)

    def trusts_ack(self, register: RegisterName) -> bool:
        setting = self.setting(register)
        return register in self.write_only_registers or (setting is not None and setting.trusts_ack)

    @property
    def appearance(self) -> Appearance | None:
        return self._one(Appearance)

    @cached_property
    def own(self) -> OwnProtocol:
        return self._one(OwnProtocol) or OwnProtocol()

    @property
    def declared_part_status(self) -> PartStatus:
        declared = self._one(PartStatus)
        if declared is None and self.parts:
            raise ValueError(f"{self.sku} has switched parts but no part status")
        return declared or NO_PART_STATUS

    @property
    def _camera(self) -> CameraReport | None:
        return next((each for each in self.reports if isinstance(each, CameraReport)), None)

    def register_writer(self, register: RegisterName) -> Callable[..., bytes | list[bytes]] | None:
        """The lamp's own command for a setting."""
        if register == Register.CONFIGURED_STRINGS and (installed := self.installation) and installed.writer:
            return installed.writer
        return setting.writer if (setting := self.setting(register)) else None

    def setting(self, register: RegisterName) -> Setting | None:
        for route in self.setting_operations:
            if getattr(route.spec, "register", None) == register:
                return route
        return None

    def register_read(self, register: RegisterName) -> ReadName | None:
        """The reply that reports a setting the lamp offers."""
        specs = (self.control_spec(control) for control in self.controls)
        return next((spec.read for spec in specs if getattr(spec, "register", None) == register), None)

    @property
    def registers(self) -> frozenset[RegisterName]:
        """The registers something on the lamp writes."""
        return frozenset(
            spec.register
            for control in self.controls
            if isinstance(spec := self.control_spec(control), SwitchSpec | SelectSpec | NumberSpec)
            and spec.register is not None
        )

    def control_spec(self, control: ControlName) -> ControlSpec:
        if (own := self.own.settings.get(control)) and own.spec:
            return own.spec
        if sensor := self.own.sensors.get(control):
            return sensor
        if (camera := self._camera) and control == Control.CAMERA_STATUS:
            return camera.spec
        if (installed := self.installation) and installed.control == control:
            return installed.spec
        return next(route.spec for route in self.setting_operations if route.name == control)

    def register_values(self, register: RegisterName) -> frozenset[int]:
        values: set[int] = set()
        for control in self.controls:
            spec = self.control_spec(control)
            if isinstance(spec, NumberSpec) and spec.register == register and spec.bounds:
                values.update(range(spec.bounds[0], spec.bounds[1] + 1))
            if isinstance(spec, SwitchSpec | SelectSpec) and spec.register == register:
                values.update((0, 1) if isinstance(spec, SwitchSpec) else (wire for _, wire in spec.options))
        return frozenset(values)

    @property
    def lights(self) -> int | None:
        return self.geometry.lights

    @property
    def transfers(self) -> frozenset[Transfer]:
        """The transfers its uploads may travel in."""
        effects = {route.transfer for route in self.effects.values()}
        return frozenset(
            {Transfer.BYTE_INDEX, *effects, *(family.transfer for family in self.native_families.values())}
        )

    def evidence(self, capability: Capability | EffectName) -> Evidence | None:
        """What confirms a capability, as the lamp declares it."""
        light, sections = self.light, self.sections
        if not isinstance(capability, Capability):
            design = next((design for design in self.designs if capability in design.kinds), None)
            return _confirming(design.confirm) if design else None
        declared: Mapping[Capability, tuple[object, Read | Observation | None]] = {
            Capability.POWER: (light.power, light.confirm_power),
            Capability.VIDEO: (self.video_spec, self.video_spec.confirm if self.video_spec else None),
            Capability.BRIGHTNESS: (light.brightness, light.brightness.confirm),
            Capability.RGB: (light.rgb, light.confirm_rgb),
            Capability.COLOUR_TEMP: (light.white, light.confirm_white),
            Capability.SEGMENT_RGB: (sections and sections.rgb, sections.confirm if sections else None),
            Capability.SEGMENT_COLOUR_TEMP: (sections and sections.white, sections.confirm if sections else None),
            Capability.SEGMENT_BRIGHTNESS: (
                sections and sections.brightness,
                sections.confirm_brightness if sections else None,
            ),
            Capability.SCENE: (self.scenes, self.scenes.confirm if self.scenes else None),
            Capability.MUSIC: (self.music_spec, self.music_spec.confirm if self.music_spec else None),
        }
        control, source = declared[capability]
        return _confirming(source) if control is not None else None

    @property
    def setting_reads(self) -> tuple[ReadName, ...]:
        controls = tuple(
            read
            for control in self.listed_controls
            if (read := self.control_spec(control).read) not in (*IDENTITY_READS, Read.PARTS)
            and not any(self.register_read(register) == read for register in self.write_only_registers)
        )
        video: tuple[ReadName, ...] = ()
        if self.video is not None:
            video = (
                *(control.read for control in (*self.video.controls, *self.video.contract.apart)),
                *(read for setting, read in VIDEO_SETTING_READS.items() if setting in self.video.registers),
            )
        dreamview = self.dreamview.reads if self.dreamview else ()
        parts = (Read.PARTS,) if self.parts and Read.PARTS in self.status.bulk else ()
        remote = (Read.REMOTE_PAIRING,) if self.remote else ()
        return tuple(dict.fromkeys((*controls, *video, *dreamview, *parts, *remote)))

    @property
    def recovery_settings(self) -> tuple[ConnectRead, ...]:
        unrecovered = {route.name for route in self.setting_operations if not route.recover}
        required = {self.control_spec(route.name).read for route in self.setting_operations if route.required}
        modes: dict[ReadName, str] = {Read.CAMERA_STATUS: self._camera.only_in} if self._camera else {}
        return tuple(
            ConnectRead(read, optional=read not in required, unless_known=False, only_in=modes.get(read))
            for read in self.setting_reads
            if read not in unrecovered
        )

    @property
    def connect_reads(self) -> tuple[ConnectRead, ...]:
        """Individual queries on connection, excluding the combined reply and settings."""
        return self.identity_reads + self.status.connect

    @property
    def asked_once(self) -> frozenset[ReadName]:
        """The reads the lamp may leave unanswered."""
        return frozenset(step.read for step in (*self.connect_reads, *self.recovery_settings) if step.optional)

    @property
    def reads(self) -> frozenset[ReadName]:
        bulk = {Read.BULK_STATUS, *self.bulk_domains} if self.status.bulk or self.status.bulk_connect else set()
        if self.device_presets:
            bulk.add(Read.LAMP_PRESETS)
        bulk.update(read for action in self.actions if not action.rearranges for read in action.then)
        groups = {Read.SCENE_GROUPS} if self.scene_groups_enabled else set()
        identity = frozenset(step.read for step in self.identity_reads)
        return identity | (self.status.reads - {Read.SCENE_GROUPS}) | frozenset(self.setting_reads) | bulk | groups

    @property
    def bulk_domains(self) -> tuple[ReadName, ...]:
        """What the combined read asks for on this identity."""
        return self.status.bulk

    @property
    def edge_evidence(self) -> Evidence | None:
        """What confirms an edge's level; None without edges."""
        return spec.edges.confirm if (spec := self.video_spec) and spec.edges else None

    @property
    def video_settings(self) -> frozenset[str]:
        if self.video is None:
            return frozenset()
        sound = {VideoSetting.SOUND_EFFECTS} if self.video.sound_effects else set()
        brightness = {VideoSetting.WHOLE_RELATIVE_BRIGHTNESS} if self.video.contract.brightness is not None else set()
        own = {control.read for control in self.video.controls}
        settings = self.video.mode_settings | sound | brightness | self.video.registers | own
        balance = self.video.white_balance
        return settings - {VideoSetting.WHITE_BALANCE} if balance and not balance.adjustable else settings
