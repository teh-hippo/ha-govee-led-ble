"""H6117 strip."""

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
from ..product import ColourRead, Declaration, Observation, Operations, Reports, Specification, Unit
from ..status import Clock, ColourMode, Connection, ConnectRead, Pacing, PolledRead, Read
from ..vocab import (
    RED,
    RGB_WHITE,
    KelvinRange,
    Span,
    StaticColour,
    calm_by_default,
    colour_from_section_pages,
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
from .templates import templates

DIY_SLOTS = (1, 240)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"))

protocols = ("1/1", "1/2", "2/1", "2/2", "3/1")
name_chosen = True
_FLAGGED_WHITES = KelvinRange(1000, 10000, palette_aliases=True)  # what a flagged companion can stand for

identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    section_pages_report_static_appearance_in_any_mode=False, pacing=Pacing(identity_interval=0.12), bulk_partial=False
)


# Without a protocol ID the device page asks only for power, every two seconds, and for the mode once power changes.
# It never reads brightness or the section pages, and reads no mode after a scene or effect, so these writes stand on
# their acknowledgement.
_POWER_HEARTBEAT = (
    Reports.on_connect(ConnectRead(Read.POWER, optional=False, unless_known=False)),
    Reports.polled(PolledRead(Read.POWER, Clock.EVERY_POLL)),
    Reports.after_power_change(Read.COLOUR_MODE),
)
# Tags that only the shared reader reports.
_SHARED_READER_MODES = frozenset({ColourMode.music_0c, ColourMode.styled_music, ColourMode.big_endian_static})


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    scene_wait = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    shared_reader = hw.at_least("1.00.02")
    segmented = shared_reader or fw.at_least("1.03.18")
    protocol_2_or_3 = pair in ("2/1", "2/2", "3/1")
    levels = shared_reader and (protocol_2_or_3 or fw.at_least("1.06.00"))
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    reads = colour_from_section_pages_not_mode_0b if shared_reader else colour_from_section_pages
    if shared_reader and fw.at_least("1.06.00"):
        colour = white_swatch_sent_as_kelvin(
            send_section_rgb_and_kelvin, white.kelvin, read=reads, agrees=white_or_its_reported_rgb
        )
    elif shared_reader or segmented:
        colour = StaticColour(send_section_rgb, reads, white_or_its_reported_rgb)
    else:
        colour = white_swatch_sent_as_kelvin(
            send_whole_temperature_flag, white.kelvin, read=flagged(_FLAGGED_WHITES), agrees=white_or_its_reported_rgb
        )
    lights = 50
    heartbeat_only = shared_reader and unit.name_chosen
    trusted, trusted_level = (read.ack, read.ack) if heartbeat_only else (read.mode, read.brightness)
    trusted_section: ColourRead | Observation = read.ack if heartbeat_only else Read.SEGMENTS
    brightness = via.scaled(6, 254, confirm=trusted_level) if unit.hardware_1x else via.percent(confirm=trusted_level)

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(15 if segmented else 1)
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
    yield spec.light(
        power=via.power,
        brightness=brightness,
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    if segmented:
        # The page for hardware before 1.00.02 dims sections on 2/x and 3/1 but reads back only their colours.
        dimmed = levels or protocol_2_or_3
        yield spec.sections(
            15,
            rgb=colour,
            brightness=via.set_section_levels if dimmed else None,
            confirm=trusted_section,
            confirm_brightness=(trusted_section if shared_reader else read.ack) if dimmed else None,
        )
        yield spec.settings(via.gradual(recover=shared_reader and not heartbeat_only))
    if shared_reader and pair == "3/1":
        yield spec.settings(via.power_return("previous", "on", "off", readable=False))
    if shared_reader:
        upload = (
            via.select_or_upload if fw.at_least("1.06.00") else via.layered_scenes(any_scene_format=fw.below("1.04.00"))
        )
        yield spec.scenes(
            unit.menu.scenes,
            upload.with_before_write_interval(scene_wait),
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
    # From hardware 1.00.02 the lamp's music and custom effects follow its protocol ID; without one only the device
    # page's palette list remains.
    if not shared_reader:
        yield from _own_editors(unit, spec, via, protocol_2_or_3=protocol_2_or_3)
    elif unit.name_chosen:
        yield _palettes_without_protocol(unit, spec, via, read)
    else:
        yield from _editors(unit, spec, via, protocol_2_or_3=protocol_2_or_3, levels=levels, lights=lights)
    if heartbeat_only:
        yield spec.reports(*_POWER_HEARTBEAT)
    yield spec.reports(read.mode if shared_reader else read.mode_without(_SHARED_READER_MODES))
    if not shared_reader and segmented:
        yield spec.reports(read.sections(4, colour_only=True, combined=False, colour=None))
    elif shared_reader and not heartbeat_only:
        report = read.sections(
            3 if levels else 4, colour=read.sections_show_white_rgb, colour_only=not levels, combined=False
        )
        yield spec.reports(report)


def _own_editors(unit: Unit, spec: Specification, via: Operations, *, protocol_2_or_3: bool) -> Iterator[Declaration]:
    """The lamp's own music and palettes, which mix colours from 1.02.03."""
    yield spec.music(
        PLAIN_MUSIC,
        via.plain_music(automatic=RED),
        sensitivity=Span(0, 99, 99),
        confirm=Reports.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    palettes = unit.menu.palettes(PALETTE, combined=unit.firmware.at_least("1.02.03"))
    yield spec.design(
        palettes,
        via.strip_palette_upload(slots=DIY_SLOTS)
        if protocol_2_or_3
        else via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12),
        confirm=Reports.mode,
    )


def _palettes_without_protocol(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Declaration:
    """The device page's palette list without a protocol ID, uploaded over A1 as on protocol 1/x."""
    return spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12),
        confirm=read.ack,
    )


def _editors(
    unit: Unit, spec: Specification, via: Operations, *, protocol_2_or_3: bool, levels: bool, lights: int
) -> Iterator[Declaration]:
    """Music and custom effects that the protocol ID selects."""
    fw, hw = unit.firmware, unit.hardware
    uploaded_music = (
        not protocol_2_or_3
        or (protocol_2_or_3 and fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00"))
        or (
            protocol_2_or_3
            and fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
    )
    editor = STANDARD_MUSIC if protocol_2_or_3 else MASKED_MUSIC
    inline = editor if uploaded_music else calm_by_default(editor)
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.music if protocol_2_or_3 else via.masked_music,
        sensitivity=Span(0, 99, 99),
        before_write_interval=0.3 if unit.hardware_1x and not protocol_2_or_3 else 0.0,
        confirm=Reports.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.upload_then_start(slots=DIY_SLOTS)
        if protocol_2_or_3
        else via.counted_upload_then_start(slots=DIY_SLOTS).with_before_write_interval(0.12),
        confirm=Reports.mode,
    )
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    if levels:
        yield spec.design(
            unit.menu.paint(lights, PAINT),
            via.upload_then_start(slots=DIY_SLOTS).with_before_write_interval(wait_on_1x),
            confirm=Reports.mode,
        )
    if protocol_2_or_3 or fw.at_least("1.04.00"):
        layers = via.upload_then_start_as_scene(default=402).with_before_write_interval(wait_on_1x)
        if levels:
            layers = layers.with_authored_brightness_algorithm(1)
        yield spec.design(unit.menu.layers(templates), layers, confirm=Reports.mode)


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6117"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
