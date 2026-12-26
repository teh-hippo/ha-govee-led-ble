"""Studio editors with their matching upload and selector routes."""

import json
from collections.abc import Iterator
from pathlib import Path

from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu
from custom_components.ha_govee_led_ble.models.status import Connection, Pacing
from tests.lamps import HRGBIC, choices
from tests.lamps.colour import SECTIONED


def _forest_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_id") == 1013 and scene.get("effect_id") == 11836 for scene in scenes):
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing Forest test catalogue")


_FOREST = _forest_menu()
_COMPACT_MUSIC = choices.music("counted_palette", "meteor").programmes
_COUNTED_MUSIC = choices.music("counted_palette", "combined").programmes
_ACCUMULATION = choices.editor("accumulation")


def _studio(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    white = via.kelvin(2000, 9000)
    yield spec.layout(lights=15)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED, white=white)
    yield spec.sections(15, rgb=SECTIONED, white=white, brightness=via.relative_level)
    yield spec.scenes(
        _FOREST, via.select_or_upload if unit.firmware.at_least("1.06.00") else via.layered_scenes(versioned=False)
    )
    yield spec.music(unit.menu.rgbic, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(15), via.upload_then_start(fixed=800))
    yield spec.design(unit.menu.rgbic_layers, via.workshop_then_start)
    yield spec.reports(read.mode, read.sections(3))


def _compact(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.music(_COMPACT_MUSIC, via.counted_palette, sensitivity=(0, 99))
    yield spec.reports(read.mode)


def _counted(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.music(_COUNTED_MUSIC, via.counted_palette, sensitivity=(0, 99))
    yield spec.reports(read.mode)


def _standard(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.layout(lights=15)
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.music(
        unit.menu.rgbic(count_sets_speed=True, energetic_companion=True, companion_sensitivity_only=True),
        via.music,
        sensitivity=(0, 99),
    )
    yield spec.reports(read.mode)


def _accumulation(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent, rgb=SECTIONED)
    yield spec.design(unit.menu.accumulation(_ACCUMULATION), via.upload_then_start("a3", fixed=254))
    yield spec.reports(read.mode)


_LIVE = Connection(pacing=Pacing(reply=0.05, read=0.1, state_poll=0, segment_poll=0))
COMPACT = Product("HZCOMPACT", HRGBIC.identity, _compact, _LIVE)
COUNTED = Product(HRGBIC.sku, HRGBIC.identity, _counted, _LIVE)
STUDIO = Product(HRGBIC.sku, HRGBIC.identity, _studio, HRGBIC.connection)
STANDARD = Product(HRGBIC.sku, HRGBIC.identity, _standard, _LIVE)
PRESET = Product(HRGBIC.sku, HRGBIC.identity, _accumulation)
