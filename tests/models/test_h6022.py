import pytest

from custom_components.ha_govee_led_ble.effects.compiler import compile_content
from custom_components.ha_govee_led_ble.models.h6020.motion import defaults as motion_defaults
from custom_components.ha_govee_led_ble.models.h6022.drawing import DRAWING
from custom_components.ha_govee_led_ble.models.h6022.scenes import set_speed, upload
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import Register
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.protocol.transport import uploads, xor_checksum
from custom_components.ha_govee_led_ble.protocol.writers.counted_palette_music import music_body
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError
from custom_components.ha_govee_led_ble.runtime.intents import (
    Colour,
    ColourTemp,
    MusicIntent,
    PaletteDiy,
    Scene,
    SetRegister,
    frames,
)
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame
from tests.identified import before_write_interval, resolve_for

MODEL = resolve_for(MODELS["H6022"], protocol="1/1")
_WIRE = schema_root(MODEL.schema)


@pytest.mark.parametrize(("lamp", "authored"), [("H6022", False), ("H6022", True), ("H6020", True)], indirect=["lamp"])
@pytest.mark.parametrize("status", [0, 1])
async def test_matrix_upload_uses_operation_status(lamp, setup_entry, monkeypatch, authored, status) -> None:
    entry = await setup_entry(lamp.speaks.model.sku)
    runtime = entry.runtime_data
    intent = (
        compile_content(
            runtime.resolved,
            motion_defaults()[0] if runtime.resolved.sku == "H6020" else DRAWING.studio()["drawing"]["content"],
            diy_code=37,
        ).intent
        if authored
        else Scene("sunrise")
    )
    handle = lamp.handle
    lamp.uploads = "unanswered"
    result_bytes = (1 - status, status) if authored else (status, 1 - status)

    def reply(client, packet):
        handle(client, packet)
        if packet.startswith(b"\xa3\xff"):
            client.notify(frame(0xA3, 0x58, *result_bytes))

    monkeypatch.setattr(lamp, "handle", reply)
    lamp.written.clear()
    if status:
        with pytest.raises(RejectedError):
            await runtime.submit(intent)
    else:
        await runtime.submit(intent)
    ((_, envelope),) = uploads(lamp.written)
    assert envelope[2] == 0x58
    start = b"\x33\x05\x0a\x25" if authored else b"\x33\x05\x04\x1e\x21"
    assert any(packet.startswith(start) for packet in lamp.written) is (status == 0)


@pytest.mark.parametrize("destination", [1, 37, 240])
def test_gradual_editor_starts_allocated_diy_destination(destination: int) -> None:
    data = bytes((0x33, 0x05, 0x0A, destination)).ljust(19, b"\0")
    write = parse(schema_root(MODEL.schema).Write, data + bytes([xor_checksum(data)]))
    assert write.body.body.sub_body.code == destination


@pytest.mark.parametrize(
    ("name", "code", "prefix"),
    [("sunrise", 8478, b"\x58\x5a"), ("halloween", 8514, b"\x58\x5a"), ("breathe", 8505, b"\x04")],
)
def test_native_scene_uses_selected_record_at_its_default_speed(name: str, code: int, prefix: bytes) -> None:
    assert MODEL.scenes is not None
    scene = MODEL.scenes.by_name[name]
    sent = frames(MODEL, Scene(name))
    ((_, envelope),) = uploads(sent)
    param = scene.param if scene.speed_default is None else set_speed(scene.param, scene.speed_default)
    body = prefix + param[1:]
    assert envelope[2 : 2 + len(body)] == body
    start = (b"\x33\x05\x04" + code.to_bytes(2, "little")).ljust(19, b"\0")
    assert sent[-1] == start + bytes([xor_checksum(start)])


@pytest.mark.parametrize(
    ("intent", "prefix"),
    [
        (Colour((18, 52, 86)), "33050d123456"),
        (Colour((255, 169, 87)), "33050dffa9570a8cffae54"),
        (Colour((255, 169, 88)), "33050dffa958"),
        (Colour((255, 249, 251)), "33050dfff9fb1964fff9fb"),
        (Colour((255, 249, 253)), "33050dfff9fd"),
        (ColourTemp(2700), "33050d0000000a8cffae54"),
    ],
)
def test_whole_colour_write(intent: Colour | ColourTemp, prefix: str) -> None:
    data = bytes.fromhex(prefix).ljust(19, b"\0")
    assert frames(MODEL, intent) == [data + bytes([xor_checksum(data)])]
    reply = decode(MODEL, frame(0xAA, data[1:]))
    assert isinstance(reply, Reply)
    assert requested_fields(MODEL, intent)["colour", 1] == reply.fields["colour", 1]


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_gradual_switch(protocol: str) -> None:
    model = resolve_for(MODELS["H6022"], protocol=protocol)
    for enabled in (0, 1):
        intent = SetRegister(Register.GRADUAL, enabled)
        assert frames(model, intent) == [frame(0x33, 0xA3, enabled)]
        reply = decode(model, frame(0xAA, 0xA3, enabled))
        assert isinstance(reply, Reply)
        assert reply.fields == requested_fields(model, intent)


@pytest.mark.parametrize(
    ("raw", "colour"),
    [(0, (18, 52, 86)), (-1, (18, 52, 86)), (1, 1), (2400, 2400), (7000, 7000)],
)
def test_whole_colour_reply(raw: int, colour: int | tuple[int, int, int]) -> None:
    data = (bytes.fromhex("aa 05 0d 12 34 56") + raw.to_bytes(2, "big", signed=True)).ljust(19, b"\0")
    reply = decode(MODEL, data + bytes([xor_checksum(data)]))
    assert isinstance(reply, Reply)
    assert reply.fields["colour", 1] == colour


@pytest.mark.parametrize("lamp", ["H6022"], indirect=True)
async def test_compact_music_readback_preserves_the_previous_white(hass, lamp, setup_entry) -> None:
    lamp.power = True
    lamp.mode = bytes.fromhex("0d 00 00 00 0a 8c ff ae 54")
    device = (await setup_entry("H6022")).runtime_data.device
    lamp.clients[-1].notify(frame(0xAA, 5, bytes.fromhex("13 39 63 01 01 ff 00 00")))
    await hass.async_block_till_done()
    assert hass.states.get("light.govee_h6022").attributes["effect"] == "Energic"
    assert device.state.inline_music is None
    snapshot = device.static_snapshot()
    assert snapshot is not None and snapshot.appearance["colour", 1] == 2700


@pytest.mark.parametrize(
    ("name", "parameters", "tail"),
    [
        ("energetic", (("style", "dynamic"),), "00 00"),
        ("rhythm", (("style", "soft"),), "01 00"),
        ("spectrum", (("gradient", False),), "00 00"),
        ("rolling", (("gradient", False), ("direction", "down")), "00 01 00"),
        ("separation", (("gradient", False),), "00 00"),
        ("hopping", (("gradient", True),), "01 19"),
        ("fountain", (("direction", "down"),), "01 01 00"),
        ("meteor", (("direction", "right"),), "01"),
    ],
)
def test_music_settings_reach_the_upload(name: str, parameters: tuple[tuple[str, object], ...], tail: str) -> None:
    palette = ((1, 2, 3), (4, 5, 6), (7, 8, 9))
    sent = frames(MODEL, MusicIntent(name, palette=palette, parameters=parameters))
    [(_, envelope)] = uploads(sent)
    assert envelope[4:].startswith(bytes([3, *sum(palette, ())]) + bytes.fromhex(tail))


def test_garys_plain_palette_turns_its_hue() -> None:
    model = resolve_for(MODELS["H6022"])
    assert model.scenes is not None
    gary = model.scenes.by_name["gary"]
    recolour = model.scene_recolour(gary)
    assert recolour is not None
    assert recolour.shifted(gary.param, 120) == bytes.fromhex("00523a640c ff0000 ff00ff fea5be fe165a")


@pytest.mark.parametrize(("name", "minimum"), [("spectrum", 3), ("rolling", 2), ("separation", 2), ("fountain", 2)])
def test_music_palette_minimum(name: str, minimum: int) -> None:
    with pytest.raises(ValueError, match=f"{minimum} to 8 colours"):
        frames(MODEL, MusicIntent(name, palette=((1, 2, 3),) * (minimum - 1)))


@pytest.mark.parametrize(("prefix", "wire"), [(0x40, b"\x58\x5a"), (0x41, b"\x58\x5a"), (0x42, b"\x04")])
def test_matrix_scene_prefix_precedes_fragmentation(prefix: int, wire: bytes) -> None:
    tail = bytes(range(32))
    [(_, envelope)] = uploads(upload(bytes([prefix]) + tail).frames)
    assert envelope[2:] == (wire + tail).ljust(len(envelope) - 2, b"\0")


def test_scene_without_a_prefix_is_refused() -> None:
    with pytest.raises(ValueError, match="no catalogue prefix"):
        upload(b"")


@pytest.mark.parametrize("prefix", [1, 2, 0x10])
@pytest.mark.parametrize("enabled", [False, True])
def test_power_message_ignores_its_prefix(prefix: int, enabled: bool) -> None:
    assert decode(MODEL, frame(0xEE, 0x30, prefix, enabled)) == Reply(("report", 0x30), {"power": enabled})


@pytest.mark.parametrize(
    ("mode", "settings", "tail"),
    [
        (0x39, {"style": 1}, b"\x01\x00"),
        (0x38, {"style": 0}, b"\x00\x00"),
        (0x54, {"gradient": 1}, b"\x01\x00"),
        (0x55, {"gradient": 0}, b"\x00\x00"),
        (0x63, {"gradient": 1, "direction": 0}, b"\x01\x00\x00"),
        (0x64, {"gradient": 0, "direction": 1}, b"\x00\x01\x00"),
        (0x33, {"gradient": 1, "companion": 25}, b"\x01\x19"),
        (0x65, {"direction": 1}, b"\x01"),
    ],
)
def test_music_uses_mode_specific_tails(mode: int, settings: dict[str, int], tail: bytes) -> None:
    sent = music_body(_WIRE.ModeCode(mode), [(1, 2, 3)], settings)
    [(_, envelope)] = uploads(sent)
    assert envelope[2 : 8 + len(tail)] == bytes((0x41, mode, 1, 1, 2, 3)) + tail
    decoded = parse(_WIRE.CompactMusicBody, envelope[3:])
    assert decoded.mode == mode


def test_music_refuses_unknown_modes_and_text_parameters() -> None:
    with pytest.raises(ValueError, match="no music layout"):
        music_body(0xFF, [], {})
    with pytest.raises(ValueError, match="companion must be an integer"):
        music_body(_WIRE.ModeCode.hopping, [(1, 2, 3)], {"gradient": 1, "companion": "25"})
    with pytest.raises(ValueError, match="requires"):
        music_body(_WIRE.ModeCode.hopping, [(1, 2, 3)], {"gradient": 1})


def test_a_scene_speed_needs_a_whole_layered_catalogue_scene() -> None:
    scenes = resolve_for(MODELS["H6022"], protocol="1/1").scenes
    assert scenes is not None
    layered = next(scene.param for scene in scenes.by_name.values() if scene.speed_range)
    with pytest.raises(ValueError, match="trailing matrix scene data"):
        set_speed(layered + b"\0", 50)
    with pytest.raises(ValueError, match="matrix scene prefix"):
        set_speed(b"\0", 50)


@pytest.mark.parametrize("sku", ["H6020", "H6022"])
@pytest.mark.parametrize(
    ("hardware", "wait"), [("1.00.05", 0.12), ("2.01.05", 0.12), ("2.02.00", 0.0), ("3.00.01", 0.0)]
)
def test_scene_uploads_wait_only_on_hardware_the_app_paces(sku: str, hardware: str, wait: float) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1", hardware=hardware)
    assert model.scenes is not None
    assert before_write_interval(model, Scene(next(iter(model.scenes.by_name)))) == wait


@pytest.mark.parametrize("hardware", ["1.00.05", "2.01.05", "3.00.01"])
def test_palette_uploads_never_wait(hardware: str) -> None:
    model = resolve_for(MODELS["H6022"], protocol="1/1", hardware=hardware)
    palette = PaletteDiy(((5, 0),), 50, ((255, 0, 0),), False, 1)

    assert not before_write_interval(model, palette)
