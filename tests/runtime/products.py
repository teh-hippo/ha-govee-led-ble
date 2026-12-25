"""Synthetic products for runtime behaviour independent of a specific lamp."""

from dataclasses import replace
from functools import partial

from custom_components.ha_govee_led_ble.models.identity import product_identity
from custom_components.ha_govee_led_ble.models.product import Product
from custom_components.ha_govee_led_ble.models.status import Pacing
from tests.lamps import choices

_PAIR_MUSIC = {start: choices.music(start, "spray").programmes for start in ("legacy_bar_music", "paired_music")}


def paced(product: Product, pacing: Pacing) -> Product:
    return replace(product, connection=replace(product.connection, pacing=pacing))


def _pair(unit, spec, via, read, *, legacy=False, size=2, grouped=False, page=3, music_only=False):
    yield spec.music(
        _PAIR_MUSIC["legacy_bar_music" if legacy else "paired_music"],
        via.legacy_bar_music if legacy else via.paired_music,
        sensitivity=(0, 99),
    )
    if music_only:
        yield spec.light()
        yield spec.reports(read.device_style)
        return
    white = via.kelvin(2000, 9000)
    rgb = via.paired_rgb if size == 2 else via.rgb
    bars = spec.parts(left=(1, 2), right=(3, 4))
    yield spec.layout(lights=size)
    yield spec.light(power=via.power, brightness=via.percent, rgb=rgb, white=white)
    yield spec.sections(size, rgb=rgb, white=white.together(bars) if grouped else white)
    yield spec.reports(read.mode, read.paired_colour if size == 2 else read.sections(page, white_by=bars))


def pair(**options) -> Product:
    return Product("HPAIR", product_identity(protocols=(), versions=()), partial(_pair, **options))
