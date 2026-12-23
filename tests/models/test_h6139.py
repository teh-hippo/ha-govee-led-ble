from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_COMBINED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.models import whole_light
from custom_components.ha_govee_led_ble.models.h613b import MODEL as H613B
from custom_components.ha_govee_led_ble.models.h6138 import MODEL as H6138
from custom_components.ha_govee_led_ble.models.h6139 import MODEL
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import EffectKind, ProtocolId, Transfer, resolve
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import early_uploads, uploads, xor_checksum
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    MusicIntent,
    PutBack,
    frames,
    steps,
)
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys

TYPE_39 = ProtocolId(10, 1)
LONGER_STRIPS = [MODELS[sku] for sku in ("H613C", "H613D", "H613E")]


def _packet(prefix: str) -> bytes:
    data = bytes.fromhex(prefix).ljust(19, b"\x00")
    return data + bytes((xor_checksum(data),))


@pytest.mark.parametrize(
    ("name", "expected"),
    [("GBK_H6139_EEFF", frozenset({TYPE_39})), ("ihoment_H6139_EEFF", frozenset()), ("Govee_H6139_EEFF", frozenset())],
)
def test_only_a_gbk_name_reads_the_advertised_protocol_id(name: str, expected: frozenset[ProtocolId]) -> None:
    identity = Identity(MODEL)
    identity.observe_advertisement(frozenset({TYPE_39}), name)

    assert identity.protocol_ids == expected


@pytest.mark.parametrize(
    "protocol_id",
    [None, TYPE_39, ProtocolId(10, 2)],
    ids=["original", "10-1", "10-2"],
)
@pytest.mark.parametrize("declared", [H6138, MODEL, H613B, *LONGER_STRIPS], ids=lambda model: model.sku)
def test_product_type_chooses_brightness_scale_and_colour_writer(declared, protocol_id: ProtocolId | None) -> None:
    identity = Identity(declared)
    identity.update({"firmware": "1.07.00", "hardware": "1.00.00"})
    name = f"ihoment_{declared.sku}_EEFF" if protocol_id is None else f"GBK_{declared.sku}_EEFF"
    pair = ProtocolId(65535, 255) if protocol_id is None and declared in [H613B, *LONGER_STRIPS] else protocol_id
    identity.observe_advertisement(frozenset() if pair is None else frozenset({pair}), name)
    model = identity.current

    if protocol_id is None:
        brightness = "33 04 80"
        rgb = "33 05 02 12 34 56 00"
        kelvin = "33 05 02 ff ff ff 01 ff ee de"
    else:
        brightness = "33 04 32"
        rgb = "33 05 0d 12 34 56 00 00 00 00 00"
        kelvin = "33 05 0d ff ee de 15 7c ff ee de"

    assert frames(model, Brightness(50)) == [_packet(brightness)]
    assert frames(model, Colour((0x12, 0x34, 0x56))) == [_packet(rgb)]
    assert frames(model, ColourTemp(5500)) == [_packet(kelvin)]


@pytest.mark.parametrize(
    ("protocol_id", "transfer"),
    [(None, Transfer.EARLY), (TYPE_39, Transfer.BYTE_INDEX)],
)
def test_palette_diy_transfer_follows_protocol_type(protocol_id: ProtocolId | None, transfer: Transfer) -> None:
    assert resolve(MODEL, "1.07.00", "1.00.00", protocol_id).effects[EffectKind.PALETTE].transfer is transfer


def test_one_strip_can_drop_palette_uploads_without_changing_its_sibling() -> None:
    changed = replace(MODEL, rules=tuple(rule for rule in MODEL.rules if rule is not whole_light.palette_transfer))
    strip = resolve(changed, "1.07.00", "1.00.00", TYPE_39)
    sibling = resolve(H6138, "1.07.00", "1.00.00", TYPE_39)
    assert EffectKind.PALETTE not in strip.effects
    assert sibling.effects[EffectKind.PALETTE].transfer is Transfer.BYTE_INDEX
    assert frames(strip, Brightness(50)) == frames(sibling, Brightness(50))


@pytest.mark.parametrize(
    ("firmware", "protocol_id", "selector"),
    [("1.02.99", None, "33 05 03 00 63"), ("1.03.00", None, "33 05 0e 00 63"), ("1.02.99", TYPE_39, "33 05 13 00 63")],
)
def test_music_selector_follows_product_type_and_firmware(
    firmware: str, protocol_id: ProtocolId | None, selector: str
) -> None:
    model = resolve(MODEL, firmware, "1.00.00", protocol_id)

    assert frames(model, MusicIntent("dynamic", sensitivity=99))[-1][:5] == bytes.fromhex(selector)


@pytest.mark.parametrize(
    ("protocol_id", "prefix", "colour"),
    [
        (None, "aa 05 02 12 34 56 00", (0x12, 0x34, 0x56)),
        (None, "aa 05 02 ff ff ff 01 ff ee de", 5500),
        (TYPE_39, "aa 05 0d 12 34 56 00 00 00 00 00", (0x12, 0x34, 0x56)),
        (TYPE_39, "aa 05 0d ff ee de 15 7c ff ee de", 5500),
    ],
)
@pytest.mark.parametrize("declared", [MODEL, H613B, *LONGER_STRIPS], ids=lambda model: model.sku)
def test_colour_reply_layout_follows_product_type(
    declared, protocol_id: ProtocolId | None, prefix: str, colour: object
) -> None:
    reply = decode(resolve(declared, "1.07.00", "1.00.00", protocol_id), _packet(prefix))

    assert isinstance(reply, Reply)
    assert reply.fields[("colour", 1)] == colour


@pytest.mark.parametrize(("flag", "raw", "expected"), [(0, 37, 37), (1, 100, 99), (0, 255, 99)])
def test_single_music_reply_clamps_sensitivity_without_changing_mode(flag: int, raw: int, expected: int) -> None:
    model = resolve(MODEL, "1.02.99", "1.00.00")
    frame = _packet(f"aa 05 03 {flag:02x} {raw:02x} 12 34 56")
    notify = parse(schema_root(model.schema).Notify, frame, model.segments, model.status.segment_group_size)
    assert notify.body.body.mode_body.sensitivity == expected
    reply = decode(model, frame)

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 0)


@pytest.mark.parametrize(("body", "expected"), [("01 25 12 34 56", "01 25 12 34 56"), ("00 2a", "00 2a")])
@pytest.mark.parametrize("lamp", ["H6139"], indirect=True)
def test_single_music_snapshot_restores_observed_settings_not_saved_defaults(listening_device, body, expected) -> None:
    device, notify = listening_device
    device.identity.observe_advertisement(frozenset(), "ihoment_H6139_EEFF")
    device.identity.update({"firmware": "1.02.99", "hardware": "1.00.00"})
    model = device.identity.current
    # The second observation supersedes a fixed colour, even when the new reply has no RGB.
    notify(_packet("aa 05 03 01 07 98 76 54"))
    notify(_packet(f"aa 05 03 {body}"))
    snapshot = device.snapshot()
    assert snapshot is not None
    saved = MusicIntent("dynamic", sensitivity=88, colour=(90, 80, 70))
    restore = steps(model, PutBack(snapshot), device.state.reported, lambda _: saved)
    assert [frame for intent in restore for frame in frames(model, intent)] == [_packet(f"33 05 03 {expected}")]
    assert device.state.reported("mode") == ("music", 0)

    device.identity.update({"firmware": "1.03.00"})
    assert device.snapshot() is None  # the previous selector does not establish a mode on this controller
    notify(_packet("aa 05 0e 00 07 00"))
    assert device.state.reported("mode") == ("music", 0)
    styled = device.snapshot()
    assert styled is not None and styled.effect == MusicIntent("dynamic", sensitivity=7, auto_colour=True)
    device.identity.update({"firmware": "1.02.99"})
    # Another selector reporting the same mode number must not reuse the previous detail.
    notify(_packet("aa 05 0e 00 07 00"))
    assert device.snapshot() is None
    notify(_packet("aa 05 02 12 34 56 00"))
    notify(_packet("aa 05 0e 00 07 00"))
    assert device.snapshot() is None


@pytest.mark.parametrize("pair", [None, TYPE_39, ProtocolId(10, 2)])
@pytest.mark.parametrize("destination", [1, 37, 240])
@pytest.mark.parametrize("combined", [False, True])
@pytest.mark.parametrize("declared", [H6138, MODEL, H613B, *LONGER_STRIPS], ids=lambda model: model.sku)
def test_new_palette_effect_upload_precedes_its_authored_start(declared, pair, destination, combined) -> None:
    model = resolve(declared, "1.07.02", "1.00.01", pair)
    family = {"family": 0, "variant": 0}
    shape = {"kind": PALETTE_COMBINED_KIND, "effects": [family]} if combined else {"kind": PALETTE_KIND, **family}
    compiled = compile_content(model, {**shape, "speed": 50, "palette": [[255, 0, 0]]}, diy_code=destination)
    sent = frames(model, compiled.intent)
    family_byte = 255 if combined else 0
    if pair is None:
        [(end, body)] = early_uploads(sent)
        assert sent[0][:2] == bytes.fromhex("a1 02")
        assert body[:2] == bytes([0xFE, family_byte])
    else:
        [(end, body)] = uploads(sent)
        assert body[2:4] == bytes([4, family_byte])
    assert sent[end + 1 :] == [_packet(f"33 05 0a {destination:02x} 00")]
    prefix = "a1 02" if pair is None else "a3 04"
    key = ("ack", *bytes.fromhex(prefix))
    assert reply_keys(model, sent[: end + 1]) == [None] * end + [key]
    assert decode(model, _packet(f"{prefix} 01")) == Ack(key, False)
    assert decode(model, _packet(f"{prefix} 00")) == Ack(key, True)
