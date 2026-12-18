"""Single-curtain installation direction and read-back."""

import pytest

from custom_components.ha_govee_led_ble.models.h70b1 import MODEL
from custom_components.ha_govee_led_ble.models.vocab import Control, Read, Register, SelectSpec, resolve
from custom_components.ha_govee_led_ble.runtime import intents, status
from tests.fake_lamp import frame


@pytest.mark.parametrize(("protocol", "side", "value"), [((1, 1), "right", 0), ((2, 1), "left", 1)])
def test_curtain_direction(protocol, side, value) -> None:
    model = resolve(MODEL, None, None, protocol)
    spec = model.control_spec(Control.CURTAIN_DIRECTION)
    assert isinstance(spec, SelectSpec)
    assert not spec.enabled_default
    write = intents.SetRegister(spec.register, dict(spec.options)[side])
    assert intents.frames(model, write) == [frame(0x33, 0x39, value)]
    assert intents.evidence(model, write) is Read.CURTAIN_DIRECTION
    assert intents.frames(model, intents.Query(Read.CURTAIN_DIRECTION)) == [frame(0xAA, 0x39)]
    reply = status.decode(model, frame(0xAA, 0x39, value))
    assert isinstance(reply, status.Reply)
    assert reply.fields == {"curtain_direction": value}
    with pytest.raises(ValueError, match="does not accept"):
        intents.frames(model, intents.SetRegister(Register.CURTAIN_DIRECTION, 2))
