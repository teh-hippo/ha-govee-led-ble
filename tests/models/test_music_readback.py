import pytest

from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.protocol.frame import parse, schema_root
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import UNKNOWN_MODE, Reply, decode
from custom_components.ha_govee_led_ble.studio.projection import catalogue
from tests.fake_lamp import bulk_frames
from tests.frames import frame
from tests.identified import resolve_for


@pytest.mark.parametrize("protocol", ["1/1", "1/2"])
@pytest.mark.parametrize(("raw", "expected"), [(50, 50), (255, 99)])
def test_h1771_music_sensitivity_in_standalone_and_combined_status(protocol, raw, expected) -> None:
    model = resolve_for(MODELS["H1771"], protocol=protocol)
    for packet in (frame(0xAA, 5, 0x13, 4, raw), *bulk_frames(bytes([5, 3, 0x13, 4, raw]))):
        reply = decode(model, packet)
        assert isinstance(reply, Reply) and reply.inline_music is not None
        assert reply.inline_music.sensitivity == expected
        assert not reply.inline_music.complete


@pytest.mark.parametrize("protocol", ["1/1", "2/1"])
def test_h6042_sensitivity_precedes_music_code(protocol) -> None:
    model = resolve_for(MODELS["H6042"], protocol=protocol)
    reply = decode(model, frame(0xAA, 5, 0x13, 100, 75, 1))
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("music", 75)
    assert reply.inline_music is not None and reply.inline_music.sensitivity == 99
    assert reply.inline_music.style == 1
    assert not reply.inline_music.complete


@pytest.mark.parametrize("protocol", ["1/1", "2/1", "2/2"])
def test_h607c_music_tail_does_not_change_live_ownership(protocol) -> None:
    model = resolve_for(MODELS["H607C"], protocol=protocol)
    state = DeviceState(lambda: model, model.product.connection.section_pages_report_static_appearance_in_any_mode)
    revisions = []
    for tail in (bytes(5), bytes([1, 1, 2, 3, 4])):
        reply = decode(model, frame(0xAA, 5, 0x13, 4, 255, tail))
        assert isinstance(reply, Reply) and reply.inline_music is not None
        assert reply.inline_music.sensitivity == 255
        assert not reply.inline_music.complete and reply.inline_music.colour is None
        state.observe(reply.fields, reply.inline_music)
        revisions.append(state.appearance_revision)
    assert revisions[0] == revisions[1]


@pytest.mark.parametrize(
    ("sku", "protocol"),
    [
        ("H61E5", "1/1"),
        ("H1A42", "1/1"),
        ("H1A43", "1/1"),
        ("H1AB2", "1/1"),
        ("H61F5", "2/2"),
        ("H61F5", "3/1"),
        ("H61F5", "4/1"),
    ],
)
def test_panel_music_readback_distinguishes_short_and_styled_replies(sku, protocol) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    for code in (50, 77, 78, 79, 80, 81):
        short = decode(model, frame(0xAA, 5, 0x13, code, 100, 1, 1, 2, 3))
        assert isinstance(short, Reply) and short.inline_music is not None
        assert short.inline_music.sensitivity == 99
        assert not short.inline_music.complete and short.inline_music.colour is None
    styled = decode(model, frame(0xAA, 5, 0x13, 4, 42, 1, 1, 2, 3, 4))
    assert isinstance(styled, Reply) and styled.inline_music is not None
    assert styled.inline_music.style == 1
    assert styled.inline_music.colour == (2, 3, 4)


@pytest.mark.parametrize(
    ("sku", "code", "prefix", "style"),
    [
        ("H61F5", 5, (1,), None),
        ("H7020", 3, (2, 1), 2),
        ("H7046", 65, (1,), None),
        ("H705A", 5, (1,), None),
        ("H705F", 74, (1,), None),
        ("H66A0", 5, (2, 1), 2),
        ("H70C2", 5, (2, 1), 2),
        ("H8604", 4, (2, 0, 1), 2),
    ],
)
def test_music_colour_changes_without_a_programme_change(sku, code, prefix, style) -> None:
    model = resolve_for(MODELS[sku], protocol="2/2" if sku == "H61F5" else "1/1")
    state = DeviceState(lambda: model, False)
    for red in (10, 11):
        reply = decode(model, frame(0xAA, 5, 0x13, code, 120, *prefix, red, 22, 33))
        assert isinstance(reply, Reply) and reply.inline_music is not None
        assert reply.inline_music.sensitivity == 99
        assert reply.inline_music.style == style
        assert reply.inline_music.colour == (red, 22, 33)
        revision = state.appearance_revision
        state.observe(reply.fields, reply.inline_music, source=reply.key[0])
        assert state.appearance_revision > revision


@pytest.mark.parametrize(
    ("sku", "codes"),
    [
        ("H705A", (49, 71, 72, 81, 113)),
        ("H705F", (49, 71, 72, 81, 113)),
        ("H66A0", range(48, 56)),
        ("H70C2", range(48, 56)),
    ],
)
def test_uploaded_music_ignores_colour_shaped_padding(sku, codes) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    for code in codes:
        reply = decode(model, frame(0xAA, 5, 0x13, code, 55, 1, 1, 2, 3, 4))
        assert isinstance(reply, Reply) and reply.inline_music is not None
        assert reply.inline_music.sensitivity == 55
        assert not reply.inline_music.complete
        assert reply.inline_music.colour is None and reply.inline_music.style is None


@pytest.mark.parametrize("selector", [0x0C, 0x13])
@pytest.mark.parametrize("protocol", ["1/1", "2/1", "3/1", "4/1"])
def test_camera_music_layout_depends_on_protocol_not_selector(protocol, selector) -> None:
    model = resolve_for(MODELS["H6199"], protocol=protocol)
    reply = decode(model, frame(0xAA, 5, selector, 4, 55, 2, 1, 11, 22, 33))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    unstyled = protocol == "1/1"
    assert reply.inline_music.style == (None if unstyled else 2)
    assert reply.inline_music.colour == ((1, 11, 22) if unstyled else (11, 22, 33))


@pytest.mark.parametrize("selector", [0x03, 0x0C, 0x0E, 0x11, 0x13])
@pytest.mark.parametrize(
    ("sku", "protocol"),
    [
        *(("H612A", protocol) for protocol in ("1/1", "1/2", "2/1")),
        *((sku, "10/1") for sku in ("H617A", "H617C", "H617E", "H617F")),
        *(("H618A", protocol) for protocol in ("2/1", "3/1")),
        ("H619A", "2/1"),
    ],
)
def test_strip_music_always_reports_styled_settings(sku, protocol, selector) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    reply = decode(model, frame(0xAA, 5, selector, 4, 55, 2, 1, 11, 22, 33))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.sensitivity == 55
    assert reply.inline_music.style == 2
    assert reply.inline_music.colour == (11, 22, 33)


@pytest.mark.parametrize("sku", ["H6102", "H6117", "H6125", "H6127", "H6144"])
@pytest.mark.parametrize(
    ("selector", "body", "style", "colour"),
    [
        (0x11, (16, 120, 0), None, None),
        (0x11, (17, 120, 1, 1, 11, 22, 33), 1, (11, 22, 33)),
        (0x11, (18, 120, 1, 11, 22, 33), None, (11, 22, 33)),
        (0x11, (50, 120, 1, 11, 22, 33), None, None),
        (0x13, (3, 120, 1, 1, 11, 22, 33), 1, (11, 22, 33)),
        (0x13, (4, 120, 0, 1, 11, 22, 33), 0, (11, 22, 33)),
        (0x13, (50, 120, 1, 1, 11, 22, 33), None, None),
    ],
)
def test_firmware_1_08_00_strip_music_replies(sku, selector, body, style, colour) -> None:
    reply = decode(resolve_for(MODELS[sku], protocol="1/1", firmware="1.08.00"), frame(0xAA, 5, selector, *body))
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("music", body[0])
    detail = reply.inline_music
    assert detail is not None
    assert (detail.sensitivity, detail.style, detail.colour) == (99, style, colour)
    assert detail.complete is (body[0] != 50)


@pytest.mark.parametrize(
    ("sku", "selector", "body", "colour", "complete"),
    [
        ("H6117", 0x01, (0, 120), None, False),
        ("H6117", 0x01, (1, 120, 11, 22, 33), (11, 22, 33), True),
        ("H6127", 0x01, (2, 120, 11, 22, 33), (11, 22, 33), True),
        ("H6127", 0x01, (3, 120, 11, 22, 33), None, False),
        ("H6125", 0x0C, (0, 120), None, False),
        ("H6125", 0x0C, (3, 120, 1, 11, 22, 33), (11, 22, 33), True),
        ("H6125", 0x0C, (4, 120, 0), None, True),
        ("H6125", 0x0C, (5, 120, 1, 1, 11, 22, 33), None, False),
    ],
)
def test_firmware_1_02_00_strip_music_replies(sku, selector, body, colour, complete) -> None:
    reply = decode(resolve_for(MODELS[sku], protocol="1/1", firmware="1.02.00"), frame(0xAA, 5, selector, *body))
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("music", body[0])
    detail = reply.inline_music
    assert detail is not None and detail.style is None
    assert (detail.sensitivity, detail.colour, detail.complete) == (99, colour, complete)


def test_h605c_music_reports_its_style_and_colour_but_not_with_energetic() -> None:
    model = resolve_for(MODELS["H605C"], protocol="1/1")
    energetic = decode(model, frame(0xAA, 5, 0x13, 5, 120, 0, 0))
    assert isinstance(energetic, Reply) and energetic.inline_music is not None
    assert (energetic.inline_music.style, energetic.inline_music.colour, energetic.inline_music.complete) == (
        None,
        None,
        False,
    )
    for code in (3, 4):
        reply = decode(resolve_for(MODELS["H605C"], protocol="1/1"), frame(0xAA, 5, 0x13, code, 120, 1, 1, 11, 22, 33))
        assert isinstance(reply, Reply) and reply.inline_music is not None
        detail = reply.inline_music
        assert (detail.sensitivity, detail.style, detail.colour) == (99, 1, (11, 22, 33))


def test_h60b0_music_reports_only_its_sensitivity() -> None:
    reply = decode(resolve_for(MODELS["H60B0"], protocol="1/1"), frame(0xAA, 5, 0x13, 48, 120, 1, 1, 11, 22, 33))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    detail = reply.inline_music
    assert (detail.sensitivity, detail.style, detail.colour, detail.complete) == (99, None, None, False)


@pytest.mark.parametrize("sku", ["H6046", "H6053"])
@pytest.mark.parametrize(
    ("selector", "body", "style", "complete"),
    [
        (0x13, (3, 120, 1, 0), 1, True),
        (0x13, (3, 120, 1, 1, 11, 22, 33, 44, 55, 66), 1, False),
        (0x13, (5, 120, 0), None, True),
        (0x13, (5, 120, 1, 11, 22, 33, 44, 55, 66), None, False),
        (0x0C, (5, 120, 1, 0), 1, True),
        (0x0C, (6, 120, 1, 11, 22, 33, 44, 55, 66), None, False),
        (0x13, (73, 120, 0, 0), None, False),
    ],
)
def test_bar_music_reports_its_settings_without_choosing_a_bar_colour(sku, selector, body, style, complete) -> None:
    reply = decode(resolve_for(MODELS[sku], protocol="1/1"), frame(0xAA, 5, selector, *body))
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("music", body[0])
    detail = reply.inline_music
    assert detail is not None and detail.colour is None
    assert (detail.sensitivity, detail.style, detail.complete) == (99, style, complete)


def test_hdmi_music_requires_an_exact_fixed_colour_flag() -> None:
    reply = decode(resolve_for(MODELS["H8604"], protocol="1/1"), frame(0xAA, 5, 0x13, 5, 55, 2, 1, 2, 3, 4, 5))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.colour is None


@pytest.mark.parametrize("tail", [(), (55,), (55, 1, 12, 34)])
def test_combined_chromatic_music_does_not_invent_missing_colour(tail) -> None:
    model = resolve_for(MODELS["H7046"], protocol="1/1")
    (packet,) = bulk_frames(bytes((5, 2 + len(tail), 0x13, 65, *tail)))
    reply = decode(model, packet)
    assert isinstance(reply, Reply) and reply.fields["mode"] == ("music", 65)
    if tail:
        assert reply.inline_music is not None and reply.inline_music.sensitivity == 55
        assert not reply.inline_music.complete and reply.inline_music.colour is None
    else:
        assert reply.inline_music is None


@pytest.mark.parametrize(("code", "raw", "expected"), [(3, 42, 42), (0x59, 100, 99), (0x8E, 255, 99)])
def test_h7025_music_reports_sensitivity_without_palette(code, raw, expected) -> None:
    model = resolve_for(MODELS["H7025"], protocol="1/1")
    reply = decode(model, frame(0xAA, 5, 0x13, code, raw))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.fields["mode"] == ("music", code)
    assert reply.inline_music.sensitivity == expected
    assert not reply.inline_music.complete


@pytest.mark.parametrize(
    ("sku", "control", "maximum", "default"),
    [("H6097", "speed", 12, 12), ("H6099", "speed", 10, 7), ("H612A", "segment_count", 10, 10)],
)
def test_day_and_night_studio_controls(sku: str, control: str, maximum: int, default: int) -> None:
    settings = catalogue(resolve_for(MODELS[sku], protocol="1/1"))["music"]["settings"]
    parameters = settings["day_and_night"]["parameters"]
    assert ("segment_count" in parameters) is (control == "segment_count")
    speed = parameters[control]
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
    reply = decode(resolve_for(MODELS[sku], protocol="1/1"), frame(0xAA, 0x05, 0x0F, *body))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", body[0])


@pytest.mark.parametrize("sku", ["H6072", "H6076"])
def test_same_floor_preset_invalidates_retained_settings_only_when_changed(sku: str) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    for sensitivity, changed in ((50, False), (51, True)):
        reply = decode(model, frame(0xAA, 5, 0x0F, 0x4D, sensitivity))
        assert isinstance(reply, Reply)
        if sensitivity == 50:
            state.observe(reply.fields, reply.inline_music)
        revision = state.appearance_revision
        state.observe(reply.fields, reply.inline_music)
        assert (state.appearance_revision != revision) is changed


@pytest.mark.parametrize("selector", [0x0F, 0x13])
def test_combined_music_preserves_matching_detail_but_detects_sensitivity_changes(selector: int) -> None:
    model = resolve_for(MODELS["H6076"], protocol="2/1")
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    standalone = decode(model, frame(0xAA, 5, 0x0F, 4, 50, 1, 1, 12, 34, 56))
    assert isinstance(standalone, Reply)
    state.observe(standalone.fields, standalone.inline_music, source=standalone.key[0])
    revision = state.appearance_revision
    for tail, level, style, colour, changes in (
        ((50, 1, 1, 12, 34, 56), 50, 1, (12, 34, 56), 0),
        ((), 50, 1, (12, 34, 56), 0),
        ((50,), 50, 1, (12, 34, 56), 0),
        ((51,), 51, 1, (12, 34, 56), 1),
        ((51, 0, 1, 2, 3), 51, 0, (12, 34, 56), 2),
        ((255, 0, 1, 2, 3, 4), 99, 0, (2, 3, 4), 3),
        ((99, 0, 0), 99, 0, None, 4),
    ):
        (packet,) = bulk_frames(bytes((5, 2 + len(tail), selector, 4, *tail)))
        reply = decode(model, packet)
        assert isinstance(reply, Reply)
        assert reply.fields["mode"] == ("music", 4)
        state.observe(reply.fields, reply.inline_music, source=reply.key[0])
        assert state.inline_music is not None and state.inline_music.sensitivity == level
        assert state.inline_music.style == style
        assert state.inline_music.colour == colour
        assert state.appearance_revision == revision + changes


@pytest.mark.parametrize("mode", [0x00, 0x0C, 0x0F, 0x47, 0x7E])
def test_a_mode_the_lamp_does_not_have_is_reported_without_details(mode: int) -> None:
    reply = decode(resolve_for(MODELS["H61F5"], protocol="2/2"), frame(0xAA, 0x05, mode, 0x04, 100, 1, 0))

    assert isinstance(reply, Reply) and set(reply.fields) == {"mode"}
    reported = reply.fields["mode"]
    if mode in (0x47, 0x7E):
        assert reported == UNKNOWN_MODE
        return
    assert isinstance(reported, tuple)
    assert reported[0] not in {"static", "scene", "diy", "music"} and reported[1] is None


def test_plain_music_readback_accepts_unknown_mode_and_reported_sensitivity() -> None:
    reply = decode(resolve_for(MODELS["H6127"], protocol="1/1"), frame(0xAA, 0x05, 0x01, 7, 100))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 7)


def test_music_0c_readback_ignores_write_limits_and_unused_flags() -> None:
    reply = decode(resolve_for(MODELS["H6199"], protocol="1/1"), frame(0xAA, 0x05, 0x0C, 5, 100, 2, 2, 1, 2, 3))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 5)
    assert reply.inline_music is not None and reply.inline_music.sensitivity == 99
    assert reply.inline_music.style == 2 and reply.inline_music.colour == (1, 2, 3)

    short = decode(resolve_for(MODELS["H6199"], protocol="1/1"), frame(0xAA, 5, 0x13, 0, 42, 1, 1, 2, 3))
    assert isinstance(short, Reply) and short.inline_music is not None
    assert not short.inline_music.complete and short.inline_music.colour is None


@pytest.mark.parametrize(("firmware", "editable"), [("1.00.01", False), ("1.03.01", True)])
def test_studio_offers_sensitivity_only_when_the_selector_sends_it(firmware: str, editable: bool) -> None:
    model = resolve_for(MODELS["H6102"], firmware=firmware, hardware="1.00.00", protocol="1/1")
    music = catalogue(model)["music"]
    assert (music["sensitivity_min"] < music["sensitivity_max"]) is editable


def test_retained_colour_reuse_after_readback() -> None:
    model = resolve_for(MODELS["H6102"], firmware="1.00.01", hardware="1.00.00", protocol="1/1")
    reply = decode(model, frame(0xAA, 0x05, 0x01, 1, 9, 1, 2, 3))
    assert isinstance(reply, Reply)
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    state.observe(reply.fields, reply.inline_music)
    intent = intents.complete(intents.MusicIntent("rolling"), state.reported, model=model)
    assert intent.colour == (1, 2, 3)


def test_retained_music_readback_keeps_unknown_modes_and_retained_fields() -> None:
    model = resolve_for(MODELS["H6102"], protocol="1/1")
    reply = decode(model, frame(0xAA, 0x05, 0x01, 7, 50))

    assert isinstance(reply, Reply)
    assert reply.fields["mode"] == ("music", 7)
    assert reply.fields["music_retained"] == 50

    reply = decode(model, frame(0xAA, 0x05, 0x01, 1, 9, 1, 2, 3))

    assert isinstance(reply, Reply)
    assert reply.fields["music_retained"] == 9
    assert reply.inline_music is not None and reply.inline_music.colour == (1, 2, 3)


@pytest.mark.parametrize(
    ("sku", "protocol"), [("H6138", None), ("H6139", None), ("H613B", "65535/255"), ("H6159", None), ("H6195", "1/1")]
)
def test_styled_music_readback_accepts_out_of_range_fields(sku: str, protocol: str | None) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol, firmware="1.06.10")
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
        ("H6199", "0c 05 32 00 01", {"style": 0, "has_fixed_colour": 1}),
        ("H6127", "01 01 32", {}),
    ],
)
def test_music_readback_preserves_known_fields_and_opaque_suffix(sku: str, prefix: str, flags: dict[str, int]) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    packet = frame(0xAA, 0x05, bytes.fromhex(f"{prefix} 12 34 56 78"))
    notify = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
    music = notify.body.body.mode_body
    if sku == "H6199":
        music = music.protocol_1_1_music

    assert (music.rgb.red, music.rgb.green, music.rgb.blue) == (18, 52, 86)
    assert {name: getattr(music, name) for name in flags} == flags
    assert music.unknown_tail == packet[2 + len(bytes.fromhex(prefix)) + 3 : -1]


@pytest.mark.parametrize(
    ("sku", "pair", "firmware", "colour"),
    [
        ("H6072", "1/1", "1.02.99", (1, 2, 3)),
        ("H6072", "1/1", "1.03.00", None),
        ("H6072", "2/1", "2.02.00", None),
        ("H6076", "1/1", "1.01.99", (1, 2, 3)),
        ("H6076", "1/1", "1.02.00", None),
        ("H6076", "2/1", "1.01.99", (1, 2, 3)),
        ("H6076", "2/1", "1.02.00", None),
        ("H60B2", "1/1", "1.03.00", (1, 2, 3)),
    ],
)
def test_floor_standalone_colour_depends_on_reader(sku, pair, firmware, colour) -> None:
    model = resolve_for(MODELS[sku], protocol=pair, firmware=firmware)
    reply = decode(model, frame(0xAA, 5, 0x0F, 77, 100, 1, 1, 2, 3))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.colour == colour
    assert reply.inline_music.complete == (colour is not None)

    uploaded = decode(model, frame(0xAA, 5, 0x13, 77, 100, 1, 1, 2, 3))
    assert isinstance(uploaded, Reply) and uploaded.inline_music is not None
    assert uploaded.fields["mode"] == ("music", 77)
    assert uploaded.inline_music.sensitivity == 99
    assert uploaded.inline_music.colour is None and not uploaded.inline_music.complete

    rhythm = decode(model, frame(0xAA, 5, 0x13, 4, 50, 1, 1, 12, 34, 56))
    assert isinstance(rhythm, Reply) and rhythm.inline_music is not None
    assert rhythm.inline_music.style == 1
    assert rhythm.inline_music.colour == (12, 34, 56)


@pytest.mark.parametrize(("sku", "code"), [("H6097", 51), ("H6099", 77)])
def test_music_flag_offsets_follow_the_reply_not_the_programme_menu(sku, code) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    reply = decode(model, frame(0xAA, 5, 0x13, code, 120, 1, 1, 2, 3, 4))
    assert isinstance(reply, Reply) and reply.inline_music is not None
    assert reply.inline_music.sensitivity == 99
    assert reply.inline_music.colour == ((1, 2, 3) if sku == "H6097" else (2, 3, 4))


@pytest.mark.parametrize("sku", ["H6072", "H6076", "H60B2"])
@pytest.mark.parametrize("code", [50, 77, 78, 79, 80, 81])
def test_uploaded_floor_music_has_no_inline_colour(sku: str, code: int) -> None:
    model = resolve_for(MODELS[sku], protocol="1/1")
    packet = frame(0xAA, 5, 15, code, 100, 1, 12, 34, 56)
    notify = parse(schema_root(model.schema).Notify, packet, model.segments, model.status.segment_group_size)
    music = notify.body.body.mode_body
    assert music.raw_sensitivity == 100
    assert music.sensitivity == 99
    assert music.unknown_tail == packet[5:-1]


@pytest.mark.parametrize(("sku", "protocol"), [("H1A42", "1/1"), ("H1A43", "1/1"), ("H1AB2", "1/1"), ("H61F5", "2/2")])
def test_energetic_takes_a_fixed_colour_on_splash_lamps(sku, protocol) -> None:
    model = resolve_for(MODELS[sku], protocol=protocol)
    assert catalogue(model)["music"]["settings"]["energetic"]["colour"]
    selected = intents.frames(model, intents.MusicIntent("energetic", 50, colour=(1, 2, 3)))
    assert selected == [frame(0x33, 5, 0x13, 5, 50, 0, 1, 1, 2, 3)]
    assert intents.frames(model, intents.MusicIntent("energetic", 50)) == [frame(0x33, 5, 0x13, 5, 50, 0, 0)]
