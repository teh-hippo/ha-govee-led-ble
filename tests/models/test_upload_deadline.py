"""How long each lamp gives an answer."""

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.upload_terms import AfterLastPacket, FromFirstPacket
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.exchange import Exchange
from custom_components.ha_govee_led_ble.runtime.intents import Query
from tests.fake_lamp import ADDRESS, Domain, heard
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


@pytest.mark.parametrize("sku", MODELS)
def test_every_rule_set_of_every_lamp_gives_a_read_its_page_s_wait(sku: str) -> None:
    assert {variant.pacing.read for variant in MODELS[sku].variants} == ({3.0, 6.0} if sku == "H6102" else {6.0})


@pytest.mark.parametrize(("firmware", "deadline", "read"), [("1.03.00", OLDER, 3.0), ("1.03.01", NEWER, 6.0)])
def test_h6102_waits_follow_its_firmware(firmware: str, deadline: object, read: float) -> None:
    model = resolve_for(MODELS["H6102"], firmware=firmware, hardware="1.00.00")
    assert (model.upload_deadline, model.pacing.read) == (deadline, read)


@pytest.mark.parametrize("lamp", ["H6102"], indirect=True)
@pytest.mark.parametrize(("firmware", "seconds"), [(b"1.03.00", 3.0), (b"1.03.01", 6.0)])
async def test_h6102_is_given_its_firmware_s_wait_once_known(hass, lamp, monkeypatch, firmware, seconds) -> None:
    lamp.versions[Domain.firmware] = firmware
    waits, send = [], Exchange.send

    async def noted(self, frames, wait, **terms):
        if frames[0][0] == QUERY_PREFIX:
            waits.append(wait)
        return await send(self, frames, wait, **terms)

    monkeypatch.setattr(Exchange, "send", noted)
    device = heard(Device(hass, ADDRESS, MODELS["H6102"]))
    device.link.hold = True
    await device.refresh()
    assert waits[0] == 6.0  # its firmware is not known yet
    waits.clear()
    await device.commands.read([Query(Read.FIRMWARE), Query(Read.POWER)])
    assert waits == [seconds, seconds]
    await device.link.release()
