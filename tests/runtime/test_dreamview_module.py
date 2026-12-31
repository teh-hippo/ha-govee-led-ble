"""Module DreamView commands, query replies and acknowledgements have distinct bodies."""

import asyncio
from dataclasses import replace
from unittest.mock import Mock

import pytest

from custom_components.ha_govee_led_ble.models.dreamview import SEPARATE_GROUP, VIDEO_GROUP, DreamView
from custom_components.ha_govee_led_ble.models.status import exactly_one
from custom_components.ha_govee_led_ble.models.vocab import ACK, Read
from custom_components.ha_govee_led_ble.runtime import intents
from custom_components.ha_govee_led_ble.runtime.status import Ack, Reply, decode, reply_keys
from tests.fake_lamp import FakeClient, Lamp, frame, lamp_for
from tests.identified import resolve_for
from tests.lamps import HVIDEO


def _model(group):
    base = resolve_for(HVIDEO, protocol="3/1")
    declarations = tuple(item for item in base.declarations if not isinstance(item, DreamView))
    return replace(base, declarations=declarations if group is None else (*declarations, group))


MODULE = DreamView(
    VIDEO_GROUP,
    max_members=10,
    member_brightness_bounds=(1, 100),
    saturation_bounds=(1, 100),
    softness_bounds=(1, 100),
    is_on=exactly_one,
    announced_is_on=exactly_one,
    same_brightness_is_on=exactly_one,
    confirm=ACK,
)
MODEL = _model(MODULE)


@pytest.mark.parametrize(
    ("read", "intent", "selector", "write", "query", "result", "value"),
    [
        (Read.DREAMVIEW, intents.DreamviewSwitch(False), 1, [0, 1], [1], [1], True),
        (
            Read.DREAMVIEW_BRIGHTNESS,
            intents.DreamviewMemberBrightness(4, 87),
            3,
            [87, 4],
            [],
            [30, 60],
            (30, 60, *(0,) * 14),
        ),
        (Read.DREAMVIEW_SAME_BRIGHTNESS, intents.DreamviewSameBrightness(True), 4, [1], [], [0], False),
        (Read.DREAMVIEW_MEMBERS, intents.DreamviewMemberConnection(4, True), 5, [4, 1], [], [0, 2], (0, 2, *(0,) * 8)),
        (Read.DREAMVIEW_SATURATION, intents.DreamviewSaturation(55), 9, [55], [], [48], 48),
        (Read.DREAMVIEW_SAMPLE, intents.DreamviewSample("part", "movie"), 10, [1, 1], [], [0, 1], ("all", "movie")),
        (Read.DREAMVIEW_SOUND, intents.DreamviewSound(False, 81), 11, [0, 81], [], [1, 71], (True, 71)),
    ],
)
def test_module_setting(read, intent, selector, write, query, result, value):
    writes = intents.frames(MODEL, intent)
    queries = intents.frames(MODEL, intents.Query(read))
    assert writes == [frame(0x33, 0x60, selector, *write)]
    assert queries == [frame(0xAA, 0x60, selector, *query)]
    [write_key] = reply_keys(MODEL, writes)
    assert write_key == ("ack", 0x33, 0x60, selector)
    for status in (0, 1):
        assert decode(MODEL, frame(0x33, 0x60, selector, status)) == Ack(write_key, status == 0)
    [query_key] = reply_keys(MODEL, queries)
    assert query_key == ("dreamview_module", selector)
    assert decode(MODEL, frame(0xAA, 0x60, selector, *result)) == Reply(query_key, {read.value: value})


@pytest.mark.parametrize(
    ("group", "intent"),
    [
        (None, intents.DreamviewSwitch(True)),
        (
            DreamView(
                SEPARATE_GROUP,
                max_members=4,
                member_brightness_bounds=(1, 100),
                saturation_bounds=(1, 100),
                softness_bounds=(1, 100),
                is_on=exactly_one,
                announced_is_on=exactly_one,
                same_brightness_is_on=None,
                confirm=ACK,
            ),
            intents.DreamviewMemberConnection(4, True),
        ),
        (
            DreamView(
                SEPARATE_GROUP,
                max_members=4,
                member_brightness_bounds=(1, 100),
                saturation_bounds=(1, 100),
                softness_bounds=(1, 100),
                is_on=exactly_one,
                announced_is_on=exactly_one,
                same_brightness_is_on=None,
                confirm=ACK,
            ),
            intents.DreamviewMemberBrightness(5, 50),
        ),
        (
            DreamView(
                SEPARATE_GROUP,
                max_members=4,
                member_brightness_bounds=(1, 100),
                saturation_bounds=(1, 100),
                softness_bounds=(1, 100),
                is_on=exactly_one,
                announced_is_on=exactly_one,
                same_brightness_is_on=None,
                confirm=ACK,
            ),
            intents.DreamviewSameBrightness(True),
        ),
        (MODULE, intents.DreamviewSound(True, 101)),
    ],
)
def test_unavailable_group_controls_are_refused_before_encoding(group, intent):
    with pytest.raises(ValueError, match=r"DreamView|member|softness|position"):
        intents.frames(_model(group), intent)


def test_switch_report_is_not_query_or_ack():
    assert decode(MODEL, frame(0xEE, 0x60, 1, 2)) == Reply(("report", 0x60), {"dreamview": False})
    assert decode(MODEL, frame(0xEE, 0x60, 9, 1)) == Reply(("report", 0x60))


async def test_module_switch_write_changes_switch_only():
    lamp = Lamp(replace(lamp_for("HVIDEO"), model=MODEL))
    client = Mock(spec=FakeClient)
    received: asyncio.Queue[bytes] = asyncio.Queue()
    client.notify.side_effect = received.put_nowait
    for request, reply in (
        (frame(0x33, 0x60, 1, 1, 1), frame(0x33, 0x60, 1, 0)),
        (frame(0xAA, 0x60, 1, 1), frame(0xAA, 0x60, 1, 1)),
        (frame(0xAA, 0x60, 4), frame(0xAA, 0x60, 4, 0)),
    ):
        lamp.handle(client, request)
        assert await asyncio.wait_for(received.get(), 1) == reply


def test_one_brightness_for_the_group_is_on_only_when_reported_as_one():
    direct = _model(
        DreamView(
            SEPARATE_GROUP,
            max_members=7,
            member_brightness_bounds=(1, 100),
            saturation_bounds=(1, 100),
            softness_bounds=(1, 100),
            is_on=exactly_one,
            announced_is_on=exactly_one,
            same_brightness_is_on=exactly_one,
            confirm=ACK,
        )
    )
    writes = intents.frames(direct, intents.DreamviewSameBrightness(True))
    assert reply_keys(direct, writes) == [("ack", 0x33, 0x60)]
    assert decode(direct, frame(0x33, 0x60, 4, 0)) == Ack(("ack", 0x33, 0x60), True)
    for model in (MODEL, direct):
        assert decode(model, frame(0xAA, 0x60, 4, 2)) == Reply(
            ("dreamview_module", 4), {"dreamview_same_brightness": False}
        )
