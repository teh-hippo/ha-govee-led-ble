"""Reading the scene bodies only one lamp has for their colours."""

import pytest

from custom_components.ha_govee_led_ble.models.h70b1 import recolour as curtain
from custom_components.ha_govee_led_ble.models.h6022.recolour import FLAT_PALETTE
from custom_components.ha_govee_led_ble.protocol.writers.recolour import Recolour

RED = (255, 0, 0)


@pytest.mark.parametrize(
    ("recolour", "body", "problem"),
    [
        (curtain.PAIRED_EFFECT, bytes((0x19, 2, 0, 9, 9)), "unknown effect"),
        (curtain.PICTURE_LAYERS, bytes((0x18, 0, 0, 0, 0, 0, 1, 1, 0, 1)), "unknown layer kind"),
        (FLAT_PALETTE, bytes((1,)), "unexpected byte"),
        (FLAT_PALETTE, bytes((0, 1, 0, 0, 4, 1, 2, 3, 4)), "not whole colours"),
        (FLAT_PALETTE, bytes((0, 1, 0, 0, 3, 1, 2, 3, 9)), "left over"),
    ],
)
def test_a_body_that_is_not_the_format_is_refused(recolour: Recolour, body: bytes, problem: str) -> None:
    with pytest.raises(ValueError, match=problem):
        recolour.find(body)


def test_a_flat_palette_may_carry_a_combined_tail() -> None:
    assert FLAT_PALETTE.find(bytes((0, 0xFF, 0, 0, 3, *RED, 2, 7, 7))).listed == [RED]
