"""Product declarations evaluated against a single observed lamp."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import IntEnum
from functools import cached_property, partial
from itertools import product
from types import MappingProxyType
from typing import Any, Literal, Self

from ..protocol.converters import BrightnessRegister, KelvinRange, brightness_percent
from ..protocol.transport import Transfer
from ..protocol.writers import (
    camera_controls,
    cut_length,
    light_count,
    masked_music,
    paired_music,
    parts,
    plain_music,
    power_on,
    register_brightness_commands,
    standard_commands,
    standard_queries,
    whole_music,
)
from ..protocol.writers.effect_bodies import LayerFit
from . import section_colour
from .actions import Action
from .appearance import Appearance
from .authoring import Slider
from .capabilities import Capability
from .design_routes import Choices, Editors, bind_designs
from .dreamview import MOVIE_FIRST_GROUP, MUSIC_GROUP, SEPARATE_GROUP, VIDEO_GROUP, DreamView
from .editing import Editor
from .effects import (
    COUNTED_DIY_ROUTE,
    DIY_ROUTE,
    SCENE_START_ROUTE,
    EffectKind,
    EffectName,
    EffectRoute,
)
from .geometry import ConfiguredStrings, Geometry, SceneGroupLayout, SectionLayout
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
from .music import Span, bind_music
from .music_replies import ReadMusic
from .own_protocol import OwnProtocol
from .preset_list import paged_presets, preset_list
from .report_routes import bind_reports
from .scene_groups import SceneGrouping
from .scenes import SceneMenu, SceneRoutes, Scenes, bind_scenes
from .section_colour import SectionColour, SectionsShown
from .static_colour import StaticColour
from .status import (
    IDENTITY_READS,
    NO_PART_STATUS,
    Connection,
    ConnectRead,
    Pacing,
    PartStatus,
    PolledRead,
    Read,
    ReadName,
    StandardStatus,
)
from .versions import ReportedVersion
from .video import BlackBorderControl, BlankScreenControl, VideoContract, VideoControl, WhiteBalance, timed_blank_screen
from .video import Video as VideoOptions
from .video_routes import bind_video
from .vocab import (
    ACK,
    CONTROL_SPECS,
    INSTALLATION_DIAGRAMS,
    STRING_COUNTS,
    VIDEO_MODE_SETTINGS,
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
    StandardCommands,
    SwitchSpec,
    VideoSetting,
)
from .vocab import Music as MusicOptions


@dataclass(frozen=True, slots=True)
class Operation:
    name: str
    arguments: tuple[str, ...] = ()  # the choices offered, where a lamp has fewer than the control lists
    writer: Callable[..., Any] | None = None  # the lamp's own command, where no shared writer fits
    recover: bool = field(kw_only=True)  # read again once the lamp is back
    readable: bool = field(kw_only=True)  # False: the lamp takes it and never reports it

    def __call__(self, *choices: str) -> Self:
        return replace(self, arguments=choices)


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
    whole: bool  # one level for all of a part, not one for each section
    groups: tuple[tuple[int, ...], ...] = ()

    def together(self, *groups: tuple[int, ...]) -> Levels:
        return replace(self, groups=groups)


@dataclass(frozen=True, slots=True)
class EdgeLevels:
    preserve_pair: bool
    editor: Slider  # each edge's level


@dataclass(frozen=True, slots=True)
class Prepared:
    frames: list[bytes]
    shows: Mapping[Any, object]


@dataclass(frozen=True, slots=True)
class Setting(Operation):
    query: Callable[[], bytes] | None = None  # None: the read shares the setting's name
    spec: ControlSpec | None = None  # None: the usual control for this setting
    shows: Callable[[int], Mapping[Any, object]] | None = None  # what replies then report; None: only its own value
    # What a write needs the lamp to report first, and the command built from that.  It refuses by raising
    # `ValueError`, and answers None where the reply is not enough.
    asks: ReadName | None = None
    prepare: Callable[[int, Mapping[Any, object]], Prepared | None] | None = None
    trusts_ack: bool = field(kw_only=True)  # confirmed by the lamp accepting it, though it can be read
    ack_each: bool = field(kw_only=True)  # each frame waits for the one before it to be acknowledged


@dataclass(frozen=True, slots=True)
class Menu:
    name: str
    paint_count: int | None = None
    choices: Choices | None = None  # what this lamp's editor offers, where it is not the standard set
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
    register: BrightnessRegister | None
    confirm: Observation

    def decode(self, raw: int) -> int:
        return self.register.from_wire(raw) if self.register else brightness_percent(raw)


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
    power: Callable[[bool], bytes] | None = None
    brightness: Brightness | None = None
    rgb: StaticColour | None = None
    white: White | None = None
    confirm_rgb: ColourRead | Observation | None = field(kw_only=True)  # None without the control
    confirm_white: ColourRead | Observation | None = field(kw_only=True)


# The sections a chosen white or brightness goes to, from those picked and the colour each section shows.
type Reach = Callable[[tuple[int, ...], Callable[[int], object]], tuple[int, ...]]


@dataclass(frozen=True, slots=True)
class Sections:
    count: int | Lights | SectionLayout
    rgb: StaticColour | None = None
    white: White | None = None
    brightness: Levels | None = None
    confirm: ColourRead | Observation = field(kw_only=True)
    confirm_brightness: Read | Observation | None = field(kw_only=True)  # None without the control
    white_reach: Reach | None = None  # None: only the sections picked
    brightness_reach: Reach | None = None


@dataclass(frozen=True, slots=True)
class PartControls:
    power: PartSwitch | None = None
    brightness: Levels | None = None
    rgb: Operation | None = None
    white: White | None = None


@dataclass(frozen=True, slots=True)
class Part:
    key: str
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
        if level := self.controls.brightness:
            if level.whole:
                found.add(Capability.BRIGHTNESS)
            if not level.whole or len(self.segments) > 1:
                found.add(Capability.SEGMENT_BRIGHTNESS)
        return frozenset(found)


@dataclass(frozen=True, slots=True)
class Parts:
    members: Mapping[str, tuple[int, ...]]

    def controls(
        self, *, power: PartSwitch, brightness: Levels, rgb: Operation, white: White | None = None
    ) -> tuple[Part, ...]:
        controls = PartControls(power, brightness, rgb, white)
        parts = []
        for index, (name, sections) in enumerate(self.members.items()):
            parts.append(Part(name, power.indices.get(name, index), sections, controls))
        return tuple(parts)


@dataclass(frozen=True, slots=True)
class Upload:
    route: EffectRoute

    def __call__(
        self,
        transfer: str | None = None,
        *,
        fixed: int | None = None,
        default: int | None = None,
        require: Observation | None = None,
        numbered: bool = False,  # the upload repeats the slot it is saved in
        confirm_start: bool = False,
    ) -> Upload:
        if require is not None and require != Reports.prefix_status:
            raise ValueError(f"Unsupported upload confirmation: {require.name}")
        return Upload(
            replace(
                self.route,
                transfer=Transfer(transfer) if transfer else self.route.transfer,
                fixed_code=fixed,
                default_code=default,
                upload_destination=numbered,
                confirm_start=confirm_start,
                upload_reply="prefix_status" if require is not None else self.route.upload_reply,
            )
        )

    def with_before_write_interval(self, seconds: float) -> Upload:
        """The lamp waits this long before each write of the request, the first and the start included."""
        return Upload(replace(self.route, before_write_interval=seconds))

    def with_authored_before_write_interval(self, seconds: float) -> Upload:
        """Layers authored without a template wait this long before each write, not as long as the templates."""
        return Upload(replace(self.route, authored_before_write_interval=seconds))

    def with_authored_brightness_algorithm(self, algorithm: int) -> Upload:
        """Layers authored without a template travel with this brightness algorithm, whatever the content says."""
        return Upload(replace(self.route, authored_brightness_algorithm=algorithm))


@dataclass(frozen=True, slots=True)
class SlotUpload:
    """An upload saved in one of the lamp's DIY slots, or under the one code it names."""

    route: EffectRoute

    def __call__(
        self,
        transfer: str | None = None,
        *,
        slots: tuple[int, int] | None = None,  # the first and last slot
        fixed: int | None = None,
        require: Observation | None = None,
        numbered: bool = False,
        confirm_start: bool = False,
    ) -> Upload:
        if (slots is None) is (fixed is None):
            raise ValueError("An upload names either the lamp's DIY slots or one fixed code")
        upload = Upload(replace(self.route, destination_range=slots))
        return upload(transfer, fixed=fixed, require=require, numbered=numbered, confirm_start=confirm_start)


@dataclass(frozen=True, slots=True)
class Design:
    editor: Menu
    apply: Upload
    confirm: Observation = field(kw_only=True)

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
    start: Callable[..., bytes] | None = None  # None: every effect brings its own
    sensitivity: Span = field(kw_only=True)  # an effect starts here when no level is asked for
    start_mode: str = field(kw_only=True)  # the effect Studio starts a new design with
    confirm: Observation = field(kw_only=True)
    kept_sensitivity: int | None = field(kw_only=True)
    keeps_choices: bool = field(kw_only=True)
    keeps_colour: bool = field(kw_only=True)
    before_write_interval: float | None = None  # seconds before each write of a music request


@dataclass(frozen=True, slots=True)
class Video:
    modes: tuple[str, ...]
    contract: VideoContract
    blank_screen: BlankScreenControl | None = None
    border: BlackBorderControl | None = field(kw_only=True)
    whole_brightness: Slider | None = None  # the whole-strip level, on a lamp that has one
    controls: tuple[VideoControl, ...] = ()
    edges: EdgeLevels | None = None
    sound: bool = field(kw_only=True)
    white_balance: WhiteBalance | None = None


@dataclass(frozen=True, slots=True)
class Lights:
    count: int | None
    maximum: int | None = None
    strings: ConfiguredStrings | None = None
    physical_limit: int | None = None

    def groups(self, size: int, *, limit: int, round_up: bool) -> SectionLayout:
        return SectionLayout(size, limit, round_up, self.maximum)


@dataclass(frozen=True, slots=True)
class Installation:
    """How many lights are installed, the counts a user may choose and how the lamp is told."""

    lights: Lights
    counts: Sequence[int]
    per_string: int | None = None
    calibrate: Callable[[int], list[bytes]] | None = None
    cancel: Callable[[], bytes] | None = None

    @property
    def control(self) -> ControlName:
        if not self.per_string:
            return Control.LIGHT_COUNT
        return Control.BULB_COUNT if self.per_string == 1 else Control.CONFIGURED_STRINGS


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionReport(Observation):
    name: str = "sections"
    size: int
    minimum_lights: int | None = None
    colour_only: bool
    combined: bool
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
    sections_show_white_rgb = section_colour.SECTIONS_SHOW_WHITE_RGB
    steady_reply_fills_sections_white = section_colour.STEADY_REPLY_FILLS_SECTIONS_WHITE
    ack = Observation("ack")
    brightness = Observation("brightness")
    camera_status = Observation("camera_status")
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
    def on_connect(*reads: ConnectRead) -> Observation:
        """The first state reads on a connection, where the lamp needs them in its own order."""
        return Observation("on_connect", reads)

    @staticmethod
    def polled(*reads: PolledRead) -> Observation:
        """Every read that keeps a held connection up to date, where the lamp asks fewer than the standard ones."""
        return Observation("polled", reads)

    @staticmethod
    def after_power_change(*reads: ReadName) -> Observation:
        """The reads after power changed outside the integration, whichever way it went."""
        return Observation("after_power_change", reads)

    power = Observation("power")
    prefix_status = Observation("prefix_status")
    scene = Observation("scene")

    @staticmethod
    def sections(
        size: int,
        *,
        minimum_lights: int | None = None,
        colour_only: bool,
        combined: bool,
        colour: SectionColour | None,
        shown: SectionsShown | None = None,
    ) -> SectionReport:
        return SectionReport(
            size=size,
            minimum_lights=minimum_lights,
            colour_only=colour_only,
            combined=combined,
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

    def installed_lights(
        self, *, nominal: int, maximum: int | None = None, physical_limit: int | None = None
    ) -> Lights:
        value = self.physical
        limit = physical_limit or maximum
        if value is None or value < 1 or (limit is not None and value > limit):
            value = nominal
        return Lights(value, maximum, physical_limit=physical_limit)

    def strings(
        self,
        counts: Sequence[int],
        *,
        bulbs: int,
        nominal: int,
        reported: range,
        physical_limit: int | None = None,
    ) -> Lights:
        capacity = max(reported) * bulbs
        if physical_limit is not None:
            capacity = min(capacity, physical_limit)
        value = self.configured
        length = min(value * bulbs, capacity) if value is not None and value in reported else nominal
        lights = self.installed_lights(nominal=length, maximum=capacity, physical_limit=physical_limit)
        return replace(lights, strings=ConfiguredStrings(bulbs, tuple(counts), max(reported)))


_strip_direction = partial(camera_controls.control, "strip_direction")
_current_limit = partial(standard_commands.flag, "current_limit")
_gradual_14 = partial(standard_commands.flag, "gradual_14")


def _setting(
    name: str, writer: Callable[..., Any], query: Callable[[], bytes], *, recover: bool, readable: bool
) -> Setting:
    return Setting(
        name, writer=writer, query=query, recover=recover, readable=readable, trusts_ack=False, ack_each=False
    )


@dataclass(frozen=True, slots=True)
class Operations(SceneRoutes):
    reports: Reports

    bar_switch = PartSwitch(parts.combined, combined=True)

    black_border = BlackBorderControl
    blank_screen = staticmethod(timed_blank_screen)

    camera_position = Operation(
        "camera_position", writer=partial(camera_controls.control, "camera_position"), recover=True, readable=True
    )

    @staticmethod
    def current_limit(*, recover: bool) -> Operation:
        return Operation("current_limit", writer=_current_limit, recover=recover, readable=True)

    @staticmethod
    def gradual_14(*, recover: bool) -> Setting:
        return _setting("gradual", _gradual_14, standard_queries.gradual_14, recover=recover, readable=True)

    music_0c = staticmethod(register_brightness_commands.music_selector)
    counted_upload_then_start = SlotUpload(COUNTED_DIY_ROUTE)
    edge_levels = EdgeLevels
    fill_sections = Operation("fill_sections", recover=True, readable=True)

    @staticmethod
    def gradual(*, recover: bool) -> Setting:
        return _setting("gradual", standard_commands.gradual, standard_queries.gradual, recover=recover, readable=True)

    indexed_switch = PartSwitch(parts.indexed_enable, combined=False)

    @staticmethod
    def installation_diagram(*numbers: int) -> Setting:
        names = tuple(f"diagram_{number}" for number in numbers)
        return Setting(
            "strip_direction",
            names,
            writer=_strip_direction,
            spec=INSTALLATION_DIAGRAMS,
            recover=True,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )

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
    movie_first_group = MOVIE_FIRST_GROUP
    music = staticmethod(standard_commands.music_selector)
    music_group = MUSIC_GROUP
    separate_group = SEPARATE_GROUP
    video_group = VIDEO_GROUP
    paired_music = staticmethod(paired_music.music)
    part_level = Levels(whole=True)
    part_switch = PartSwitch(parts.enable, combined=False)

    @staticmethod
    def percent(*, confirm: Observation) -> Brightness:
        return Brightness(None, confirm)

    plain_music = plain_music.Selector

    power = staticmethod(standard_commands.power)

    @staticmethod
    def power_return(*choices: str, readable: bool) -> Setting:
        query = standard_queries.power_on_behaviour
        return _setting("power_on_behaviour", power_on.setting, query, recover=True, readable=readable)(*choices)

    @staticmethod
    def power_return_state(*choices: str) -> Setting:
        query = standard_queries.power_on_state
        return _setting("power_on_behaviour", power_on.setting, query, recover=True, readable=True)(*choices)

    rhythm_flag = staticmethod(standard_commands.rhythm_flag_music_selector)

    @staticmethod
    def scaled(low: int, high: int, *, confirm: Observation) -> Brightness:
        return Brightness(BrightnessRegister(low, high), confirm)

    set_section_levels = Levels(whole=False)
    single_music = staticmethod(whole_music.single_music_selector)
    styled_music = staticmethod(whole_music.music_selector)
    swap_bars = Action("swap_bars", parts.swap, then=(Read.COLOUR_MODE, Read.SEGMENTS), rearranges=True, button=False)
    strip_palette_upload = SlotUpload(replace(DIY_ROUTE, before_write_interval=0.0))
    upload_then_start = SlotUpload(DIY_ROUTE)

    upload_then_start_as_scene = Upload(SCENE_START_ROUTE)

    def strings(
        self,
        counts: Sequence[int],
        *,
        bulbs: int,
        nominal: int,
        reported: range,
        physical_limit: int | None = None,
    ) -> Installation:
        lights = self.reports.strings(
            counts, bulbs=bulbs, nominal=nominal, reported=reported, physical_limit=physical_limit
        )
        return Installation(lights, counts, bulbs)

    def light_count(self, minimum: int, maximum: int, *, nominal: int) -> Installation:
        """Calibrate any count by locating the last light, which a cancel abandons."""
        counts = range(minimum, maximum + 1)
        count = self.reports.physical
        lights = Lights(count if count in counts else nominal, maximum)
        return Installation(lights, counts, calibrate=light_count.direct_calibration, cancel=light_count.direct_cancel)

    @staticmethod
    def cut_length(lights: Lights, whole_metres: range, form: IntEnum) -> Installation:
        """Set a whole-metre length directly, or any shorter one by showing those metres and locating the last light."""
        return Installation(
            lights,
            range(1, whole_metres[-1] + 1),
            calibrate=cut_length.Calibrate(form, whole_metres),
            cancel=cut_length.Cancel(form),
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
        if count is None or count < 1:
            raise ValueError("Paint requires a known light count")
        return Menu("paint", paint_count=count, choices=choices)

    @staticmethod
    def palettes(choices: PaletteSpec, *, combined: bool) -> Menu:
        return PaletteMenu(choices=choices, combined=combined, listed_families=None)

    projection = Menu("projection")
    scenes: SceneMenu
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
    | Scenes
    | Music
    | Video
    | DreamView
    | DevicePresets
    | Appearance
    | OwnProtocol
    | PartStatus
    | ColourPieces
    | LayerLimits
    | LayerFit
)


class Specification:
    """Features declared independently of execution order."""

    design = Design
    device_presets = staticmethod(preset_list)
    layer_fit = LayerFit
    layer_limits = LayerLimits
    paged_presets = staticmethod(paged_presets)
    light = Controls
    music = Music
    scenes = staticmethod(bind_scenes)
    sections = Sections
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
        sections: tuple[int, ...] = (),
        power: PartSwitch,
        brightness: Levels | None = None,
        rgb: Operation | None = None,
        white: White | None = None,
        level_setting: str | None = None,
        white_setting: str | None = None,
    ) -> Part:
        controls = PartControls(power, brightness, rgb, white)
        return Part(name, index, sections, controls, level_setting, white_setting)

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
    {"ack": ACK, "mode": Read.COLOUR_MODE, "brightness": Read.BRIGHTNESS}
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
    name_chosen_reads: tuple[ConnectRead, ...] | None = None
    hardware: Callable[[str | None, str | None], str | None] | None = None  # None: as the lamp reports it

    def __post_init__(self) -> None:
        if not self.protocols:
            raise ValueError(f"{self.sku} lists no protocol IDs")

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
                    unit = Unit(
                        self.sku, protocol, fw, hw, wifi_fw, wifi_hw, Menus(SceneMenu(self.folder)), dependencies
                    )
                    variant = self._describe(unit, Reports(None, None), ())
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
        scene_groups: SceneGroupLayout = (),
    ) -> Resolved:
        unit = Unit(
            self.sku,
            self._rules(identified),
            ReportedVersion(firmware),
            ReportedVersion(self.hardware(firmware, hardware) if self.hardware else hardware),
            ReportedVersion(wifi_firmware),
            ReportedVersion(wifi_hardware),
            Menus(SceneMenu(self.folder)),
        )
        return self._describe(unit, Reports(lights, configured_strings), scene_groups)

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
        return self.product.pacing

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
        count = self.sections.count if self.sections else 1
        if isinstance(count, Lights):
            count = count.groups(1, limit=count.maximum or count.count or 1, round_up=True)
        layered = any(EffectKind.LAYERED in design.kinds for design in self.designs)
        fit = self._one(LayerFit) if layered else None
        if layout is None:
            return Geometry(count, layer_fit=fit)
        return Geometry(count, layout.count, fit, layout.strings, layout.physical_limit)

    @property
    def segments(self) -> int:
        geometry = self.geometry
        if isinstance(geometry.sections, int):
            return geometry.sections
        return geometry.sections.count(geometry.lights or 1)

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
    def layout(self) -> Lights | None:
        return self._one(Lights)

    @property
    def sections(self) -> Sections | None:
        return self._one(Sections)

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

    @property
    def scenes(self) -> Scenes | None:
        return self._one(Scenes)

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
    def setting_operations(self) -> tuple[Operation, ...]:
        return tuple(route for route in self.settings if isinstance(route, Operation))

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
        if Reports.camera_status in self.reports:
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

    def register_writer(self, register: RegisterName) -> Callable[..., bytes | list[bytes]] | None:
        """The lamp's own command for a setting."""
        if register == Register.CONFIGURED_STRINGS and any(isinstance(route, Installation) for route in self.settings):
            return standard_commands.configured_strings
        return setting.writer if (setting := self.setting(register)) else None

    def setting(self, register: RegisterName) -> Setting | None:
        for route in self.setting_operations:
            if getattr(self.control_spec(route.name), "register", None) == register:
                return (
                    route
                    if isinstance(route, Setting)
                    else Setting(
                        route.name,
                        route.arguments,
                        writer=route.writer,
                        recover=route.recover,
                        readable=route.readable,
                        trusts_ack=False,
                        ack_each=False,
                    )
                )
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
        if control in STRING_COUNTS and (layout := self.geometry.configured_strings) is not None:
            return SelectSpec(Register.CONFIGURED_STRINGS, layout.options, visible_default=True, enabled_default=True)
        route = next((each for each in self.setting_operations if each.name == control), None)
        own_spec = route.spec if isinstance(route, Setting) else None
        spec = own_spec or CONTROL_SPECS[control]
        if route is None or not isinstance(spec, SelectSpec):
            return spec
        if not route.arguments:
            if own_spec is None:
                raise ValueError(f"{self.sku} states no choices for {control}")
            return spec
        wires = dict(spec.options)
        return replace(spec, options=tuple((str(name), wires[str(name)]) for name in route.arguments))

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
            Capability.BRIGHTNESS: (light.brightness, light.brightness.confirm if light.brightness else None),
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
        if capability not in declared:
            return Read.POWER if capability is Capability.POWER else Read.COLOUR_MODE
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
        return tuple(dict.fromkeys((*controls, *video, *dreamview, *parts)))

    @property
    def recovery_settings(self) -> tuple[ConnectRead, ...]:
        unrecovered = {route.name for route in self.setting_operations if not route.recover}
        return tuple(
            ConnectRead(read, optional=read != Read.GRADUAL or not self.status.requires_blending, unless_known=False)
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
        """What the combined read asks for on this identity, in the reference's order."""
        settings = tuple(read for read in self.setting_reads if read in self.status.bulk and read != Read.GRADUAL)
        segments = (Read.SEGMENTS,) if Read.SEGMENTS in self.status.bulk else ()
        gradual = (Read.GRADUAL,) if Read.GRADUAL in self.setting_reads and Read.GRADUAL in self.status.bulk else ()
        return (*settings, *segments, *gradual)

    @property
    def edge_evidence(self) -> Evidence:
        return Read.RELATIVE_BRIGHTNESS if self.video is not None and self.video.preserve_edge_pair else ACK

    @property
    def video_settings(self) -> frozenset[str]:
        if self.video is None:
            return frozenset()
        sound = {VideoSetting.SOUND_EFFECTS} if self.video.sound_effects else set()
        brightness = {VideoSetting.WHOLE_RELATIVE_BRIGHTNESS} if self.video.contract.brightness is not None else set()
        own = {control.read for control in self.video.controls}
        settings = VIDEO_MODE_SETTINGS | sound | brightness | self.video.registers | own
        balance = self.video.white_balance
        return settings - {VideoSetting.WHITE_BALANCE} if balance and not balance.adjustable else settings
