"""Replies decode in the form the lamp's identity gives: segment page layouts, and acknowledgements of its uploads."""

from dataclasses import replace

import pytest

from custom_components.ha_govee_led_ble.models.vocab import Read, resolve
from custom_components.ha_govee_led_ble.protocol.transport import A1_PREFIX, A1_UPLOAD, COMMAND_PREFIX, QUERY_PREFIX
from custom_components.ha_govee_led_ble.protocol.writers.standard_commands import Cmd
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import Query
from custom_components.ha_govee_led_ble.runtime.intents import PaletteDiy, frames
from custom_components.ha_govee_led_ble.runtime.intents import Query as QueryIntent
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.fake_lamp import frame
from tests.lamps import HPAGES as MODEL
from tests.lamps import HRGBIC, NATIVE
from tests.lamps import HVIDEO as VIDEO_MODEL

RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)
PAGE = [(10, RED), (20, GREEN), (30, BLUE), (40, WHITE)]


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
        commands=replace(MODEL.commands, segments=1),
        status=replace(MODEL.status, mode_colour=True),
    )
    reply = decode(bulb, frame(QUERY_PREFIX, Query.Domain.colour_mode, Cmd.MultiSub.whole_static, payload))
    assert isinstance(reply, Reply) and reply.fields[("colour", 1)] == expected


def test_an_early_upload_waits_for_one_acknowledgement_at_its_end() -> None:
    model = resolve(VIDEO_MODEL, "1.06.00", "1.00.05", (1, 1))  # protocol 1/1 speaks the early language
    sent = frames(model, PaletteDiy(((0, 0),), 50, (RED, GREEN), combined=False, code=1))

    keys = reply_keys(model, sent)

    upload_ack = ("ack", A1_PREFIX, A1_UPLOAD)
    assert keys == [None] * (len(sent) - 2) + [upload_ack, ("ack", COMMAND_PREFIX, Cmd.CommandOp.multi)]
    assert decode(model, frame(A1_PREFIX, A1_UPLOAD)) == Ack(upload_ack, True)


@pytest.mark.parametrize("raw", [b"\x00\x00", b"\xff\xff", b"\x00\x1f"])
def test_out_of_range_physical_ic_count_reply_does_not_update_identity(raw: bytes) -> None:
    reply = decode(HRGBIC, frame(QUERY_PREFIX, Query.Domain.physical_ic_count, raw[0], raw[1:]))
    assert reply == Reply(("physical_ic_count", 0))
