"""Replies decode in the form the lamp's identity gives: segment page layouts, and acknowledgements of its uploads."""

from dataclasses import replace
from types import SimpleNamespace

import pytest

from custom_components.ha_govee_led_ble.models.vocab import (
    Capability,
    Geometry,
    KelvinRange,
    Music,
    MusicMode,
    Read,
    WholeColourLayout,
    resolve,
)
from custom_components.ha_govee_led_ble.protocol.converters import segment_mask_pair
from custom_components.ha_govee_led_ble.protocol.transport import (
    COMMAND_PREFIX,
    EARLY_UPLOAD_COMMAND,
    EARLY_UPLOAD_PREFIX,
    QUERY_PREFIX,
)
from custom_components.ha_govee_led_ble.protocol.writers import paired_colour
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
from tests.lamps import HPAGES as MODEL
from tests.lamps import HVIDEO as VIDEO_MODEL
from tests.lamps import NATIVE, PAIRED_MUSIC

RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)
PAGE = [(10, RED), (20, GREEN), (30, BLUE), (40, WHITE)]


def test_brightness_reply_scaling_is_independent_of_command_selection() -> None:
    early = resolve(VIDEO_MODEL, None, None, (1, 1))
    model = replace(early, commands=MODEL.commands)
    data = frame(QUERY_PREFIX, Query.Domain.brightness, 20)
    assert decode(model, data) == Reply(("brightness", 0), {"brightness": 1})
    assert requested_fields(model, Brightness(20)) == {"brightness": 1}


def _full(group: int, records: list[tuple[int, tuple[int, int, int]]]) -> bytes:
    return frame(QUERY_PREFIX, Query.Domain.segments, group, b"".join(bytes([level, *rgb]) for level, rgb in records))


@pytest.mark.parametrize(
    ("model", "identity", "data", "fields"),
    [
        pytest.param(
            MODEL,
            ("1.06.00", "1.00.02", None),
            _full(2, PAGE[:3]),
            {
                **{("level", n): level for n, (level, _rgb) in enumerate(PAGE[:3], 4)},
                **{("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE[:3], 4)},
            },
            id="three-per-page",
        ),
        pytest.param(
            MODEL,
            ("1.00.11", "3.08.01", (3, 1)),
            _full(2, PAGE),
            {
                **{("level", n): level for n, (level, _rgb) in enumerate(PAGE, 5)},
                **{("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE, 5)},
            },
            id="four-per-page",
        ),
        pytest.param(
            VIDEO_MODEL,
            ("1.06.00", "1.00.05", (1, 1)),
            frame(QUERY_PREFIX, Query.Domain.colour_segments, 2, b"".join(bytes(rgb) for _level, rgb in PAGE)),
            {("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE, 5)},
            id="colour-only",
        ),
    ],
)
def test_segment_pages_follow_the_identity(model, identity, data, fields) -> None:
    reply = decode(resolve(model, *identity), data)

    assert isinstance(reply, Reply) and dict(reply.fields) == fields


def test_segment_page_before_identity_resolves_group_size_is_ignored() -> None:
    assert MODEL.status.segment_group_size is None
    assert decode(MODEL, _full(2, PAGE[:3])) is None


def test_binary_serial_device_info_reply_stays_out_of_identity_and_waiter_key() -> None:
    assert reply_keys(NATIVE, frames(NATIVE, QueryIntent(Read.HARDWARE))) == [("hardware", 0)]
    assert decode(NATIVE, frame(QUERY_PREFIX, Query.Domain.hardware, 2, b"12345678")) == Reply(("hardware", 2))
    assert decode(NATIVE, frame(QUERY_PREFIX, Query.Domain.firmware, 0)) == Reply(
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
    bulb = replace(
        MODEL,
        geometry=replace(MODEL.geometry, sections=1),
        status=replace(MODEL.status, mode_colour=True),
    )
    reply = decode(bulb, frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, payload))
    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == expected


@pytest.mark.parametrize("tag", [0x02, 0x0D])
@pytest.mark.parametrize(
    ("layout", "payload", "number", "colour"),
    [
        (None, "11223301ffeede00", None, None),
        (WholeColourLayout.FLAGGED, "11223302ffeede00", None, (17, 34, 51)),
        (WholeColourLayout.FLAGGED, "11223301ffeede00", None, 5500),
        (WholeColourLayout.FLAGGED, "ffffff0100000000", None, None),
        (WholeColourLayout.SIGNED_KELVIN, "1122330000ffeede", 0, (17, 34, 51)),
        (WholeColourLayout.SIGNED_KELVIN, "11223301ffffeede", 511, 511),
        (WholeColourLayout.SIGNED_KELVIN, "112233fff0ffeede", -16, (255, 238, 222)),
    ],
)
def test_whole_colour_reply_layout_is_independent_of_tag(
    tag: int, layout: WholeColourLayout | None, payload: str, number: int | None, colour: object
) -> None:
    bulb = replace(
        MODEL,
        sku="HWHOLE",
        geometry=Geometry(sections=1),
        status=replace(
            MODEL.status, mode_colour=True, mode_colour_layout=layout, companion_kelvin=KelvinRange(2000, 9000)
        ),
    )
    reply = decode(bulb, frame(QUERY_PREFIX, Query.Domain.colour_mode, tag, bytes.fromhex(payload)))

    assert reply == Reply(
        ("colour_mode", 0),
        {"mode": ("static", number), **({("colour", 1): colour} if colour is not None else {})},
    )


def test_kelvin_marked_companion_alias_decodes_as_kelvin(monkeypatch) -> None:
    bulb = replace(
        MODEL,
        geometry=replace(MODEL.geometry, sections=1),
        status=replace(MODEL.status, mode_colour=True, companion_kelvin=KelvinRange(2000, 9000)),
    )
    mode = SimpleNamespace(
        mode=SimpleNamespace(name="whole_static"),
        mode_body=SimpleNamespace(
            kelvin=0,
            is_kelvin=1,
            companion=SimpleNamespace(red=255, green=209, blue=163),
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
    model = replace(
        MODEL,
        sku="HPAIR",
        capabilities=frozenset(
            {Capability.RGB, Capability.COLOUR_TEMP, Capability.SEGMENT_RGB, Capability.SEGMENT_COLOUR_TEMP}
        ),
        geometry=Geometry(sections=2, lights=2),
        commands=replace(
            MODEL.commands,
            mask=segment_mask_pair,
            writers=replace(MODEL.commands.writers, static_colour=paired_colour.static_colour),
        ),
        status=replace(MODEL.status, mode_pair_colour=True),
        confirm={Capability.SEGMENT_RGB: Read.COLOUR_MODE, Capability.SEGMENT_COLOUR_TEMP: Read.COLOUR_MODE},
    )
    assert frames(model, SegmentColour((((1,), RED),)))[0][:9] == bytes.fromhex("33050d01ff00000000")
    assert reply_keys(model, frames(model, SegmentColour((((1,), RED),)))) == [("ack", 0x33, 5)]
    assert frames(model, SegmentColourTemp((2,), 4000))[0][:9] == bytes.fromhex("33050d10ffd5a10fa0")
    reply = decode(
        model,
        frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, bytes.fromhex("ff000000000000000fa0")),
    )
    assert isinstance(reply, Reply)
    assert reply.fields == {"mode": ("static", None), ("colour", 1): RED, ("colour", 2): 4000}
    state = DeviceState(lambda: model, retained_palette=False)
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


@pytest.mark.parametrize(
    ("writer", "code", "prefix"),
    [(paired_colour.legacy_music, 5, "33050c051e010111ff0000"), (paired_colour.music, 3, "330513031e010111ff0000")],
)
def test_paired_music_uses_the_identity_writer(writer, code: int, prefix: str) -> None:
    model = replace(
        MODEL,
        sku="HPAIR",
        capabilities=frozenset({Capability.MUSIC}),
        music=Music(modes=(MusicMode("rhythm", code, supports_calm=True),)),
        commands=replace(MODEL.commands, writers=replace(MODEL.commands.writers, music_selector=writer)),
    )
    sent = frames(model, MusicIntent("rhythm", sensitivity=30, calm=True, colour=RED, power_on=False))
    assert sent[0].hex().startswith(prefix)
    assert reply_keys(model, sent) == [("ack", 0x33, 5)]


@pytest.mark.parametrize(
    ("writer", "code", "selector"),
    [(paired_colour.legacy_music, 5, 0x0C), (paired_colour.music, 3, 0x13)],
)
@pytest.mark.parametrize(("target", "mask"), [("left", 0x01), ("right", 0x10), (None, 0x11)])
def test_paired_music_target_uses_the_identity_writer(
    writer, code: int, selector: int, target: str | None, mask: int
) -> None:
    model = replace(
        PAIRED_MUSIC,
        music=Music(modes=(MusicMode("rhythm", code, supports_calm=True, colour_targets={"left": 1, "right": 16}),)),
        commands=replace(PAIRED_MUSIC.commands, writers=replace(PAIRED_MUSIC.commands.writers, music_selector=writer)),
    )
    sent = frames(model, MusicIntent("rhythm", 30, colour=(1, 2, 3), power_on=False, colour_target=target))
    packet = sent[0]
    assert packet[:11] == bytes([0x33, 5, selector, code, 30, 0, 1, mask, 1, 2, 3])
    assert reply_keys(model, sent) == [("ack", 0x33, 5)]


@pytest.mark.parametrize("selector", [Cmd.MultiSub.static, Cmd.MultiSub.whole_static])
def test_segmented_bar_kelvin_is_authoritative_over_page_colours(selector: int) -> None:
    model = replace(
        MODEL,
        sku="HPAIR",
        geometry=Geometry(sections=4, lights=4),
        status=replace(MODEL.status, segment_group_size=3, kelvin_bars=((1, 2), (3, 4))),
    )
    reply = decode(model, frame(QUERY_PREFIX, Query.Domain.colour_mode, selector, bytes.fromhex("000fa00000")))
    assert isinstance(reply, Reply)
    assert reply.fields == {
        "mode": ("static", None),
        ("bar_kelvin", 1): 4000,
        ("bar_kelvin", 2): 0,
        ("colour", 1): 4000,
        ("colour", 2): 4000,
    }
    state = DeviceState(lambda: model, retained_palette=False)
    state.observe(reply.fields)
    page = {("colour", 1): RED, ("colour", 2): RED, ("colour", 3): BLUE}
    assert state.overlay_bar_kelvin(page) == {("colour", 1): 4000, ("colour", 2): 4000, ("colour", 3): BLUE}
    assert kelvin_segments(model, (2,)) == (2,)
    grouped = replace(model, commands=replace(model.commands, kelvin_groups=((1, 2), (3, 4))))
    assert kelvin_segments(grouped, (2,)) == (1, 2)
    assert not state.matches(("colour", 3), 4000, model.commands.kelvin(4000)[1])


def test_an_early_upload_waits_for_one_acknowledgement_at_its_end() -> None:
    model = resolve(VIDEO_MODEL, "1.06.00", "1.00.05", (1, 1))  # protocol 1/1 speaks the early language
    sent = frames(model, PaletteDiy(((0, 0),), 50, (RED, GREEN), combined=False, code=1))

    keys = reply_keys(model, sent)

    upload_ack = ("ack", EARLY_UPLOAD_PREFIX, EARLY_UPLOAD_COMMAND)
    assert keys == [None] * (len(sent) - 2) + [upload_ack, ("ack", COMMAND_PREFIX, Cmd.CommandOp.multi)]
    assert decode(model, frame(EARLY_UPLOAD_PREFIX, EARLY_UPLOAD_COMMAND)) == Ack(upload_ack, True)
