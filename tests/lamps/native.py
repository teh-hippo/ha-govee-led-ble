"""Native ceiling and accumulation upload products."""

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
from custom_components.ha_govee_led_ble.models.status import PartStatus, Read
from tests.lamps import choices
from tests.lamps.colour import SECTIONED, WHOLE


def _scene_menu() -> SceneMenu:
    models = Path(__file__).parents[2] / "custom_components" / "ha_govee_led_ble" / "models"
    for path in sorted(models.glob("*/scenes.json")):
        scenes = json.loads(path.read_text(encoding="utf-8"))["effects"]
        if any(scene.get("scene_type") == 5 and "layer_speeds" in scene.get("speed", {}) for scene in scenes):
            return SceneMenu(path.parent.name)
    raise RuntimeError("Missing native scene test catalogue")


_SCENES = _scene_menu()
_NATIVE = choices.editor("native_diy")
_BULK = PartStatus(bulk=frozenset({Read.POWER_ON_BEHAVIOUR, Read.PARTS}))
_ACCUMULATION = choices.editor("accumulation")


def describe(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    levels = unit.protocol in ("1/2", "1/3")
    split = levels or (not unit.listed and unit.firmware.one_of("1.00.41") and unit.hardware.one_of("1.04.03"))
    whole = unit.protocol == "1/1"
    white = via.kelvin(2700, 6500)
    part_white = white if split and unit.protocol != "1/2" else None
    part_rgb = via.fill_sections if split else None
    yield spec.layout(lights=133)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        rgb=WHOLE if whole else SECTIONED if split else None,
        white=white if whole or split else None,
    )
    if not whole:
        yield spec.sections(
            13,
            rgb=SECTIONED if split else None,
            white=part_white,
            brightness=via.set_section_levels if levels else None,
        )
    yield spec.part(
        "panel",
        0,
        sections=(13,) if split else (),
        power=via.part_switch,
        brightness=via.part_level if whole or split else None,
        rgb=part_rgb,
        white=part_white,
    )
    yield spec.part(
        "ring", 1, sections=tuple(range(1, 13)) if split else (), power=via.part_switch, rgb=part_rgb, white=part_white
    )
    yield spec.settings(via.power_return)
    yield spec.scenes(_SCENES, via.select_or_upload)
    yield spec.design(unit.menu.native_diy(_NATIVE), via.upload_then_start("a3", fixed=254))
    yield spec.design(unit.menu.native_paint, via.upload_then_start("a4", fixed=254))
    yield _BULK
    yield spec.reports(read.mode)
    if split:
        yield spec.reports(read.sections(4, combined=levels))


def _accumulation(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.layout(lights=133)
    yield spec.light(power=via.power, brightness=via.percent(confirm=read.ack))
    yield spec.sections(13)
    yield spec.settings(via.power_return)
    yield spec.scenes(_SCENES, via.select_or_upload)
    yield spec.design(unit.menu.accumulation(_ACCUMULATION), via.upload_then_start("a3", fixed=254))
    yield _BULK
    yield spec.reports(read.mode)


NATIVE = Product("HNATIVE", product_identity(protocols=("1/1", "1/2", "1/3")), describe)
ACCUMULATION = Product("HACCUMULATION", NATIVE.identity, _accumulation)
