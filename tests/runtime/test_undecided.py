"""While a rule waits for a value only some actions need, the device does only what every identity it may have does
alike: the same writes, replies, confirmation and reads."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.h618a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import IdentityValue, Pacing
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import Power, SegmentBrightness
from tests.fake_lamp import ADDRESS, Domain, Lamp, Speaks

NEVER = 10**6  # replies dropped: the lamp never answers
WAITS_FOR_FIRMWARE = replace(
    MODEL,
    setup_needs=frozenset({IdentityValue.HARDWARE, IdentityValue.PROTOCOL_ID}),
    pacing=Pacing(reply=0.05, read=0.01, state_poll=0, segment_poll=0),
)
# Its segment pages hold four records each, which only the firmware version tells apart from three.
FOUR_PER_PAGE = Speaks(
    WAITS_FOR_FIRMWARE, "ihoment_H618A_EEFF", b"1.00.11", b"3.08.01", "segments", 4, {0x8803: bytes.fromhex("ec000301")}
)


@pytest.fixture
async def device(hass, lamp: Lamp):
    lamp.drop = {Domain.firmware: NEVER}
    device = Device(hass, ADDRESS, WAITS_FOR_FIRMWARE)
    device.identity.advertisement(FOUR_PER_PAGE.advertised)
    await device.refresh()
    assert device.identity.missing == []
    yield device
    await device.release()


@pytest.mark.parametrize("lamp", [FOUR_PER_PAGE], indirect=True)
async def test_a_write_confirmed_differently_by_each_identity_waits(device, lamp) -> None:
    before = len(lamp.written)

    with pytest.raises(ValueError, match="firmware version unknown"):
        await device.submit(SegmentBrightness((1,), 50))  # page read-back on some identities, the ACK on others
    assert not lamp.written[before:]

    await device.submit(Power(True))
    assert lamp.power


@pytest.mark.parametrize("lamp", [FOUR_PER_PAGE], indirect=True)
async def test_pages_laid_out_differently_by_each_identity_are_not_read(device, lamp) -> None:
    assert not any(data[1] == Domain.segments for data in lamp.written)
    assert all(device.state.value(("colour", n)) is None for n in range(1, MODEL.commands.segments + 1))
    assert device.state.field("power").observed is not None
