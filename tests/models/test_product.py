"""Product discovery must find conditional features without offering them prematurely."""

from collections.abc import Iterator

from custom_components.ha_govee_led_ble.models.identity import product_identity
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Product,
    Reports,
    Specification,
    Unit,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from tests.lamps.colour import SECTIONED


def test_binding_video_does_not_prevent_resolving_another_controller() -> None:
    product = MODELS["H6199"]
    assert product.resolve(protocol="2/1").video is not None
    assert product.resolve(protocol="1/1").video is not None


def _conditional(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.light(power=via.power, brightness=via.percent)
    if (
        unit.firmware.at_least("1.02.00")
        and unit.hardware.in_half_open_range("2.00.00", "3.00.00")
        and unit.wifi_firmware.at_least("1.01.00")
        and unit.protocol == "2/1"
    ):
        yield spec.sections(4, rgb=SECTIONED)


def test_nested_conditions_are_discovered_but_only_activate_on_report() -> None:
    policy = product_identity(protocols=("1/1", "2/1"), optional=("wifi_firmware", "wifi_hardware"))
    product = Product("H0000", policy, _conditional)
    assert {variant.segments for variant in product.variants} == {1, 4}
    identity = Identity(product)
    assert "protocol ID (from its advertisement)" in identity.missing
    identity.observe_advertisement(frozenset({(2, 1)}))
    assert identity.missing == ["firmware version", "hardware version"]
    identity.update({"firmware": "1.02.00", "hardware": "2.00.00"})
    assert not identity.missing
    assert identity.current.segments == 1
    identity.update({"wifi_firmware": "1.01.00"})
    assert identity.current.segments == 4
    identity.update({"hardware": "3.00.00"})
    assert identity.current.segments == 1


def _installed(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    installation = via.light_count(1, 20, nominal=20)
    yield spec.layout(lights=installation.lights)
    yield spec.light(power=via.power, brightness=via.percent)
    yield spec.sections(installation.lights, rgb=SECTIONED)


def test_installed_geometry_does_not_change_factory_geometry_or_require_an_unused_id() -> None:
    policy = product_identity(protocols=("1/1",), query="physical_ic_count")
    identity = Identity(Product("H0000", policy, _installed))
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    assert identity.missing == ["installed light count"]
    identity.update({"physical_ic_count": "12"})
    assert not identity.missing
    assert identity.current.lights == identity.current.segments == 12
    assert identity.factory_geometry().lights == 20
    identity.update({"physical_ic_count": "6"})
    assert identity.current.segments == 6
