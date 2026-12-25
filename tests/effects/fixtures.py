"""Shared resolved editors for saved content and replay."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.product import Menus, Operations, Specification
from custom_components.ha_govee_led_ble.models.registry import MODELS
from tests.lamps import HRGBIC

METEORS = replace(
    HRGBIC.resolve(),
    product=replace(
        HRGBIC, grouped_templates=next(item.grouped_templates for item in MODELS.values() if item.grouped_templates)
    ),
    declarations=(
        Specification.light(power=Operations.power),
        Specification.layout(lights=90),
        Specification.design(Menus.grouped_meteors_layers, Operations.fixed_workshop_then_start),
    ),
)
