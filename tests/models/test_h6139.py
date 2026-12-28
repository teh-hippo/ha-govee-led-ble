from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import PALETTE_COMBINED_KIND, PALETTE_KIND
from custom_components.ha_govee_led_ble.models.effects import EffectKind
from custom_components.ha_govee_led_ble.models.identity import Decision, NameChosen, ProtocolRules
from custom_components.ha_govee_led_ble.models.product import Design, Product, Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.advertisement import ProtocolId
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import Transfer, counted_uploads, uploads, xor_checksum
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Colour,
    ColourTemp,
    MusicIntent,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.identified import resolve_for

TYPE_39 = ProtocolId(10, 1)
MODEL = MODELS["H6139"]
H6138 = MODELS["H6138"]
H613B = MODELS["H613B"]
LONGER_STRIPS = [MODELS[sku] for sku in ("H613C", "H613D", "H613E")]


# H613B to H613E list this ID for the controller H6138 and H6139 run when their name chooses it.
NAME_CHOSEN_CONTROLLER_ID = ProtocolId(0xFFFF, 0xFF)


def _strip(product: Product, pair: ProtocolId | None, firmware: str = "1.07.00", hardware: str = "1.00.00") -> Resolved:
    """`None` asks for the name-chosen controller, reached by name or by the ID the lamp lists for it."""
    if pair is None and not product.name_chosen:
        pair = NAME_CHOSEN_CONTROLLER_ID
    return resolve_for(product, firmware=firmware, hardware=hardware, protocol=str(pair) if pair else None)


def _packet(prefix: str) -> bytes:
    data = bytes.fromhex(prefix).ljust(19, b"\x00")
    return data + bytes((xor_checksum(data),))


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("GBK_H6139_EEFF", ProtocolRules(TYPE_39, "10/1")),
        ("ihoment_H6139_EEFF", NameChosen()),
        ("Govee_H6139_EEFF", NameChosen()),
    ],
)
def test_only_a_gbk_name_reads_the_advertised_protocol_id(name: str, expected: Decision) -> None:
    identity = Identity(MODEL)
    identity.observe(TYPE_39, name)

    assert identity.decision == expected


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
    identity.observe(pair, name)
    identity.settle()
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
    [(None, Transfer.COUNTED), (TYPE_39, Transfer.BYTE_INDEX)],
)
def test_palette_diy_transfer_follows_protocol_type(protocol_id: ProtocolId | None, transfer: Transfer) -> None:
    assert _strip(MODEL, protocol_id).effects[EffectKind.PALETTE].transfer is transfer


def test_one_strip_can_drop_palette_uploads_without_changing_its_sibling() -> None:
    def without_palette(unit, spec, via, read):
        for item in MODEL.describe(unit, spec, via, read):
            if not isinstance(item, Design) or EffectKind.PALETTE not in item.kinds:
                yield item

    strip = _strip(replace(MODEL, describe=without_palette), TYPE_39)
    sibling = _strip(H6138, TYPE_39)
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
    model = _strip(MODEL, protocol_id, firmware)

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
    reply = decode(_strip(declared, protocol_id), _packet(prefix))

    assert isinstance(reply, Reply)
    assert reply.fields[("colour", 1)] == colour


@pytest.mark.parametrize(("flag", "raw"), [(0, 37), (1, 100), (0, 255)])
def test_single_music_reply_preserves_unsigned_sensitivity(flag: int, raw: int) -> None:
    model = _strip(MODEL, None, "1.02.99")
    frame = _packet(f"aa 05 03 {flag:02x} {raw:02x} 12 34 56")
    notify = parse(schema_root(model.schema).Notify, frame, model.segments, model.status.segment_group_size)
    assert notify.body.body.mode_body.sensitivity == raw
    reply = decode(model, frame)

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 0)
    assert reply.inline_music is not None and reply.inline_music.sensitivity == raw
    assert reply.inline_music.colour == ((0x12, 0x34, 0x56) if flag else None)


@pytest.mark.parametrize("pair", [None, TYPE_39, ProtocolId(10, 2)])
@pytest.mark.parametrize("destination", [1, 37, 240])
@pytest.mark.parametrize("combined", [False, True])
@pytest.mark.parametrize("declared", [H6138, MODEL, H613B, *LONGER_STRIPS], ids=lambda model: model.sku)
def test_new_palette_effect_upload_precedes_its_authored_start(declared, pair, destination, combined) -> None:
    model = _strip(declared, pair, "1.07.02", "1.00.01")
    family = {"family": 0, "variant": 0}
    shape = {"kind": PALETTE_COMBINED_KIND, "effects": [family]} if combined else {"kind": PALETTE_KIND, **family}
    compiled = compile_content(model, {**shape, "speed": 50, "palette": [[255, 0, 0]]}, diy_code=destination)
    sent = frames(model, compiled.intent)
    family_byte = 255 if combined else 0
    if pair is None:
        [(end, body)] = counted_uploads(sent)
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
