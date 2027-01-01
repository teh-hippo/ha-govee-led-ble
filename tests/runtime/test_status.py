"""Replies decode in the form the lamp's identity gives: segment page layouts, and acknowledgements of its uploads."""

from dataclasses import replace
from functools import partial
from types import SimpleNamespace

import pytest

from custom_components.ha_govee_led_ble.models.put_back import BRIGHTNESS_NUMBER
from custom_components.ha_govee_led_ble.models.static_colour import Read as ColourReader
from custom_components.ha_govee_led_ble.models.static_colour import (
    StaticColour,
    colour_from_mode_reply,
    flagged,
    signed,
    white_or_its_reported_rgb,
)
from custom_components.ha_govee_led_ble.models.status import ColourMode, exactly_one
from custom_components.ha_govee_led_ble.models.vocab import Read
from custom_components.ha_govee_led_ble.protocol.converters import RGB_WHITE, KelvinRange
from custom_components.ha_govee_led_ble.protocol.transport import (
    COMMAND_PREFIX,
    COUNTED_UPLOAD_COMMAND,
    COUNTED_UPLOAD_PREFIX,
    QUERY_PREFIX,
)
from custom_components.ha_govee_led_ble.protocol.writers import whole_colour
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import Cmd
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import Query
from custom_components.ha_govee_led_ble.runtime import status
from custom_components.ha_govee_led_ble.runtime.intents import (
    Brightness,
    MusicIntent,
    PaletteDiy,
    SegmentColour,
    SegmentColourTemp,
    frames,
    kelvin_segments,
)
from custom_components.ha_govee_led_ble.runtime.intents import Query as QueryIntent
from custom_components.ha_govee_led_ble.runtime.operations import requested_fields
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.fake_lamp import frame
from tests.identified import resolve_for
from tests.lamps import HPAGES, HVIDEO, NATIVE
from tests.lamps.connection import scheduled
from tests.runtime.products import pair


def _bulb(unit, spec, via, read, *, layout=colour_from_mode_reply):
    yield spec.upload_answered_after_last_packet(seconds=6.0, packets=100)
    yield spec.light(
        rgb=StaticColour(whole_colour.static_colour, layout, white_or_its_reported_rgb, swatches=None),
        white=via.kelvin(2000, 9000, direct_rgb=RGB_WHITE, palette_aliases=False),
        confirm_rgb=read.ack,
        confirm_white=read.ack,
        power=via.power,
        brightness=via.percent(confirm=read.ack),
        confirm_power=read.power,
        power_is_on=exactly_one,
    )
    yield spec.reports(read.mode)
    yield spec.reports(*scheduled(read, Read.POWER, Read.COLOUR_MODE))


MODEL = resolve_for(replace(HPAGES, describe=_bulb))

RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)
PAGE = [(10, RED), (20, GREEN), (30, BLUE), (40, WHITE)]


def test_brightness_reply_scaling_is_independent_of_command_selection(monkeypatch) -> None:
    model = resolve_for(HVIDEO, protocol="1/1")
    monkeypatch.setattr(type(model), "commands", MODEL.commands)
    data = frame(QUERY_PREFIX, Query.Domain.brightness, 20)
    assert decode(model, data) == Reply(("brightness", 0), {"brightness": 1, BRIGHTNESS_NUMBER: 20})
    assert requested_fields(model, Brightness(20)) == {"brightness": 1}


def _full(group: int, records: list[tuple[int, tuple[int, int, int]]]) -> bytes:
    return frame(QUERY_PREFIX, Query.Domain.segments, group, b"".join(bytes([level, *rgb]) for level, rgb in records))


@pytest.mark.parametrize(
    ("model", "identity", "data", "fields"),
    [
        pytest.param(
            HPAGES,
            ("1.06.00", "1.00.02", "2/1"),
            _full(2, PAGE[:3]),
            {
                **{("level", n): level for n, (level, _rgb) in enumerate(PAGE[:3], 4)},
                **{("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE[:3], 4)},
            },
            id="three-per-page",
        ),
        pytest.param(
            HPAGES,
            ("1.00.11", "3.08.01", "3/1"),
            _full(2, PAGE),
            {
                **{("level", n): level for n, (level, _rgb) in enumerate(PAGE, 5)},
                **{("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE, 5)},
            },
            id="four-per-page",
        ),
        pytest.param(
            HVIDEO,
            ("1.06.00", "1.00.05", "1/1"),
            frame(QUERY_PREFIX, Query.Domain.colour_segments, 2, b"".join(bytes(rgb) for _level, rgb in PAGE)),
            {("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE, 5)},
            id="colour-only",
        ),
    ],
)
def test_segment_pages_follow_the_identity(model, identity, data, fields) -> None:
    reply = decode(resolve_for(model, identity[2], firmware=identity[0], hardware=identity[1]), data)

    assert isinstance(reply, Reply) and dict(reply.fields) == fields


def test_binary_serial_device_info_reply_stays_out_of_identity_and_waiter_key() -> None:
    model = resolve_for(NATIVE)
    assert reply_keys(model, frames(model, QueryIntent(Read.HARDWARE))) == [("hardware", 0)]
    assert decode(model, frame(QUERY_PREFIX, Query.Domain.hardware, 2, b"12345678")) == Reply(("hardware", 2))
    assert decode(model, frame(QUERY_PREFIX, Query.Domain.firmware, 0)) == Reply(
        ("firmware", 0), identity={"firmware": ""}
    )


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        (bytes.fromhex("1122330000000000"), (17, 34, 51)),
        (bytes.fromhex("ffffff0fa0ffd5a1"), 4000),
    ],
)
def test_standalone_whole_static_mode_decodes_rgb_and_kelvin(payload: bytes, expected: object) -> None:
    bulb = MODEL
    reply = decode(bulb, frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, payload))
    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == expected


@pytest.mark.parametrize("tag", [0x02, 0x0D])
@pytest.mark.parametrize(
    ("layout", "payload", "number", "colour"),
    [
        (colour_from_mode_reply, "11223301ffeede00", None, None),
        (flagged(KelvinRange(2000, 9000, palette_aliases=True)), "11223302ffeede00", None, (17, 34, 51)),
        (flagged(KelvinRange(2000, 9000, palette_aliases=True)), "11223301ffeede00", None, 5500),
        (flagged(KelvinRange(2000, 9000, palette_aliases=True)), "ffffff0100000000", None, None),
        (signed, "1122330000ffeede", 0, (17, 34, 51)),
        (signed, "11223301ffffeede", 511, 511),
        (signed, "112233fff0ffeede", -16, (255, 238, 222)),
    ],
)
def test_whole_colour_reply_layout_is_independent_of_tag(
    tag: int, layout: ColourReader, payload: str, number: int | None, colour: object
) -> None:
    bulb = resolve_for(replace(HPAGES, sku="HWHOLE", describe=partial(_bulb, layout=layout)))
    reply = decode(bulb, frame(QUERY_PREFIX, Query.Domain.colour_mode, tag, bytes.fromhex(payload)))

    assert reply == Reply(
        ("colour_mode", 0),
        {"mode": ("static", number), **({("colour", 1): colour} if colour is not None else {})},
    )


def test_kelvin_marked_companion_alias_decodes_as_kelvin(monkeypatch) -> None:
    bulb = resolve_for(
        replace(HPAGES, describe=partial(_bulb, layout=flagged(KelvinRange(2000, 9000, palette_aliases=True))))
    )
    mode = SimpleNamespace(
        mode=ColourMode.whole_static,
        mode_body=SimpleNamespace(
            flagged=SimpleNamespace(kelvin=0, is_kelvin=1, companion=SimpleNamespace(red=255, green=209, blue=163)),
        ),
    )
    notify = SimpleNamespace(
        header=QUERY_PREFIX,
        body=SimpleNamespace(domain=SimpleNamespace(name="colour_mode"), body=mode),
    )
    monkeypatch.setattr(status, "parse", lambda *_args, **_kwargs: notify)

    reply = decode(bulb, frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, bytes(16)))

    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == 4000


def test_paired_colour_write_reply_confirmation_and_restore() -> None:
    model = resolve_for(pair())
    assert frames(model, SegmentColour((((1,), RED),)))[0][:9] == bytes.fromhex("33050d01ff00000000")
    assert reply_keys(model, frames(model, SegmentColour((((1,), RED),)))) == [("ack", 0x33, 5)]
    assert frames(model, SegmentColourTemp((2,), 4000))[0][:9] == bytes.fromhex("33050d02ffd5a10fa0")
    reply = decode(
        model,
        frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, bytes.fromhex("ff000000000000000fa0")),
    )
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("static", None), ("colour", 1): RED, ("colour", 2): 4000}
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    generations = state.request({("colour", 2): 4000})
    state.finish(generations)
    state.observe(reply.fields)
    assert state.confirmed(generations)
    baseline = state.baseline
    assert baseline == {("colour", 1): RED, ("colour", 2): 4000}
    invalid = decode(
        model,
        frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, bytes.fromhex("ff0000ffff1122330000")),
    )
    assert isinstance(invalid, Reply)
    state.observe(invalid.fields)
    assert state.value(("colour", 1)) is None
    assert state.baseline is None
    assert invalid.fields[("colour", 2)] == (17, 34, 51)


@pytest.mark.parametrize(("target", "mask"), [("left_bar", 0x01), ("right_bar", 0x10), (None, 0x11)])
def test_paired_music_colours_the_chosen_light(target: str | None, mask: int) -> None:
    model = resolve_for(pair())
    sent = frames(model, MusicIntent("rhythm", 30, colour=(1, 2, 3), colour_target=target))
    assert sent[0][:11] == bytes([0x33, 5, 0x13, 3, 30, 0, 1, mask, 1, 2, 3])
    assert reply_keys(model, sent) == [("ack", 0x33, 5)]


@pytest.mark.parametrize("selector", [Cmd.MultiSub.static, Cmd.MultiSub.whole_static])
def test_segmented_bar_kelvin_is_authoritative_over_page_colours(selector: int) -> None:
    model = resolve_for(pair(size=4))
    reply = decode(model, frame(QUERY_PREFIX, Query.Domain.colour_mode, selector, bytes.fromhex("000fa00000")))
    assert isinstance(reply, Reply)
    assert reply.fields == {
        "mode": ("static", None),
        ("bar_kelvin", 1): 4000,
        ("bar_kelvin", 2): 0,
        ("colour", 1): 4000,
        ("colour", 2): 4000,
    }
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    state.observe(reply.fields)
    page = {("colour", 1): RED, ("colour", 2): RED, ("colour", 3): BLUE}
    assert state.overlay_bar_kelvin(page) == {("colour", 1): 4000, ("colour", 2): 4000, ("colour", 3): BLUE}
    assert kelvin_segments(model, (2,)) == (2,)
    grouped = resolve_for(pair(size=4, grouped=True))
    assert kelvin_segments(grouped, (2,)) == (1, 2)
    assert not state.matches(("colour", 3), 4000, model.commands.kelvin(4000)[1])


def test_a_counted_upload_waits_for_one_acknowledgement_at_its_end() -> None:
    model = resolve_for(
        HVIDEO, firmware="1.06.00", hardware="1.00.05", protocol="1/1"
    )  # protocol 1/1 counts its uploads
    sent = frames(model, PaletteDiy(((0, 0),), 50, (RED, GREEN), combined=False, code=1))

    keys = reply_keys(model, sent)

    upload_ack = ("ack", COUNTED_UPLOAD_PREFIX, COUNTED_UPLOAD_COMMAND)
    assert keys == [None] * (len(sent) - 2) + [upload_ack, ("ack", COMMAND_PREFIX, Cmd.CommandOp.multi)]
    assert decode(model, frame(COUNTED_UPLOAD_PREFIX, COUNTED_UPLOAD_COMMAND)) == Ack(upload_ack, True)
