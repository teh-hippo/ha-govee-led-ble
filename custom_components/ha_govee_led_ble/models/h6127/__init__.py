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
from ..product import ColourRead, Declaration, Lights, Observation, Operations, Reports, Specification, Unit, White
from ..status import Clock, ColourMode, Connection, ConnectRead, Pacing, PolledRead, Read
from ..vocab import (
    RED,
    RGB_WHITE,
    KelvinRange,
    Span,
    StaticColour,
    calm_by_default,
    colour_from_mode_reply_not_mode_0b,
    colour_from_section_pages_not_mode_0b,
    flagged,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    send_whole_temperature_flag,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER
from .music import MASKED_MUSIC, PALETTE, PLAIN_MUSIC, STANDARD_MUSIC, uploaded_effects
from .paint import PAINT
from .palette import PALETTE as DEVICE_PAGE_PALETTE
from .status import BRIGHTNESS_REPORTS_FLOOR_ZERO
from .templates import templates

DIY_SLOTS = (1, 240)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"), (16, "Energetic"), (22, "Rainbow"))

protocols = ("1/1", "1/2", "10/1", "10/2", "10/3")
name_chosen = True
_FLAGGED_WHITES = KelvinRange(1000, 10000, palette_aliases=True)  # what a flagged companion can stand for

identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.0), bulk_partial=False
)


# Without a protocol ID, from 1.03.01, the device page asks only for power, every two seconds, and for the mode once
# power changes.  It never reads brightness or the section pages, and reads no mode after a scene or effect, so these
# writes stand on their acknowledgement.  It sizes the sketch tab to the light count the lamp reports unasked.
_POWER_HEARTBEAT = (
    Reports.on_connect(ConnectRead(Read.POWER, optional=False, unless_known=False)),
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
    heartbeat_only = unit.name_chosen and segmented
    trusted, trusted_level = (read.ack, read.ack) if heartbeat_only else (read.mode, read.brightness)
    trusted_section: ColourRead | Observation = read.ack if heartbeat_only else Read.SEGMENTS
    white = (
        via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
        if shared_reader
        else via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    )
    colour = _colour(white, levels=levels, segmented=segmented, shared_reader=shared_reader)
    brightness = via.scaled(6, 254, confirm=trusted_level) if unit.hardware_1x else via.percent(confirm=trusted_level)
    lights = 50
    # The reported count is a signed 16-bit value the sketch tab takes as it is.  Below 1.03.01 the device page never
    # reads it.
    reported = 32767 if unit.name_chosen else None
    sketched = read.installed_lights(nominal=lights, physical_limit=reported) if heartbeat_only else Lights(lights)

    yield spec.layout(lights=Lights(lights, physical_limit=reported))
    yield spec.colour_pieces(15 if segmented else 1)
    yield from _layer_rules(spec)
    yield spec.light(
        power=via.power,
        brightness=brightness,
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    if segmented:
        yield spec.sections(
            15,
            rgb=colour,
            brightness=via.set_section_levels if levels else None,
            confirm=trusted_section,
            confirm_brightness=trusted_section if levels else None,
        )
    if pair is None and segmented:
        yield spec.settings(via.gradual_14(recover=False))
    elif pair == "10/3" or segmented:
        yield spec.settings(via.gradual_14(recover=True) if one else via.gradual(recover=True))
    if fw.at_least("1.04.00") or (segmented and pair != "1/1"):
        # Below 1.04.00 only protocols 1/2 and 10/2 leave scenes out by their format.
        unfiltered = fw.below("1.04.00") and pair not in ("1/2", "10/2")
        yield spec.scenes(
            unit.menu.scenes,
            via.layered_scenes(any_scene_format=extended or unfiltered).with_before_write_interval(scene_wait),
            confirm=trusted,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    elif segmented:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22, names=_SHORT_LIST_NAMES),
            via.select_scene,
            confirm=trusted,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 15, names=_SHORT_LIST_NAMES),
            via.select_scene,
            confirm=trusted,
            speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        )
    if own_editors:
        yield from _own_editors(unit, spec, via, full=pair == "10/3", ten=ten, confirm=trusted)
    elif unit.name_chosen:
        yield _palettes_without_protocol(unit, spec, via, read)
    else:
        yield from _editors(unit, spec, via, ten=ten, levels=levels, lights=lights)
    any_slot = pair == "10/3" or (levels and not own_editors and not unit.name_chosen)
    yield _paint(unit, spec, via, any_slot=any_slot, lights=sketched, confirm=trusted)
    if heartbeat_only:
        yield spec.reports(*_POWER_HEARTBEAT, read.light_count)
    if segmented:
        yield BRIGHTNESS_REPORTS_FLOOR_ZERO
    if segmented and not unit.name_chosen:
        yield spec.reports(
            read.sections(
                3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels, combined=False
            )
        )
    yield spec.reports(read.mode if shared_reader else read.mode_without(_SECTION_CONTROLLER_MODES))


def _colour(white: White, *, levels: bool, segmented: bool, shared_reader: bool) -> StaticColour:
    """A picked white goes out as that white, except on sections that take no brightness."""
    if levels:
        return white_swatch_sent_as_kelvin(
            send_section_rgb_and_kelvin,
            white.kelvin,
            read=colour_from_section_pages_not_mode_0b,
            agrees=white_or_its_reported_rgb,
        )
    if segmented:
        return StaticColour(send_section_rgb, colour_from_section_pages_not_mode_0b, white_or_its_reported_rgb)
    return white_swatch_sent_as_kelvin(
        send_whole_temperature_flag,
        white.kelvin,
        read=colour_from_mode_reply_not_mode_0b if shared_reader else flagged(_FLAGGED_WHITES),
        agrees=white_or_its_reported_rgb,
    )


def _own_editors(
    unit: Unit, spec: Specification, via: Operations, *, full: bool, ten: bool, confirm: Observation
) -> Iterator[Declaration]:
    """The lamp's own music, with its own palettes, which combine from 1.01.20, or protocol 10/3's full editors."""
    yield spec.music(
        PLAIN_MUSIC,
        via.plain_music(automatic=RED),
        sensitivity=Span(0, 99, 99),
        confirm=confirm,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    if full:
        yield spec.design(
            unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
            via.upload_then_start(slots=DIY_SLOTS),
            confirm=Reports.mode,
        )
        yield _layers(unit, spec, via, levels=False)
        return
    palettes = unit.menu.palettes(PALETTE, combined=unit.firmware.at_least("1.01.20"))
    yield spec.design(
        palettes,
        via.strip_palette_upload(slots=DIY_SLOTS)
        if ten
        else via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12),
        confirm=confirm,
    )


def _palettes_without_protocol(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Declaration:
    """The device page's palette list without a protocol ID, uploaded over A1 as on protocol 1/x."""
    return spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12),
        confirm=read.ack,
    )


def _editors(
    unit: Unit, spec: Specification, via: Operations, *, ten: bool, levels: bool, lights: int
) -> Iterator[Declaration]:
    """Music and custom effects that the protocol ID selects."""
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
    editor = STANDARD_MUSIC if ten else MASKED_MUSIC
    inline = editor if uploaded_music else calm_by_default(editor)
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.music if ten else via.masked_music,
        sensitivity=Span(0, 99, 99),
        before_write_interval=0.3 if unit.hardware_1x and not ten and fw.at_least("1.07.00") else 0.0,
        confirm=Reports.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.upload_then_start(slots=DIY_SLOTS)
        if ten
        else via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12),
        confirm=Reports.mode,
    )
    if fw.at_least("1.04.00") or ten or pair == "1/2":
        yield _layers(unit, spec, via, levels=levels)


def _layers(unit: Unit, spec: Specification, via: Operations, *, levels: bool) -> Declaration:
    layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(0.12 if unit.hardware_1x else 0.0)
    if levels:
        layers = layers.with_authored_brightness_algorithm(1)
    return spec.design(unit.menu.layers(templates), layers, confirm=Reports.mode)


def _paint(
    unit: Unit, spec: Specification, via: Operations, *, any_slot: bool, lights: Lights, confirm: Observation
) -> Declaration:
    """The sketch tab always starts Paint as number 800; with section brightness the DIY page offers any slot."""
    upload = via.upload_then_start(slots=DIY_SLOTS) if any_slot else via.upload_then_start(fixed=800)
    return spec.design(
        unit.menu.paint(lights, PAINT),
        upload.with_before_write_interval(0.12 if unit.hardware_1x else 0.0),
        confirm=confirm,
    )


def _layer_rules(spec: Specification) -> Iterator[Declaration]:
    yield spec.layer_limits(
        layers=5,
        colours=6,
        fewest_colours=1,
        brightness_patterns=3,
        blank=BLANK_LAYER,
        brightness_orders=(
            "Brightest to Darkest",
            "Brightest, Darkest, Brightest",
            "Darkest to Brightest",
            "Darkest, Brightest, Darkest",
        ),
        movement_directions=("Forward", "Backward", "Forward and Back", "Back and Forward"),
    )
    yield spec.layer_fit(most_random=25, lights_per_segment=2, spare_lights=2)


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
