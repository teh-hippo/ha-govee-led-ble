"""Floor Lamp 2 part switches, DreamView and effect uploads."""

import base64
import json
from dataclasses import replace
from pathlib import Path

import pytest

from custom_components.ha_govee_led_ble.defaults import catalogue_template
from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.authoring import SAME_FAMILIES
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h607c.effects import PALETTE
from custom_components.ha_govee_led_ble.models.h607c.recolour import COMPOSED_SCENE
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.transport import uploads
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, PartPower, frames
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.conftest import call
from tests.fake_lamp import ADDRESS, FakeClient, frame, heard
from tests.identified import resolve_for
from tests.studio_client import live, ws

MODEL = resolve_for(MODELS["H607C"], protocol="1/1")
PARTS = frame(0xAA, 7, 8)


def test_music_group_omits_video_group_identifier() -> None:
    assert frames(MODEL, intents.DreamviewSwitch(True)) == [frame(0x33, 0x60, 1, 1)]
    assert frames(MODEL, intents.Query(Read.DREAMVIEW)) == [frame(0xAA, 0x60, 1)]
    assert frames(MODEL, intents.DreamviewSameBrightness(False)) == [frame(0x33, 0x60, 4, 0)]
    with pytest.raises(ValueError, match="video settings"):
        frames(MODEL, intents.DreamviewSaturation(50))
    with pytest.raises(ValueError, match="cannot read"):
        frames(MODEL, intents.Query(Read.DREAMVIEW_SOUND))


def test_dual_music_keeps_part_order_lengths_and_custom_rhythm_settings() -> None:
    palette = ((1, 2, 3), (4, 5, 6))
    intent = MusicIntent("paired", 42, palette=palette, parameters=(("pole", "fusion"), ("base", "rhythm")))
    sent = frames(MODEL, intent)
    with pytest.raises(ValueError, match="unknown music palette target"):
        frames(MODEL, replace(intent, part_palettes=(("unknown", palette),)))
    [(_, envelope)] = uploads(sent)
    colours = bytes(range(1, 7))
    expected = b"\x41\x82\x4f\x07\x02" + colours + b"\x72\x0a\x02" + colours + bytes(3)
    assert envelope[2 : 2 + len(expected)] == expected
    assert sent[-1].startswith(bytes.fromhex("330513822a"))


def test_dual_music_shared_palette_and_independent_overrides() -> None:
    content = {
        "kind": "music",
        "mode": "paired",
        "parameters": {"pole": "hopping", "base": "fantasy"},
        "sensitivity": 50,
        "palette": [[1, 2, 3]],
    }
    shared = compile_content(MODEL, content).intent
    [(_, envelope)] = uploads(frames(MODEL, shared))
    pole = bytes.fromhex("4182 330d 01010203 01010119620103123a")
    assert envelope[2:].startswith(pole + bytes.fromhex("7404 01010203"))
    overrides = {"base": [[4, 5, 6], [7, 8, 9]]}
    edited = compile_content(MODEL, {**content, "part_palettes": overrides}).intent
    [(_, envelope)] = uploads(frames(MODEL, edited))
    assert envelope[2:].startswith(pole + bytes.fromhex("7407 02040506070809"))
    restored = intents.complete(MusicIntent("paired", 11), lambda _: None, lambda _: edited, model=MODEL)
    assert frames(MODEL, restored)[:-1] == frames(MODEL, edited)[:-1]


@pytest.mark.parametrize("lamp", [MODEL.sku], indirect=True)
async def test_retained_music_edit_preserves_independent_palettes(hass, setup_entry, lamp, hass_ws_client) -> None:
    lamp.power = True
    entry = await setup_entry(MODEL.sku)
    client = await hass_ws_client(hass)
    content = {
        "kind": "music",
        "mode": "paired",
        "sensitivity": 50,
        "parameters": {"pole": "hopping", "base": "fantasy"},
        "palette": [[1, 2, 3], [10, 11, 12]],
        "part_palettes": {"base": [[4, 5, 6], [7, 8, 9]]},
    }
    assert (await live(client, entry, 1, content))["success"]
    await hass.async_block_till_done()
    retained = (await ws(client, "devices"))["result"]["devices"][0]["retained_music_edit"]
    assert retained["mode"] == "paired"
    mark = len(lamp.written)
    result = await ws(
        client, "music/edit_retained", config_entry_id=entry.entry_id, mode="paired", parameters={"pole": "fusion"}
    )
    assert result["success"], result
    [(_, body)] = uploads(lamp.written[mark:])
    assert body[2:].startswith(bytes.fromhex("4182 4f07 020102030a0b0c 7407 02040506070809"))


def test_dual_music_checks_each_selected_mode_against_its_own_palette() -> None:
    content = {
        "kind": "music",
        "mode": "paired",
        "sensitivity": 80,
        "parameters": {"pole": "fantasy", "base": "luminous"},
    }
    parts = {"pole": [[1, 2, 3]], "base": [[4, 5, 6]] * 4}
    assert frames(MODEL, compile_content(MODEL, {**content, "part_palettes": parts}).intent)
    for target, size in (("pole", 0), ("pole", 9), ("base", 3), ("base", 9)):
        with pytest.raises(EffectError, match=target):
            compile_content(MODEL, {**content, "part_palettes": {**parts, target: [[1, 2, 3]] * size}})
    with pytest.raises(EffectError, match="targets"):
        compile_content(MODEL, {**content, "part_palettes": {"unknown": [[1, 2, 3]]}})


def test_paired_section_editor_uploads_independent_settings_and_selects_saved_code() -> None:
    content = catalogue_template(MODEL, "template:native:paired")
    content["effects"] = [
        {"family": 108, "style": 13, "speed": 12, "palette": [[1, 2, 3], [4, 5, 6]]},
        {"family": 110, "style": 0, "speed": 87, "palette": [[7, 8, 9]], "secondary": [[10, 11, 12]]},
    ]
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=37).intent)
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].startswith(bytes.fromhex("560b99 6c09 0d0c02 010203040506 6e0a 0057 010a0b0c 01070809"))
    assert sent[-1].startswith(bytes.fromhex("33050a2500"))
    with pytest.raises(EffectError):
        compile_content(MODEL, content, diy_code=0)


def test_paired_section_editor_leaves_either_section_dark_but_not_both() -> None:
    content = catalogue_template(MODEL, "template:native:paired")
    none = {"family": 0, "style": 0}
    glow = {"family": 110, "style": 0, "speed": 87, "palette": [[7, 8, 9]], "secondary": [[10, 11, 12]]}
    content["effects"] = [none, glow]
    [(_, envelope)] = uploads(frames(MODEL, compile_content(MODEL, content, diy_code=37).intent))
    assert envelope[2:].startswith(bytes.fromhex("560b99 0000 6e0a 0057 010a0b0c 01070809"))
    with pytest.raises(EffectError, match="at least one section"):
        compile_content(MODEL, {**content, "effects": [none, none]}, diy_code=37)


def test_section_editor_drip_keeps_two_palettes_and_fixed_speed() -> None:
    content = catalogue_template(MODEL, "template:native:113:0")
    content.update(palette=[[1, 2, 3], [4, 5, 6]], secondary=[[7, 8, 9], [10, 11, 12]])
    sent = frames(MODEL, compile_content(MODEL, content, diy_code=1).intent)
    [(_, envelope)] = uploads(sent)
    assert envelope[2:].startswith(bytes.fromhex("560b710032 020708090a0b0c 02010203040506"))
    # The family states the speed it sends, whatever a design holds.
    assert frames(MODEL, compile_content(MODEL, {**content, "speed": 51}, diy_code=1).intent) == sent


def test_a_palette_without_the_lamps_own_body_is_never_sent() -> None:
    intent = compile_content(MODEL, catalogue_template(MODEL, "template:native:paired"), diy_code=1).intent
    assert isinstance(intent, intents.PaletteDiy)
    with pytest.raises(ValueError, match="do not match this controller"):
        frames(MODEL, replace(intent, own_body=None))


def test_part_info_selector_distinguishes_switches_from_hardware() -> None:
    reply = decode(MODEL, frame(0xAA, 7, 8, 100, 5))
    assert isinstance(reply, Reply) and reply.key == ("parts", 0)
    assert reply.fields == {"power": True, ("part", 0): False, ("part", 1): True}
    report = decode(MODEL, frame(0xEE, 0x30, 1, 5))
    assert isinstance(report, Reply) and report.fields == reply.fields
    assert decode(MODEL, frame(0xAA, 7, 9, 100, 5)) is None


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
@pytest.mark.parametrize("acknowledged", [True, False])
async def test_part_switch_is_settled_by_its_acknowledgement(
    hass, lamp, monkeypatch, acknowledged, quick_reads
) -> None:
    device = heard(Device(hass, ADDRESS, MODELS[MODEL.sku]))
    await device.refresh()
    assert PARTS in lamp.written
    lamp.written.clear()
    original = FakeClient.write_gatt_char

    async def write(client, characteristic, data, *args, **kwargs):
        if not acknowledged and data[:2] == b"\x33\x30":
            lamp.written.append(bytes(data))
            return
        await original(client, characteristic, data, *args, **kwargs)

    monkeypatch.setattr(FakeClient, "write_gatt_char", write)
    assert await device.submit(PartPower("base", False)) is acknowledged
    assert device.state.field(("part", 1)).confirmed is acknowledged
    assert lamp.written[0] == frame(0x33, 0x30, 1, 0)
    assert PARTS not in lamp.written
    await device.link.release()


@pytest.mark.parametrize(("mode", "code"), [("stippling", 131), ("splash", 132)])
def test_soft_colours_start_stippling_and_splash(mode, code) -> None:
    [(_, envelope)] = uploads(frames(MODEL, MusicIntent(mode)))
    colours = bytes.fromhex("ff6464 ff7d0a ffff0a 1eff1e 0affff 050aff c814ff")
    expected = bytes((0x41, code, 7)) + colours
    assert envelope[2 : 2 + len(expected)] == expected


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_lamp_is_on_while_either_part_is_on(hass, setup_entry, lamp) -> None:
    lamp.power, lamp.parts = False, [False, False]
    await setup_entry("H607C")
    main, pole, base = "light.govee_h607c", "light.govee_h607c_strip_light", "light.govee_h607c_base"

    def shown() -> list[str]:
        return [hass.states.get(entity).state for entity in (main, pole, base)]

    lamp.written.clear()
    await call(hass, pole)
    assert shown() == ["on", "on", "off"]
    await call(hass, pole, "turn_off")
    assert shown() == ["off", "off", "off"]
    await call(hass, main)
    assert shown() == ["on", "on", "on"]
    assert [packet for packet in lamp.written if packet[0] == 0x33] == [
        frame(0x33, 0x30, 0, 1),
        frame(0x33, 0x30, 0, 0),
        frame(0x33, 1, 1),
    ]


@pytest.mark.parametrize(("flags", "on"), [(0b001, False), (0b010, True), (0b100, True), (0b110, True)])
def test_reported_parts_decide_whether_the_lamp_is_on(flags: int, on: bool) -> None:
    for packet in (frame(0xAA, 7, 8, 0, flags), frame(0xEE, 0x30, 1, flags)):
        reply = decode(MODEL, packet)
        assert isinstance(reply, Reply) and reply.fields["power"] is on


def test_sections_are_each_checked_with_shared_defaults() -> None:
    families = PALETTE.combined_families
    assert families != SAME_FAMILIES
    family = families[0]
    part = {"family": family.code, "style": family.substyles[0].code}
    draft = {"kind": "palette_combined", "speed": 50, "palette": [[255, 0, 0]] * family.palette_min}
    for parts, reason in (
        ([part] * 3, "1 to 2 effects"),
        ([part, {**part, "style": 255}], "unknown section"),
        ([part, {**part, "palette": []}], "section palette size"),
        ([part, {**part, "secondary": [[0, 0, 0]]}], "secondary palette size"),
    ):
        with pytest.raises(EffectError, match=reason):
            compile_content(MODEL, {**draft, "effects": parts}, diy_code=24)


def test_a_turned_quiet_scene_writes_its_movement_flags_afresh() -> None:
    folder = Path(__file__).parents[2] / "custom_components/ha_govee_led_ble/models/h607c"
    catalogue = json.loads((folder / "scenes.json").read_text())
    [quiet] = [effect for effect in catalogue["effects"] if effect["name"] == "Quiet"]
    body = base64.b64decode(quiet["param"])
    assert body[77] == 0xC2
    assert COMPOSED_SCENE.shifted(body, 120)[77] == 0x02
    assert COMPOSED_SCENE.shifted(body, 0) == body
