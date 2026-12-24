"""Shared resolved editors for saved content and replay."""

from dataclasses import replace

from custom_components.ha_govee_led_ble.models.product import Menus, Operations, Specification
from tests.lamps import HRGBIC

METEORS = replace(
    HRGBIC.resolve(),
    declarations=(
        Specification.light(power=Operations.power),
        Specification.layout(lights=90),
        Specification.design(Menus.grouped_meteors_layers, Operations.fixed_workshop_then_start),
    ),
)
