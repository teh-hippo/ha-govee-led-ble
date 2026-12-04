"""Segment pages decode in the layout the lamp's identity gives: brightness and colour, or colour only."""

import pytest

from custom_components.ha_govee_led_ble.models.h618a import MODEL
from custom_components.ha_govee_led_ble.models.vocab import apply_rules
from custom_components.ha_govee_led_ble.protocol.transport import QUERY_PREFIX
from custom_components.ha_govee_led_ble.protocol.writers.standard_queries import Query
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests.fake_lamp import frame

RED, GREEN, BLUE, WHITE = (255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 255)
PAGE = [(10, RED), (20, GREEN), (30, BLUE), (40, WHITE)]


def _full(group: int, records: list[tuple[int, tuple[int, int, int]]]) -> bytes:
    return frame(QUERY_PREFIX, Query.Domain.segments, group, b"".join(bytes([level, *rgb]) for level, rgb in records))


@pytest.mark.parametrize(
    ("identity", "data", "fields"),
    [
        pytest.param(
            ("1.06.00", "1.00.02", None),
            _full(2, PAGE[:3]),
            {
                **{("level", n): level for n, (level, _rgb) in enumerate(PAGE[:3], 4)},
                **{("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE[:3], 4)},
            },
            id="three-per-page",
        ),
        pytest.param(
            ("1.00.11", "3.08.01", (3, 1)),
            _full(2, PAGE),
            {
                **{("level", n): level for n, (level, _rgb) in enumerate(PAGE, 5)},
                **{("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE, 5)},
            },
            id="four-per-page",
        ),
        pytest.param(
            ("1.05.00", "1.00.01", None),
            frame(QUERY_PREFIX, Query.Domain.colour_segments, 2, b"".join(bytes(rgb) for _level, rgb in PAGE)),
            {("colour", n): rgb for n, (_level, rgb) in enumerate(PAGE, 5)},
            id="colour-only",
        ),
    ],
)
def test_segment_pages_follow_the_identity(identity, data, fields) -> None:
    model = apply_rules(MODEL, *identity)

    reply = decode(model, data)

    assert isinstance(reply, Reply) and dict(reply.fields) == fields
