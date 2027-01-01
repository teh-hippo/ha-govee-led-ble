"""H6117 strip."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION, composed_scene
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
    Register,
    SelectSpec,
    Span,
    StaticColour,
    SwitchSpec,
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
from .blank_layer import BLANK_LAYER, FILL_PATTERNS, MOVE_DISTANCE
from .music import MASKED_MUSIC, PALETTE, PLAIN_MUSIC, STANDARD_MUSIC, uploaded_effects
from .paint import PAINT
from .palette import PALETTE as DEVICE_PAGE_PALETTE
from .templates import templates

DIY_SLOTS = (1, 240)

# What its short list calls the scenes that the catalogue names with a variant letter.
_SHORT_LIST_NAMES = ((8, "Twinkle"), (15, "Snow Flake"))

hardware = as_reported
protocols = ("1/1", "1/2", "2/1", "2/2", "3/1")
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
        identity_interval=0.12,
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


# Without a protocol ID the device page asks only for power, every two seconds, and for the mode once power changes.
# It never reads brightness or the section pages, and reads no mode after a scene or effect, so these writes stand on
# their acknowledgement.
_POWER_HEARTBEAT = (
    Reports.on_connect(Read.POWER),
    Reports.polled(every_poll=(Read.POWER,), state=(), segments=()),
    Reports.after_power_change(Read.COLOUR_MODE),
)
# Tags that only the shared reader reports.
_SHARED_READER_MODES = frozenset({ColourMode.music_0c, ColourMode.styled_music, ColourMode.big_endian_static})


GRADUAL_CONTROL = SwitchSpec(Register.GRADUAL, visible_default=True, reported_in=Register.GRADUAL)
POWER_ON_CONTROL = SelectSpec(
    Register.POWER_ON_BEHAVIOUR,
    (
        ("previous", 0),
        ("on", 1),
        ("off", 2),
    ),
    title="power_on_behaviour",
    visible_default=False,
    enabled_default=True,
    reported_in=Register.POWER_ON_BEHAVIOUR,
)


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
        colour = StaticColour(send_section_rgb, reads, white_or_its_reported_rgb, swatches=None)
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
    yield from (
        spec.put_back(
            via.ordinary_look(
                levels=via.levels_together(15) if segmented and (levels or protocol_2_or_3) else None,
                smooth_change=segmented,
                switches=via.no_switches,
            ),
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
            power_is_on=read.exactly_one,
        ),
    )
    if segmented:
        # The page for hardware before 1.00.02 dims sections on 2/x and 3/1 but reads back only their colours.
        dimmed = levels or protocol_2_or_3
        yield spec.sections(
            15,
            rgb=colour,
            brightness=via.set_section_levels if dimmed else None,
            lowest_brightness=1 if dimmed else None,
            unlit=NO_COLOUR,
            confirm=trusted_section,
            confirm_brightness=(trusted_section if shared_reader else read.ack) if dimmed else None,
            white_reach=as_picked,
            brightness_reach=as_picked,
            every_section=via.one_by_one,
        )
        yield spec.settings(
            via.gradual(
                GRADUAL_CONTROL,
                is_on=read.exactly_one,
                recover=shared_reader and not heartbeat_only,
                required=shared_reader and not heartbeat_only,
                readable=True,
                trusts_ack=False,
                ack_each=False,
            )
        )
    if shared_reader and pair == "3/1":
        yield spec.settings(
            via.power_return(
                POWER_ON_CONTROL,
                recover=True,
                required=False,
                readable=False,
                trusts_ack=False,
                ack_each=False,
            )
        )
    # Only a lamp that edits layers starts an edited scene.
    edited_start = (
        via.scene_selector
        if shared_reader and not unit.name_chosen and (protocol_2_or_3 or fw.at_least("1.04.00"))
        else None
    )
    if shared_reader:
        # Below 1.04.00 it takes each scene's code alone.
        route = (
            via.scenes_by_upload(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=frozenset({0, 1}),
                palette_colours=(4, 4),
                compose=composed_scene,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=scene_wait,
            ).with_recolouring(SCENE_COLOURS)
            if fw.at_least("1.06.00")
            else via.scenes_by_upload(
                operations=FORMAT_ZERO_LAYERED_OPERATIONS,
                scene_formats=frozenset({0}),
                palette_colours=(4, 4),
                compose=None,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=scene_wait,
            ).with_recolouring(SCENE_COLOURS)
            if fw.at_least("1.04.00")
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
    else:
        yield spec.scenes(
            unit.menu.scenes.only(0, 1, 4, 5, 7, 8, 9, 15, names=_SHORT_LIST_NAMES),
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
    # From hardware 1.00.02 the lamp's music and custom effects follow its protocol ID; without one only the device
    # page's palette list remains.
    if not shared_reader:
        yield from _own_editors(unit, spec, via, protocol_2_or_3=protocol_2_or_3)
    elif unit.name_chosen:
        yield _palettes_without_protocol(unit, spec, via, read)
    else:
        yield from _editors(unit, spec, via, protocol_2_or_3=protocol_2_or_3, levels=levels, lights=lights)
    yield spec.reports(
        *(_POWER_HEARTBEAT if heartbeat_only else _state_reads(read, pages=segmented if not shared_reader else True))
    )
    yield spec.reports(read.mode if shared_reader else read.mode_without(_SHARED_READER_MODES))
    if not shared_reader and segmented:
        yield spec.reports(
            read.sections(
                4,
                colour_only=True,
                colour=None,
            )
        )
    elif shared_reader and not heartbeat_only:
        report = read.sections(
            3 if levels else 4,
            colour=read.sections_show_white_rgb,
            colour_only=not levels,
        )
        yield spec.reports(report, read.section_level_zero_shows(100))


def _own_editors(unit: Unit, spec: Specification, via: Operations, *, protocol_2_or_3: bool) -> Iterator[Declaration]:
    """The lamp's own music and palettes, which mix colours from 1.02.03."""
    yield spec.reports(Reports.music(described_music))
    yield spec.music(
        PLAIN_MUSIC,
        via.plain_music(automatic=RED),
        sensitivity=Span(0, 99, 99),
        confirm=Reports.mode,
        start_mode="energetic",
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=EVERY_EFFECT, colour_under_automatic=False
        ),
    )
    palettes = unit.menu.palettes(PALETTE, combined=unit.firmware.at_least("1.02.03"))
    yield spec.design(
        palettes,
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        )
        if protocol_2_or_3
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
    unit: Unit, spec: Specification, via: Operations, *, protocol_2_or_3: bool, levels: bool, lights: int
) -> Iterator[Declaration]:
    """Music and custom effects that the protocol ID selects."""
    fw, hw = unit.firmware, unit.hardware
    if not protocol_2_or_3:
        # The uploaded effects arrive with 1.07.00.  Before it the four masked effects are each a single write.
        uploaded_music = fw.at_least("1.07.00")
        modes = (*MASKED_MUSIC, *uploaded_effects(lights)) if uploaded_music else calm_by_default(MASKED_MUSIC)
        music_wait = 0.3 if uploaded_music and unit.hardware_1x else 0.0
    else:
        # Without the uploaded effects these protocols have no music from the lamp's own microphone.
        uploaded_music = (fw.at_least("2.04.00") and hw.in_half_open_range("2.01.00", "2.02.00")) or (
            fw.at_least("3.01.00")
            and (hw.in_half_open_range("3.00.00", "3.04.00") or hw.in_half_open_range("3.05.00", "4.00.00"))
        )
        modes = (*STANDARD_MUSIC, *uploaded_effects(lights)) if uploaded_music else ()
        music_wait = 0.0
    if modes:
        yield spec.reports(Reports.music(described_music))
        yield spec.music(
            modes,
            via.music if protocol_2_or_3 else via.masked_music,
            sensitivity=Span(0, 99, 99),
            before_write_interval=music_wait,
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
        if protocol_2_or_3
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
    if protocol_2_or_3 or fw.at_least("1.04.00"):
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
