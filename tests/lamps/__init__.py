"""Synthetic products for exercising the shared runtime against test-only schemas."""

import sys
from collections.abc import Iterator
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing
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
    white = via.kelvin(2000, 9000)
    yield spec.layout(lights=15)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED, white=white)
    yield spec.sections(15, rgb=SECTIONED, white=white, brightness=via.set_section_levels)
    yield spec.music(strip_music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(choices.PALETTE, combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(15, choices.paint()), via.upload_then_start)
    yield spec.layer_limits(layers=5, colours=6, template_colours=8, brightness_patterns=3)
    yield spec.design(unit.menu.layers(twinkles, blank=BLANK_LAYER), via.upload_then_start_as_scene(default=402))
    yield spec.reports(read.mode, read.sections(3))


def _receiver(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power)


HRGBIC = synthetic(
    "HRGBIC",
    _strip,
    Connection(section_pages_report_static_appearance_in_any_mode=True, pacing=Pacing(identity_interval=0.0)),
    protocols=("10/1",),
)
HTRANSFER = synthetic("HTRANSFER", _receiver, reads=())
POWER_ONLY_HVIDEO = synthetic("HVIDEO", _receiver, reads=())
SYNTHETIC_MODELS = {
    product.sku: product
    for product in (HRGBIC, HSCENEFORMAT, HPAGES, PARTS, INDEXED_PARTS, BULK, NATIVE, ACCUMULATION, HVIDEO)
}
