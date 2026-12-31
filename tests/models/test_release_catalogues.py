"""Automation examples from v7.41.0 scene_catalogues/<sku>.json, not device evidence."""

from dataclasses import replace

import pytest
from homeassistant.config_entries import ConfigEntryState

from custom_components.ha_govee_led_ble.effect_names import entries, native_categories, resolve
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.runtime.identity import Identity
from custom_components.ha_govee_led_ble.runtime.intents import Colour, MusicIntent, PaletteDiy, frames
from tests.fake_lamp import frame, lamp_for
from tests.identified import resolve_for

_AFTERNOON = ("Afternoon", (176, 158))
_RELEASE_SCENES = {
    "H1771": ("Rainbow", (32155, 44344)),
    "H600A": ("Adventure Game", (3142, 3292)),
    "H601C": ("Asleep", (3420, 3575)),
    "H6046": ("Action", (3432, 3587)),
    "H605C": ("Dracarys", (29884, 41599)),
    "H6072": ("Sunrise", (1606, 1681)),
    "H6076": ("Accumulation", (1249, 1324)),
    "H607C": ("Dracarys", (29881, 41596)),
    "H6097": _AFTERNOON,
    "H6099": _AFTERNOON,
    "H60A1": ("Afternoon", (10212, 17082)),
    "H60A6": ("Afternoon", (18499, 28663)),
    "H60B0": ("Dracarys", (29890, 41605)),
    "H6102": ("Sunrise", (128, 110)),
    "H6117": _AFTERNOON,
    "H6125": _AFTERNOON,
    "H617A": ("Afternoon", (1056, 1118)),
    "H617C": _AFTERNOON,
    "H617E": _AFTERNOON,
    "H617F": _AFTERNOON,
    "H6181": ("Sunrise", (49, 46)),
    "H6199": _AFTERNOON,
    "H619A": ("Afternoon", (176, 9258)),
    "H61F5": ("Afternoon", (13313, 21960)),
    "H66A0": ("Afternoon", (21214, 31700)),
    "H7020": ("Aurora", (544, 590)),
    "H7025": ("Rainbow", (15683, 25512)),
}


@pytest.mark.parametrize("sku", _RELEASE_SCENES)
def test_release_scene_names_select_their_template(sku: str) -> None:
    label, template = _RELEASE_SCENES[sku]
    options = {"effect_categories": ["scenes"], "effect_families": []}
    matches = []
    for model in MODELS[sku].variants:
        names = entries(model, native_categories(model, options), prefix=False)
        selected = resolve(names, f"Scene: {label}")
        if selected is not None:
            assert resolve(names, f"{label} [Scene]") == selected
            assert selected.source == "scene" and model.scenes is not None
            matches.append(model.scenes.by_name[selected.value].template)
    assert set(matches) == {template}


@pytest.mark.parametrize(("sku", "protocol"), [("H618A", "3/1"), ("H619A", "2/1")])
@pytest.mark.parametrize(
    ("firmware", "hardware", "available"),
    [("1.05.99", "3.00.00", False), ("1.06.00", "1.00.01", False), ("1.06.00", "1.00.02", True)],
)
def test_layered_scene_versions_are_independent_of_page_size(sku, protocol, firmware, hardware, available) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware=firmware, hardware=hardware)
    scenes = model.scenes
    assert scenes is not None
    versioned = [scene for scene in scenes.by_name.values() if scene.scene_format == 1]
    assert versioned and all(scenes.accepts(scene) is available for scene in versioned)


def test_release_h6179_scene_name_retains_selection_code() -> None:
    model = resolve_for(MODELS["H6179"])
    names = entries(model, frozenset({"scenes"}), prefix=False)
    selected = resolve(names, "Scene: Breathe")
    assert selected is not None and model.scenes is not None
    assert resolve(names, "Breathe [Scene]") == selected
    assert model.scenes.by_name[selected.value].code == 10


@pytest.mark.parametrize("lamp", ["H6097"], indirect=True)
async def test_release_h6097_entry_plays_afternoon(hass, lamp, setup_entry) -> None:
    lamp.white_balance_position = bytes([50])
    lamp.power = True
    options = {"effect_categories": ["scenes"], "effect_families": []}
    entry = await setup_entry("H6097", version=8, data={"model": "H6097"}, options=options.copy())
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == {"model": "H6097"} and entry.options == options
    lamp.written.clear()
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.govee_h6097", "effect": "Scene: Afternoon"}, blocking=True
    )
    assert any(frame.startswith(bytes.fromhex("330504ec00")) for frame in lamp.written)


@pytest.mark.parametrize("lamp", ["H607C"], indirect=True)
async def test_release_h607c_entry_plays_compose_scene(hass, lamp, setup_entry) -> None:
    lamp.power = True
    options = {"effect_categories": ["scenes"], "effect_families": []}
    entry = await setup_entry("H607C", version=8, data={"model": "H607C"}, options=options.copy())
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == {"model": "H607C"} and entry.options == options
    lamp.written.clear()
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": "light.govee_h607c", "effect": "Scene: Dracarys"}, blocking=True
    )
    frames = [frame for frame in lamp.written if frame[0] in {0xA3, 0x33}]
    assert frames[0][4:7] == bytes.fromhex("0a0222")
    assert frames[-1].startswith(bytes.fromhex("330504363f0000"))


def test_h6102_diy_slot_follows_the_protocol_id_and_firmware() -> None:
    identity = Identity(MODELS["H6102"])
    identity.advertisement({0x8803: bytes.fromhex("ec000102")}, "ihoment_H6102_EEFF")
    identity.update({"firmware": "1.01.19", "hardware": "1.00.03"})
    assert identity.protocol_id == (1, 2)
    assert identity.hardware == "1.00.00"
    intent = PaletteDiy(((0, 0),), 50, ((1, 2, 3),), False, 37)
    sent = frames(identity.current, intent)
    assert sent[1].startswith(bytes.fromhex("a1020125"))
    assert sent[-1].startswith(bytes.fromhex("33050a25"))
    identity.update({"firmware": "1.08.08"})
    assert identity.hardware == "1.00.03"
    assert identity.current.segments == 15
    identity.advertisement({0x8803: bytes.fromhex("ec000a01")}, "ihoment_H6102_EEFF")
    assert identity.protocol_id == (10, 1)
    assert frames(identity.current, intent)[0][0] == 0xA3


@pytest.mark.parametrize(
    "lamp",
    [replace(lamp_for("H6102"), firmware=b"1.00.01", advertised={0x8803: bytes.fromhex("ec000101")})],
    indirect=True,
)
@pytest.mark.parametrize(
    ("reported", "colour", "expected"),
    [
        ("010155123456", None, "3305010255123456"),
        ("0101e6123456", (9, 8, 7), "33050102e6090807"),
        ("010309", None, "3305010209ff0000"),
    ],
)
async def test_release_h6102_entry_retains_music_settings(lamp, setup_entry, reported, colour, expected) -> None:
    data = {"model": "H6102"}
    lamp.mode = bytes.fromhex("0101070000ff")
    entry = await setup_entry("H6102", version=8, data=data.copy())
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == data
    device = entry.runtime_data.device
    assert (device.identity.firmware, device.identity.hardware) == ("1.00.01", "1.00.00")
    assert device.identity.protocol_id == (1, 1)
    lamp.mode = bytes.fromhex(reported)
    lamp.clients[-1].notify(frame(0xAA, 5, lamp.mode))
    await device.commands.submit(MusicIntent("rolling", colour=colour))
    assert any(packet.startswith(bytes.fromhex(expected)) for packet in lamp.written)


@pytest.mark.parametrize("lamp", ["H605C"], indirect=True)
async def test_release_h605c_entry_keeps_data(lamp, setup_entry) -> None:
    data = {"model": "H605C"}
    options = {"effect_categories": ["scenes"], "prefix_effect_names": True}
    entry = await setup_entry("H605C", version=8, data=data.copy(), options=options.copy())
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == data and entry.options == options
    assert entry.runtime_data.device.identity.protocol_id == (1, 2)


@pytest.mark.parametrize(
    "lamp",
    [
        replace(lamp_for("H1A42"), lights=n, advertised={0x8803: bytes((0xEC, 0, 1, code))})
        for code in (1, 2)
        for n in (4, 5, 6, 12)
    ],
    indirect=True,
)
async def test_release_h1a42_installed_sections_and_offered_scenes(lamp, setup_entry) -> None:
    entry = await setup_entry("H1A42", version=8, data={"model": "H1A42"})
    assert entry.state is ConfigEntryState.LOADED
    model = entry.runtime_data.device.identity.current
    assert model.lights == lamp.lights
    assert model.segments == min(lamp.lights, 5)
    [colour] = frames(model, Colour((12, 34, 56)))
    assert int.from_bytes(colour[12:19], "little") == (0x0F if lamp.lights == 4 else 0x1F)
    assert {frame[2] for frame in lamp.written if frame[:2] == b"\xaa\xa5"} == ({1} if lamp.lights == 4 else {1, 2})
    assert model.scenes is not None
    assert {42, 43} <= {scene.code for scene in model.scenes.by_name.values()}


@pytest.mark.parametrize("lamp", ["H1771", "H1A42", "H60B0", "H6125", "H6181", "H7025"], indirect=True)
async def test_release_entry_retains_options(setup_entry, lamp) -> None:
    data = {"model": lamp.speaks.model.sku}
    options = {"effect_categories": ["scenes"], "prefix_effect_names": True}
    entry = await setup_entry(lamp.speaks.model.sku, version=8, data=data.copy(), options=options.copy())
    assert entry.state is ConfigEntryState.LOADED
    assert entry.data == data and entry.options == options


@pytest.mark.parametrize("sku", ["H6046", "H6053", "H6102"])
def test_a_lamp_without_a_scene_speed_control_offers_no_speed(sku: str) -> None:
    scenes = resolve_for(MODELS[sku]).scenes
    assert scenes is not None
    assert not any(scene.speed_options or scene.speed_range for scene in scenes.by_name.values())
