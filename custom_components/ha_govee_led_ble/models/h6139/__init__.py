"""H6139 RGB LED Strip."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION
from ..catalogue import SceneOperation
from ..identity import (
    Advertised,
    Decision,
    NameChosen,
    NameForm,
    Rejected,
    RejectReason,
    as_reported,
    awaiting,
    connect_reads,
    listed_rules,
    name_form,
    unnamed,
)
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..scenes import RGB_SCENE_OPERATIONS
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, Pacing, Read
from ..vocab import (
    EVERY_EFFECT,
    KEPT,
    NO_EFFECT,
    RGB_WHITE,
    CarryOver,
    ProtocolId,
    Span,
    flagged_or_lowest,
    replace,
    send_whole_temperature_flag,
    signed,
    single_music,
    style_and_sensitivity,
    style_by_code,
    style_by_flag,
    styled_music,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
    white_swatch_sent_with_kelvin,
)
from .menus import BLOOM, DYNAMIC_AND_SOFT, SHINY, WHOLE_BASIC_PALETTE

DIY_SLOTS = (1, 240)

_STYLE_PAIR = frozenset({"dynamic", "soft"})  # one effect in two styles

hardware = as_reported
protocols = ("10/1", "10/2")
name_chosen = True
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


def _picker_palettes(unit: Unit) -> bool:
    hw = unit.hardware
    return unit.firmware.at_least("2.04.00") and (
        hw.in_half_open_range("2.01.00", "2.02.00")
        or hw.in_half_open_range("3.00.00", "3.04.00")
        or hw.in_half_open_range("3.05.00", "4.00.00")
    )


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    fw, listed = unit.firmware, not unit.name_chosen
    upload = (
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        )
        if listed
        else via.counted_upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            body_destination=FIXED_DIY_DESTINATION,
            confirm_start=False,
            before_write_interval=0.12,
        )
    )
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)

    yield spec.colour_pieces(1)
    yield spec.put_back(
        via.ordinary_look(levels=None, smooth_change=False, switches=via.no_switches),
        gap=0.015,
    )
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness) if listed else via.scaled(6, 254, confirm=read.brightness),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, white_rgb_in_both_fields=True, read=signed, agrees=white_or_its_reported_rgb
        )
        if listed
        else white_swatch_sent_as_kelvin(
            send_whole_temperature_flag,
            white.kelvin,
            read=flagged_or_lowest(replace(white.kelvin, palette_aliases=True)),
            agrees=white_or_its_reported_rgb,
        ),
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=read.exactly_one,
    )
    scene_wait = 0.12 if unit.hardware_1x or unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    if listed or fw.at_least("1.03.00"):
        yield spec.scenes(
            unit.menu.scenes,
            via.scenes_by_upload(
                operations=RGB_SCENE_OPERATIONS,
                scene_formats=frozenset(),
                palette_colours=(1, 7),
                compose=None,
                confirm_start=False,
                upload_reply="status",
                before_write_interval=scene_wait,
            ),
            confirm=read.mode,
            speed_names=(),
            start=via.scene_selector,
            edited_start=None,
        )
    else:
        yield spec.scenes(
            unit.menu.scenes.only(4, 5, 7, 8, 9, 10, 16),
            via.scenes_by_code(
                operations=frozenset({SceneOperation.PLAIN}),
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=read.mode,
            speed_names=(),
            start=via.scene_selector,
            edited_start=None,
        )
    uploaded_music = _picker_palettes(unit) if listed else fw.at_least("1.07.00")
    if listed and uploaded_music:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.music, style_by_code
    elif listed:
        music, start, reply = DYNAMIC_AND_SOFT, via.music, style_by_flag
    elif uploaded_music:
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.styled_music, style_and_sensitivity
    elif fw.at_least("1.03.00"):
        music, start, reply = DYNAMIC_AND_SOFT, via.styled_music, styled_music
    else:
        music, start, reply = DYNAMIC_AND_SOFT[:1], via.single_music, single_music
    yield spec.music(
        music,
        start,
        sensitivity=Span(0, 99, 99),
        confirm=read.ack if reply is style_by_flag else read.mode,
        before_write_interval=0.3 if uploaded_music and unit.hardware_1x else 0.0,
        start_mode="soft" if music == DYNAMIC_AND_SOFT else "dynamic",
        upload_reply="status",
        carry=CarryOver(
            sensitivity=KEPT, style=NO_EFFECT, colour_mode=_STYLE_PAIR, colour=_STYLE_PAIR, colour_under_automatic=False
        )
        if len(music) > 1
        else CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=EVERY_EFFECT,
            colour=EVERY_EFFECT,
            colour_under_automatic=False,
        ),
    )
    yield spec.design(unit.menu.palettes(WHOLE_BASIC_PALETTE, combined=True), upload, confirm=read.mode)

    yield spec.reports(
        read.mode,
        read.music(reply),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def selects_protocol_rules(pair: ProtocolId) -> bool:
    """A GBK_ ID from type 10 code 1 up needs a listed type 10 ID; a lower one runs the controller the SKU selects."""
    return pair.protocol_type >= 10 and pair.protocol_code >= 1  # noqa: PLR2004


def identify(evidence: Advertised) -> Decision:
    pair = evidence.pair
    match name_form(evidence.name, "H6139"):
        case NameForm.GBK if pair is None:
            return awaiting(evidence)
        case NameForm.GBK if pair is not None and selects_protocol_rules(pair):
            return listed_rules(evidence, protocols)
        case NameForm.GBK:
            return NameChosen(pair)
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
        case None:
            return unnamed(evidence)
    return NameChosen()
