"""Synthetic products for runtime behaviour independent of a specific lamp."""

from dataclasses import replace
from functools import partial
from typing import Any

from custom_components.ha_govee_led_ble.models.music import KEPT, NO_EFFECT, CarryOver, Span
from custom_components.ha_govee_led_ble.models.music_replies import style_by_flag
from custom_components.ha_govee_led_ble.models.product import Product, as_picked
from custom_components.ha_govee_led_ble.models.static_colour import (
    Reading,
    StaticColour,
    rgb,
    white_by_bar,
    white_or_its_reported_rgb,
)
from custom_components.ha_govee_led_ble.models.status import Pacing, Read, exactly_one
from custom_components.ha_govee_led_ble.models.vocab import RED
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE, Rgb, kelvin_report_rgb, shown_rgb
from custom_components.ha_govee_led_ble.protocol.writers import standard_commands
from tests.frames import frame
from tests.identified import synthetic
from tests.lamps import choices
from tests.lamps.connection import PLAIN

_PAIR_MUSIC = choices.music("spray", start=choices.music_start("both_bars_selector"))


def _pair_colour(rgb: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
    return frame(0x33, 5, 0x0D, mask, bytes(shown_rgb(rgb, kelvin, preview)), kelvin.to_bytes(2))


def _pair_read(data: Any) -> Reading:
    colours: dict[Any, object] = {}
    for n, source in enumerate(data.mode_body.source_layout.sources, 1):
        kelvin = int(source.kelvin)
        known = not kelvin or kelvin_report_rgb(kelvin) is not None
        colours["colour", n] = (kelvin or rgb(source.rgb)) if known else None
    return Reading(fields=colours, confirms_mode=True, shown_only=False)


def paced(product: Product, pacing: Pacing) -> Product:
    return replace(product, connection=replace(product.connection, pacing=pacing))


def _pair(unit, spec, via, read, *, size=2, grouped=False, page=3, music_only=False):
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.music(
        _PAIR_MUSIC.programmes,
        _PAIR_MUSIC.start,
        sensitivity=Span(0, 99, 99),
        confirm=read.ack if music_only else None,
        carry=CarryOver(
            sensitivity=KEPT,
            style=NO_EFFECT,
            colour_mode=NO_EFFECT,
            colour=NO_EFFECT,
            colour_under_automatic=False,
        ),
        start_mode="energetic",
        upload_reply=None,
        before_write_interval=0.0,
    )
    if music_only:
        yield spec.light(
            confirm_rgb=None,
            confirm_white=None,
            power=via.power,
            brightness=via.percent(confirm=read.ack),
            confirm_power=read.power,
            power_is_on=exactly_one,
        )
        yield spec.reports(read.music(style_by_flag))
        yield spec.reports(
            read.on_connect(Read.POWER),
            read.polled(every_poll=(Read.POWER,), state=(), segments=()),
        )
        return
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    bars = spec.parts(left=(1, 2), right=(3, 4))
    colour = (
        StaticColour(_pair_colour, _pair_read, white_or_its_reported_rgb, swatches=None)
        if size == 2
        else white_by_bar(standard_commands.static_colour, bars.members, swatches=None)
    )
    yield spec.layout(lights=size)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=colour,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    yield spec.brush(RED)
    yield spec.sections(
        size,
        rgb=colour,
        white=white.together(bars) if grouped else white,
        confirm=Read.SEGMENTS,
        confirm_brightness=None,
        white_reach=as_picked,
        brightness_reach=as_picked,
        lowest_brightness=None,
        unlit=(0, 0, 0),
        every_section=via.one_by_one,
    )
    yield spec.reports(read.mode)
    paged = size != 2
    yield spec.reports(
        read.on_connect(Read.POWER, Read.BRIGHTNESS, Read.COLOUR_MODE, *((Read.SEGMENTS,) if paged else ())),
        read.polled(
            every_poll=(Read.POWER,),
            state=(Read.BRIGHTNESS, Read.COLOUR_MODE),
            segments=(*((Read.SEGMENTS,) if paged else ()),),
        ),
    )
    if paged:
        yield spec.reports(read.sections(page, colour_only=False, colour=None))


def pair(**options) -> Product:
    return synthetic("HPAIR", partial(_pair, **options), reads=(), connection=PLAIN)
