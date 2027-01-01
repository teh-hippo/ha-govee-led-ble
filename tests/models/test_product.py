"""Product discovery must find conditional features without offering them prematurely."""

from collections.abc import Iterator
from dataclasses import fields, replace

import pytest

from custom_components.ha_govee_led_ble.models.geometry import capped_or_normal
from custom_components.ha_govee_led_ble.models.identity import connect_reads
from custom_components.ha_govee_led_ble.models.product import (
    Declaration,
    Operations,
    Reports,
    Specification,
    Unit,
    as_picked,
)
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.scenes import (
    EVERY_SCENE_OPERATION,
    SceneMenu,
    SceneOffer,
    SceneRoutes,
    bind_scenes,
)
from custom_components.ha_govee_led_ble.models.status import Connection, Read, exactly_one
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from tests.identified import resolve_for, synthetic
from tests.lamps.colour import SECTIONED
from tests.lamps.connection import PLAIN
from tests.lamps.settings import LIGHT_COUNT


def test_binding_video_does_not_prevent_resolving_another_controller() -> None:
    product = MODELS["H6199"]
    assert resolve_for(product, protocol="2/1").video is not None
    assert resolve_for(product, protocol="1/1").video is not None


def _conditional(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        confirm_rgb=None,
        confirm_white=None,
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    if (
        unit.firmware.at_least("1.02.00")
        and unit.hardware.in_half_open_range("2.00.00", "3.00.00")
        and unit.wifi_firmware.at_least("1.01.00")
        and unit.protocol == "2/1"
    ):
        yield spec.sections(
            4,
            rgb=SECTIONED,
            confirm=Read.SEGMENTS,
            confirm_brightness=None,
            white_reach=as_picked,
            brightness_reach=as_picked,
            lowest_brightness=None,
            unlit=(0, 0, 0),
            every_section=via.one_by_one,
        )


def test_nested_conditions_are_discovered_but_only_activate_on_report() -> None:
    reads = connect_reads(optional=("wifi_firmware", "wifi_hardware"), versions=("firmware", "hardware"))
    product = synthetic("H0000", _conditional, protocols=("1/1", "2/1"), reads=reads, connection=PLAIN)
    assert {variant.segments for variant in product.variants} == {1, 4}
    identity = Identity(product)
    assert "protocol ID (from its advertisement)" in identity.missing
    identity.observe(ProtocolId(2, 1), "Govee_H0000_ABCD")
    assert identity.missing == ["firmware version", "hardware version"]
    identity.update({"firmware": "1.02.00", "hardware": "2.00.00"})
    assert not identity.missing
    assert identity.current.segments == 1
    identity.update({"wifi_firmware": "1.01.00"})
    assert identity.current.segments == 4
    identity.update({"hardware": "3.00.00"})
    assert identity.current.segments == 1


def _installed(unit: Unit, spec: Specification, via: Operations, read: Reports) -> Iterator[Declaration]:
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    installation = via.locate_last_light(
        1,
        20,
        nominal=20,
        physical_limit=20,
        odd_count=capped_or_normal,
        spec=LIGHT_COUNT,
        confirm=Read.PHYSICAL_IC_COUNT,
        reread=(Read.POWER, Read.COLOUR_MODE, Read.SEGMENTS),
    )
    yield spec.layout(lights=installation.lights)
    yield spec.light(
        power=via.power,
        brightness=via.percent(confirm=read.brightness),
        confirm_rgb=None,
        confirm_white=None,
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    yield spec.sections(
        installation.lights.groups(1, limit=20, round_up=True, fewest=0),
        rgb=SECTIONED,
        confirm=Read.SEGMENTS,
        confirm_brightness=None,
        white_reach=as_picked,
        brightness_reach=as_picked,
        lowest_brightness=None,
        unlit=(0, 0, 0),
        every_section=via.one_by_one,
    )


def test_installed_geometry_does_not_change_factory_geometry_or_require_an_unused_id() -> None:
    identity = Identity(
        synthetic(
            "H0000",
            _installed,
            reads=connect_reads(query="physical_ic_count", versions=("firmware", "hardware")),
            connection=PLAIN,
        )
    )
    identity.observe(ProtocolId(1, 1), "Govee_H0000_ABCD")
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    assert identity.missing == ["installed light count"]
    identity.update({"physical_ic_count": "12"})
    assert not identity.missing
    assert identity.current.lights == identity.current.segments == 12
    assert identity.factory_geometry().lights == 20
    identity.update({"physical_ic_count": "6"})
    assert identity.current.segments == 6


def test_every_lamp_plays_only_the_scenes_in_its_own_folder() -> None:
    for product in MODELS.values():
        assert {variant.scenes.catalogue for variant in product.variants if variant.scenes} <= {product.folder}


def test_a_lamp_that_names_another_folder_still_plays_its_own_scenes() -> None:
    model = resolve_for(MODELS["H6199"])
    [offered] = [each for each in model.declarations if isinstance(each, SceneOffer)]
    others = tuple(offered.from_folder("h617a") if each is offered else each for each in model.declarations)
    borrowing = replace(model, declarations=others).scenes
    assert borrowing is not None and borrowing.catalogue == "h6199"


def test_scenes_confirmed_by_an_observation_stay_hashable() -> None:
    def listed(confirm):
        return bind_scenes(
            SceneMenu(),
            SceneRoutes.scenes_by_code(
                operations=EVERY_SCENE_OPERATION,
                scene_formats=frozenset(),
                selects_every_scene=False,
                before_write_interval=0.0,
            ),
            confirm=confirm,
            speed_names=(),
            start=Operations.scene_selector,
            edited_start=None,
        )

    assert hash(listed(Reports.ack)) == hash(listed(Reports.ack))
    flagged = replace(Reports.mode, flagged=False)
    assert hash(listed(flagged)) == hash(listed(replace(Reports.mode, flagged=False)))
    assert not flagged.flagged


def test_a_lamp_must_state_its_bluetooth_addresses() -> None:
    stated = {field.name: getattr(PLAIN, field.name) for field in fields(PLAIN) if field.name != "addresses"}
    with pytest.raises(TypeError, match="addresses"):
        Connection(**stated)
