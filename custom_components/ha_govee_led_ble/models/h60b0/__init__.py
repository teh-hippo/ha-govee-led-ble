"""H60B0 top, side and independent white light.

Not offered: choosing what a music group plays. Only Govee's cloud has the list, so use the Govee app.
"""

from collections.abc import Iterator

from ..identity import Advertised, Decision, as_reported, connect_reads, listed_rules
from ..music_replies import described_music
from ..product import Declaration, Menu, Operations, Reports, Specification, Unit, as_picked
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Clock, Connection, Pacing, Read
from ..vocab import (
    ACK,
    KEPT,
    NO_COLOUR,
    NO_EFFECT,
    RED,
    RGB_WHITE,
    CarryOver,
    PolledRead,
    Register,
    SelectSpec,
    Span,
    colour_from_section_pages,
    send_whole,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
)
from .effects import SECTION_FADES, SOURCE_FADES, scene_route
from .music import MUSIC, NEBULA_MUSIC
from .presets import PRESETS
from .sources import OWN_PROTOCOL, PARTS, PARTS_WITH_EXCHANGE, paint_places, put_back_sources, shown_sections

DIY_SLOTS = (1, 240)

hardware = as_reported
protocols = ("1/1", "1/2", "1/3")
name_chosen = False
identity_reads = connect_reads(versions=())
connection = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    bulk_connect=(Read.POWER_ON_BEHAVIOUR, Read.SEGMENTS, "source_parts", "source_mode"),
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


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.brush(RED)
    wait_on_1x_or_2_01 = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    yield spec.reports(read.mode_by_plain_query)
    yield OWN_PROTOCOL
    white = via.kelvin(2700, 6500, direct_rgb=RGB_WHITE, palette_aliases=False)
    colour = white_swatch_sent_as_kelvin(
        send_whole, white.kelvin, read=colour_from_section_pages, agrees=white_or_its_reported_rgb
    )

    # The reference's top light page fills every piece with any colour and its side page colours only the chosen pieces.
    yield spec.colour_pieces(1)
    yield spec.put_back(put_back_sources, gap=0.015)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=Read.SEGMENTS,
        confirm_white=Read.SEGMENTS,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
        combined_power_is_on=read.not_zero,
    )
    yield spec.parts(top=(9,), side=tuple(range(1, 9))).controls(
        titles={"top": "nebula_light" if unit.protocol == "1/3" else "ripple_light", "side": "sidelight"},
        power=via.part_switch(top=1, side=2),
        rgb=via.fill_sections,
        white=white,
        brightness=via.set_section_levels,
    )
    yield spec.part(
        "bottom",
        3,
        title="lower_light",
        power=via.part_switch,
        brightness=via.set_section_levels,
        white=white,
        level_setting="white_level",
        white_setting="white_kelvin",
    )
    yield spec.sections(
        9,
        rgb=colour,
        white=white,
        brightness=via.set_section_levels,
        lowest_brightness=1,
        unlit=NO_COLOUR,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
        white_reach=as_picked,
        brightness_reach=as_picked,
        every_section=paint_places,
    )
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
        scene_route(wait_on_1x_or_2_01),
        confirm=read.mode,
        speed_names=(("Slow", "Medium", "Fast"), ("Slowest", "Slow", "Fast", "Fastest")),
        start=via.scene_selector,
        edited_start=None,
    )
    yield spec.reports(read.music(described_music))
    yield spec.music(
        NEBULA_MUSIC if unit.protocol == "1/3" else MUSIC,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        start_mode="stippling",
        start=None,
        upload_reply="status",
        before_write_interval=0.0,
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=NO_EFFECT, colour=NO_EFFECT, colour_under_automatic=False
        ),
    )
    yield spec.sync(
        via.music_group,
        max_members=5,
        member_brightness_bounds=(1, 100),
        saturation_bounds=None,
        softness_bounds=None,
        is_on=read.exactly_one,
        announced_is_on=read.exactly_one,
        same_brightness_is_on=read.exactly_one,
        confirm=ACK,
    )
    if unit.protocol == "1/3":
        yield spec.design(
            Menu("section_fade", editor=SECTION_FADES),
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
    else:
        yield spec.design(
            Menu("source_fade", editor=SOURCE_FADES),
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
    yield PARTS_WITH_EXCHANGE if unit.protocol == "1/1" else PARTS
    yield PRESETS
    yield spec.reports(
        read.sections(
            4,
            shown=shown_sections,
            colour_only=False,
            colour=None,
        )
    )
    yield spec.reports(
        read.on_connect(),
        read.polled(
            every_poll=(Read.POWER,),
            state=(Read.BRIGHTNESS, Read.COLOUR_MODE),
            segments=(Read.SEGMENTS,),
            then=(PolledRead(Read.PARTS, Clock.STATE),),
        ),
    )


def identify(evidence: Advertised) -> Decision:
    return listed_rules(evidence, protocols)
