"""H6182 TV Backlight."""

from collections.abc import Iterator

from ...protocol.writers.effect_bodies import FIXED_DIY_DESTINATION, composed_scene
from ..catalogue import SceneOperation
from ..identity import (
    Advertised,
    Decision,
    NameChosen,
    NameForm,
    ProtocolRules,
    Rejected,
    RejectReason,
    as_reported,
    connect_reads,
    listed_rules,
    name_form,
    unnamed,
)
from ..product import Declaration, Operations, Reports, Specification, Unit
from ..scenes import ANY_FORMAT, EVERY_SCENE_OPERATION
from ..status import EVERY_SECTION, REREAD_EVERYTHING, Addresses, Connection, ConnectRead, Pacing, Read
from ..vocab import (
    EVERY_EFFECT,
    KEPT,
    NO_EFFECT,
    RGB_WHITE,
    CarryOver,
    Span,
    flagged_or_lowest,
    replace,
    send_whole_temperature_flag,
    signed,
    single_music,
    style_by_code,
    style_by_flag,
    white_or_its_reported_rgb,
    white_swatch_sent_as_kelvin,
    white_swatch_sent_with_kelvin,
)
from .menus import BLOOM, DYNAMIC_AND_SOFT, SHINY, WHOLE_BASIC_PALETTE
from .status import BRIGHTNESS_REPORTS

DIY_SLOTS = (1, 240)

_STYLE_PAIR = frozenset({"dynamic", "soft"})  # one effect in two styles

hardware = as_reported
_MINIMUM_GBK_TYPE = 2
protocols = ("2/1",)
name_chosen = True
identity_reads = connect_reads(versions=("firmware", "hardware"))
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
name_chosen_reads = (
    ConnectRead(Read.FIRMWARE, optional=True, unless_known=False),
    ConnectRead(Read.HARDWARE, optional=False, unless_known=False),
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
    fw, pair = unit.firmware, None if unit.name_chosen else unit.protocol
    type_two = pair == "2/1"
    upload = (
        via.upload_then_start(
            slots=DIY_SLOTS,
            upload_reply="status",
            write_start=via.diy_selector,
            numbered=False,
            confirm_start=False,
            before_write_interval=0.0,
        )
        if type_two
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
        brightness=via.scaled(20, 254, confirm=read.brightness)
        if unit.hardware_1x and not type_two
        else via.percent(confirm=read.brightness),
        rgb=white_swatch_sent_with_kelvin(
            white.kelvin, white_rgb_in_both_fields=True, read=signed, agrees=white_or_its_reported_rgb
        )
        if type_two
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
    scene_wait = 0.12 if unit.hardware.in_half_open_range("2.01.00", "2.02.00") else 0.0
    if unit.hardware_1x:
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
    elif type_two and fw.at_least("1.03.00"):
        yield spec.scenes(
            unit.menu.scenes,
            via.scenes_by_upload(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=frozenset({0, 1}),
                palette_colours=(1, 7),
                compose=composed_scene,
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
            unit.menu.scenes,
            via.scenes_by_code(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=ANY_FORMAT,
                selects_every_scene=True,
                before_write_interval=scene_wait,
            ),
            confirm=read.mode,
            speed_names=(),
            start=via.scene_selector,
            edited_start=None,
        )
    if type_two and _picker_palettes(unit):
        music, start, reply = (*DYNAMIC_AND_SOFT, BLOOM, SHINY), via.music, style_by_code
    elif type_two:
        music, start, reply = DYNAMIC_AND_SOFT, via.music, style_by_flag
    else:
        music, start, reply = DYNAMIC_AND_SOFT[:1], via.single_music, single_music
    yield spec.music(
        music,
        start,
        sensitivity=Span(0, 99, 99),
        confirm=read.ack if reply is style_by_flag else read.mode,
        start_mode="soft" if music == DYNAMIC_AND_SOFT else "dynamic",
        upload_reply="status",
        before_write_interval=0.0,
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

    yield BRIGHTNESS_REPORTS
    yield spec.reports(
        read.mode,
        read.music(reply),
    )
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE),
        read.polled(every_poll=(Read.POWER,), state=(Read.BRIGHTNESS, Read.COLOUR_MODE), segments=()),
    )


def identify(evidence: Advertised) -> Decision:
    """GBK_ names use the same controller from type 2 and code 1 upwards."""
    match name_form(evidence.name, "H6182"):
        case NameForm.GBK:
            pair = evidence.pair
            if pair is not None and pair.protocol_type >= _MINIMUM_GBK_TYPE and pair.protocol_code >= 1:
                return ProtocolRules(pair, "2/1")
            return listed_rules(evidence, protocols)
        case NameForm.GVH_COMPACT:
            return Rejected(RejectReason.UNSUPPORTED_NAME)
        case None:
            return unnamed(evidence)
    return NameChosen()
