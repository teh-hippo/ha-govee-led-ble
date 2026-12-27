"""A strip whose identity selects the segment page size."""

import json
from collections.abc import Iterator
from pathlib import Path

from custom_components.ha_govee_led_ble.models.identity import product_identity
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.scenes import SceneMenu
from custom_components.ha_govee_led_ble.models.status import Connection, Read
from custom_components.ha_govee_led_ble.models.vocab import rgbic_layers
from tests.lamps.colour import SECTIONED
from tests.lamps.music import strip_music


def _scene_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_id") == 1013 and scene.get("effect_id") == 12747 for scene in scenes):
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing segment test catalogue")


_SCENES = _scene_menu()


def describe(
    unit: Unit,
    spec: Specification,
    via: Operations,
    read: Reports,
    *,
    scaled: bool = False,
    confirm_white: bool = False,
) -> Iterator[Declaration]:
    four = unit.protocol == "3/1" and unit.hardware.at_least("3.00.00")
    versioned = unit.firmware.at_least("1.06.00") and unit.hardware.at_least("1.00.02")
    white = via.kelvin(2000, 9000)
    yield spec.layout(lights=15)
    yield spec.light(
        power=via.power,
        brightness=via.scaled(6, 254) if scaled else via.percent,
        rgb=SECTIONED,
        white=white,
        confirm_white=Read.SEGMENTS if confirm_white else None,
    )
    yield spec.sections(15, rgb=SECTIONED, white=white, brightness=via.set_section_levels)
    yield spec.scenes(_SCENES, via.layered_scenes(any_scene_format=versioned))
    yield spec.music(strip_music, via.music, sensitivity=(0, 99))
    yield spec.design(unit.menu.palettes(combined=True), via.upload_then_start)
    yield spec.design(unit.menu.paint(15), via.upload_then_start)
    yield spec.design(unit.menu.layers(rgbic_layers), via.workshop_then_start)
    yield spec.reports(read.mode, read.sections(4 if four else 3))


HPAGES = Product(
    "HPAGES",
    product_identity(protocols=("2/1", "3/1")),
    describe,
    Connection(section_pages_report_static_appearance_in_any_mode=True),
)
