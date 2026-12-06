"""A model's Effect Studio facts as the pre-8.0 backend gives them: the rebuild's models/<sku>/studio.json.

Run against master's code (see README.md): studio_facts.py SKU OUT.json
"""

import json
import sys
from typing import Any

from custom_components.ha_govee_led_ble.const import MODEL_PROFILES
from custom_components.ha_govee_led_ble.effect_catalogue import custom_effect_catalogue_payload
from custom_components.ha_govee_led_ble.effect_contracts import device_effect_capabilities
from custom_components.ha_govee_led_ble.effect_diy_codec import default_generic_diy_selector
from custom_components.ha_govee_led_ble.effect_domain import MultiEffect, PaintedEffect, SingleEffect


def facts(sku: str) -> dict[str, Any]:
    profile = MODEL_PROFILES[sku]
    payload: Any = custom_effect_catalogue_payload()
    models = payload.get("models", payload)
    catalogue = next(m for m in models if m.get("sku") == sku) if isinstance(models, list) else models[sku]
    device = device_effect_capabilities(
        "entry",
        sku,
        profile.name,
        profile.segment_count,
        light_entity_id=None,
        physical_ic_count=profile.physical_ic_count,
        physical_ic_capacity=profile.physical_ic_capacity,
        profile=profile,
    ).to_dict()
    samples = {
        "h617a_painted": PaintedEffect.__new__(PaintedEffect),
        "h617a_single": SingleEffect.__new__(SingleEffect),
        "h617a_multi": MultiEffect.__new__(MultiEffect),
    }
    kinds = {flow["content_kind"] for flow in catalogue["workflows"]}
    return {
        "catalogue": catalogue,
        "custom_effects": device["custom_effects"],
        "diy_selectors": {
            kind: default_generic_diy_selector(content, profile) for kind, content in samples.items() if kind in kinds
        },
        "physical_ic_capacity": device["physical_ic_capacity"],
        "physical_ic_count": device["physical_ic_count"],
        "profiles": device["profiles"],
        "readback": device["readback"],
        "static_composition": device["static_composition"],
    }


if __name__ == "__main__":
    sku, out = sys.argv[1:]
    with open(out, "w", encoding="utf-8") as file:
        json.dump(facts(sku), file, indent=1, sort_keys=True)
        file.write("\n")
