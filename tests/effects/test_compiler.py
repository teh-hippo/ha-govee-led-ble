"""Saved-effect content that would set protocol bits outside its own fields is refused."""

import copy

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import EffectError
from custom_components.ha_govee_led_ble.models.catalogue import studio
from custom_components.ha_govee_led_ble.models.h617a import MODEL

ADVANCED = "template:native-diy:501"


@pytest.mark.parametrize("extensions", [0x80, 0x01])
def test_distribution_extensions_cannot_set_direction_or_method(extensions: int) -> None:
    facts = studio(MODEL.folder)
    assert facts is not None
    content = copy.deepcopy(next(t["content"] for t in facts["catalogue"]["templates"] if t["id"] == ADVANCED))
    content["layers"][0]["distribution"]["extensions"] = extensions

    with pytest.raises(EffectError, match="extensions"):
        compile_content(MODEL, content, diy_code=0)
