"""Every catalogue template a lamp lists, keyed by template ID."""

from typing import Any

from custom_components.ha_govee_led_ble.effects.native import content as native_content
from custom_components.ha_govee_led_ble.effects.templates import layered_template, native_template_id, own_templates
from custom_components.ha_govee_led_ble.models.product import Resolved


def templates(model: Resolved) -> dict[str, dict[str, Any]]:
    found = {
        f"template:native-diy:{preset.preset_id}": layered_template(model, preset.preset_id)
        for preset in model.layered_presets
    }
    found.update(
        {
            native_template_id(model, preset): native_content(preset.body, preset.family, preset_id=preset.preset_id)
            for preset in model.native_presets
        }
    )
    found.update(own_templates(model))
    return found
