"""Identity: one protocol ID per lamp; unlisted IDs work as the newest listed; setup waits for what is required."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import (
    Case,
    ConnectRead,
    Geometry,
    Model,
    Outcome,
    ProtocolId,
    Read,
    Rule,
    Scenes,
    SectionLayout,
    When,
    resolve_rules,
)
from custom_components.ha_govee_led_ble.runtime.identity import Identity, ProtocolConflictError
from tests.lamps import HRGBIC as MODEL
from tests.lamps import HVIDEO as VIDEO_MODEL

LISTED, UNLISTED = ProtocolId(10, 1), ProtocolId(11, 1)
ON_LISTED, OTHERWISE = (Scenes(MODEL.folder, frozenset({n})) for n in (1, 0))


def _scene_rule(*, advertised_only: bool = False) -> Rule:
    when = When(protocol_ids=frozenset({LISTED}), advertised_only=advertised_only)
    return Rule(
        "test: scene format by protocol ID",
        cases=(Case((when,), Outcome(scenes=ON_LISTED)),),
        otherwise=Outcome(scenes=OTHERWISE),
    )


BY_PROTOCOL = replace(MODEL, rules=(_scene_rule(),))


STANDARD_LANGUAGE = {0x8803: bytes([0xEC, 0x00, 0x02, 0x01])}  # protocol 2/1
WIFI = {"wifi_firmware": "1.00.30", "wifi_hardware": "1.03.00"}
OLDER_LAMP = {0x8800: bytes.fromhex("ec000a01")}  # broadcast version 0 carries no protocol ID


@pytest.mark.parametrize("pair", [None, ProtocolId(1, 2), ProtocolId(99, 1)])
def test_strict_admission_precedes_fallback_and_identity_reads(pair: ProtocolId | None) -> None:
    model = replace(
        MODEL,
        identity=replace(MODEL.identity, require_listed_protocol_id=True, protocol_ids=frozenset({ProtocolId(1, 1)})),
    )
    identity = Identity(model)
    identity.observe_advertisement(frozenset() if pair is None else frozenset({pair}))
    with pytest.raises(ProtocolConflictError):
        _ = identity.current
    with pytest.raises(ProtocolConflictError):
        resolve_rules(model, None, None, pair)
    identity.advertisement(_advertising((1, 1)))
    assert identity.current.sku == model.sku


def _advertising(*ids: tuple[int, int]) -> dict[int, bytes]:
    """Manufacturer data as HA keys it: company 0x88vv (broadcast version vv), then magic, type u2be, code."""
    if not ids:
        return OLDER_LAMP
    return {0x8803 - n: bytes([0xEC, *protocol_type.to_bytes(2), code]) for n, (protocol_type, code) in enumerate(ids)}


def _identified(model: Model = BY_PROTOCOL) -> Identity:
    identity = Identity(model)
    identity.update({"firmware": "1.06.10", "hardware": "1.00.05"})
    return identity


def test_a_rule_on_the_protocol_id_waits_for_an_advertisement() -> None:
    identity = _identified()

    assert identity.missing == ["protocol ID (from its advertisement)"]


@pytest.mark.parametrize("sku", sorted(MODELS))
def test_listed_controllers_survive_an_incomplete_scan(sku: str) -> None:
    model = MODELS[sku]
    policy = model.identity
    for pair in policy.protocol_ids:
        prefixes = next((names for names, ids in policy.protocol_routes if pair in ids), policy.protocol_id_names)
        name = f"{(prefixes or ('ihoment_',))[0]}{sku}_ABCD"
        identity = Identity(model)
        identity.advertisement(_advertising(pair), name)
        if policy.queries_protocol and not policy.prefer_advertised_protocol_id:
            assert identity.protocol_id is None and identity.missing
            identity.update({"protocol_id": str(pair)})
        assert identity.protocol_id == pair
        identity.advertisement({}, name)
        assert identity.selection.effective == pair
        assert not identity.selection.unlisted


def _querying_lamp(*, prefer_advertisement: bool) -> Identity:
    policy = replace(
        BY_PROTOCOL.identity,
        protocol_ids=frozenset({LISTED}),
        require_listed_protocol_id=True,
        reads=(*BY_PROTOCOL.identity.reads, ConnectRead(Read.PROTOCOL_ID)),
        prefer_advertised_protocol_id=prefer_advertisement,
    )
    return _identified(replace(MODEL, identity=policy, rules=(_scene_rule(advertised_only=True),)))


def test_advertisement_can_supersede_the_same_id_learned_by_query() -> None:
    identity = _querying_lamp(prefer_advertisement=True)
    identity.advertisement(OLDER_LAMP)
    assert identity.missing == ["protocol ID"]
    identity.update({"protocol_id": str(LISTED)})
    queried = identity.needs_protocol_query and not identity.protocol_advertised
    assert not identity.missing and queried
    assert identity.current.scenes == OTHERWISE

    identity.advertisement(_advertising(LISTED))
    assert identity.current.scenes == ON_LISTED
    identity.advertisement({})
    identity.update({"protocol_id": str(UNLISTED)})
    assert identity.protocol_advertised and not identity.needs_protocol_query
    assert identity.protocol_id == LISTED


@pytest.mark.parametrize("ids", [(UNLISTED,), (LISTED, UNLISTED)])
def test_invalid_advertisement_cannot_be_masked_by_a_fallback_reply(ids) -> None:
    identity = _querying_lamp(prefer_advertisement=True)
    identity.update({"protocol_id": str(LISTED)})
    identity.advertisement(_advertising(*ids))
    with pytest.raises(ProtocolConflictError):
        _ = identity.current


def test_query_only_policy_ignores_conflicting_advertised_ids() -> None:
    identity = _querying_lamp(prefer_advertisement=False)
    identity.advertisement(_advertising(LISTED, UNLISTED))
    assert identity.missing == ["protocol ID"]
    identity.update({"protocol_id": str(LISTED)})
    assert identity.protocol_id == LISTED and not identity.protocol_advertised
    assert identity.current.scenes == OTHERWISE


def test_a_model_without_such_a_rule_does_not_wait() -> None:
    assert _identified(MODEL).missing == []


@pytest.mark.parametrize("require_pair", [False, True])
def test_pairless_named_record_only_delays_opted_in_models(require_pair: bool) -> None:
    model = replace(
        BY_PROTOCOL,
        identity=replace(BY_PROTOCOL.identity, protocol_id_names=("GBK_",), require_named_protocol_id=require_pair),
    )
    identity = _identified(model)
    identity.advertisement({0x8803: b"\xec"}, "GBK_test")
    assert identity.advertised is not require_pair
    identity.advertisement(_advertising(LISTED), "GBK_test")
    identity.advertisement({}, "GBK_test")
    assert identity.advertised and identity.protocol_id == LISTED
    original = _identified(model)
    original.advertisement({}, "ihoment_test")
    assert original.advertised and original.protocol_id is None


@pytest.mark.parametrize(
    ("advertised", "scenes"),
    [
        pytest.param((), OTHERWISE, id="older-lamp-advertises-none"),
        pytest.param((LISTED,), ON_LISTED, id="listed"),
        pytest.param((UNLISTED,), ON_LISTED, id="unlisted-works-as-newest-listed"),
    ],
)
def test_rules_follow_the_advertised_protocol_id(advertised, scenes) -> None:
    identity = _identified()
    identity.advertisement(_advertising(*advertised))

    assert identity.missing == []
    assert identity.current.scenes == scenes


def test_two_protocol_ids_at_once_refuse() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED, UNLISTED))

    with pytest.raises(ProtocolConflictError, match="10/1 and 11/1 at once"):
        _ = identity.current


def test_firmware_and_hardware_are_required_and_the_wifi_versions_are_not() -> None:
    identity = Identity(VIDEO_MODEL)
    identity.advertisement(STANDARD_LANGUAGE)
    assert identity.missing == ["firmware version", "hardware version"]
    assert identity.current == VIDEO_MODEL  # identity is still being read with the declared model

    identity.update({"firmware": "1.10.04", "hardware": "3.02.01"})

    assert identity.missing == []


def test_an_advertisement_without_manufacturer_data_is_an_older_lamp() -> None:
    identity = _identified()
    assert identity.current == BY_PROTOCOL  # identity is still being read with the declared model

    identity.advertisement({})

    assert identity.missing == []
    assert identity.current.scenes == OTHERWISE


def test_a_protocol_id_counts_only_under_the_names_the_model_reads_it_under() -> None:
    model = replace(BY_PROTOCOL, identity=replace(BY_PROTOCOL.identity, protocol_id_names=("GBK_",)))
    for name, scenes in (
        (f"ihoment_{MODEL.sku}_EEFF", OTHERWISE),
        (f"GBK_{MODEL.sku}_EEFF", ON_LISTED),
    ):
        identity = _identified(model)
        identity.advertisement(_advertising(LISTED), name)
        assert identity.current.scenes == scenes, name


def test_a_known_protocol_id_is_not_forgotten() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED))
    identity.advertisement(OLDER_LAMP)

    assert identity.current.scenes == ON_LISTED


def test_a_conflict_is_never_mistaken_for_unknown_identity() -> None:
    identity = _identified()
    identity.advertisement(_advertising(LISTED, UNLISTED))

    with pytest.raises(ProtocolConflictError):
        _ = identity.current


def test_a_version_the_lamp_has_not_reported_holds_no_condition() -> None:
    identity = Identity(VIDEO_MODEL)
    identity.update({"firmware": "1.10.04", "hardware": "3.02.01"})
    identity.advertisement(STANDARD_LANGUAGE)

    assert identity.current.video is not None
    assert identity.current.video.registers == frozenset()  # they need the Wi-Fi versions
    identity.update(WIFI)
    assert identity.current.video is not None
    assert identity.current.video.registers  # offered once the lamp reports them


def test_a_model_counting_installed_lights_waits_for_the_count() -> None:
    counted = replace(
        MODEL,
        geometry=Geometry(SectionLayout(per_section=2, max_sections=10), lights=20),
        identity=replace(MODEL.identity, reads=(*MODEL.identity.reads, ConnectRead(Read.PHYSICAL_IC_COUNT))),
    )
    identity = _identified(counted)
    assert identity.missing == ["installed light count"]
    identity.update({"physical_ic_count": "12"})
    assert identity.missing == []
    assert identity.current.lights == 12
