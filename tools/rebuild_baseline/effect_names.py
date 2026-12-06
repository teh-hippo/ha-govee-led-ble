"""A model's effect names and aliases as the pre-8.0 light lists them: tests/contract/fixtures/<sku>_effects.json.

Run against master's code (see README.md), one argument per identity, any value may be empty:
effect_names.py SKU LABEL=protocol_type,protocol_code,firmware,hardware[,wifi_firmware,wifi_hardware] ... > OUT.json
Wi-Fi versions do not change master's names; they are recorded for the rebuild's rules.
"""

import json
import sys
from typing import Any

from custom_components.ha_govee_led_ble.const import (
    device_profile,
    effect_categories_from_options,
    effect_families_from_options,
    supported_effect_categories,
)
from custom_components.ha_govee_led_ble.effect_selector import effect_selector_entries

# The option combinations tests/contract/test_effect_names.py checks.
OPTIONS: dict[str, dict[str, Any]] = {
    "default": {},
    "families_music_only": {"effect_families": ["music"]},
    "categories_scenes": {"effect_categories": ["scenes"]},
    "categories_empty": {"effect_categories": []},
}
FAMILY_CATEGORY = {"scenes": "scenes", "music": "reactive", "video": "video"}


def names(sku: str, label: str, identity: str) -> dict[str, Any]:
    protocol_type, protocol_code, firmware, hardware = identity.split(",")[:4]
    profile = device_profile(
        sku,
        int(protocol_type) if protocol_type else None,
        int(protocol_code) if protocol_code else None,
        firmware=firmware or None,
        hardware=hardware or None,
    )
    out: dict[str, Any] = {}
    for name, options in OPTIONS.items():
        configured = effect_categories_from_options(sku, options)
        categories = frozenset(configured) & frozenset(supported_effect_categories(sku, profile=profile))
        native = set(categories)
        families = effect_families_from_options(sku, options)
        if isinstance(families, frozenset):
            native -= {category for family, category in FAMILY_CATEGORY.items() if family not in families}
        for style in ("plain", "prefix"):
            entries = effect_selector_entries(
                sku,
                categories,
                (),
                prefix_effect_names=style == "prefix",
                native_categories=frozenset(native),
                profile=profile,
                video_modes=profile.video_modes,
            )
            empty = not supported_effect_categories(sku, profile=profile) or (not entries and not configured)
            out[f"{label}/{name}/{style}"] = {
                "effect_list": [] if empty else ["off", *(e.display_label for e in entries)],
                "aliases": {e.display_label: sorted(e.aliases) for e in entries},
                "values": {e.display_label: [e.source, e.value] for e in entries},
            }
    return out


if __name__ == "__main__":
    sku, *identities = sys.argv[1:]
    golden: dict[str, Any] = {"identities": {}}
    for spec in identities:
        label, identity = spec.split("=")
        golden |= names(sku, label, identity)
        protocol_type, protocol_code, firmware, hardware, *wifi = identity.split(",")
        golden["identities"][label] = {
            "firmware": firmware,
            "hardware": hardware,
            "protocol_id": [int(protocol_type), int(protocol_code)] if protocol_type else None,
            "wifi": wifi or None,
        }
    json.dump(golden, sys.stdout, indent=1, sort_keys=True)
    sys.stdout.write("\n")
