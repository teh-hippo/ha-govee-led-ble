import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import UNKNOWN_MODE, Reply, decode
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import bulk_frames
from tests.frames import frame


@pytest.mark.parametrize(("sku", "maximum", "default"), [("H6097", 12, 12), ("H6099", 10, 7), ("H612A", 10, 10)])
def test_day_and_night_studio_controls(sku: str, maximum: int, default: int) -> None:
    settings = catalogue(MODELS[sku].resolve(protocol="1/1"))["music"]["settings"]
    positional = {name for name, mode in settings.items() if mode.get("positional_day_and_night")}
    assert positional == (set() if sku == "H612A" else {"day_and_night"})
    parameters = settings["day_and_night"]["parameters"]
    speed = parameters["segment_count"]
    assert (speed["min"], speed["max"], speed["default"]) == (1, maximum, default)
    assert parameters["gradient"]["default"] is False


@pytest.mark.parametrize("sku", ["H6072", "H6076"])
@pytest.mark.parametrize(
    "body",
    [
        (0x04, 100, 1, 0),
        (0x04, 50, 2, 0),
        (0x00, 50, 2, 1, 2, 3),
        (0x4D, 100),
        (0x99, 200),
    ],
)
def test_rhythm_flag_music_readback_ignores_write_limits(sku: str, body: tuple[int, ...]) -> None:
    reply = decode(MODELS[sku].resolve(protocol="1/1"), frame(0xAA, 0x05, 0x0F, *body))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", body[0])


@pytest.mark.parametrize("sku", ["H6072", "H6076"])
def test_same_floor_preset_invalidates_retained_settings_only_when_changed(sku: str) -> None:
    model = MODELS[sku].resolve(protocol="1/1")
    state = DeviceState(lambda: model, retained_palette=False)
    for sensitivity, changed in ((50, False), (51, True)):
        reply = decode(model, frame(0xAA, 5, 0x0F, 0x4D, sensitivity))
        assert isinstance(reply, Reply)
        if sensitivity == 50:
            state.observe(reply.fields, reply.inline_music)
        revision = state.appearance_revision
        state.observe(reply.fields, reply.inline_music)
        assert (state.appearance_revision != revision) is changed


def test_combined_music_preserves_matching_detail_but_detects_sensitivity_changes() -> None:
    model = MODELS["H6076"].resolve(protocol="2/1")
    state = DeviceState(lambda: model, retained_palette=False)
    standalone = decode(model, frame(0xAA, 5, 0x0F, 4, 50, 1, 1, 12, 34, 56))
    assert isinstance(standalone, Reply)
    state.observe(standalone.fields, standalone.inline_music, source=standalone.key[0])
    revision = state.appearance_revision
    for tail, level, style, colour, changes in (
        ((), 50, 1, (12, 34, 56), 0),
        ((50,), 50, 1, (12, 34, 56), 0),
        ((51,), 51, 1, (12, 34, 56), 1),
        ((51, 0, 1, 2, 3), 51, 0, (12, 34, 56), 2),
        ((255, 0, 1, 2, 3, 4), 99, 0, (2, 3, 4), 3),
        ((99, 0, 0), 99, 0, None, 4),
    ):
        (packet,) = bulk_frames(bytes((5, 2 + len(tail), 0x0F, 4, *tail)))
        reply = decode(model, packet)
        assert isinstance(reply, Reply)
        state.observe(reply.fields, reply.inline_music, source=reply.key[0])
        assert state.inline_music is not None and state.inline_music.sensitivity == level
        assert state.inline_music.style == style
        assert state.inline_music.colour == colour
        assert state.appearance_revision == revision + changes


@pytest.mark.parametrize("mode", [0x00, 0x0C, 0x0F, 0x47, 0x7E])
def test_a_mode_the_lamp_does_not_have_is_reported_without_details(mode: int) -> None:
    reply = decode(MODELS["H61F5"].resolve(protocol="2/2"), frame(0xAA, 0x05, mode, 0x04, 100, 1, 0))

    assert isinstance(reply, Reply) and set(reply.fields) == {"mode"}
    reported = reply.fields["mode"]
    if mode in (0x47, 0x7E):
        assert reported == UNKNOWN_MODE
        return
    assert isinstance(reported, tuple)
    assert reported[0] not in {"static", "scene", "diy", "music"} and reported[1] is None


def test_plain_music_readback_accepts_unknown_mode_and_reported_sensitivity() -> None:
    reply = decode(MODELS["H6127"].resolve(protocol="1/1"), frame(0xAA, 0x05, 0x01, 7, 100))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 7)


def test_early_music_readback_ignores_write_limits_and_unused_flags() -> None:
    reply = decode(MODELS["H6199"].resolve(protocol="1/1"), frame(0xAA, 0x05, 0x0C, 5, 100, 2, 2, 1, 2, 3))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 5)


@pytest.mark.parametrize(("firmware", "editable"), [("1.00.01", False), ("1.03.01", True)])
def test_studio_offers_sensitivity_only_when_the_selector_sends_it(firmware: str, editable: bool) -> None:
    model = MODELS["H6102"].resolve(firmware=firmware, hardware="1.00.00", protocol="1/1")
    music = catalogue(model)["music"]
    assert (music["sensitivity_min"] < music["sensitivity_max"]) is editable


def test_retained_colour_reuse_after_readback() -> None:
    model = MODELS["H6102"].resolve(firmware="1.00.01", hardware="1.00.00", protocol="1/1")
    reply = decode(model, frame(0xAA, 0x05, 0x01, 1, 9, 1, 2, 3))
    assert isinstance(reply, Reply)
    intent = intents.complete(intents.MusicIntent("rolling"), reply.fields.get, model=model)
    assert intent.colour == (1, 2, 3)


def test_retained_music_readback_keeps_unknown_modes_and_retained_fields() -> None:
    model = MODELS["H6102"].resolve(protocol="1/1")
    reply = decode(model, frame(0xAA, 0x05, 0x01, 7, 50))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 7)
    assert reply.fields["music_retained"] == 50

    reply = decode(model, frame(0xAA, 0x05, 0x01, 1, 9, 1, 2, 3))

    assert isinstance(reply, Reply)
    assert reply.fields["music_retained"] == 9
    assert reply.fields["music_colour"] == (1, 2, 3)


@pytest.mark.parametrize(
    ("sku", "protocol"), [("H6138", None), ("H6139", None), ("H613B", "65535/255"), ("H6159", None), ("H6195", "1/1")]
)
def test_styled_music_readback_accepts_out_of_range_fields(sku: str, protocol: str | None) -> None:
    model = MODELS[sku].resolve(protocol=protocol, firmware="1.06.10")
    reply = decode(model, frame(0xAA, 0x05, 0x0E, 1, 100, 1, 10, 11, 12))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 1)


@pytest.mark.parametrize(
    ("sku", "prefix", "flags"),
    [
        ("H6072", "0f 04 32 01 01", {"style": 1, "has_fixed_colour": 1}),
        ("H1A42", "13 03 64 01", {"sensitivity": 99, "has_fixed_colour": 1}),
        ("H1A43", "13 04 32 01 01", {"style": 1, "has_fixed_colour": 1}),
        ("H1AB2", "13 85 32 01", {"has_fixed_colour": 1}),
        ("H6199", "0c 05 32 00 01", {"is_calm": 0, "has_fixed_colour": 1}),
        ("H6127", "01 01 32", {}),
    ],
)
def test_music_readback_preserves_known_fields_and_opaque_suffix(sku: str, prefix: str, flags: dict[str, int]) -> None:
    model = MODELS[sku].resolve(protocol="1/1")
    packet = frame(0xAA, 0x05, bytes.fromhex(f"{prefix} 12 34 56 78"))
    notify = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
    music = notify.body.body.mode_body

    assert (music.rgb.red, music.rgb.green, music.rgb.blue) == (18, 52, 86)
    assert {name: getattr(music, name) for name in flags} == flags
    assert music.unknown_tail == packet[2 + len(bytes.fromhex(prefix)) + 3 : -1]


@pytest.mark.parametrize(
    ("sku", "pair", "firmware", "colour"),
    [
        ("H6072", "1/1", "1.02.99", (1, 2, 3)),
        ("H6072", "1/1", "1.03.00", None),
        ("H6072", "2/1", "2.02.00", None),
        ("H6076", "2/1", "1.01.99", (1, 2, 3)),
        ("H6076", "2/1", "1.02.00", None),
        ("H60B2", "1/1", "1.03.00", (1, 2, 3)),
    ],
)
def test_floor_standalone_colour_depends_on_reader(sku, pair, firmware, colour) -> None:
    model = MODELS[sku].resolve(protocol=pair, firmware=firmware)
    reply = decode(model, frame(0xAA, 5, 0x0F, 77, 100, 1, 1, 2, 3))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.colour == colour
    assert reply.inline_music.complete == (colour is not None)


@pytest.mark.parametrize(("sku", "code"), [("H6097", 51), ("H6099", 77)])
def test_music_flag_offsets_follow_the_reply_not_the_programme_menu(sku, code) -> None:
    model = MODELS[sku].resolve(protocol="1/1")
    reply = decode(model, frame(0xAA, 5, 0x13, code, 120, 1, 1, 2, 3, 4))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.sensitivity == 99
    assert reply.inline_music.colour == ((1, 2, 3) if sku == "H6097" else (2, 3, 4))


@pytest.mark.parametrize("sku", ["H6072", "H6076", "H60B2"])
@pytest.mark.parametrize("code", [50, 77, 78, 79, 80, 81])
def test_uploaded_floor_music_has_no_inline_colour(sku: str, code: int) -> None:
    model = MODELS[sku].resolve(protocol="1/1")
    packet = frame(0xAA, 5, 15, code, 100, 1, 12, 34, 56)
    notify = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
    music = notify.body.body.mode_body
    assert music.raw_sensitivity == 100
    assert music.sensitivity == 99
    assert music.unknown_tail == packet[5:-1]
