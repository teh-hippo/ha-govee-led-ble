"""How long each lamp gives an upload's answer."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.upload_terms import AfterLastPacket, FromFirstPacket
from tests.identified import resolve_for

NEWER = AfterLastPacket(seconds=6.0, packets=100)
OLDER = FromFirstPacket(seconds=3.0, packets=4)


@pytest.mark.parametrize(("packets", "due"), [(1, 26.0), (98, 26.0), (99, 32.0), (199, 38.0)])
def test_the_wait_restarts_with_each_packet_and_grows_with_the_upload(packets: int, due: float) -> None:
    assert NEWER.due(packets, first=10.0, last=20.0) == due


@pytest.mark.parametrize(("packets", "due"), [(1, 13.0), (4, 13.0), (5, 16.0)])
def test_one_wait_covers_the_whole_upload(packets: int, due: float) -> None:
    assert OLDER.due(packets, first=10.0, last=12.0) == due


@pytest.mark.parametrize("sku", MODELS)
def test_every_rule_set_of_every_lamp_states_its_deadline(sku: str) -> None:
    assert {variant.upload_deadline for variant in MODELS[sku].variants} <= (
        {NEWER, OLDER} if sku == "H6102" else {NEWER}
    )


@pytest.mark.parametrize(("firmware", "deadline"), [("1.03.00", OLDER), ("1.03.01", NEWER)])
def test_h6102_deadline_follows_its_firmware(firmware: str, deadline: object) -> None:
    assert resolve_for(MODELS["H6102"], firmware=firmware, hardware="1.00.00").upload_deadline == deadline
