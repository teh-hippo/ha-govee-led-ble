"""Outdoor string settings and upload routes exercised with a synthetic lamp."""

import asyncio
from dataclasses import replace
from typing import Any

import pytest
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er

from custom_components.ha_govee_led_ble.const import CONF_CONNECTION_MODE, CONNECTION_MODE_HOLD, DOMAIN, address_id
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.effects.content import Item
from custom_components.ha_govee_led_ble.effects.templates import layered_template
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h7046.drawing import DRAWING
from custom_components.ha_govee_led_ble.models.h7046.palette import set_speed
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Register
from custom_components.ha_govee_led_ble.protocol.transport import uploads, word_indexed_uploads
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    AuthoredUpload,
    Colour,
    MusicIntent,
    PaletteDiy,
    PutBack,
    RunAction,
    Scene,
    SegmentColour,
    SetRegister,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.status import Ack, decode
from custom_components.ha_govee_led_ble.studio import Studio
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from custom_components.ha_govee_led_ble.studio.saved import Keep
from tests.conftest import call, govee_entry
from tests.fake_lamp import ADDRESS, BYTE_INDEX_UPLOAD_PREFIX, FINAL_BYTE_INDEX, Domain, frame, heard, lamp_for
from tests.identified import resolve_for
from tests.studio_client import apply_custom_effect, live, saved, ws

LAMP_SKU = "H7020"


@pytest.mark.parametrize(
    ("lamp", "orders"),
    [
        ("H7020", ("1715171517", "1517151715")),
        ("H7029", ("17151715", "15171517")),
        ("H705A", ("1517151715", "1517151715")),
    ],
    indirect=["lamp"],
)
async def test_spin_editor_defaults(setup_entry, lamp, orders) -> None:
    model = (await setup_entry(lamp.speaks.model.sku)).runtime_data.resolved
    palette = bytes.fromhex("07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff")
    for preset, order in enumerate(orders, 17):
        packets = frames(model, compile_content(model, layered_template(model, preset)).intent)
        _, body = next(uploads(packets))
        movements = [layer[:3] for layer in body.split(palette)[1:]]
        assert movements == [bytes((flag, 0, 248)) for flag in bytes.fromhex(order)]


@pytest.mark.parametrize("sku", ["H7020", "H7029", "H705A", "H705F"])
def test_spin_editor_sets_every_layer_and_keeps_its_directions(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    for preset in (17, 18):
        draft = layered_template(model, preset)
        _, untouched = next(uploads(frames(model, compile_content(model, draft).intent)))
        draft["grouped"].update(palettes=[[[1, 2, 3], [4, 5, 6]]], value=160)
        _, body = next(uploads(frames(model, compile_content(model, draft).intent)))
        palette = bytes.fromhex("02 010203 040506")
        before = [
            layer[:3]
            for layer in untouched.split(bytes.fromhex("07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff"))[1:]
        ]
        assert [layer[:3] for layer in body.split(palette)[1:]] == [bytes((flag, 0, 160)) for flag, _, _ in before]
        draft["grouped"]["value"] = 251
        with pytest.raises(EffectError, match="150 to 250"):
            compile_content(model, draft)
        for palettes, error in (
            ([[[1, 2, 3]], [[1, 2, 3]]], "one template colour group"),
            ([[]], "1 to 8 colours"),
            ([[[1, 2, 3]] * 9], "1 to 8 colours"),
        ):
            draft["grouped"].update(palettes=palettes, value=160)
            with pytest.raises(EffectError, match=error):
                compile_content(model, draft)


@pytest.mark.parametrize("sku", ["H7020", "H7029"])
def test_ribbon_starts_in_the_editor_colours_and_speed(sku: str) -> None:
    model = resolve_for(MODELS[sku])
    draft = layered_template(model, 19)
    rainbow = "07 ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff 8b00ff"
    _, body = next(uploads(frames(model, compile_content(model, draft).intent)))
    assert body[4:] == bytes.fromhex(
        f"32 00 020a05 02 02 ff1900ca0000 ff1900ca0000 02 ca 0a {rainbow} 000080 000000 04"
        f"2c 00 000001 00 01 c47400ca1414 00 ca 0a {rainbow} 000080 000080 01 0000"
    )
    draft["grouped"].update(palettes=[[[9, 9, 9]]], value=253)
    _, body = next(uploads(frames(model, compile_content(model, draft).intent)))
    assert body.count(bytes.fromhex("fd 0a 01 090909")) == 2


@pytest.mark.parametrize("lamp", ["H705A"], indirect=True)
async def test_rejected_manual_count_does_not_replace_geometry(setup_entry, lamp, monkeypatch) -> None:
    entry = await setup_entry("H705A", options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    original = lamp.handle

    def echo_count(client, data):
        if data[:2] == b"\x33\x0f":
            client.notify(data)
        else:
            original(client, data)

    monkeypatch.setattr(lamp, "handle", echo_count)
    with pytest.raises(RejectedError):
        await entry.runtime_data.device.submit(SetRegister(Register.CONFIGURED_STRINGS, 9))
    assert entry.runtime_data.resolved.lights == 36
    assert entry.runtime_data.resolved.segments == 9


@pytest.mark.parametrize("lamp", ["H705A", "H705F"], indirect=True)
@pytest.mark.parametrize("count", [0, 3, 4])
async def test_only_complete_sections_request_pages(setup_entry, lamp, count) -> None:
    lamp.versions[Domain.physical_ic_count] = count.to_bytes(2)
    entry = await setup_entry(lamp.speaks.model.sku, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    assert entry.runtime_data.resolved.lights == (count or lamp.speaks.lights)
    assert [packet[2] for packet in lamp.written if packet[:2] == b"\xaa\xa5"] == ([1] if count == 4 else [])
    if count < 4:
        mark = len(lamp.written)
        with pytest.raises(ValueError, match="complete section"):
            await entry.runtime_data.device.submit(SegmentColour((((1,), (12, 34, 56)),)))
        assert not lamp.written[mark:]


@pytest.mark.parametrize("lamp", [replace(lamp_for(sku), lights=120) for sku in ("H705A", "H705F")], indirect=True)
async def test_reported_length_can_exceed_configurable_strings(setup_entry, lamp) -> None:
    entry = await setup_entry(lamp.speaks.model.sku, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    model = entry.runtime_data.resolved
    assert (model.lights, model.segments) == (120, 30)
    assert frame(0xAA, 0xA5, 8) in lamp.written
    with pytest.raises(ValueError, match="does not accept 10"):
        frames(model, SetRegister(Register.CONFIGURED_STRINGS, 10))


@pytest.mark.parametrize("lamp", [replace(lamp_for("H705A"), lights=35)], indirect=True)
async def test_manual_installation_uses_physical_lights_not_colour_sections(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H705A", options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    select = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{address_id(ADDRESS)}_configured_strings")
    assert select is not None and hass.states.get(select).state == "2"
    assert entry.runtime_data.resolved.segments == 8
    lamp.clients[-1].notify(frame(0xEE, 0x21, 0, 72, 6))
    assert entry.runtime_data.resolved.lights == 35
    with pytest.raises(ValueError, match="cannot refresh installation"):
        frames(entry.runtime_data.resolved, RunAction("refresh_installation"))
    await call(hass, select, "select_option", domain="select", option="2")
    assert not any(packet[:2] == b"\x33\x0f" for packet in lamp.written)
    mark = len(lamp.written)
    await call(hass, select, "select_option", domain="select", option="9")
    assert entry.runtime_data.resolved.lights == 108
    assert entry.runtime_data.resolved.segments == 27
    assert frame(0x33, 0x0F, 9) in lamp.written[mark:]
    assert not any(packet[:2] == b"\xaa\x0f" for packet in lamp.written)
    assert [packet[2] for packet in lamp.written[mark:] if packet[:2] == b"\xaa\xa5"] == list(range(1, 8))


@pytest.mark.parametrize(
    "lamp", [replace(lamp_for("H705A"), advertised={0x8803: bytes.fromhex("ec000101")})], indirect=True
)
async def test_refresh_installation_reads_new_count_before_section_pages(hass, setup_entry, lamp) -> None:
    entry = await setup_entry("H705A", options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    button = er.async_get(hass).async_get_entity_id("button", DOMAIN, f"{address_id(ADDRESS)}_refresh_installation")
    assert button is not None
    with pytest.raises(ValueError, match="no configured strings setting"):
        frames(entry.runtime_data.resolved, SetRegister(Register.CONFIGURED_STRINGS, 1))
    lamp.versions[Domain.physical_ic_count] = (12).to_bytes(2)
    lamp.segments = lamp.segments[:3]
    mark = len(lamp.written)
    await call(hass, button, "press", domain="button")
    assert lamp.written[mark:] == [frame(0x33, 0x42), frame(0xAA, 0x40), frame(0xAA, 0xA5, 1)]
    assert entry.runtime_data.resolved.segments == 3
    lamp.clients[-1].notify(frame(0xEE, 0x21, 0, 72, 6))
    assert entry.runtime_data.resolved.lights == 72
    assert entry.runtime_data.resolved.segments == 18
    assert frames(entry.runtime_data.resolved, Colour((1, 2, 3)))[0][12:16] == bytes.fromhex("ffff0300")


@pytest.mark.parametrize("lamp", ["H7029"], indirect=True)
async def test_mixed_length_strings_use_reported_bulbs_and_four_layer_spin(setup_entry, lamp) -> None:
    lamp.configured_strings = 23
    lamp.segments = (lamp.segments * 3)[:23]
    model = (await setup_entry("H7029")).runtime_data.resolved
    assert model.music is None and catalogue(model)["music"] is None
    assert model.segments == 23
    assert frames(model, SetRegister(Register.CONFIGURED_STRINGS, 16)) == [frame(0x33, 0x0F, 16)]
    with pytest.raises(ValueError, match="does not accept 12"):
        frames(model, SetRegister(Register.CONFIGURED_STRINGS, 12))
    assert frames(model, Colour((1, 2, 3)))[0][12:16] == bytes.fromhex("ffff7f00")
    packets = frames(model, compile_content(model, layered_template(model, 17)).intent)
    assert packets[0][4:6] == bytes.fromhex("0204")
    assert packets[-1][:5] == bytes.fromhex("330504fe01")


@pytest.mark.parametrize("lamp", ["H7029"], indirect=True)
@pytest.mark.parametrize(("reported", "lights"), [(1, 8), (17, 17)])
async def test_bulb_count_select_offers_shipped_sets_and_lays_out_the_reported_count(
    hass, setup_entry, lamp, reported, lights
) -> None:
    lamp.configured_strings = reported
    entry = await setup_entry("H7029", options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    select = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{address_id(ADDRESS)}_bulb_count")
    assert select is not None and hass.states.get(select).state == "unknown"
    assert hass.states.get(select).attributes["options"] == ["8", "16", "23", "24"]
    assert entry.runtime_data.resolved.segments == lights
    lamp.segments *= 3
    mark = len(lamp.written)
    assert (await call(hass, select, "select_option", domain="select", option="24")).state == "24"
    assert frame(0x33, 0x0F, 24) in lamp.written[mark:]
    assert entry.runtime_data.resolved.segments == 24


@pytest.mark.parametrize(("sku", "reported", "lights"), [("H7020", 3, 45), ("H7020", 9, 56), ("H7025", 2, 30)])
def test_strings_lay_out_fifteen_bulbs_for_any_reported_count(sku: str, reported: int, lights: int) -> None:
    model = resolve_for(MODELS[sku], configured_strings=reported)
    assert (model.lights, model.segments, model.colour_pieces) == (lights, lights, lights)


@pytest.mark.parametrize("lamp", ["H7025"], indirect=True)
async def test_second_string_is_read_before_its_sections(hass, setup_entry, lamp) -> None:
    lamp.configured_strings = 2
    lamp.segments *= 2
    entry = await setup_entry("H7025", options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    assert entry.runtime_data.resolved.segments == 30
    asked = [packet[:2] for packet in lamp.written]
    assert asked.index(bytes.fromhex("aa0f")) < asked.index(bytes.fromhex("ac03"))
    await entry.runtime_data.device.submit(SegmentColour((((30,), (1, 2, 3)),)))
    assert lamp.segments[29][1] == (1, 2, 3)
    select = er.async_get(hass).async_get_entity_id("select", DOMAIN, f"{address_id(ADDRESS)}_configured_strings")
    assert (await call(hass, select, "select_option", domain="select", option="1")).state == "1"
    assert frame(0x33, 0x0F, 1) in lamp.written
    assert entry.runtime_data.resolved.segments == 15


@pytest.mark.parametrize("lamp", ["H7025"], indirect=True)
async def test_bulb_ack_checks_status_after_prefix_before_activation(setup_entry, lamp) -> None:
    entry = await setup_entry("H7025")
    model = entry.runtime_data.resolved
    device = entry.runtime_data.device
    intent = compile_content(model, _saved_bulb(16, 3, secondary=[[1, 2, 3]]).content, diy_code=23).intent
    for prefix, status in ((0, 1), (0x10, 0)):
        ack = decode(model, frame(BYTE_INDEX_UPLOAD_PREFIX, 0x58, prefix, status))
        assert isinstance(ack, Ack) and ack.ok == (status == 0)
        lamp.upload_ack_prefix = prefix
        lamp.uploads = "refused" if status else "accepted"
        lamp.written.clear()
        if status:
            with pytest.raises(RejectedError):
                await device.submit(intent)
        else:
            assert await device.submit(intent)
        assert any(packet[:2] == bytes((BYTE_INDEX_UPLOAD_PREFIX, FINAL_BYTE_INDEX)) for packet in lamp.written)
        activations = [packet[:5] for packet in lamp.written if packet[:3] == bytes.fromhex("33050a")]
        assert activations == ([] if status else [bytes.fromhex("33050a1700")])


def test_studio_offers_bulb_settings() -> None:
    effects = catalogue(lamp_for("H7025").model)["palette"]["effects"]
    offered = {
        item["family"]: [
            (s["name"], s["min"], s["max"], s["default"], len(s.get("options", []))) for s in item["settings"]
        ]
        for item in effects
        if "settings" in item
    }
    assert offered == {
        12: [("quantity", 1, 10, 5, 0)],
        13: [("spray_width", 1, 5, 3, 0), ("spray_gap", 2, 5, 3, 0)],
        14: [("direction", 1, 2, 1, 2)],
        15: [("density", 0, 2, 1, 3)],
        17: [("direction", 1, 2, 1, 2)],
    }


@pytest.mark.parametrize("family", [14, 17])
@pytest.mark.parametrize(("style", "minimum"), [(0, 1), (1, 2)])
def test_bulb_palette_variant_bounds(family: int, style: int, minimum: int) -> None:
    model = lamp_for("H7025").model
    option = next(item for item in catalogue(model)["palette"]["effects"] if item["family"] == family)
    entry = next(item for item in option["styles"] if item["style"] == style)
    assert entry.get("palette_min", option["palette_min"]) == minimum
    content = {"kind": "palette", "family": family, "style": style, "speed": 0}
    for size in (minimum, 8):
        assert frames(model, compile_content(model, {**content, "palette": [[1, 2, 3]] * size}, diy_code=23).intent)
    for size in (minimum - 1, 9):
        with pytest.raises(EffectError, match="palette must contain"):
            compile_content(model, {**content, "palette": [[1, 2, 3]] * size}, diy_code=23)


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
async def test_h7046_restores_the_three_colours_of_each_bulb(hass, lamp) -> None:
    red, green, blue = (255, 0, 0), (0, 255, 0), (0, 0, 255)
    lamp.power, lamp.mode = True, bytes((0x15, 1, 0, 0))
    lamp.segments = [(100, red)] * 20
    lamp.lower_colours = {2: (green, blue), 19: (green, blue)}
    device = heard(Device(hass, ADDRESS, MODELS["H7046"]))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        snapshot = device.static_snapshot()
        assert snapshot is not None
        assert await device.submit(SegmentColour(((tuple(range(1, 21)), blue),)))
        assert not lamp.lower_colours
        lamp.written.clear()
        assert await device.submit(PutBack(snapshot))
        assert frame(0x33, 5, 0x15, 5, *red, *green, *blue, 0x04, 0x00, 0x08) in lamp.written
        assert lamp.segments == [(100, red)] * 20
        assert lamp.lower_colours == {2: (green, blue), 19: (green, blue)}
        device.state.delivered({("colour", 3): red})
        unconfirmed = device.state.baseline
        assert unconfirmed is not None
        assert ("gradient", 3) not in unconfirmed and ("gradient", 20) in unconfirmed
    finally:
        await device.link.release()


def test_h7046_canvas_takes_one_or_three_colours_for_each_bulb() -> None:
    model = lamp_for("H7046").model
    assert catalogue(model)["bulb_colours"] is True
    red, green, blue = [255, 0, 0], [0, 255, 0], [0, 0, 255]
    segments = [[red, green, blue], red, [red, red, red], *[None] * 16, [red, green, blue]]
    content = {"kind": "static_rgb", "segments": segments, "rgb_scale": 100}
    assert frames(model, compile_content(model, content).intent) == [
        frame(0x33, 5, 0x15, 5, *red, *green, *blue, 0x01, 0x00, 0x08),
        frame(0x33, 5, 0x15, 1, *red, 0, 0, 0, 0, 0, 0x06),
    ]
    dimmed = compile_content(model, {**content, "rgb_scale": 50}).intent
    assert frames(model, dimmed)[0][4:13] == bytes((128, 0, 0, 0, 128, 0, 0, 0, 128))
    with pytest.raises(EffectError, match="one colour or 3"):
        compile_content(model, {**content, "segments": [[red, green], *[None] * 19]})
    plain = lamp_for("H617A").model
    assert "bulb_colours" not in catalogue(plain)
    with pytest.raises(EffectError, match="takes one colour"):
        compile_content(plain, {**content, "segments": [[red, green, blue], *[None] * (plain.segments - 1)]})


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
async def test_saved_bulb_colours_stay_named_until_a_lower_colour_changes(
    hass, setup_entry, lamp, hass_ws_client
) -> None:
    lamp.power = True
    entry = await setup_entry("H7046")
    entity = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    light = next(item.entity_id for item in entity if item.domain == "light")
    colours = [[255, 0, 0], [0, 255, 0], [0, 0, 255]]
    client = await hass_ws_client(hass)
    item = await saved(
        client, "Bulb blend", {"kind": "static_rgb", "segments": [colours, *[None] * 19], "rgb_scale": 100}
    )
    await apply_custom_effect(hass, light, effect_id=item["id"])
    assert hass.states.get(light).attributes["effect"] == "Bulb blend"
    await entry.runtime_data.async_refresh()
    assert hass.states.get(light).attributes["effect"] == "Bulb blend"
    lamp.lower_colours[0] = ((0, 255, 0), (9, 9, 9))
    lamp.clients[-1].lost(lamp.clients[-1])
    await entry.runtime_data.async_refresh()
    assert hass.states.get(light).attributes["effect"] == "off"


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
async def test_linked_bulb_designs_follow_library_on_live_and_apply(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(lamp.speaks.model.sku)
    model = entry.runtime_data.resolved
    client = await hass_ws_client(hass)
    child = {"kind": "palette", "family": 114, "style": 0, "speed": 0, "palette": [[1, 2, 3], [4, 5, 6]]}
    design = await saved(client, "Ocean", child)
    group = {"bulbs": [1, 2], "design_id": design["id"]}
    effect = await saved(client, "Garden", {"kind": "grouped", "groups": [group]})
    revised = {**child, "palette": [[91, 62, 73], [1, 2, 3]]}
    update = await ws(
        client,
        "library/update",
        item_id=design["id"],
        expected_version=1,
        expected_updated_at=design["updated_at"],
        name="Ocean",
        content=revised,
    )
    assert update["success"], update
    changed = update["result"]["item"]
    assert any(item.get("design_ids") == [design["id"]] for item in update["result"]["library"]["items"])
    expected = {"kind": "grouped", "groups": [{"bulbs": [1, 2], "child": revised}]}
    intent = compile_content(model, expected, diy_code=23).intent
    assert isinstance(intent, AuthoredUpload)
    mark = len(lamp.written)
    preview = await live(client, entry, 1, effect["content"], diy_code=23)
    assert preview["success"], preview
    await hass.async_block_till_done(wait_background_tasks=True)
    assert intent.payload in next(word_indexed_uploads(lamp.written[mark:]))[1]
    mark = len(lamp.written)
    await apply_custom_effect(hass, f"light.govee_{model.sku.lower()}", effect="Garden", diy_destination=23)
    assert intent.payload in next(word_indexed_uploads(lamp.written[mark:]))[1]
    nested = await ws(
        client,
        "library/create",
        name="Nested",
        content={"kind": "grouped", "groups": [{"bulbs": [1], "design_id": effect["id"]}]},
    )
    assert nested["error"]["code"] == "invalid_format"
    invalid = await ws(
        client,
        "library/update",
        item_id=design["id"],
        expected_version=changed["version"],
        expected_updated_at=changed["updated_at"],
        name="Ocean",
        content=effect["content"],
    )
    assert invalid["error"]["code"] == "invalid_format"
    deleted = await ws(
        client,
        "library/delete",
        item_id=changed["id"],
        expected_version=changed["version"],
        expected_updated_at=changed["updated_at"],
    )
    assert deleted["success"]
    replacement = (await ws(client, "library/get", item_id=effect["id"]))["result"]["item"]
    assert replacement["version"] == 2
    plain = replacement["content"]["groups"][0]
    assert "design_id" not in plain and plain["bulbs"] == group["bulbs"]
    assert plain["child"]["palette"] == [[255, 214, 170]] * 2
    assert frames(model, compile_content(model, replacement["content"], diy_code=23).intent)


@pytest.mark.parametrize("lamp", ["H7046"], indirect=True)
async def test_deleting_a_design_keeps_what_the_open_effect_showed(hass, setup_entry, lamp, hass_ws_client) -> None:
    entry = await setup_entry(lamp.speaks.model.sku)
    client = await hass_ws_client(hass)
    palette = {"kind": "palette", "family": 114, "style": 0, "speed": 0, "palette": [[1, 2, 3], [4, 5, 6]]}
    design = (await ws(client, "library/create", name="Ocean", content=palette))["result"]["item"]
    linked = {"kind": "grouped", "groups": [{"bulbs": [1], "design_id": design["id"]}]}
    opened, other = [
        (await ws(client, "library/create", name=name, content=linked))["result"]["item"]
        for name in ("Patio", "Garden")
    ]
    revised = {**palette, "palette": [[7, 8, 9], [10, 11, 12]]}
    design = (
        await ws(
            client,
            "library/update",
            item_id=design["id"],
            expected_version=1,
            expected_updated_at=design["updated_at"],
            name="Ocean",
            content=revised,
        )
    )["result"]["item"]

    async def delete(version: int) -> dict[str, Any]:
        keep = {
            "config_entry_id": entry.entry_id,
            "item_id": opened["id"],
            "expected_version": version,
            "expected_updated_at": opened["updated_at"],
        }
        return await ws(
            client,
            "library/delete",
            item_id=design["id"],
            expected_version=design["version"],
            expected_updated_at=design["updated_at"],
            keep=keep,
        )

    assert (await delete(2))["error"]["code"] == "conflict"
    assert (await ws(client, "library/get", item_id=design["id"]))["success"]
    kept = (await delete(1))["result"]["kept"]
    stored = [(await ws(client, "library/get", item_id=item["id"]))["result"]["item"] for item in (opened, other)]
    assert kept == stored[0] and kept["version"] == 2
    assert kept["content"]["groups"] == [{"bulbs": [1], "child": design["content"]}]
    assert stored[1]["content"]["groups"][0]["child"]["palette"] == [[255, 214, 170]] * 2


async def test_a_design_edit_the_light_cannot_run_keeps_the_previous_design(hass) -> None:
    studio = Studio(hass)
    await studio.load()
    model = resolve_for(MODELS["H7046"], firmware="1.01.26", hardware="3.07.01", protocol="1/1")
    palette = {"kind": "palette", "family": 114, "style": 0, "speed": 0, "palette": [[1, 2, 3], [4, 5, 6]]}
    design = await studio.saved.create("Ocean", palette, None)
    content = {"kind": "grouped", "groups": [{"bulbs": [1], "design_id": design.id}]}
    effect = await studio.saved.create("Patio", content, None)
    before = studio.saved.compile(model, effect.content, 23).intent
    drawing = DRAWING.studio()["drawing"]["content"]
    await studio.saved.update(design.id, "Ocean", drawing, design.version, design.updated_at, None)
    assert studio.saved.compile(model, effect.content, 23).intent == before
    kept = await studio.saved.delete(
        design.id,
        design.version + 1,
        studio.library.get(design.id).updated_at,
        Keep(effect.id, 1, effect.updated_at, model),
    )
    assert kept is not None and studio.saved.compile(model, kept.content, 23).intent == before


def test_h7046_drawing_gate_applies_to_group_children() -> None:
    base = MODELS["H7046"]
    protocol_1_1 = resolve_for(base, firmware="1.01.26", hardware="3.07.01", protocol="1/1")
    assert "drawing" not in catalogue(protocol_1_1)
    for protocol in ("1/2", "1/3"):
        model = resolve_for(base, firmware="1.01.26", hardware="3.07.01", protocol=protocol)
        drawing = catalogue(model)["drawing"]["content"]
        drawing["layers"][0]["pixels"][54] = [255, 0, 0]
        intent = compile_content(model, drawing, diy_code=23).intent
        assert isinstance(intent, AuthoredUpload)
        assert intent.payload == bytes.fromhex("5affffff64000114000307000102ff0000003632640001d00700000000")
        assert frames(model, intent)[0][4:6] == b"\x58\x5a"
        grouped = {"kind": "grouped", "groups": [{"bulbs": [10], "child": drawing}]}
        assert frames(model, compile_content(model, grouped, diy_code=23).intent)[0][:7] == bytes.fromhex(
            "a40000 01 0300 62"
        )
        with pytest.raises(EffectError):
            compile_content(protocol_1_1, grouped, diy_code=23)


@pytest.mark.parametrize(
    ("family", "style", "options", "prefix"),
    [
        (103, 2, {}, "02320102"),
        (107, 3, {"secondary": [[7, 8, 9]]}, "03320107080903"),
        (111, 9, {}, "0a320903"),
        (114, 0, {}, "0c3201"),
        (121, 5, {}, "0e320005"),
        (50, 10, {"enabled": False}, "07320a00"),
        (51, 9, {"enabled": True}, "08320901"),
        (53, 0, {"enabled": True, "secondary": [[7, 8, 9]]}, "0d3201070809"),
        (54, 4, {"enabled": False, "secondary": [[7, 8, 9]]}, "09320400070809"),
    ],
)
def test_chromatic_palette_fields(family: int, style: int, options: dict[str, object], prefix: str) -> None:
    model = lamp_for("H7046").model
    content = {
        "kind": "palette",
        "family": family,
        "style": style,
        "speed": 50,
        "palette": [[1, 2, 3], [4, 5, 6]],
        **options,
    }
    packets = frames(model, compile_content(model, content, diy_code=23).intent)
    _, body = next(uploads(packets))
    assert body[2:].startswith(bytes.fromhex(f"58{prefix}02010203040506"))


def test_a_chromatic_scene_takes_one_speed() -> None:
    assert set_speed(bytes.fromhex("0b4e0007"), (55,)) == bytes.fromhex("0b370007")
    with pytest.raises(ValueError, match="unpack"):
        set_speed(bytes.fromhex("0b4e0007"), (55, 60))


@pytest.mark.parametrize(
    ("family", "options", "reason"),
    [
        (109, {"enabled": True}, "no switch"),
        (111, {"line_width": 2}, "no line width"),
        (109, {"secondary": [[7, 8, 9]]}, "no secondary"),
        (54, {"enabled": 1}, "true or false"),
        (54, {"secondary": []}, "one background colour"),
    ],
)
def test_chromatic_palettes_refuse_settings_they_do_not_have(family, options, reason) -> None:
    model = lamp_for("H7046").model
    assert model.palette is not None
    style = next(item for item in model.palette.families if item.code == family).substyles[0].code
    content = {"kind": "palette", "family": family, "style": style, "speed": 50, "palette": [[1, 2, 3]] * 2}
    with pytest.raises(EffectError, match=reason):
        compile_content(model, content | options, diy_code=23)


def test_chromatic_group_admission_and_child_bounds() -> None:
    model = lamp_for("H7046").model
    child = {"kind": "palette", "family": 114, "style": 0, "speed": 0, "palette": [[1, 2, 3], [4, 5, 6]]}
    content = {"kind": "grouped", "groups": [{"bulbs": [2], "child": child}]}
    intent = compile_content(model, content, diy_code=23).intent
    assert isinstance(intent, AuthoredUpload)
    assert intent.payload.endswith(bytes.fromhex("0c000102010203040506"))
    for groups, reason in (
        ([], "at least one"),
        ([{"child": child}], "bulb selection"),
        ([{"bulbs": [2], "child": content}], "palette or drawing"),
        ([{"bulbs": [11], "child": child}], "out of range"),
    ):
        with pytest.raises(EffectError, match=reason):
            compile_content(model, {"kind": "grouped", "groups": groups}, diy_code=23)
    with pytest.raises(EffectError):
        compile_content(lamp_for("H7025").model, child, diy_code=23)
    child["family"] = 115
    with pytest.raises(EffectError, match="bulb groups"):
        compile_content(model, content, diy_code=23)
    child["family"] = 104
    child["palette"] = [[1, 2, 3]] * 4
    with pytest.raises(EffectError, match="2 to 3"):
        compile_content(model, content, diy_code=23)


def test_dyeing_width_is_independent_of_direction() -> None:
    model = lamp_for("H7046").model
    content = {"kind": "palette", "family": 10, "style": 4, "speed": 50, "palette": [[1, 2, 3], [4, 5, 6]]}
    for options, width in (({}, 2), ({"line_width": 1}, 1), ({"line_width": 3}, 3)):
        intent = compile_content(model, {**content, **options}, diy_code=23).intent
        assert frames(model, intent)[0][4:].startswith(bytes.fromhex(f"580a3204{width:02x}02010203040506"))
    with pytest.raises(EffectError):
        compile_content(model, {**content, "line_width": 4}, diy_code=23)


def test_grouped_palette_reuses_child_settings() -> None:
    base = lamp_for("H7025").model
    model = lamp_for("H7046").model
    child = {"kind": "palette", "family": 110, "style": 3, "speed": 50, "palette": [[1, 2, 3], [4, 5, 6]]}
    assert catalogue(model)["grouped_positions"] == 10
    content = {"kind": "grouped", "groups": [{"bulbs": [1, 9], "child": child}]}
    compiled = compile_content(model, content, diy_code=23)
    assert isinstance(compiled.intent, AuthoredUpload)
    assert compiled.intent.payload == bytes.fromhex("00010201010a00000b000a32030202010203040506")
    packets = frames(model, compiled.intent)
    assert packets[0][:7] == bytes.fromhex("a40000 01 0200 62")
    assert packets[-1][:5] == bytes.fromhex("33050a1700")
    with pytest.raises(EffectError):
        compile_content(base, content, diy_code=23)


def _saved_bulb(family: int, style: int, **parameters) -> Item:
    return Item.new(
        "Lights",
        {
            "kind": "palette",
            "family": family,
            "style": style,
            "speed": 0,
            "palette": [[1, 2, 3], [4, 5, 6]],
            **parameters,
        },
    )


@pytest.mark.parametrize(
    ("item", "prefix"),
    [
        (_saved_bulb(12, 5, quantity=10), "0c000a"),
        (_saved_bulb(13, 2, spray_width=5, spray_gap=2), "0d00020502"),
        (_saved_bulb(14, 1, direction=2), "0e000201"),
        (_saved_bulb(15, 1, density=0), "0f0000"),
        (_saved_bulb(16, 3, secondary=[[12, 34, 56]]), "1000030c2238"),
        (_saved_bulb(17, 1, direction=2), "11000201"),
    ],
)
def test_saved_bulb_parameters_survive_playback(item, prefix) -> None:
    model = lamp_for("H7025").model
    content = item.content
    intent = compile_content(model, content, diy_code=23).intent
    assert isinstance(intent, PaletteDiy)
    packets = frames(model, intent)
    with pytest.raises(ValueError, match="DIY destination"):
        frames(model, replace(intent, code=254))
    assert packets[0][4:].startswith(bytes.fromhex(f"58{prefix}02010203040506"))
    assert packets[-1][:5] == bytes.fromhex("33050a1700")


@pytest.mark.parametrize(
    ("family", "secondary", "reason"),
    [(16, [], "one secondary"), (16, [[1, 2, 3]] * 2, "one secondary"), (12, [[1, 2, 3]], "no secondary")],
)
def test_bulb_background_belongs_to_star_flash(family, secondary, reason) -> None:
    style = {12: 5, 16: 3}[family]
    with pytest.raises(EffectError, match=reason):
        compile_content(lamp_for("H7025").model, _saved_bulb(family, style, secondary=secondary).content, diy_code=23)


@pytest.mark.parametrize("lamp", ["H7025"], indirect=True)
async def test_saved_star_flash_applies_without_rewriting_library(
    hass, hass_storage, hass_ws_client, lamp, setup_entry
) -> None:
    item = _saved_bulb(16, 3, secondary=[[12, 34, 56]])
    key = "ha_govee_led_ble.effect_library"
    hass_storage[key] = {
        "key": key,
        "version": 2,
        "minor_version": 4,
        "data": {"generation": 1, "items": {item.id: item.to_dict()}},
    }
    entry = await setup_entry("H7025", options={"register_effect_studio": True})
    client = await hass_ws_client(hass)
    result = await ws(
        client,
        "apply",
        config_entry_id=entry.entry_id,
        item_id=item.id,
        expected_version=1,
        updated_at=item.updated_at,
        diy_code=23,
    )
    assert result["result"]["deployment"]["source_content_hash"] == item.content_hash
    assert any(packet[4:11] == bytes.fromhex("581000030c2238") for packet in lamp.written)
    assert any(packet[:5] == bytes.fromhex("33050a1700") for packet in lamp.written)
    assert (await ws(client, "library/get", item_id=item.id))["result"]["item"] == item.to_dict()


@pytest.mark.parametrize("lamp", ["H7025"], indirect=True)
async def test_bulb_string_reads_its_state_at_once_and_uploads_music(setup_entry, lamp) -> None:
    entry = await setup_entry("H7025")
    device = entry.runtime_data.device
    assert entry.runtime_data.resolved.segments == 15
    assert any(packet[:5] == bytes.fromhex("ac030241a5") for packet in lamp.written)
    palette = ((255, 0, 0), (255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255))
    assert await device.submit(MusicIntent("hopping", 55, palette=palette))
    assert sum(packet[0] == BYTE_INDEX_UPLOAD_PREFIX for packet in lamp.written) == 2
    assert any(packet[:5] == bytes.fromhex("3305134837") for packet in lamp.written)


def _bulb_music_settings(intent: MusicIntent) -> bytes:
    model = resolve_for(MODELS["H7025"], firmware="1.03.13", protocol="1/1")
    body = b"".join(packet[2:-1] for packet in frames(model, intent) if packet[0] == BYTE_INDEX_UPLOAD_PREFIX)[3:]
    return body[2 + 3 * body[1] :]


def test_bulb_music_presets_fit_one_string() -> None:
    assert _bulb_music_settings(MusicIntent("piano_keys")).startswith(bytes.fromhex("00050a0404"))
    assert _bulb_music_settings(MusicIntent("day_and_night")).startswith(bytes.fromhex("030a"))
    pieces = MusicIntent("day_and_night", parameters=(("pieces", 1),))
    assert _bulb_music_settings(pieces)[:2] == bytes.fromhex("010a")
    flow = MusicIntent("flow", parameters=(("direction", "reverse"), ("groups", 3)))
    assert _bulb_music_settings(flow).startswith(bytes.fromhex("010305"))


@pytest.mark.parametrize("lamp", ["H7025"], indirect=True)
async def test_bulb_palettes_use_fixed_start_and_distinct_fields(setup_entry, lamp) -> None:
    model = (await setup_entry("H7025")).runtime_data.resolved
    for family, style, prefix in (
        (13, 2, "0d32020303"),
        (14, 1, "0e320101"),
        (15, 1, "0f3201"),
        (16, 3, "1032030000ff"),
        (17, 0, "11320100"),
    ):
        content = {
            "kind": "palette",
            "family": family,
            "style": style,
            "speed": 50,
            "palette": [[1, 2, 3], [4, 5, 6]],
        }
        packets = frames(model, compile_content(model, content, diy_code=23).intent)
        assert packets[0][4:].startswith(bytes.fromhex(f"58{prefix}02010203040506"))
        assert packets[-1][:5] == bytes.fromhex("33050a1700")
        with pytest.raises(ValueError, match="DIY destination"):
            compile_content(model, content, diy_code=254)


async def test_string_count_select_rereads_the_new_geometry(hass, setup_entry, lamp) -> None:
    lamp.configured_strings = 2
    lamp.segments *= 2
    lamp.power = True
    entry = govee_entry(LAMP_SKU, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    address = address_id(ADDRESS)
    registry.async_get_or_create(
        "switch", DOMAIN, f"{address}_power_off_memory", config_entry=entry, suggested_object_id="old_memory"
    )
    await setup_entry(entry)
    select = registry.async_get_entity_id("select", DOMAIN, f"{address}_configured_strings")
    memory = registry.async_get_entity_id("switch", DOMAIN, f"{address}_power_off_memory")
    assert select is not None and memory == "switch.old_memory"
    assert hass.states.get(select).state == "2"
    assert hass.states.get(memory).state == "off"
    assert (await call(hass, memory, domain="switch")).state == "on"
    assert (await call(hass, memory, "turn_off", domain="switch")).state == "off"
    assert [packet[2] for packet in lamp.written if packet[:2] == b"\x33\x41"] == [1, 0]
    client = lamp.clients[-1]
    for strings, mask in [(1, "ff7f0000"), (2, "ffffff3f")]:
        mark = len(lamp.written)
        state = await call(hass, select, "select_option", domain="select", option=str(strings))
        assert state.state == str(strings)
        assert entry.runtime_data.resolved.segments == 15 * strings
        assert [packet[2] for packet in lamp.written[mark:] if packet[:2] == b"\xaa\xa5"] == list(
            range(1, 5 * strings + 1)
        )
        mark = len(lamp.written)
        await call(hass, "light.govee_h7020", rgb_color=(strings, 0, 0))
        (static,) = [packet for packet in lamp.written[mark:] if packet[:4] == b"\x33\x05\x15\x01"]
        assert static[12:16].hex() == mask
        assert lamp.clients[-1] is client and client.connected

    lamp.ignore_writes = True
    with pytest.raises(HomeAssistantError):
        await call(hass, select, "select_option", domain="select", option="1")
    assert hass.states.get(select).state == "2"
    assert not client.connected


async def test_queued_mask_and_section_use_confirmed_configured_count(setup_entry, lamp) -> None:
    lamp.power = True
    entry = await setup_entry(govee_entry(LAMP_SKU, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD}))
    device: Device = entry.runtime_data.device
    assert await device.submit(SetRegister(Register.CONFIGURED_STRINGS, 1))
    client = lamp.clients[-1]
    for strings, mask in [(2, "ffffff3f"), (1, "ff7f0000")]:
        mark = len(lamp.written)
        lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
        count = asyncio.create_task(device.submit(SetRegister(Register.CONFIGURED_STRINGS, strings)))
        await asyncio.wait_for(lamp.write_started.wait(), 1)

        async def queued(intent: Colour | SegmentColour, started: asyncio.Event) -> bool:
            started.set()
            return await device.submit(intent)

        whole_started, section_started = asyncio.Event(), asyncio.Event()
        whole = asyncio.create_task(queued(Colour((strings, 0, 0)), whole_started))
        section = asyncio.create_task(queued(SegmentColour((((16,), (0, strings, 0)),)), section_started))
        await asyncio.wait_for(asyncio.gather(whole_started.wait(), section_started.wait()), 1)
        lamp.write_gate.set()
        confirmed, painted, individual = await asyncio.gather(count, whole, section, return_exceptions=True)
        assert confirmed is painted is True
        masks = [packet[12:16].hex() for packet in lamp.written[mark:] if packet[:4] == b"\x33\x05\x15\x01"]
        if strings == 2:
            assert individual is True
            assert masks == [mask, "00800000"]
        else:
            assert isinstance(individual, ValueError)
            assert masks == [mask]
        assert lamp.clients[-1] is client and client.connected


@pytest.mark.parametrize(
    ("lamp", "preset", "selector"),
    [
        (LAMP_SKU, 17, "fc01"),
        (LAMP_SKU, 18, "fc01"),
        (LAMP_SKU, 19, "fd01"),
        (LAMP_SKU, None, "1108"),
        ("H705A", 17, "fc01"),
        ("H705A", None, "260b"),
    ],
    indirect=["lamp"],
)
async def test_scene_and_template_uploads_check_their_own_ack_byte(
    setup_entry, lamp, monkeypatch, preset, selector
) -> None:
    entry = await setup_entry(lamp.speaks.model.sku)
    device = entry.runtime_data.device
    model = entry.runtime_data.resolved
    scene = "sunrise" if model.sku == "H705A" else "candy"
    intent = Scene(scene) if preset is None else compile_content(model, layered_template(model, preset)).intent
    original = lamp.handle
    status = 1

    def handle(client, data):
        if data[:2] == bytes((BYTE_INDEX_UPLOAD_PREFIX, FINAL_BYTE_INDEX)):
            lamp.written.append(data)
            statuses = (status, 1 - status) if preset is None else (1 - status, status)
            client.notify(frame(BYTE_INDEX_UPLOAD_PREFIX, 2, *statuses))
        else:
            original(client, data)

    monkeypatch.setattr(lamp, "handle", handle)
    mark = len(lamp.written)
    with pytest.raises(RejectedError):
        await device.submit(intent)
    assert not any(packet[:3] == b"\x33\x05\x04" for packet in lamp.written[mark:])

    status = 0
    assert await device.submit(intent)
    assert lamp.mode == bytes.fromhex(f"04{selector}")


@pytest.mark.parametrize("lamp", ["H705F"], indirect=True)
async def test_blending_is_read_and_switched(hass, setup_entry, lamp) -> None:
    lamp.camera[Domain.gradual] = 1
    await setup_entry("H705F")
    entity = er.async_get(hass).async_get_entity_id("switch", DOMAIN, f"{address_id(ADDRESS)}_gradual")
    assert entity is not None and hass.states.get(entity).state == "on"

    for on in (False, True):
        state = await call(hass, entity, "turn_on" if on else "turn_off", domain="switch")
        assert state.state == ("on" if on else "off")
        assert frame(0x33, 0xA3, int(on)) in lamp.written
    assert frame(0xAA, 0xA3) in lamp.written


@pytest.mark.parametrize(("reported", "sent"), [(0, True), (0x7FFF, True), (None, False)])
@pytest.mark.parametrize("lamp", ["H705A", "H705F"], indirect=True)
async def test_a_string_count_guessed_from_an_odd_count_is_still_written(setup_entry, lamp, reported, sent) -> None:
    sku = lamp.speaks.model.sku
    normal = 36 if sku == "H705A" else 108
    expected = 108 if reported else normal
    chosen = expected // 12
    if reported is not None:
        lamp.versions[Domain.physical_ic_count] = reported.to_bytes(2)
        lamp.segments = lamp.segments[:1] * (expected // 4)
    entry = await setup_entry(sku, options={CONF_CONNECTION_MODE: CONNECTION_MODE_HOLD})
    lamp.written.clear()

    assert await entry.runtime_data.device.submit(SetRegister(Register.CONFIGURED_STRINGS, chosen))
    assert (frame(0x33, 0x0F, chosen) in lamp.written) is sent


def test_h7020_rhythm_starts_soft() -> None:
    model = resolve_for(MODELS["H7020"])
    assert frames(model, MusicIntent("rhythm"))[-1][:8] == bytes.fromhex("3305130363010000")
    assert frames(model, MusicIntent("rhythm", calm=False))[-1][:8] == bytes.fromhex("3305130363000000")
