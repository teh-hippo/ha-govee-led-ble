"""H6102 RGBIC TV strip."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION
from ...protocol.writers.recolour import LAYERED_SCENE, PALETTE_SCENE
from ..authoring import SAME_FAMILIES
from ..catalogue import SceneOperation, SceneType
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
from ..layered_presets import LayerCounts
from ..product import ColourRead, Declaration, Observation, Operations, Reports, Specification, Unit, White, as_picked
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
    KelvinRange,
    PaletteSpec,
    Register,
    Repeated,
    Span,
    StaticColour,
    SwitchSpec,
    calm_by_default,
    colour_from_section_pages_not_mode_0b,
    flagged,
    replace,
    send_section_rgb,
    send_section_rgb_and_kelvin,
    send_whole_temperature_flag,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .identity import hardware as hardware
from .music import (
    MASKED_MUSIC,
    MUSIC_PALETTE,
    PALETTE,
    PLAIN_MUSIC,
    STANDARD_MUSIC,
    music_reply,
    retained_selector,
    uploaded_effects,
)
from .paint import PAINT
from .palette import PALETTE as DEVICE_PAGE_PALETTE
from .scenes import SCENES_BELOW_1_03_01
from .status import BRIGHTNESS_REPORTS_FLOOR_ZERO
from .templates import templates

DIY_SLOTS = (1, 240)

FOUR_COLOUR_PALETTE = PaletteSpec(
    families=tuple(replace(family, palette_max=4) for family in PALETTE.families),
    default_colours=MUSIC_PALETTE[:4],
    combined_speed_min=0,
    combined_speed_max=100,
    combined_max=4,
    start_effect=0,
    combined_families=SAME_FAMILIES,
)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"), (16, "Energetic"), (22, "Rainbow"))

protocols = ("1/1", "1/2", "10/1", "10/2")
name_chosen = True
_FLAGGED_WHITES = KelvinRange(1000, 10000, palette_aliases=True)  # what a flagged companion can stand for

identity_reads = connect_reads(versions=("firmware", "hardware"))
name_chosen_reads = identity_reads
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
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
# Tags that only firmware from 1.03.01 reports.
_MODES_FROM_1_03_01 = frozenset(
    {ColourMode.single_music, ColourMode.music_0c, ColourMode.styled_music, ColourMode.big_endian_static}
)


CURRENT_LIMIT_CONTROL = SwitchSpec(Register.CURRENT_LIMIT, visible_default=True, reported_in=Register.CURRENT_LIMIT)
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


def _waits(spec: Specification, *, segmented: bool) -> tuple[Declaration, ...]:
    if segmented:
        return (spec.upload_answered_after_last_packet(seconds=6.0, packets=100),)
    return spec.upload_answered_from_first_packet(seconds=3.0, packets=4), spec.reads_answered(seconds=3.0)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    fw, hw, pair = unit.firmware, unit.hardware, None if unit.name_chosen else unit.protocol
    scene_wait = 0.12 if unit.hardware_1x or hw.in_half_open_range("2.01.00", "2.02.00") else 0.0
    protocol_1 = pair in ("1/1", "1/2")
    segmented = fw.at_least("1.03.01")
    ten = not unit.name_chosen and not protocol_1
    standard = ten and segmented
    extended = fw.at_least("1.06.00") and hw.at_least("1.00.03")
    levels = standard or extended
    # From 1.03.01 music and custom effects follow the protocol ID; without one only the device page's palettes remain.
    own_editors = not segmented
    heartbeat_only = segmented and unit.name_chosen
    trusted, trusted_level = (read.ack, read.ack) if heartbeat_only else (read.mode, read.brightness)
    trusted_section: ColourRead | Observation = read.ack if heartbeat_only else Read.SEGMENTS
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = _colour(white, levels=levels, segmented=segmented)
    lights = 60
    brightness = (
        via.percent(confirm=trusted_level)
        if segmented and not unit.hardware_1x
        else via.scaled(20, 254, confirm=trusted_level)
    )

    yield spec.layout(lights=lights)
    yield from (
        *_waits(spec, segmented=segmented),
        spec.brush(RED),
        spec.colour_pieces(15 if segmented else 1),
    )
    yield from _layer_rules(spec, lights=lights)
    yield from (
        spec.put_back(
            via.ordinary_look(
                levels=via.levels_together(15) if levels else None, smooth_change=True, switches=via.no_switches
            )
            if segmented
            else via.colour_alone,
            gap=0.015,
        ),
        spec.light(
            power=via.power,
            brightness=brightness,
            rgb=colour,
            white=white,
            confirm_rgb=read.ack,
            confirm_white=read.ack,
            confirm_power=read.power,
            power_is_on=read.exactly_one if segmented else read.not_zero,
        ),
    )
    if segmented:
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
            )
        else:
            yield spec.settings(
                via.gradual_14(
                    GRADUAL_CONTROL,
                    is_on=read.exactly_one,
                    recover=True,
                    required=True,
                    readable=True,
                    trusts_ack=False,
                    ack_each=False,
                )
                if protocol_1
                else via.gradual(
                    GRADUAL_CONTROL,
                    is_on=read.exactly_one,
                    recover=True,
                    required=True,
                    readable=True,
                    trusts_ack=False,
                    ack_each=False,
                )
            )
    if fw.at_least("1.01.20") and hw.at_least("1.00.02"):
        yield spec.settings(
            via.current_limit(
                CURRENT_LIMIT_CONTROL,
                is_on=read.exactly_one,
                recover=not heartbeat_only,
                required=False,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
        )
    # Only a lamp that edits layers starts an edited scene.
    edited_start = (
        via.scene_selector
        if segmented and not unit.name_chosen and (fw.at_least("1.04.00") or ten or pair == "1/2")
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
            speed_names=(),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(
                *(
                    (0, 1, 4, 5, 7, 8, 9, 10, 15, 16, 21, 22)
                    if segmented
                    else (0, 1, 4, 5, 7, 8, 9, 15)
                    if fw.at_least("1.01.20")
                    else (0, 1, 4, 5, 7, 8, 9)
                ),
                names=_SHORT_LIST_NAMES,
            ),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=trusted,
            speed_names=(),
            start=via.scene_selector,
            edited_start=edited_start,
        )
    yield spec.reports(read.music(music_reply))
    if own_editors:
        yield from _own_editors(unit, spec, via, confirm=trusted)
    elif unit.name_chosen:
        yield _palettes_without_protocol(unit, spec, via, read)
    else:
        yield from _editors(unit, spec, via, ten=ten, levels=levels, lights=lights)
    yield spec.reports(
        *(_POWER_HEARTBEAT if heartbeat_only else _state_reads(read, pages=segmented and not unit.name_chosen))
    )
    if segmented:
        yield BRIGHTNESS_REPORTS_FLOOR_ZERO
        yield spec.reports(read.mode)
        if not unit.name_chosen:
            yield spec.reports(
                read.sections(
                    3 if levels else 4,
                    colour=read.sections_show_white_rgb,
                    colour_only=not levels,
                ),
                read.section_level_zero_shows(100),
            )
    else:
        yield SCENES_BELOW_1_03_01
        yield spec.reports(read.mode_without(_MODES_FROM_1_03_01), read.nothing_unasked)


def _colour(white: White, *, levels: bool, segmented: bool) -> StaticColour:
    """A picked white goes out as that white where the lamp takes section brightness."""
    if levels:
        return white_swatch_sent_as_kelvin(
            send_section_rgb_and_kelvin,
            white.kelvin,
            read=colour_from_section_pages_not_mode_0b,
            agrees=white_or_its_reported_rgb,
        )
    if segmented:
        return StaticColour(
            send_section_rgb, colour_from_section_pages_not_mode_0b, white_or_its_reported_rgb, swatches=None
        )
    return StaticColour(send_whole_temperature_flag, flagged(_FLAGGED_WHITES), white_or_its_reported_rgb, swatches=None)


def _own_editors(unit: Unit, spec: Specification, via: Operations, *, confirm: Observation) -> Iterator[Declaration]:
    """The lamp's own music and palettes, with four colours a palette below 1.01.20 and 300 ms between packets."""
    yield spec.music(
        PLAIN_MUSIC,
        retained_selector,
        sensitivity=Span(0, 99, 99),
        confirm=confirm,
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=Repeated(0),
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
        ),
    )
    palettes = (
        unit.menu.palettes(PALETTE, combined=True)
        if unit.firmware.at_least("1.01.20")
        else unit.menu.palettes(FOUR_COLOUR_PALETTE, combined=False)
    )
    yield spec.design(
        palettes,
        via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=True,
            confirm_start=False,
            before_write_interval=0.3,
        ),
        confirm=confirm,
    )


def _palettes_without_protocol(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Declaration:
    """The device page's palette list without a protocol ID, uploaded over A1 as on protocol 1/x."""
    return spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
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
        start_mode="energetic",
        upload_reply="status",
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        )
        if uploaded_music
        else CarryOver(
            sensitivity=KEPT,
            style=EVERY_EFFECT,
            colour_mode=EVERY_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
        ),
    )
    yield spec.design(
        unit.menu.palettes(DEVICE_PAGE_PALETTE, combined=True),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        )
        if ten
        else via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.12,
        ),
        confirm=Reports.mode,
    )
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


def _layer_rules(spec: Specification, *, lights: int) -> Iterator[Declaration]:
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


def identify(evidence: Advertised) -> Decision:
    """A branded name without an ID, or a GVH_ or GV name, runs the controller the SKU selects."""
    match name_form(evidence.name, "H6102"):
        case NameForm.BRANDED if evidence.pair is None and evidence.settled:
            return NameChosen()
        case NameForm.BRANDED | NameForm.GBK:
            return listed_rules(evidence, protocols)
        case NameForm.GVH_UNDERSCORE | NameForm.GV:
            return NameChosen()
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
    return unnamed(evidence)
