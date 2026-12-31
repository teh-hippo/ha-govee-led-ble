"""H705F scene groups: eligibility, saved assignments, and the separate layout editor."""

import asyncio
from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content, reported_signatures
from custom_components.ha_govee_led_ble.models.catalogue import Scene as CatalogueScene
from custom_components.ha_govee_led_ble.models.catalogue import SceneType
from custom_components.ha_govee_led_ble.models.editing import EffectError
from custom_components.ha_govee_led_ble.models.h705f.groups import GROUPS
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Read, Register
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    Scene,
    SceneGroups,
    SetRegister,
    SetSceneGroupLayout,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.intents.scene_groups import resumed_groups
from custom_components.ha_govee_led_ble.runtime.status import SCENE_ASSIGNMENTS
from custom_components.ha_govee_led_ble.studio import projection
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import ADDRESS, Domain, frame, heard, lamp_for
from tests.identified import before_write_interval, resolve_for
from tests.studio_client import saved, ws

OUTDOOR = MODELS["H705F"]
SCENE_GROUP_MODEL = replace(
    OUTDOOR, connection=replace(OUTDOOR.connection, pacing=replace(OUTDOOR.pacing, reply=0.02, read=0.02))
)
SPEAKS = lamp_for("H705F")
CONTROLLER = resolve_for(
    SCENE_GROUP_MODEL,
    protocol="2/1",
    firmware=SPEAKS.firmware.decode(),
    hardware=SPEAKS.hardware.decode(),
    wifi_firmware="1.02.05",
    wifi_hardware="1.04.01",
)
SCENE_GROUP_LAMP = pytest.mark.parametrize(
    "lamp",
    [replace(SPEAKS, model=CONTROLLER, wifi=(b"1.02.05", b"1.04.01"))],
    indirect=True,
)
GROUP_LAYOUT = b"\x01\x03\x09\x00\x07\x00\x0b\x00\x05"
GROUP_CODES = bytes.fromhex("34125678341200000000")
GROUP_SCENES = SceneGroups(("first", "second", "first"))


@pytest.mark.parametrize(
    ("protocol", "wifi_hardware", "wifi_firmware", "eligible"),
    [
        ("1/2", "1.04.01", "1.02.05", True),
        ("2/1", "1.07.00", "1.01.09", True),
        ("1/1", "1.07.00", "1.02.05", False),
        ("2/1", "1.04.00", "1.02.05", False),
        ("2/1", "1.06.99", "1.02.04", False),
        ("2/1", "1.07.00", "1.01.08", False),
        ("2/1", None, "1.02.05", False),
    ],
)
def test_scene_groups_use_controller_versions_and_reported_layout(protocol, wifi_hardware, wifi_firmware, eligible):
    model = resolve_for(
        OUTDOOR,
        firmware="1.02.04",
        hardware="3.06.01",
        protocol=protocol,
        wifi_hardware=wifi_hardware,
        wifi_firmware=wifi_firmware,
    )
    assert "scene_groups" not in catalogue(model)["custom_kinds"]
    model = replace(model, scene_groups=((16, False), (20, True)))
    spec = catalogue(model)
    assert ("scene_groups" in spec["custom_kinds"]) == eligible
    if eligible:
        assert spec["scene_groups"]["groups"] == [{"lights": 16, "reversed": False}, {"lights": 20, "reversed": True}]


def test_saved_scene_groups_require_complete_assignments_and_identify_their_readback() -> None:
    model = resolve_for(
        OUTDOOR,
        protocol="2/1",
        wifi_hardware="1.07.00",
        wifi_firmware="1.01.09",
        scene_groups=((12, False), (24, True)),
    )
    assignments = [{"scene_id": 10737, "effect_id": 17942}, {"scene_id": 33896, "effect_id": 46134}]
    content = {"kind": "scene_groups", "assignments": assignments}
    compiled = compile_content(model, content)
    assert compiled.diy_code is None
    reported = (11219, -31707, 0, 0, 0)  # Sunrise and A&M (33829 on upload)
    assert reported_signatures(model, compiled.mode, scene_assignments=reported) == {compiled.signature}
    assert resumed_groups(model, reported) == compiled.intent
    assert compiled.signature not in reported_signatures(
        model, compiled.mode, scene_assignments=(-31707, 11219, 0, 0, 0)
    )
    assert not reported_signatures(model, compiled.mode)
    with pytest.raises(EffectError, match="fresh layout"):
        compile_content(replace(model, scene_groups=()), content)
    with pytest.raises(EffectError, match="every observed group"):
        compile_content(model, {**content, "assignments": assignments[:1]})
    with pytest.raises(EffectError, match="DIY destinations"):
        compile_content(model, content, diy_code=1)


@pytest.fixture
def scene_group_catalogue(monkeypatch) -> None:
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.models.scenes.scenes",
        lambda _catalogue: {
            "first": CatalogueScene("First", 0x1234, SceneType.PLAIN, b""),
            "second": CatalogueScene("Second", 0x7856, SceneType.PALETTE, bytes.fromhex("030001ab1234")),
        },
    )


@SCENE_GROUP_LAMP
@pytest.mark.parametrize("readback", ["match", "codes", "id"])
async def test_scene_groups_needs_full_fresh_mode_reply(
    hass, lamp, monkeypatch, scene_group_catalogue, readback
) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    device = heard(Device(hass, ADDRESS, SCENE_GROUP_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    assert device.identity.current.scene_groups == ((9, True), (7, False), (11, True))
    assert device.state.reported(Read.SCENE_GROUPS) == device.identity.current.scene_groups
    await device.link.release()
    assert device.identity.current.scene_groups
    apply = lamp.apply_command

    def report_mode(command, data):
        if data[:3] != b"\x33\x05\x47":
            apply(command, data)
            return
        identity = b"\x01\x00" if readback == "id" else b"\x00\x00"
        codes = GROUP_CODES[:-2] + (b"\x01\x00" if readback == "codes" else b"\x00\x00")
        lamp.mode = b"\x47" + identity + codes

    monkeypatch.setattr(lamp, "apply_command", report_mode)
    lamp.written.clear()
    assert await device.submit(GROUP_SCENES) is (readback == "match")
    relevant = [
        packet for packet in lamp.written if packet[0] == 0xA3 or packet[:2] in {b"\xaa\x48", b"\x33\x05", b"\xaa\x05"}
    ]
    assert relevant[:6] == [
        frame(0xAA, 0x48),
        frame(0xA3, 0, bytes.fromhex("0102a4060400050034120000")),
        frame(0xA3, 0xFF),
        frame(0xA3, 0, bytes.fromhex("0102a406040002005678060001030001ab")),
        frame(0xA3, 0xFF, bytes.fromhex("1234")),
        frame(0x33, 0x05, 0x47, bytes.fromhex("00000101010000")),
    ]
    assert relevant[6][:2] == b"\xaa\x05"
    assert device.state.field("mode").confirmed is (readback == "match")
    assert device.state.field(SCENE_ASSIGNMENTS).confirmed is (readback == "match")
    await device.link.release()


@SCENE_GROUP_LAMP
async def test_deferred_groups_do_not_replace_a_newer_scene(hass, lamp, scene_group_catalogue) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    device = heard(Device(hass, ADDRESS, SCENE_GROUP_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    try:
        await device.refresh()
        device.commands.power_changed_outside()
        async with lamp.pause_poll(device):
            groups = asyncio.create_task(device.submit(GROUP_SCENES))
            scene = asyncio.create_task(device.submit(Scene("first")))
            await asyncio.sleep(0)
            mode = device.state.field("mode")
            assert mode.requested == ("scene", 0x1234)
        await asyncio.gather(groups, scene)
        assert mode.requested == ("scene", 0x1234) and not mode.pending
    finally:
        await device.link.release()


@SCENE_GROUP_LAMP
@pytest.mark.parametrize("changed", [None, b"\x00\x03\x09\x00\x07\x00\x0b\x00\x04"])
async def test_scene_groups_refuses_missing_or_changed_layout_before_upload(
    hass, lamp, scene_group_catalogue, changed
) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    device = heard(Device(hass, ADDRESS, SCENE_GROUP_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    await device.link.release()
    lamp.written.clear()
    if changed is None:
        del lamp.versions[0x48]
    else:
        lamp.versions[0x48] = changed
    with pytest.raises(ValueError, match=r"fresh layout|layout changed"):
        await device.submit(GROUP_SCENES)
    assert all(packet[0] == 0xAA for packet in lamp.written)
    assert device.identity.current.scene_groups != ((9, True), (7, False), (11, True))
    assert await device.submit(Brightness(50))
    await device.link.release()


@pytest.mark.usefixtures("scene_group_catalogue")
def test_scene_group_plan_refuses_unassigned_or_unsupported_scenes() -> None:
    resolved = replace(CONTROLLER, scene_groups=((9, False), (9, False)))
    with pytest.raises(ValueError, match="every observed group"):
        frames(resolved, SceneGroups(("first",)))
    with pytest.raises(ValueError, match="has no group scene"):
        frames(resolved, SceneGroups(("first", "unknown")))
    with pytest.raises(ValueError, match="does not support"):
        frames(
            resolve_for(OUTDOOR, protocol="1/1", scene_groups=resolved.scene_groups), SceneGroups(("first", "first"))
        )


@SCENE_GROUP_LAMP
@pytest.mark.parametrize("saved", [True, False])
async def test_scene_group_layout_saves_inside_the_editor_and_reads_back(
    hass, lamp, scene_group_catalogue, saved
) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    device = heard(Device(hass, ADDRESS, SCENE_GROUP_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    current = device.identity.current.scene_groups
    groups = ((12, False), (15, True))
    lamp.ignore_writes = not saved
    lamp.written.clear()
    assert await device.submit(SetSceneGroupLayout(current, groups)) is saved
    commands = [packet for packet in lamp.written if packet[:2] in {b"\x33\x46", b"\x33\x48"}]
    assert commands == [
        frame(0x33, 0x46, 0),
        frame(0x33, 0x48, bytes.fromhex("0102ff0c000f0002")),
        frame(0x33, 0x46, 1),
    ]
    assert lamp.written[0] == frame(0xAA, 0x48)
    assert lamp.written.index(commands[-1]) < max(
        i for i, packet in enumerate(lamp.written) if packet == frame(0xAA, 0x48)
    )
    assert device.identity.current.scene_groups == (groups if saved else current)
    await device.link.release()


@SCENE_GROUP_LAMP
async def test_scene_group_layout_refuses_a_layout_changed_since_it_was_seen(hass, lamp, scene_group_catalogue) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    device = heard(Device(hass, ADDRESS, SCENE_GROUP_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    seen = device.identity.current.scene_groups
    lamp.versions[0x48] = b"\x00\x02\x0e\x00\x0d\x00\x00"
    lamp.written.clear()
    with pytest.raises(ValueError, match="layout changed"):
        await device.submit(SetSceneGroupLayout(seen, ((20, False), (7, False))))
    assert all(packet[0] == 0xAA for packet in lamp.written)
    await device.link.release()


def test_scene_group_layout_plan_keeps_every_light_in_a_nonempty_group() -> None:
    current = ((9, False), (9, False))
    resolved = replace(CONTROLLER, scene_groups=current)
    with pytest.raises(ValueError, match="cover all 18 lights"):
        frames(resolved, SetSceneGroupLayout(current, ((9, False), (10, False))))
    assert frames(resolved, SetSceneGroupLayout(current, ((14, False), (4, False))))[1] == frame(
        0x33, 0x48, bytes.fromhex("0102ff0e00040000")
    )
    with pytest.raises(ValueError, match="at least 1 light"):
        frames(resolved, SetSceneGroupLayout(current, ((18, False), (0, False))))
    with pytest.raises(ValueError, match="between 1 and 5"):
        frames(resolved, SetSceneGroupLayout(current, ((5, False),) * 6))
    with pytest.raises(ValueError, match="layout changed"):
        frames(resolved, SetSceneGroupLayout(((18, False),), current))


STUDIO_LAYOUT = b"\x00\x02\x36\x00\x36\x00\x02"


@SCENE_GROUP_LAMP
async def test_studio_applies_saved_scene_groups_then_edits_the_layout_separately(
    hass, setup_entry, lamp, hass_ws_client, monkeypatch
) -> None:
    lamp.versions[0x48] = STUDIO_LAYOUT
    entry = await setup_entry("H705F")
    client = await hass_ws_client(hass)
    device = (await ws(client, "device", config_entry_id=entry.entry_id))["result"]["device"]
    spec = device["catalogue"]["scene_groups"]
    assert spec["groups"] == [{"lights": 54, "reversed": False}, {"lights": 54, "reversed": True}]
    assert spec["layout"] == {"max_groups": 5, "min_group_lights": 1, "min_lights_to_split": 10}
    assignments = [{"scene_id": 10737, "effect_id": 17942}, {"scene_id": 10738, "effect_id": 17943}]
    item = await saved(client, "Eaves", {"kind": "scene_groups", "assignments": assignments})
    codes = bytes.fromhex("d32bf22b000000000000")  # Sunrise and Sunset
    apply = lamp.apply_command

    def report_mode(command, data):
        if data[:3] == b"\x33\x05\x47":
            lamp.mode = b"\x47\x00\x00" + codes
        else:
            apply(command, data)

    monkeypatch.setattr(lamp, "apply_command", report_mode)
    fields = {"item_id": item["id"], "expected_version": item["version"], "updated_at": item["updated_at"]}
    result = await ws(client, "apply", config_entry_id=entry.entry_id, **fields)
    assert result["result"]["deployment"]["phase"] == "confirmed", result
    state = (await ws(client, "device", config_entry_id=entry.entry_id))["result"]["device"]["active_state"]
    assert state["active_effect"]["confidence"] != "unknown"

    stale = [{"lights": 108, "reversed": False}]
    groups = [{"lights": 30, "reversed": True}, {"lights": 24, "reversed": False}, {"lights": 54, "reversed": True}]
    refused = await ws(client, "scene_groups/layout/set", config_entry_id=entry.entry_id, expected=stale, groups=groups)
    assert refused["error"]["code"] == "invalid_format"
    assert "layout changed" in refused["error"]["message"]
    lamp.written.clear()
    result = await ws(
        client, "scene_groups/layout/set", config_entry_id=entry.entry_id, expected=spec["groups"], groups=groups
    )
    assert result["result"]["scene_groups"]["groups"] == groups
    assert frame(0x33, 0x48, bytes.fromhex("0103ff1e0018003600050000")) in lamp.written
    assert not any(packet[:3] == b"\x33\x05\x47" for packet in lamp.written)
    lamp.ignore_writes = True
    unconfirmed = await ws(
        client, "scene_groups/layout/set", config_entry_id=entry.entry_id, expected=groups, groups=stale
    )
    assert unconfirmed["error"]["code"] == "device_state_unconfirmed"


@pytest.mark.usefixtures("scene_group_catalogue")
def test_scene_group_plans_refuse_without_a_usable_layout_or_catalogue(monkeypatch) -> None:
    layout = ((9, False), (9, False))
    enabled = replace(CONTROLLER, scene_groups=layout)
    with pytest.raises(ValueError, match="fresh layout"):
        frames(replace(enabled, scene_groups=()), SceneGroups(("first", "first")))
    with pytest.raises(ValueError, match="does not support"):
        frames(resolve_for(OUTDOOR, protocol="1/1", scene_groups=layout), SetSceneGroupLayout(layout, layout))
    with pytest.raises(ValueError, match="fresh layout"):
        frames(replace(enabled, scene_groups=()), SetSceneGroupLayout((), layout))
    with pytest.raises(ValueError, match="unsupported group scene body"):
        GROUPS.assign(1, CatalogueScene("Still", 0x1234, SceneType.PLAIN, b""), b"\x01")
    assert resumed_groups(resolve_for(OUTDOOR, protocol="1/1", scene_groups=layout), (0x1234,) * 5) is None
    assert resumed_groups(enabled, (0x1234, 0x1234)) is None
    assert resumed_groups(enabled, (0x1234, 0x1234, 0x1234, 0, 0)) is None
    assert resumed_groups(enabled, (0x1234, 0x7856, 0, 0, 0)) == SceneGroups(("first", "second"))
    assert resumed_groups(enabled, (0x1234, 0x9999, 0, 0, 0)) is None
    monkeypatch.setattr(
        "custom_components.ha_govee_led_ble.models.scenes.scenes",
        lambda _catalogue: {
            "first": CatalogueScene("First", 0x1234, SceneType.PLAIN, b""),
            "alias": CatalogueScene("Alias", 0x1234, SceneType.PLAIN, b""),
        },
    )
    with pytest.raises(ValueError, match="share a group scene code"):
        frames(enabled, SceneGroups(("first", "alias")))
    assert projection.scene_groups(enabled) is None  # no scene has a Studio template


@SCENE_GROUP_LAMP
async def test_installation_change_rereads_the_scene_group_layout(hass, lamp) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    device = heard(Device(hass, ADDRESS, SCENE_GROUP_MODEL))
    device.advertisement(lamp.speaks.advertised, lamp.speaks.name)
    await device.refresh()
    lamp.versions[0x48] = b"\x00\x01\x6c\x00\x00"
    lamp.written.clear()
    await device.submit(SetRegister(Register.CONFIGURED_STRINGS, 9))
    assert frame(0xAA, 0x48) in lamp.written
    assert device.identity.current.scene_groups == ((108, False),)
    await device.link.release()


@SCENE_GROUP_LAMP
async def test_a_check_that_dies_during_identity_keeps_the_wifi_rules(hass, setup_entry, lamp, quick_reads) -> None:
    lamp.versions[0x48] = GROUP_LAYOUT
    coordinator = (await setup_entry("H705F")).runtime_data
    await coordinator.device.link.release()
    hardware = lamp.versions.pop(Domain.hardware)

    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert coordinator.device.identity.current.scene_groups_enabled
    assert coordinator.last_update_success

    lamp.versions[Domain.hardware] = hardware
    assert await coordinator.submit(Brightness(50))
    assert lamp.brightness == 50


def test_scene_groups_go_without_the_wait_a_single_scene_takes() -> None:
    model = resolve_for(
        OUTDOOR,
        protocol="2/1",
        hardware="1.00.01",
        wifi_hardware="1.07.00",
        wifi_firmware="1.01.09",
        scene_groups=((12, False), (24, True)),
    )
    assert before_write_interval(model, GROUP_SCENES) == 0.0
    assert before_write_interval(model, Scene("first")) == 0.12
