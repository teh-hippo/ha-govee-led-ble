"""Product declarations evaluated against a single observed lamp."""

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import cached_property
from itertools import product
from types import MappingProxyType
from typing import Literal

from ..protocol.converters import PERCENT_MAX, BrightnessRegister, KelvinRange, brightness_percent
from ..protocol.transport import Transfer
from ..protocol.writers import early_commands, projector, standard_commands
from .authoring import PHYSICAL_IC_PAINT
from .capabilities import Capability
from .design_routes import Choices, Editors, bind_designs
from .effects import (
    BULB_CANVAS,
    EARLY_EDITOR_ROUTE,
    EDITOR_ROUTE,
    FIXED_WORKSHOP_ROUTE,
    WORKSHOP_ROUTE,
    Canvas,
    EffectKind,
    EffectRoute,
    Encoding,
    Start,
)
from .geometry import ConfiguredStrings, Geometry, Recipe, SceneGroupLayout, SectionLayout
from .grouped_layers import GroupedTemplates
from .identity import IdentityPolicy
from .lamp_presets import DevicePresets
from .light_routes import bind_commands
from .music_routes import bind_music
from .report_routes import bind_reports
from .scenes import SceneMenu, SceneRoutes, Scenes, bind_scenes
from .status import IDENTITY_READS, Connection, ConnectRead, Pacing, PartDialect, Read, SectionColour, StandardStatus
from .versions import ReportedVersion, Version, parse
from .video_routes import bind_video
from .vocab import (
    ACK,
    CONTROL_SPECS,
    DREAMVIEW_READS,
    INSTALLATION_DIAGRAMS,
    STANDARD_CONFIRM,
    VIDEO_MODE_SETTINGS,
    VIDEO_SETTING_READS,
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Control,
    ControlSpec,
    DreamView,
    EnclosureLight,
    Evidence,
    LayeredPreset,
    NativeFamily,
    NativePreset,
    NumberSpec,
    PaintSpec,
    PaletteSpec,
    Register,
    SelectSpec,
    SensorSpec,
    StandardCommands,
    SwitchSpec,
    VideoContract,
    VideoSetting,
    VideoSettings,
    WhiteBalanceGains,
)
from .vocab import Music as MusicOptions
from .vocab import Video as VideoOptions


@dataclass(frozen=True, slots=True)
class Operation:
    name: str
    arguments: tuple[object, ...] = ()
    options: Mapping[str, object] = field(default_factory=dict)

    def __call__(self, *args: object, **options: object) -> Operation:
        return replace(self, arguments=args, options=MappingProxyType(options))

    def together(self, *groups: object) -> Operation:
        return replace(self, options=MappingProxyType({**self.options, "groups": groups}))


@dataclass(frozen=True, slots=True)
class Menu:
    name: str
    options: Mapping[str, object] = field(default_factory=dict)
    canvas: Canvas | None = None
    paint_count: int | None = None
    choices: Choices | None = None  # what this lamp's editor offers, where it is not the standard set

    def __call__(self, choices: Choices | None = None, /, **options: object) -> Menu:
        return replace(self, choices=choices, options=MappingProxyType(options))

    def with_palettes(self) -> Menu:
        return self(palettes=True)


@dataclass(frozen=True, slots=True)
class Observation:
    name: str
    arguments: tuple[object, ...] = ()
    options: Mapping[str, object] = field(default_factory=dict)

    def __call__(self, *args: object, **options: object) -> Observation:
        return replace(self, arguments=args, options=MappingProxyType(options))


@dataclass(frozen=True, slots=True)
class Brightness:
    register: BrightnessRegister | None = None
    confirm: Observation | None = None

    def __call__(self, *, confirm: Observation) -> Brightness:
        return replace(self, confirm=confirm)

    def write(self, percent: int) -> bytes:
        if self.register is not None:
            return early_commands.brightness(self.register.to_wire(percent))
        if not 1 <= percent <= PERCENT_MAX:
            raise ValueError("brightness must be between 1 and 100")
        return standard_commands.brightness(percent)

    def decode(self, raw: int) -> int:
        return self.register.from_wire(raw) if self.register else brightness_percent(raw)


@dataclass(frozen=True, slots=True)
class White:
    kelvin: KelvinRange
    direct_rgb: tuple[int, int, int] | None = None
    groups: Parts | None = None

    def together(self, groups: Parts) -> White:
        return replace(self, groups=groups)


type ColourRead = Literal[Read.COLOUR_MODE, Read.SEGMENTS]


@dataclass(frozen=True, slots=True)
class Controls:
    power: Callable[[bool], bytes] | None = None
    brightness: Brightness | None = None
    rgb: Operation | None = None
    white: White | None = None
    confirm_rgb: ColourRead | None = None
    confirm_white: ColourRead | None = None


@dataclass(frozen=True, slots=True)
class Sections:
    count: int | Lights | SectionLayout
    rgb: Operation | None = None
    white: White | None = None
    brightness: Operation | None = None


@dataclass(frozen=True, slots=True)
class PartControls:
    power: Operation | None = None
    brightness: Operation | None = None
    rgb: Operation | None = None
    white: White | None = None


@dataclass(frozen=True, slots=True)
class Part:
    key: str
    enable: int
    segments: tuple[int, ...]
    controls: PartControls

    @property
    def capabilities(self) -> frozenset[Capability]:
        found = set[Capability]()
        if self.controls.rgb:
            found.add(Capability.RGB)
        if self.controls.white:
            found.add(Capability.COLOUR_TEMP)
        if level := self.controls.brightness:
            if level.name in {"panel_level", "bar_level"}:
                found.add(Capability.BRIGHTNESS)
            if level.name != "panel_level" and (level.name != "bar_level" or len(self.segments) > 1):
                found.add(Capability.SEGMENT_BRIGHTNESS)
        return frozenset(found)


@dataclass(frozen=True, slots=True)
class Parts:
    members: Mapping[str, tuple[int, ...]]

    def controls(
        self, *, power: Operation, brightness: Operation, rgb: Operation, white: White | None = None
    ) -> tuple[Part, ...]:
        controls = PartControls(power, brightness, rgb, white)
        parts = []
        for index, (name, sections) in enumerate(self.members.items()):
            enable = power.options[name] if power.name in {"bar_switch", "source_switch"} else index
            if not isinstance(enable, int):
                raise TypeError(f"Invalid switch index for {name}")
            parts.append(Part(name, enable, sections, controls))
        return tuple(parts)


@dataclass(frozen=True, slots=True)
class Upload:
    route: EffectRoute

    def __call__(
        self,
        transfer: str = "a3",
        *,
        fixed: int | None = None,
        default: int | None = None,
        encoding: Encoding | None = None,
        require: Observation | None = None,
    ) -> Upload:
        if require is not None and require != Reports.prefix_status:
            raise ValueError(f"Unsupported upload confirmation: {require.name}")
        return Upload(
            replace(
                self.route,
                transfer=Transfer(transfer),
                fixed_code=fixed,
                default_code=default,
                destination_range=self.route.destination_range if fixed is None else None,
                encoding=encoding,
                upload_reply="prefix_status" if require is not None else self.route.upload_reply,
            )
        )


@dataclass(frozen=True, slots=True)
class Design:
    editor: Menu
    apply: Upload

    @property
    def kinds(self) -> tuple[EffectKind, ...]:
        match self.editor.name:
            case "paint":
                return (EffectKind.PAINTED,)
            case "palettes":
                if self.editor.options.get("combined"):
                    return EffectKind.PALETTE, EffectKind.PALETTE_COMBINED
                return (EffectKind.PALETTE,)
            case "normal_layers" | "rgbic_layers" | "stock_layers" | "grouped_meteors_layers" | "layer_presets":
                return (EffectKind.LAYERED,)
            case name:
                return (EffectKind(name),)

    @property
    def route(self) -> EffectRoute:
        route = self.apply.route
        if self.editor.canvas is not None:
            return replace(route, canvas=self.editor.canvas)
        if self.editor.name == "projection":
            return replace(route, encoding="projection")
        if self.editor.name == "grouped":
            positions = self.editor.options["positions"]
            if not isinstance(positions, int):
                raise TypeError("Grouped effects need a position count")
            return replace(route, positions=positions)
        return route


@dataclass(frozen=True, slots=True)
class Music:
    programmes: Menu | MusicOptions
    start: Operation
    sensitivity: tuple[int, int] | None = None
    selector: Callable[..., bytes] | None = None  # a model's own writer for the start command


@dataclass(frozen=True, slots=True)
class Video:
    modes: tuple[str, ...]
    start: Operation
    edit: Operation | None = None
    regions: int | None = None
    blank_screen: BlankScreenPolicy | None = None
    border: Operation | None = None
    brightness: Operation | None = None
    blank_screen_timers: BlankScreenTimerChoices = field(default_factory=BlankScreenTimerChoices)
    calibration: Operation | None = None
    contract: VideoContract | None = None  # a model's own reading and writing of the video mode
    contrast: Operation | None = None
    defaults: VideoSettings = field(default_factory=VideoSettings)
    edges: Operation | None = None
    enclosure: EnclosureLight | None = None
    inline_brightness: Operation | None = None
    saturation: Operation | None = None
    sensitivity: Operation | None = None
    sound: Operation | None = None
    white_balance: Operation | Observation | None = None
    white_balance_gains: tuple[WhiteBalanceGains, ...] = ()


@dataclass(frozen=True, slots=True)
class Sounds:
    volume: tuple[int, int]


@dataclass(frozen=True, slots=True)
class Sync:
    route: Operation
    same_brightness: bool
    max_members: int
    music_group: bool = False
    movie_first: bool = False


@dataclass(frozen=True, slots=True)
class Lights:
    count: int | None
    maximum: int | None = None
    strings: ConfiguredStrings | None = None
    physical_limit: int | None = None

    def groups(self, size: int, *, limit: int, round_up: bool = True) -> SectionLayout:
        return SectionLayout(size, limit, round_up, self.maximum)


@dataclass(frozen=True, slots=True)
class Installation:
    lights: Lights
    counts: Sequence[int]
    per_string: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionReport(Observation):
    name: str = "sections"
    size: int
    minimum_lights: int | None = None
    colour_only: bool = False
    combined: bool = False
    colour: SectionColour = SectionColour.PAGE
    white_by: Parts | None = None
    white_per_source: bool = False
    white_per_head: bool = False
    replay_levels_through: int | None = None


@dataclass(frozen=True, slots=True)
class Reports:
    physical: int | None
    configured: int | None
    tint = SectionColour.TINT
    refill = SectionColour.REFILL
    retain = SectionColour.RETAIN
    legacy_scene = Observation("legacy_scene")

    ack = Observation("ack")
    brightness = Observation("brightness")
    calibrated = Observation("calibrated")
    camera_status = Observation("camera_status")
    colour_if_present = Observation("colour_if_present")
    completion = Observation("completion")
    enclosure_light = Observation("enclosure_light")
    external_music = Observation("external_music")
    flagged_colour = Observation("flagged_colour")
    gradual = Observation("gradual")
    hdmi_input = Observation("hdmi_input")
    indexed_palette = Observation("indexed_palette")
    indexed_switches = Observation("indexed_switches")
    inline_edge_levels = Observation("inline_edge_levels")
    logo_mode = Observation("logo_mode")
    mode = Observation("mode")
    numeric_kelvin = Observation("numeric_kelvin")
    paired_colour = Observation("paired_colour")
    part_switches = Observation("part_switches")
    bulk_parts = Observation("bulk_parts")
    plain_mode = Observation("plain_mode")
    palette_music = Observation("picker_music")
    device_style = Observation("device_style")

    @staticmethod
    def picker_music(unit: Unit) -> Observation:
        return Reports.palette_music if unit.picker_palettes else Reports.device_style

    @staticmethod
    def original_music(firmware: ReportedVersion) -> Observation:
        if firmware.at_least("1.07.00"):
            return Reports.style_and_sensitivity
        return Reports.styled_music if firmware.at_least("1.03.00") else Reports.single_music

    power = Observation("power")
    prefix_status = Observation("prefix_status")
    projection = Observation("projection")
    scene = Observation("scene")

    @staticmethod
    def sections(
        size: int,
        *,
        minimum_lights: int | None = None,
        colour_only: bool = False,
        combined: bool = False,
        colour: SectionColour = SectionColour.PAGE,
        white_by: Parts | None = None,
        white_per_source: bool = False,
        white_per_head: bool = False,
        replay_levels_through: int | None = None,
    ) -> SectionReport:
        return SectionReport(
            size=size,
            minimum_lights=minimum_lights,
            colour_only=colour_only,
            combined=combined,
            colour=colour,
            white_by=white_by,
            white_per_source=white_per_source,
            white_per_head=white_per_head,
            replay_levels_through=replay_levels_through,
        )

    signed_kelvin = Observation("signed_kelvin")
    single_music = Observation("single_music")
    sources = Observation("sources")
    static_mode = Observation("static_mode")
    strip_mode = Observation("strip_mode")
    style_and_sensitivity = Observation("style_and_sensitivity")
    styled_music = Observation("styled_music")
    capped_styled_music = Observation("capped_styled_music")
    switch_mask = Observation("switch_mask")
    video = Observation("video")
    white_balance = Observation("white_balance")

    def installed_lights(
        self, *, nominal: int, maximum: int | None = None, physical_limit: int | None = None
    ) -> Lights:
        value = self.physical
        limit = physical_limit or maximum
        if value is None or value < 1 or (limit is not None and value > limit):
            value = nominal
        return Lights(value, maximum, physical_limit=physical_limit)

    def strings(self, counts: Sequence[int], *, bulbs: int, nominal: int, physical_limit: int | None = None) -> Lights:
        value = self.configured
        length = value * bulbs if value is not None and value in counts else nominal
        lights = self.installed_lights(nominal=length, maximum=max(counts) * bulbs, physical_limit=physical_limit)
        return replace(lights, strings=ConfiguredStrings(bulbs, max(counts)))

    def bulbs(self, counts: Sequence[int], *, nominal: int) -> Lights:
        return self.strings(counts, bulbs=1, nominal=nominal)


@dataclass(frozen=True, slots=True)
class Operations(SceneRoutes):
    reports: Reports

    bar_level = Operation("bar_level")
    bar_switch = Operation("bar_switch")
    big_endian_rgb = Operation("big_endian_rgb")
    black_border = Operation("black_border")

    @staticmethod
    def blank_screen(low_brightness: int, same_tone: int, *, detection: int = 2) -> BlankScreenPolicy:
        return BlankScreenPolicy(detection, low_brightness, same_tone)

    brightness_mode = Operation("brightness_mode")
    bulb_colour = Operation("bulb_colour")
    bulb_music = Operation("bulb_music")
    calibrate_and_wait = Operation("calibrate_and_wait")
    calibrate_hdr = Operation("calibrate_hdr")
    camera = Operation("camera")
    camera_position = Operation("camera_position")
    capture = Operation("capture")
    clamped_capture = Operation("clamped_capture")
    colour_calibration = Operation("colour_calibration")
    compact_music = Operation("compact_music")
    controller = Operation("controller")
    counted_palette = Operation("counted_palette")
    current_limit = Operation("current_limit")
    curtain_direction = Operation("curtain_direction")
    device_switch = Operation("device_switch")
    disconnect_projector_speaker = Operation("disconnect_projector_speaker")
    disconnect_speaker = Operation("disconnect_speaker")
    dreamview_laser = Operation("dreamview_laser")
    early_colour = Operation("early_colour")
    early_swatch = Operation("early_swatch")
    early_gradual = Operation("early_gradual")
    early_music = Operation("early_music")
    early_rgb = Operation("early_rgb")
    early_upload_then_start = Upload(EARLY_EDITOR_ROUTE)
    early_video_music = Operation("early_video_music")
    edge_levels = Operation("edge_levels")
    edit_fresh_video = Operation("edit_fresh_video")
    edit_projection = Operation("edit_projection")
    enclosure_light = EnclosureLight
    fill_sections = Operation("fill_sections")
    fixed_workshop_then_start = Upload(FIXED_WORKSHOP_ROUTE)
    four_style = Operation("four_style")
    gradient = Operation("gradient")
    gradual = Operation("gradual")
    hdmi = Operation("hdmi")
    hdmi_input = Operation("hdmi_input")
    hdmi_music = Operation("hdmi_music")
    hdr_calibration = Operation("hdr_calibration")
    hdr_contrast = Operation("hdr_contrast")
    independent_saturation = Operation("independent_saturation")
    indexed_switch = Operation("indexed_switch")
    initialise_projection = Operation("initialise_projection")
    inline_level = Operation("inline_level")
    installation_diagram = Operation("installation_diagram")
    keep_music_setting = Operation("keep_music_setting")

    @staticmethod
    def kelvin(
        low: int,
        high: int,
        *,
        direct_rgb: tuple[int, int, int] | None = None,
        display: tuple[int, int] | None = None,
        palette_aliases: bool = False,
    ) -> White:
        return White(KelvinRange(low, high, display=display, palette_aliases=palette_aliases), direct_rgb)

    legacy_bar_music = Operation("legacy_bar_music")
    masked_music = Operation("masked_music")
    masked_rgb = Operation("masked_rgb")
    module = Operation("module")
    music = Operation("music")
    normalised_capture = Operation("normalised_capture")
    numbered_upload_then_start = Upload(replace(EARLY_EDITOR_ROUTE, upload_destination=True))
    paired_music = Operation("paired_music")
    paired_rgb = Operation("paired_rgb")
    pairing_prompt = Operation("pairing_prompt")
    panel_level = Operation("panel_level")
    part_switch = Operation("part_switch")
    percent = Brightness()
    plain_music = Operation("plain_music")
    position = Operation("position")
    power = staticmethod(standard_commands.power)
    power_return = Operation("power_return")
    power_return_state = Operation("power_return_state")
    projector_pairing = Operation("projector_pairing")
    projector_power = staticmethod(projector.power)
    quiet_start = Operation("quiet_start")
    refresh_installation = Operation("refresh_installation")
    relative_level = Operation("relative_level")
    repeat_tint = Operation("repeat_tint")
    restore_power = Operation("restore_power")
    rgb = Operation("rgb")
    rhythm_flag = Operation("rhythm_flag")

    @staticmethod
    def scaled(low: int, high: int) -> Brightness:
        return Brightness(BrightnessRegister(low, high))

    scaled_music = Operation("scaled_music")
    scene_groups = Operation("scene_groups")
    set_logo = Operation("set_logo")
    set_low_blue_light = Operation("set_low_blue_light")
    set_section_levels = Operation("set_section_levels")
    short_energetic = Operation("short_energetic")
    single_music = Operation("single_music")
    sound_effects = Operation("sound_effects")
    source_level = Operation("source_level")
    source_switch = Operation("source_switch")
    strip_direction = Operation("strip_direction")
    styled_music = Operation("styled_music")
    swap_bars = Operation("swap_bars")
    section_swatch = Operation("section_swatch")
    swatch_or_rgb = Operation("swatch_or_rgb")
    upload_then_scene = Upload(EffectRoute(Transfer.BYTE_INDEX, Start.SCENE))
    strip_palette_upload = Upload(replace(EDITOR_ROUTE, before_write_interval=0.0))
    upload_then_start = Upload(EDITOR_ROUTE)
    video_level = Operation("video_level")
    video_sensitivity = Operation("video_sensitivity")

    white_balance = Operation("white_balance")
    whole_colour = Operation("whole_colour")
    workshop_then_start = Upload(WORKSHOP_ROUTE)
    write_only_power_return = Operation("write_only_power_return")

    def strings(
        self, counts: Sequence[int], *, bulbs: int, nominal: int, physical_limit: int | None = None
    ) -> Installation:
        lights = self.reports.strings(counts, bulbs=bulbs, nominal=nominal, physical_limit=physical_limit)
        return Installation(lights, counts, bulbs)

    def light_count(self, minimum: int, maximum: int, *, nominal: int) -> Installation:
        counts = range(minimum, maximum + 1)
        count = self.reports.physical
        return Installation(Lights(count if count in counts else nominal, maximum), counts)


@dataclass(frozen=True, slots=True)
class Menus:
    """Choices and editors offered by a product."""

    accumulation = Menu("accumulation")
    bulb_drawing = Menu("drawing", canvas=BULB_CANVAS)

    @staticmethod
    def drawing(
        width: int, height: int, *, layers: int, speed_min: int = 0, max_upload_frames: int | None = None
    ) -> Menu:
        return Menu("drawing", canvas=Canvas(width, height, layers, speed_min, max_upload_frames))

    dual_section = Menu("dual_section")
    dynamic = Menu("dynamic")
    dynamic_and_soft = Menu("dynamic_and_soft")
    floor_programmes = Menu("floor_programmes")
    grouped = Menu("grouped")
    grouped_meteors_layers = Menu("grouped_meteors_layers")
    layer_presets = Menu("layer_presets")
    native_diy = Menu("native_diy")
    native_paint = Menu("native_paint")
    normal_layers = Menu("normal_layers")

    @staticmethod
    def original_music(firmware: ReportedVersion, *, single: str = "dynamic") -> Menu:
        if firmware.at_least("1.07.00"):
            return Menus.dynamic_and_soft.with_palettes()
        return Menus.dynamic_and_soft if firmware.at_least("1.03.00") else Menus.dynamic(single=single)

    @staticmethod
    def paint(lights: Lights | int, choices: PaintSpec = PHYSICAL_IC_PAINT) -> Menu:
        count = lights.count if isinstance(lights, Lights) else lights
        if count is None or count < 1:
            raise ValueError("Paint requires a known light count")
        return Menu("paint", paint_count=count, choices=choices)

    palettes = Menu("palettes")
    projection = Menu("projection")
    rgbic = Menu("rgbic")
    rgbic_layers = Menu("rgbic_layers")
    ripple_compose = Menu("ripple_compose")
    scenes: SceneMenu
    section_fade = Menu("section_fade")
    sensitivity_only = Menu("sensitivity_only")
    sized_palette = Menu("sized_palette")
    source_fade = Menu("source_fade")
    spatial = Menu("spatial")
    stock_layers = Menu("stock_layers")
    strip_programmes = Menu("strip_programmes")


@dataclass(frozen=True, slots=True)
class Settings:
    writable: tuple[Operation | Installation, ...]


@dataclass(frozen=True, slots=True)
class Observations:
    sources: tuple[Observation, ...]


type Declaration = (
    Lights
    | Controls
    | Sections
    | Part
    | tuple[Part, ...]
    | Settings
    | Operation
    | Observations
    | Design
    | Scenes
    | Music
    | Video
    | Sounds
    | Sync
    | DevicePresets
)


class Specification:
    """Features declared independently of execution order."""

    design = Design
    device_presets = DevicePresets
    light = Controls
    music = Music
    scenes = staticmethod(bind_scenes)
    sections = Sections
    sounds = Sounds
    sync = Sync
    video = Video

    @staticmethod
    def layout(*, lights: Lights | int) -> Lights:
        return lights if isinstance(lights, Lights) else Lights(lights)

    @staticmethod
    def actions(operation: Operation) -> Operation:
        return operation

    @staticmethod
    def part(
        name: str,
        index: int,
        *,
        sections: tuple[int, ...] = (),
        power: Operation,
        brightness: Operation | None = None,
        rgb: Operation | None = None,
        white: White | None = None,
    ) -> Part:
        return Part(name, index, sections, PartControls(power, brightness, rgb, white))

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
    advertised: bool
    unlisted: bool
    firmware: ReportedVersion
    hardware: ReportedVersion
    wifi_firmware: ReportedVersion
    wifi_hardware: ReportedVersion
    menu: Menus
    _dependencies: set[Read] | None = field(default=None, compare=False, repr=False)

    @property
    def protocol(self) -> str | None:
        if self._dependencies is not None:
            self._dependencies.add(Read.PROTOCOL_ID)
        return self._protocol

    @property
    def listed(self) -> bool:
        return self.protocol is not None and not self.unlisted

    @property
    def first_board(self) -> bool:
        return self.hardware.in_half_open_range("1.00.00", "2.00.00")

    @property
    def picker_palettes(self) -> bool:
        return self.firmware.at_least("2.04.00") and any(
            self.hardware.in_half_open_range(low, high)
            for low, high in (("2.01.00", "2.02.00"), ("3.00.00", "3.04.00"), ("3.05.00", "4.00.00"))
        )

    @property
    def picker_music(self) -> Menu:
        return self.menu.dynamic_and_soft.with_palettes() if self.picker_palettes else self.menu.dynamic_and_soft


@dataclass(frozen=True)
class Product:
    sku: str
    identity: IdentityPolicy
    describe: Callable[[Unit, Specification, Operations, Reports], Iterable[Declaration]]
    connection: Connection = field(default_factory=Connection)
    grouped_templates: GroupedTemplates | None = None

    @cached_property
    def controls(self) -> frozenset[Control]:
        return frozenset(control for variant in self.variants for control in variant.controls)

    def control_specs[T: ControlSpec](self, kind: type[T]) -> Iterator[tuple[Control, T]]:
        for control in Control:
            for variant in self.variants:
                if control in variant.controls and isinstance(spec := variant.control_spec(control), kind):
                    yield control, spec
                    break

    @cached_property
    def required_reads(self) -> frozenset[Read]:
        reads = {step.read for step in self.identity.reads if not step.optional and step.reply_interval is None}
        reads.update(self._inventory[1])
        if self.identity.require_listed_protocol_id:
            reads.add(Read.PROTOCOL_ID)
        if Read.PHYSICAL_IC_COUNT in self.connection.bulk_connect:
            reads.add(Read.PHYSICAL_IC_COUNT)
        return frozenset(reads)

    def awaits_protocol_id(self, name: str) -> bool:
        """Whether this lamp's behaviour depends on an ID that its Bluetooth name does not already settle."""
        return Read.PROTOCOL_ID in self.required_reads and not self.identity.names_original_controller(name)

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
    def _inventory(self) -> tuple[tuple[Resolved, ...], frozenset[Read]]:
        """Collect possible menus before setup, including predicates hidden behind earlier conditions."""
        found: list[Resolved] = []
        dependencies: set[Read] = set()
        protocols: list[str | None] = [str(pair) for pair in sorted(self.identity.protocol_ids)]
        if self.identity.accepts_original:
            protocols.append(None)
        for protocol in protocols:
            points: list[set[Version | None]] = [{None, (0, 0, 0)} for _ in range(4)]
            visited: set[tuple[Version | None, ...]] = set()
            while True:
                pending = set(product(*points)) - visited
                if not pending:
                    break
                visited.update(pending)
                for values in sorted(pending, key=str):
                    fw, hw, wifi_fw, wifi_hw = (
                        ReportedVersion(value, bounds) for value, bounds in zip(values, points, strict=True)
                    )
                    for advertised in (
                        (False, True) if protocol and self.identity.queries_protocol else (bool(protocol),)
                    ):
                        unit = Unit(
                            self.sku,
                            protocol,
                            advertised,
                            False,
                            fw,
                            hw,
                            wifi_fw,
                            wifi_hw,
                            Menus(SceneMenu(self.folder)),
                            dependencies,
                        )
                        variant = self._describe(unit, Reports(None, None), ())
                        if variant not in found:
                            found.append(variant)
        return tuple(found), frozenset(dependencies)

    def resolve(
        self,
        *,
        protocol: str | None = None,
        advertised: bool = False,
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
            protocol,
            advertised,
            protocol is not None and all(str(pair) != protocol for pair in self.identity.protocol_ids),
            ReportedVersion(parse(firmware)),
            ReportedVersion(parse(self.identity.hardware(firmware, hardware))),
            ReportedVersion(parse(wifi_firmware)),
            ReportedVersion(parse(wifi_hardware)),
            Menus(SceneMenu(self.folder)),
        )
        return self._describe(unit, Reports(lights, configured_strings), scene_groups)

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
    def identity(self) -> IdentityPolicy:
        return self.product.identity

    @property
    def folder(self) -> str:
        return self.product.folder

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

    @cached_property
    def dreamview(self) -> DreamView | None:
        if not (sync := self.sync):
            return None
        return DreamView(
            max_members=sync.max_members,
            enabled=True,
            same_brightness=sync.same_brightness,
            module_addressed=sync.route == Operations.module,
            music_group=sync.music_group,
            movie_first=sync.movie_first,
        )

    @property
    def layered_recipe(self) -> Recipe | None:
        for design in self.designs:
            match design.editor.name:
                case "rgbic_layers":
                    return Recipe.RGBIC
                case "normal_layers":
                    return Recipe.NORMAL
                case "grouped_meteors_layers":
                    return Recipe.GROUPED_METEORS
                case "layer_presets":
                    return Recipe.BULB
        return None

    @property
    def paint(self) -> PaintSpec | None:
        return self.editors.paint

    @property
    def paint_count(self) -> int:
        for design in self.designs:
            if design.editor.paint_count is not None:
                if design.route.transfer is Transfer.BYTE_INDEX:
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
    def scene_groups_enabled(self) -> bool:
        return Operations.scene_groups in self.actions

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
            count = count.groups(1, limit=count.maximum or count.count or 1)
        fit = any(
            EffectKind.LAYERED in design.kinds and design.editor.options.get("resize", True) for design in self.designs
        )
        if layout is None:
            return Geometry(count, fit_layered=fit)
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

    @cached_property
    def kelvin(self) -> KelvinRange:
        sections = self.sections
        white = self.light.white or (sections.white if sections else None)
        return white.kelvin if white else KelvinRange(1000, 10000)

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
    def effects(self) -> Mapping[EffectKind, EffectRoute]:
        routes: dict[EffectKind, EffectRoute] = {}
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
    def sync(self) -> Sync | None:
        return self._one(Sync)

    @property
    def sounds(self) -> Sounds | None:
        return self._one(Sounds)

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
    def setting_operations(self) -> tuple[Operation, ...]:
        return tuple(route for route in self.settings if isinstance(route, Operation))

    @property
    def actions(self) -> tuple[Operation, ...]:
        return tuple(item for item in self.declarations if isinstance(item, Operation))

    @property
    def controls(self) -> frozenset[Control]:
        controls = set[Control]()
        for route in self.settings:
            if isinstance(route, Installation):
                controls.add(Control.CONFIGURED_STRINGS if route.per_string else Control.LIGHT_COUNT)
                continue
            match route.name:
                case "restore_power" | "power_return" | "power_return_state" | "write_only_power_return":
                    controls.add(Control.POWER_ON_BEHAVIOUR)
                case "early_gradual":
                    controls.add(Control.GRADUAL)
                case "installation_diagram":
                    controls.add(Control.STRIP_DIRECTION)
                case "device_switch":
                    controls.add(Control(str(route.arguments[0])))
                case "hdmi_input":
                    continue
                case name:
                    controls.add(Control(name))
        if self.sounds:
            controls.update(
                (Control.LOCAL_SOUND, Control.LOCAL_SOUND_ENABLED, Control.LOCAL_SOUND_PLAYBACK, Control.LOCAL_VOLUME)
            )
        if Operations.set_logo in self.actions:
            controls.add(Control.LOGO)
        if Operations.set_low_blue_light in self.actions:
            controls.add(Control.LOW_BLUE_LIGHT)
        if Reports.calibrated in self.reports:
            controls.add(Control.WHITE_BALANCE_CALIBRATED)
        if Reports.camera_status in self.reports:
            controls.add(Control.CAMERA_STATUS)
        return frozenset(controls)

    @property
    def write_only_registers(self) -> frozenset[Register]:
        if Operations.write_only_power_return(confirm=Reports.ack) in self.settings:
            return frozenset({Register.POWER_ON_BEHAVIOUR})
        return frozenset()

    @property
    def calibrate_white_balance(self) -> bool:
        return Operations.calibrate_and_wait(Reports.completion) in self.actions

    @property
    def calibrate_hdr(self) -> bool:
        return Operations.calibrate_hdr in self.actions

    @property
    def disconnect_speaker(self) -> bool:
        return any(
            action in self.actions
            for action in (Operations.disconnect_speaker, Operations.disconnect_projector_speaker)
        )

    def switch_numbers(self, register: Register, on: bool) -> tuple[int, ...]:
        """The lamp's switch number, then any other it turns on with it."""
        route = next(item for item in self.setting_operations if item.arguments[:1] == (register.value,))
        numbers = (route.arguments[1], route.options.get("then_on") if on else None)
        return tuple(number for number in numbers if isinstance(number, int))

    @property
    def refresh_installation(self) -> bool:
        return Operations.refresh_installation in self.actions

    @property
    def projector_split(self) -> bool | None:
        for action in self.actions:
            if action.name == "initialise_projection":
                return bool(action.options["split"])
        return None

    @property
    def edits_projection(self) -> bool:
        return Operations.edit_projection in self.actions and Reports.projection in self.reports

    @property
    def registers(self) -> frozenset[Register]:
        """The registers something on the lamp writes."""
        return frozenset(
            spec.register
            for control in self.controls
            if isinstance(spec := self.control_spec(control), SwitchSpec | SelectSpec | NumberSpec)
            and spec.register is not None
        )

    def control_spec(self, control: Control) -> ControlSpec:
        if control is Control.LOCAL_VOLUME and (sounds := self.sounds):
            return NumberSpec(Read.POWER, enabled_default=True, register=Register.LOCAL_VOLUME, bounds=sounds.volume)
        if control is Control.LOGO:
            for report in self.reports:
                if report.name == "logo_mode":
                    return SensorSpec(Read.LOGO, tuple(str(name) for name in report.arguments))
        if control is Control.POWER_ON_BEHAVIOUR and Operations.restore_power in self.settings:
            return SwitchSpec(Register.POWER_ON_BEHAVIOUR)
        if control is Control.CONFIGURED_STRINGS and (layout := self.geometry.configured_strings) is not None:
            return SelectSpec(Register.CONFIGURED_STRINGS, layout.options)
        spec = CONTROL_SPECS[control]
        if not isinstance(spec, SelectSpec):
            return spec
        for route in self.setting_operations:
            if control is Control.STRIP_DIRECTION and route.name == "installation_diagram":
                spec = INSTALLATION_DIAGRAMS
                names = tuple(f"diagram_{number}" for number in route.arguments)
            elif route.name == control.value and route.arguments:
                names = tuple(str(option) for option in route.arguments)
            else:
                continue
            wires = dict(spec.options)
            return replace(spec, options=tuple((name, wires[name]) for name in names))
        return spec

    def register_values(self, register: Register) -> frozenset[int]:
        values: set[int] = set()
        for control in self.controls:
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
    def lights(self) -> int | None:
        return self.geometry.lights

    @property
    def transfers(self) -> frozenset[Transfer]:
        """The transfers its uploads may travel in."""
        effects = {route.transfer for route in self.effects.values()}
        return frozenset(
            {Transfer.BYTE_INDEX, *effects, *(family.transfer for family in self.native_families.values())}
        )

    def evidence(self, capability: Capability | EffectKind) -> Evidence | None:
        """What confirms a capability. A section write trusts its ACK where the section pages are not read."""
        if capability is Capability.RGB and self.light.confirm_rgb:
            return self.light.confirm_rgb
        if capability is Capability.COLOUR_TEMP and self.light.confirm_white:
            return self.light.confirm_white
        if capability in (Capability.SEGMENT_RGB, Capability.SEGMENT_COLOUR_TEMP) and self.status.mode_pair_colour:
            return Read.COLOUR_MODE
        if capability is Capability.MUSIC and Reports.device_style in self.reports:
            return ACK
        if capability is Capability.BRIGHTNESS and self.light.brightness and self.light.brightness.confirm:
            source = self.light.brightness.confirm
            if source == Reports.ack:
                return ACK
            if source == Reports.mode:
                return Read.COLOUR_MODE
        found = STANDARD_CONFIRM.get(capability)
        if found == Read.SEGMENTS and Read.SEGMENTS not in self.reads:
            return ACK
        return found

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
                or read not in {Read.DREAMVIEW_SATURATION, Read.DREAMVIEW_SAMPLE, Read.DREAMVIEW_SOUND}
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
        skip_gradual = any(
            route.name == "gradual" and route.options.get("recover") is False for route in self.setting_operations
        )
        return tuple(
            ConnectRead(read, optional=read is not Read.GRADUAL or not self.status.requires_blending)
            for read in self.setting_reads
            if read is not Read.GRADUAL or not skip_gradual
        )

    @property
    def connect_reads(self) -> tuple[ConnectRead, ...]:
        """Individual queries on connection, excluding the combined reply and settings."""
        return self.identity.reads + self.status.connect

    @property
    def asked_once(self) -> frozenset[Read]:
        """The reads the lamp may leave unanswered."""
        return frozenset(step.read for step in (*self.connect_reads, *self.recovery_settings) if step.optional)

    @property
    def reads(self) -> frozenset[Read]:
        bulk = {Read.BULK_STATUS, *self.bulk_domains} if self.status.bulk or self.status.bulk_connect else set()
        if self.device_presets:
            bulk.add(Read.LAMP_PRESETS)
        if self.calibrate_hdr:
            bulk.add(Read.HDR_CALIBRATION)
        groups = {Read.SCENE_GROUPS} if self.scene_groups_enabled else set()
        identity = frozenset(step.read for step in self.identity.reads)
        return identity | (self.status.reads - {Read.SCENE_GROUPS}) | frozenset(self.setting_reads) | bulk | groups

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
