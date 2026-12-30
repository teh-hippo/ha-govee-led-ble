"""What counts as unexpected, and what is worth telling the user about."""

import pytest

from custom_components.ha_govee_led_ble.runtime.unexpected import Unexpected, UnexpectedMessages, explain, kind
from tests.frames import frame
from tests.identified import resolve_for
from tests.lamps import HRGBIC

MODEL = resolve_for(HRGBIC)


@pytest.mark.parametrize(
    ("sent", "found"),
    [
        (frame(0xAA, 0x01, 1), None),
        (frame(0xAA, 0x05, 0x7B), Unexpected("mode 0x7b", "not described", reportable=True)),
        (frame(0xAA, 0xA5, 0xFE), Unexpected("reply 0xa5", "/types/segment_page_reply/seq/0", reportable=True)),
        (frame(0xAA, 0x23, 1, 7, 30), Unexpected("reply 0x23", "not described")),  # a timer set in the reference
        (frame(0xEE, 0x24), Unexpected("report 0x24", "not described")),
        (frame(0xAA, 0x05, 0x7B)[:-1] + b"\0", Unexpected("frame", "corrupt")),
        (b"", Unexpected("frame", "corrupt")),
    ],
)
def test_explain(sent: bytes, found: Unexpected | None) -> None:
    assert explain(MODEL, sent) == found


def test_reading_a_message_clears_it_and_out_of_scope_messages_never_count() -> None:
    messages = UnexpectedMessages()
    page, timer = frame(0xAA, 0xA5, 0xFE), frame(0xAA, 0x23, 1)
    for connection in (1, 2):
        for sent in (page, timer):
            found = explain(MODEL, sent)
            assert found is not None
            messages.add(found, connection)
    assert {item.message for item in messages.reportable} == {"reply 0xa5"}
    messages.clear({kind(frame(0xAA, 0xA5, 1))})
    assert not messages.reportable


def test_only_the_same_mode_clears_a_mode() -> None:
    messages = UnexpectedMessages()
    mode = Unexpected("mode 0x15", "not described", reportable=True)
    for connection in (1, 2):
        messages.add(mode, connection)
    messages.clear({kind(frame(0xAA, 0x04, 0x15)), kind(frame(0xAA, 0x05, 0x04))})
    assert messages.reportable == {mode}
    messages.clear({kind(frame(0xAA, 0x05, 0x15))})
    assert not messages.reportable


def test_a_light_that_keeps_inventing_modes_stays_bounded() -> None:
    messages = UnexpectedMessages()
    for number in range(256):
        messages.add(Unexpected(f"mode {number}", "not described", reportable=True), 1)
    assert len(messages.seen) == 32
