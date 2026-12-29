"""Nothing a lamp accepts is left without something that confirms it."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.vocab import ACK, Capability
from custom_components.ha_govee_led_ble.runtime import intents
from tests.models.variants import variants

_RGB = (1, 2, 3)
_KELVIN = 4000
_PERCENT = 50
_LIGHT = {
    Capability.POWER: intents.Power(True),
    Capability.BRIGHTNESS: intents.Brightness(_PERCENT),
    Capability.RGB: intents.Colour(_RGB),
    Capability.COLOUR_TEMP: intents.ColourTemp(_KELVIN),
    Capability.SEGMENT_RGB: intents.SegmentColour((((1,), _RGB),)),
    Capability.SEGMENT_COLOUR_TEMP: intents.SegmentColourTemp((1,), _KELVIN),
    Capability.SEGMENT_BRIGHTNESS: intents.SegmentBrightness((1,), _PERCENT),
}


def _requests(model: Resolved) -> Iterator[object]:
    yield from (intent for capability, intent in _LIGHT.items() if capability in model.capabilities)
    if Capability.SCENE in model.capabilities:
        assert model.scenes is not None
        yield intents.Scene(next(iter(model.scenes.by_name)))
    if model.music is not None:
        yield from (intents.MusicIntent(mode.slug) for mode in model.music.modes)
    yield from (intents.SetRegister(register, 0) for register in model.registers)
    yield from (intents.PartPower(part.key, True) for part in model.parts)
    yield from (intents.RunAction(action.name) for action in model.actions)
    if model.installation is not None:
        yield intents.SetLightCount(model.installation.counts[0])


def test_every_request_of_every_lamp_has_something_that_confirms_it() -> None:
    unconfirmed = [
        (sku, request)
        for sku, model in variants()
        for request in _requests(model)
        if (found := intents.evidence(model, request)) is None or (found != ACK and found not in model.reads)
    ]
    unconfirmed += [
        (sku, kind) for sku, model in variants() for kind in (*model.effects,) if model.evidence(kind) is None
    ]
    assert not unconfirmed


def test_every_lamp_confirms_power() -> None:
    assert not [sku for sku, model in variants() if intents.evidence(model, intents.Power(True)) is None]


def test_choosing_music_sends_no_power_command() -> None:
    for sku, model in variants():
        for mode in model.music.modes if model.music is not None else ():
            power = model.commands.writers.power(True)
            assert power not in intents.frames(model, intents.MusicIntent(mode.slug)), (sku, mode.slug)
