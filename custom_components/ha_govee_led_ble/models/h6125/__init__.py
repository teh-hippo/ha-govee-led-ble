"""H6125 LED Strip."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION
from ...protocol.writers.recolour import LAYERED_SCENE, PALETTE_SCENE
from ..catalogue import SceneOperation, SceneType
from ..identity import (
    Advertised,
    Decision,
    NameChosen,
    NameForm,
    Rejected,
    RejectReason,
    as_reported,
    connect_reads,
    listed_rules,
    name_form,
    unnamed,
)
from ..layered_presets import LayerCounts
from ..music_replies import described_music
from ..product import ColourRead, Declaration, Observation, Operations, Reports, Specification, Unit, as_picked
from ..scenes import (
    ALL_LAYERED_OPERATIONS,
    ANY_FORMAT,
    EVERY_SCENE_OPERATION,
    FORMAT_ZERO_LAYERED_OPERATIONS,
    SceneColours,
)
from ..status import (
    EVERY_SECTION,
    REREAD_EVERYTHING,
    Addresses,
    ColourMode,
    Connection,
    Pacing,
    Read,
)
from ..vocab import (
    EVERY_EFFECT,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    Register,
    Span,
    StaticColour,
    SwitchSpec,
    calm_by_default,
    colour_from_section_pages,
    colour_from_section_pages_not_mode_0b,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .music import MASKED_MUSIC, RHYTHM_WITHOUT_STYLE_MUSIC, STANDARD_MUSIC, uploaded_effects
from .paint import PAINT
from .palette import PALETTE
from .status import BRIGHTNESS_REPORTS_FLOOR_ZERO
from .templates import templates

DIY_SLOTS = (1, 240)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"), (16, "Energetic"), (22, "Rainbow"))

hardware = as_reported
protocols = ("1/1", "1/2", "10/1", "10/2", "10/3")
name_chosen = True
identity_reads = connect_reads(versions=("firmware", "hardware"))
name_chosen_reads = identity_reads
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=True,
    pacing=Pacing(
        identity_interval=0.0,
        reply=6.0,
        read=6.0,
        poll=2.0,
        state_poll=15.0,
        segment_poll=60.0,
        handshake=6.0,
    ),
    power_refresh=REREAD_EVERYTHING,
    sections_to_read=EVERY_SECTION,
)


# Without a protocol ID, from 1.03.01, the device page asks only for power, every two seconds, and for the mode once
# power changes.  It never reads brightness or the section pages, and reads no mode after a scene or effect, so these
# writes stand on their acknowledgement.
_POWER_HEARTBEAT = (
    Reports.on_connect(Read.POWER),
    Reports.polled(every_poll=(Read.POWER,), state=(), segments=()),
    Reports.after_power_change(Read.COLOUR_MODE),
)
# Tags that only the shared reader reports.
_SHARED_READER_MODES = frozenset(
    {
        ColourMode.static_02,
        ColourMode.single_music,
        ColourMode.whole_static,
        ColourMode.styled_music,
        ColourMode.big_endian_static,
        ColourMode.masked_music,
        ColourMode.music,
        ColourMode.static,
    }
)


GRADUAL_CONTROL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)


SCENE_COLOURS = SceneColours(
    offsets=range(0, 331, 30), start=0, by_type={SceneType.PALETTE: PALETTE_SCENE, SceneType.LAYERED: LAYERED_SCENE}
)


def _state_reads(read: Reports, *, pages: bool) -> tuple[Observation, ...]:
    """What is read on connection and polled, where the lamp is asked for more than power."""
    segments = (Read.SEGMENTS,) if pages else ()
    return (
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, *segments),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=segments),
    )


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    scene_wait = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    protocol_1 = pair in ("1/1", "1/2")
    segmented = fw.at_least("1.03.01")
    ten = not unit.name_chosen and not protocol_1
    standard = ten and segmented
    extended = fw.at_least("1.06.00") and hw.at_least("1.00.03")
    shared_reader = segmented or pair == "10/3"
    piece_page = standard or pair == "10/3"
    levels = piece_page or ((protocol_1 or pair is None) and extended)
    # From 1.03.01 music and custom effects follow the protocol ID; without one only the device page's palettes remain.
    own_editors = not segmented
    heartbeat_only = segmented and unit.name_chosen
    trusted, trusted_level = (read.ack, read.ack) if heartbeat_only else (read.mode, read.brightness)
    reads_pages = shared_reader and not unit.name_chosen
    trusted_section: ColourRead | Observation = Read.SEGMENTS if reads_pages else read.ack
    white = (
        via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
        if shared_reader
        else via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    )
    reads = colour_from_section_pages_not_mode_0b if shared_reader else colour_from_section_pages
    colour = (
        white_swatch_sent_as_kelvin(
            send_section_rgb_and_kelvin, white.kelvin, read=reads, agrees=white_or_its_reported_rgb
        )
        if standard or extended
        else StaticColour(send_section_rgb, reads, white_or_its_reported_rgb, swatches=None)
    )
    lights = 50
    brightness = via.scaled(6, 254, confirm=trusted_level) if unit.hardware_1x else via.percent(confirm=trusted_level)

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(15)
    yield spec.layer_limits(
        effects=LayerCounts(layers=5, colours=6, brightness_patterns=3),
        scenes=LayerCounts(layers=6, colours=11, brightness_patterns=3),
        fewest_colours=1,
        blank=BLANK_LAYER,
        fill_patterns=FILL_PATTERNS,
        move_distance=MOVE_DISTANCE,
        editor_lights=lights,
        brightness_orders=(
            "Brightest-Darkest",
            "Brightest-Darkest-Brightest",
            "Darkest-Brightest",
            "Darkest-Brightest-Darkest",
        ),
        movement_directions=("Forward", "Forward and Backward", "Backward", "Backward and Forward"),
        brightness_types=("Unified", "Gradient"),
        distributions=(
            ("Unified Color", ()),
            ("Based on Number of IC", ("Forward", "Backward")),
            ("Based on Segment", ("Forward", "Backward")),
            ("Based on Segment, Color gradient", ("Forward", "Backward")),
        ),
    )
    yield spec.put_back(
        via.ordinary_look(levels=None, smooth_change=True, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=brightness,
        rgb=colour,
        white=white,
        confirm_white=trusted_section,
        confirm_rgb=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
    )
    yield spec.sections(
        15,
        rgb=colour,
        brightness=via.set_section_levels if levels else None,
        lowest_brightness=1 if levels else None,
        unlit=NO_COLOUR,
        confirm=trusted_section,
        confirm_brightness=trusted_section if levels else None,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=via.one_by_one,
    )
    if pair is None:
        yield spec.settings(
            via.gradual_14(
                GRADUAL_CONTROL,
                is_on=read.exactly_one,
                recover=False,
                required=False,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
            if segmented
            else via.gradual_14(
                GRADUAL_CONTROL,
                is_on=read.exactly_one,
                recover=True,
                required=True,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
        )
    else:
        yield spec.settings(
            via.gradual(
                GRADUAL_CONTROL,
                is_on=read.exactly_one,
                recover=True,
                required=True,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
            if piece_page
            else via.gradual_14(
                GRADUAL_CONTROL,
                is_on=read.exactly_one,
                recover=True,
                required=True,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
        )

    # Only a lamp that edits layers starts an edited scene.
    edited_start = (
        via.scene_selector
        if (pair == "10/3" if own_editors else not unit.name_chosen)
        and (fw.at_least("1.04.00") or ten or pair == "1/2")
        else None
    )
    if fw.at_least("1.04.00") or (segmented and pair != "1/1"):
        # Below 1.04.00 only protocols 1/2 and 10/2 take uploaded scenes; the rest take each scene's code alone.
        route = (
            via.scenes_by_upload(
                operations=ALL_LAYERED_OPERATIONS if extended else FORMAT_ZERO_LAYERED_OPERATIONS,
                scene_formats=ANY_FORMAT if extended else frozenset({0}),
                palette_colours=(4, 4),
                compose=None,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=scene_wait,
            ).with_recolouring(SCENE_COLOURS)
            if fw.at_least("1.04.00") or pair in ("1/2", "10/2")
            else via.scenes_by_code(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=ANY_FORMAT,
                selects_every_scene=True,
                before_write_interval=scene_wait,
            )
        )
        yield spec.scenes(
            unit.menu.scenes,
            route,
            confirm=trusted,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    elif segmented:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22, names=_SHORT_LIST_NAMES),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=trusted,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 15, 16, 21, 22, names=_SHORT_LIST_NAMES),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=trusted,
            speed_names=(
                ("Slow", "Medium", "Fast"),
                ("Slowest", "Slow", "Fast", "Fastest"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5"),
                ("Speed 1", "Speed 2", "Speed 3", "Speed 4", "Speed 5", "Speed 6", "Speed 7"),
            ),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    if own_editors or not unit.name_chosen:
        yield from _editors(unit, spec, via, own=own_editors, ten=ten, levels=levels, lights=lights, confirm=trusted)
    else:
        yield _palettes_without_protocol(unit, spec, via, read)
    yield spec.reports(*(_POWER_HEARTBEAT if heartbeat_only else _state_reads(read, pages=reads_pages)))
    if shared_reader:
        yield BRIGHTNESS_REPORTS_FLOOR_ZERO
    yield spec.reports(read.mode if shared_reader else read.mode_without(_SHARED_READER_MODES))
    if reads_pages:
        yield spec.reports(
            read.sections(
                3 if levels else 4,
                colour=read.sections_show_white_rgb,
                colour_only=not levels,
            ),
            *((read.section_level_zero_shows(100),) if levels else ()),
        )


def _palettes_without_protocol(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Declaration:
    """The device page's palette list without a protocol ID, uploaded over A1 as on protocol 1/x."""
    return spec.design(
        unit.menu.palettes(PALETTE, combined=True),
        via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.12,
        ),
        confirm=read.ack,
    )


def _editors(
    unit: Unit,
    spec: Specification,
    via: Operations,
    *,
    own: bool,
    ten: bool,
    levels: bool,
    lights: int,
    confirm: Observation,
) -> Iterator[Declaration]:
    """Music and custom effects, from the lamp's own editors below 1.03.01 or the protocol ID's from then on."""
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    protocol_1 = pair in ("1/1", "1/2")
    standard = ten and not own
    masked = protocol_1 and not own
    uploaded_music = (
        (protocol_1 and fw.at_least("1.07.00"))
        or (ten and fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00"))
        or (
            ten
            and fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
    )
    editor = STANDARD_MUSIC if standard else MASKED_MUSIC if masked else RHYTHM_WITHOUT_STYLE_MUSIC
    starts_soft = (standard or masked) and not uploaded_music
    inline = calm_by_default(editor) if starts_soft else editor
    yield spec.reports(Reports.music(described_music))
    yield spec.music(
        (*inline, *uploaded_effects(lights)) if uploaded_music else inline,
        via.music if standard else via.masked_music if masked else via.music_0c,
        sensitivity=Span(0, 99, 99),
        before_write_interval=0.3 if unit.hardware_1x and masked and fw.at_least("1.07.00") else 0.0,
        confirm=confirm,
        start_mode="energetic",
        upload_reply="status",
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        )
        if own or uploaded_music
        else CarryOver(
            sensitivity=KEPT,
            style=EVERY_EFFECT,
            colour_mode=EVERY_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
        ),
    )
    if not ten:
        yield spec.design(
            unit.menu.palettes(PALETTE, combined=True),
            via.counted_upload_then_start(
                slots=DIY_SLOTS,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                body_destination=FIXED_DIY_DESTINATION,
                confirm_start=False,
                before_write_interval=0.12,
            ),
            confirm=confirm,
        )
    elif own:
        yield spec.design(
            unit.menu.palettes(PALETTE, combined=True),
            via.upload_then_start(
                slots=DIY_SLOTS,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=0.0,
            ),
            confirm=Reports.mode,
        )
    else:
        yield spec.design(
            unit.menu.palettes(PALETTE, combined=True),
            via.upload_then_start(
                slots=DIY_SLOTS,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=0.0,
            ),
            confirm=Reports.mode,
        )
    if own and pair != "10/3":
        return
    wait_on_1x = 0.12 if unit.hardware_1x else 0.0
    if levels:
        yield spec.design(
            unit.menu.paint(lights, PAINT),
            via.upload_then_start(
                slots=DIY_SLOTS,
                upload_reply="status",
                write_start=via.diy_selector,
                numbered=False,
                confirm_start=False,
                before_write_interval=wait_on_1x,
            ),
            confirm=Reports.mode,
        )
    if fw.at_least("1.04.00") or ten or pair == "1/2":
        layers = via.upload_then_start_as_scene(
            default=402,
            upload_reply="prefix_status",
            write_start=via.scene_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=wait_on_1x,
            authored_before_write_interval=wait_on_1x,
        )
        yield spec.design(unit.menu.layers(templates), layers, confirm=Reports.mode)


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6125"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
