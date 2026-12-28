"""H6127 RGBIC strip."""

from collections.abc import Iterator

from ..identity import (
    Advertised,
    Decision,
    NameChosen,
    NameForm,
    Rejected,
    RejectReason,
    connect_reads,
    listed_rules,
    name_form,
    unnamed,
)
from ..product import Declaration, Lights, Observation, Operations, Reports, Specification, Unit
from ..status import Clock, ColourMode, Connection, ConnectRead, PolledRead, Read
from ..vocab import (
    MUSIC_PALETTE,
    PaletteSpec,
    StaticColour,
    colour_from_mode_reply_not_mode_0b,
    colour_from_section_pages_not_mode_0b,
    flagged,
    replace,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    send_whole_temperature_flag,
    white_or_its_reported_rgb,
)
from .music import MASKED_MUSIC, PALETTE, PLAIN_MUSIC, STANDARD_MUSIC, uploaded_effects
from .paint import PAINT
from .palette import PALETTE as DEVICE_PAGE_PALETTE
from .status import BRIGHTNESS_REPORTS_FLOOR_ZERO
from .templates import templates

# Four colours a palette, and no rhythm style.
FOUR_COLOUR_PALETTE = PaletteSpec(
    families=tuple(
        replace(family, palette_max=4, substyles=tuple(style for style in family.substyles if style.key != "rhythm"))
        for family in PALETTE.families
    ),
    default_colours=MUSIC_PALETTE[:4],
    basic_speed_min=1,
    combined_speed_min=0,
    combined_max=4,
)

protocols = ("1/1", "1/2", "10/1", "10/2", "10/3")
name_chosen = True
identity_reads = connect_reads()
connection = Connection(section_pages_report_static_appearance_in_any_mode=False)


# Without a protocol ID the device page asks only for power, every two seconds, and for the mode once power changes.
# It never reads brightness or the section pages, and reads no mode after a scene or effect, so these writes stand on
# their acknowledgement.  From 1.03.01 it sizes the sketch tab to the light count the lamp reports unasked.
_POWER_HEARTBEAT = (
    Reports.on_connect(ConnectRead(Read.POWER)),
    Reports.polled(PolledRead(Read.POWER, Clock.EVERY_POLL)),
    Reports.after_power_change(Read.COLOUR_MODE),
)
# Tags that only the section controller uses.
_SECTION_CONTROLLER_MODES = frozenset(
    {ColourMode.single_music, ColourMode.music_0c, ColourMode.styled_music, ColourMode.big_endian_static}
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    scene_wait = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    one = pair in ("1/1", "1/2")
    segmented = fw.at_least("1.03.01")
    ten = not unit.name_chosen and not one
    extended = fw.at_least("1.06.00") and hw.at_least("1.00.03")
    shared_reader = segmented or pair == "10/3"
    levels = (ten and segmented) or extended
    # From 1.03.01 music and custom effects follow the protocol ID; without one only the device page's palettes remain.
    own_editors = not segmented
    trusted = read.ack if unit.name_chosen else None
    white = via.kelvin(2000, 9000) if segmented else via.kelvin(2700, 6500)
    colour = StaticColour(
        send_section_rgb_and_kelvin if levels else send_section_rgb if segmented else send_whole_temperature_flag,
        colour_from_section_pages_not_mode_0b
        if segmented
        else colour_from_mode_reply_not_mode_0b
        if shared_reader
        else flagged,
        white_or_its_reported_rgb,
    )
    brightness = via.scaled(6, 254) if unit.hardware_1x else via.percent
    lights = 50
    # The reported count is a signed 16-bit value the sketch tab takes as it is.  Below 1.03.01 the device page never
    # reads it.
    reported = 32767 if unit.name_chosen else None
    counted = unit.name_chosen and segmented
    sketched = read.installed_lights(nominal=lights, physical_limit=reported) if counted else Lights(lights)

    yield spec.layout(lights=Lights(lights, physical_limit=reported))
    yield spec.colour_pieces(15 if segmented else 1)
    yield spec.light(
        power=via.power,
        brightness=brightness(confirm=read.ack) if unit.name_chosen else brightness,
        rgb=colour,
        white=white,
    )
    if segmented:
        yield spec.sections(15, rgb=colour, brightness=via.set_section_levels if levels else None)
    if pair is None and segmented:
        yield spec.settings(via.gradual(recover=False))
    elif pair == "10/3" or segmented:
        yield spec.settings(via.gradual_14 if one else via.gradual)
    if ten or fw.at_least("1.04.00") or (segmented and pair == "1/2"):
        yield spec.scenes(
            unit.menu.scenes,
            via.layered_scenes(any_scene_format=extended).with_before_write_interval(scene_wait),
            confirm=trusted,
        )
    elif segmented:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22), via.select_scene, confirm=trusted
        )
    else:
        codes = (0, 1, 4, 5, 7, 8, 9, 15) if fw.at_least("1.01.20") else (0, 1, 4, 5, 7, 8, 9)
        yield spec.scenes(unit.menu.scenes.only(*codes), via.select_scene, confirm=trusted)
    if own_editors:
        yield from _own_editors(unit, spec, via, ten=ten, confirm=trusted)
    elif unit.name_chosen:
        yield _palettes_without_protocol(unit, spec, via, read)
    else:
        yield from _editors(unit, spec, via, ten=ten, levels=levels, lights=lights)
    any_slot = levels and not own_editors and not unit.name_chosen
    yield _paint(unit, spec, via, any_slot=any_slot, lights=sketched, confirm=trusted)
    if counted:
        yield spec.reports(*_POWER_HEARTBEAT, read.light_count)
    elif unit.name_chosen:
        yield spec.reports(*_POWER_HEARTBEAT)
    if segmented:
        yield BRIGHTNESS_REPORTS_FLOOR_ZERO
    if segmented and not unit.name_chosen:
        yield spec.reports(
            read.sections(3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels)
        )
    yield spec.reports(read.mode if shared_reader else read.mode(unused=_SECTION_CONTROLLER_MODES))


def _own_editors(
    unit: Unit, spec: Specification, via: Operations, *, ten: bool, confirm: Observation | None
) -> Iterator[Declaration]:
    """The lamp's own music and palettes, with four colours a palette below 1.01.20."""
    upload_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    yield spec.music(PLAIN_MUSIC, via.plain_music, sensitivity=(0, 99), confirm=confirm)
    palettes = (
        unit.menu.palettes(PALETTE, combined=True)
        if unit.firmware.at_least("1.01.20")
        else unit.menu.palettes(FOUR_COLOUR_PALETTE)
    )
    yield spec.design(
        palettes,
        via.strip_palette_upload if ten else via.counted_upload_then_start.with_before_write_interval(upload_wait),
        confirm=confirm,
    )


def _palettes_without_protocol(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Declaration:
    """The device page's palette list without a protocol ID, uploaded over A1 as on protocol 1/x."""
    upload_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    return spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.counted_upload_then_start.with_before_write_interval(upload_wait),
        confirm=read.ack,
    )


def _editors(
    unit: Unit, spec: Specification, via: Operations, *, ten: bool, levels: bool, lights: int
) -> Iterator[Declaration]:
    """Music and custom effects that the protocol ID selects."""
    upload_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    fw, hw, pair = unit.firmware, unit.hardware, unit.protocol
    uploaded_music = (
        (not ten and fw.at_least("1.07.00"))
        or (ten and fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00"))
        or (
            ten
            and fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
    )
    inline = STANDARD_MUSIC if ten else MASKED_MUSIC
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.music if ten else via.masked_music,
        sensitivity=(0, 99),
        before_write_interval=0.3 if unit.hardware_1x and not ten and fw.at_least("1.07.00") else 0.0,
    )
    yield spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.upload_then_start if ten else via.counted_upload_then_start.with_before_write_interval(upload_wait),
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    if fw.at_least("1.04.00") or ten or pair == "1/2":
        layers = via.upload_then_start_as_scene.with_before_write_interval(wait_on_1x)
        if levels:
            layers = layers.with_authored_brightness_algorithm(1)
        yield spec.design(unit.menu.layers(templates), layers)


def _paint(
    unit: Unit, spec: Specification, via: Operations, *, any_slot: bool, lights: Lights, confirm: Observation | None
) -> Declaration:
    """The sketch tab always starts Paint as number 800; with section brightness the DIY page offers any slot."""
    upload = via.upload_then_start if any_slot else via.upload_then_start(fixed=800)
    return spec.design(
        unit.menu.paint(lights, PAINT),
        upload.with_before_write_interval(0.12 if unit.hardware_1x else 0.0),
        confirm=confirm,
    )


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6127"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
