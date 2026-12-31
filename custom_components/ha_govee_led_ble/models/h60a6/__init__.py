"""H60A6 Ceiling Light.

Uploads use 20-byte messages. The reference can send bigger ones, which only saves time.
"""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import composed_scene
from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..product import Declaration, Operations, Reports, Specification, Unit, as_picked
from ..scenes import EVERY_SCENE_OPERATION, SceneColours
from ..status import EVERY_SECTION, Addresses, Connection, Pacing, PartStatus, Read, ReadName
from ..vocab import (
    NO_COLOUR,
    READ_BY_NAME,
    RED,
    RGB_WHITE,
    Register,
    SelectSpec,
    colour_from_mode_reply,
    white_or_its_reported_rgb,
    white_swatch_sent_with_kelvin,
)
from .calibration import RING_CALIBRATION
from .colour import (
    PANEL,
    RING,
    PanelAndRing,
    PutBackPanelAndRing,
    brightness_reach,
    put_back_groups,
    put_back_one_colour,
    section_colour,
    white_reach,
)
from .effects import DRAWING, LARGE_PACKET_GAP, NATIVE, PAINT
from .spatial import SPATIAL

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2", "1/3", "1/4")
name_chosen = False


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
    offsets=range(0, 331, 30),
    start=0,
    by_type={},
)


def _mode_when_on(on: bool) -> tuple[ReadName, ...]:
    return (Read.COLOUR_MODE,) if on else ()


identity_reads = connect_reads(versions=("firmware", "hardware"))
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    power_refresh=_mode_when_on,
    pacing=Pacing(
        identity_interval=0.0,
        reply=6.0,
        read=6.0,
        poll=2.0,
        state_poll=15.0,
        segment_poll=60.0,
        handshake=6.0,
    ),
    sections_to_read=EVERY_SECTION,
)


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    pair = unit.protocol
    levels = pair in ("1/2", "1/3", "1/4")
    whites = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    section_white = whites if pair in ("1/3", "1/4") else None
    part_level = via.set_section_levels if levels else None
    part_rgb = via.fill_sections if levels else None
    one_colour = white_swatch_sent_with_kelvin(
        whites.kelvin, read=colour_from_mode_reply, agrees=white_or_its_reported_rgb, white_rgb_in_both_fields=False
    )
    sections = section_colour(whites.kelvin, shows_whites=section_white is not None)
    lights = 133
    plain_scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0

    yield spec.layout(lights=lights)
    yield spec.colour_pieces(13 if levels else 1)
    panel_and_ring = PanelAndRing(whites.kelvin)
    yield spec.put_back(
        put_back_one_colour
        if pair == "1/1"
        else PutBackPanelAndRing(panel_and_ring)
        if section_white
        else put_back_groups,
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=one_colour if pair == "1/1" else sections,
        white=whites,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
        combined_power_is_on=read.not_zero,
    )
    yield spec.part(
        "panel",
        0,
        title="main_light",
        sections=(PANEL,) if levels else (),
        power=via.part_switch,
        brightness=part_level,
        rgb=part_rgb,
        white=section_white,
    )
    yield spec.part(
        "ring",
        1,
        title="back_light",
        sections=RING if levels else (),
        power=via.part_switch,
        brightness=part_level,
        rgb=part_rgb,
        white=section_white,
    )
    if levels:
        yield spec.sections(
            13,
            rgb=sections,
            white=section_white,
            brightness=via.set_section_levels,
            lowest_brightness=1,
            unlit=NO_COLOUR,
            white_reach=white_reach if section_white else as_picked,
            brightness_reach=brightness_reach if section_white else as_picked,
            confirm=Read.SEGMENTS,
            confirm_brightness=Read.SEGMENTS,
            every_section=panel_and_ring if section_white else via.grouped_colours(4, first_group=1),
        )
        yield from map(spec.actions, RING_CALIBRATION)
    yield spec.settings(
        via.power_return(
            POWER_ON_CONTROL,
            recover=True,
            required=False,
            readable=True,
            trusts_ack=False,
            ack_each=False,
        )
    )

    yield spec.scenes(
        unit.menu.scenes,
        via.scenes_by_upload(
            operations=EVERY_SCENE_OPERATION,
            scene_formats=frozenset({0, 1}),
            palette_colours=None,
            compose=composed_scene,
            confirm_start=False,
            upload_reply="status",
            before_write_interval=plain_scene_wait,
        ).with_recolouring(SCENE_COLOURS),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"),),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.design(
        unit.menu.native_diy(NATIVE),
        via.upload_then_start(
            fixed=254,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ).sent_as("a3"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.native_paint,
        via.upload_then_start(
            fixed=254,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=LARGE_PACKET_GAP,
        ).sent_as("a4"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.paint(lights, PAINT),
        via.upload_then_start(
            fixed=800,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=LARGE_PACKET_GAP,
        ).sent_as("a4"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.drawing(editor=DRAWING),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=LARGE_PACKET_GAP,
        ).sent_as("a4"),
        confirm=read.mode,
    )
    yield spec.design(
        unit.menu.spatial(editor=SPATIAL),
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        ),
        confirm=read.mode,
    )

    yield PartStatus(
        individual=False,
        wakes_alone=pair == "1/4",  # seen on a lamp; the other protocols are untried
        remembers_appearance=False,
        query=READ_BY_NAME,
        confirm=Read.PARTS,
    )
    yield spec.reports(read.mode)
    pages = (Read.SEGMENTS,) if levels else ()
    yield spec.reports(read.bulk(Read.POWER_ON_BEHAVIOUR, Read.PARTS, *pages, partial=True))
    if levels:
        yield spec.reports(
            read.sections(
                4,
                colour_only=False,
                colour=None,
            ),
            read.section_level_zero_shows(100),
        )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.COLOUR_MODE,), segments=()),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
