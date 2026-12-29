"""Synthetic products for exercising the shared runtime against test-only schemas."""

import sys
from collections.abc import Iterator
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from custom_components.ha_govee_led_ble.models.music import Span
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing, Read
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE
from tests.identified import synthetic
from tests.lamps import choices
from tests.lamps.bulk import BULK
from tests.lamps.colour import SECTIONED
from tests.lamps.layered import BLANK_LAYER, twinkles
from tests.lamps.music import strip_music
from tests.lamps.native import ACCUMULATION, NATIVE
from tests.lamps.pages import HPAGES
from tests.lamps.parts import INDEXED_PARTS, PARTS
from tests.lamps.scene_format import HSCENEFORMAT
from tests.lamps.video import BORDER_VIDEO as BORDER_VIDEO
from tests.lamps.video import DIRECT_VIDEO as DIRECT_VIDEO
from tests.lamps.video import HVIDEO

DIY_SLOTS = (1, 240)


def _load_schemas() -> None:
    package = "custom_components.ha_govee_led_ble.protocol.generated"
    for path in sorted(Path(__file__).with_name("generated").glob("*.py")):
        spec = spec_from_file_location(f"{package}.{path.stem}", path)
        assert spec is not None and spec.loader is not None, "run make protocol"
        module = module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)


_load_schemas()


def _strip(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False)
    yield spec.layout(lights=15)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        rgb=SECTIONED,
        white=white,
        confirm_rgb=read.ack,
        confirm_white=read.ack,
    )
    yield spec.sections(
        15,
        rgb=SECTIONED,
        white=white,
        brightness=via.set_section_levels,
        confirm=Read.SEGMENTS,
        confirm_brightness=Read.SEGMENTS,
    )
    yield spec.music(
        strip_music,
        via.music,
        sensitivity=Span(0, 99, 99),
        confirm=read.mode,
        kept_sensitivity=None,
        keeps_choices=False,
        keeps_colour=False,
        start_mode="energetic",
    )
    yield spec.design(
        unit.menu.palettes(choices.PALETTE, combined=True), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode
    )
    yield spec.design(unit.menu.paint(15, choices.paint()), via.upload_then_start(slots=DIY_SLOTS), confirm=read.mode)
    yield spec.colour_pieces(15)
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
    yield spec.design(unit.menu.layers(twinkles), via.upload_then_start_as_scene(default=402), confirm=read.mode)
    yield spec.reports(read.mode, read.sections(3, colour_only=False, combined=False, colour=None))


def _receiver(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, confirm_rgb=None, confirm_white=None)


HRGBIC = synthetic(
    "HRGBIC",
    _strip,
    Connection(
        section_pages_report_static_appearance_in_any_mode=True,
        pacing=Pacing(identity_interval=0.0),
        bulk_partial=False,
    ),
    protocols=("10/1",),
)
HTRANSFER = synthetic("HTRANSFER", _receiver, reads=())
POWER_ONLY_HVIDEO = synthetic("HVIDEO", _receiver, reads=())
SYNTHETIC_MODELS = {
    product.sku: product
    for product in (HRGBIC, HSCENEFORMAT, HPAGES, PARTS, INDEXED_PARTS, BULK, NATIVE, ACCUMULATION, HVIDEO)
}
