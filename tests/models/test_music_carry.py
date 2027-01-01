"""What picking another music effect keeps, as the reference keeps it on each lamp."""

import asyncio
import contextlib
from typing import Any

import pytest

from custom_components.ha_govee_led_ble.models.product import Resolved
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.status import Read
from custom_components.ha_govee_led_ble.runtime.commands import RejectedError, UnansweredError
from custom_components.ha_govee_led_ble.runtime.device import Device
from custom_components.ha_govee_led_ble.runtime.intents import MusicIntent, Power, Query, complete, frames
from custom_components.ha_govee_led_ble.runtime.state import DeviceState
from custom_components.ha_govee_led_ble.runtime.status import Reply, decode
from tests import ADDRESS
from tests.fake_lamp import frame, heard
from tests.identified import resolve_for
from tests.models.variants import variants

BLUE = (0, 0, 255)
RED = (255, 0, 0)
LEVEL = 0x2A


class Picks:
    """One lamp, and what it has been sent and has reported."""

    def __init__(self, sku: str, protocol: str | None, **facts: str) -> None:
        self.model: Resolved = resolve_for(MODELS[sku], protocol=protocol, **facts)
        self.state = DeviceState(lambda: self.model, section_pages_report_static_appearance_in_any_mode=False)

    def pick(self, mode: str, **asked: Any) -> bytes:
        intent = complete(MusicIntent(mode, **asked), self.state.reported, model=self.model)
        self.state.music_sent(
            intent.mode,
            sensitivity=intent.sensitivity,
            calm=intent.calm,
            colour=intent.colour,
            auto_colour=intent.auto_colour,
            target=intent.colour_target,
        )
        return bytes(frames(self.model, intent)[-1])

    def report(self, body: str) -> None:
        reply = decode(self.model, frame(0xAA, *bytes.fromhex(body)))
        assert isinstance(reply, Reply)
        self.state.observe(reply.fields, reply.inline_music)


def _is(sent: bytes, expected: str) -> None:
    """`expected` is the start of the message; all that follows it, up to the checksum, is zero."""
    assert sent[:-1] == bytes.fromhex(expected).ljust(len(sent) - 1, b"\0"), sent.hex(" ")


@pytest.mark.parametrize(
    ("sku", "protocol", "facts", "first", "style", "then", "expected"),
    [
        # Everything is kept.
        ("H6199", "2/1", {}, "rhythm", True, "spectrum", "33 05 13 04 2a 01 01 00 00 ff"),
        ("H6199", "1/1", {}, "rhythm", True, "spectrum", "33 05 0c 03 2a 01 00 00 ff"),
        ("H605C", "1/1", {}, "rhythm", True, "spectrum", "33 05 13 04 2a 01 01 00 00 ff"),
        ("H605C", "1/1", {}, "rhythm", True, "energetic", "33 05 13 05 2a"),
        ("H8604", "1/1", {}, "rhythm", True, "spectrum", "33 05 13 04 2a 01 00 01 00 00 ff"),
        ("H7020", "1/1", {}, "rhythm", True, "spectrum", "33 05 13 04 2a 00 01 00 00 ff"),
        ("H6102", "1/1", {"firmware": "1.04.00"}, "rhythm", True, "spectrum", "33 05 11 12 2a 01 00 00 ff"),
        ("H6125", "1/1", {"firmware": "1.04.00"}, "rhythm", True, "spectrum", "33 05 11 12 2a 01 00 00 ff"),
        ("H6127", "1/1", {"firmware": "1.04.00"}, "rhythm", True, "spectrum", "33 05 11 12 2a 01 00 00 ff"),
        (
            "H6117",
            "1/1",
            {"firmware": "1.04.00", "hardware": "1.00.02"},
            "spectrum",
            None,
            "spectrum",
            "33 05 11 12 2a 01 00 00 ff",
        ),
        ("H6144", "1/1", {"firmware": "1.04.00"}, "rhythm", True, "spectrum", "33 05 11 12 2a 01 00 00 ff"),
        ("H6102", "10/1", {"firmware": "1.04.00"}, "rhythm", True, "spectrum", "33 05 13 04 2a 01 01 00 00 ff"),
        ("H6144", "2/1", {"firmware": "1.04.00"}, "rhythm", True, "spectrum", "33 05 13 04 2a 01 01 00 00 ff"),
        ("H6144", "1/1", {"firmware": "1.04.00"}, "spectrum", None, "energetic", "33 05 11 10 2a 01 00 00 ff"),
        # Sensitivity and colour, on the message that holds no more.
        (
            "H6117",
            "1/1",
            {"firmware": "1.00.00", "hardware": "1.00.00"},
            "spectrum",
            None,
            "spectrum",
            "33 05 01 01 2a 00 00 ff",
        ),
        ("H6127", "1/1", {"firmware": "1.00.00"}, "rolling", None, "spectrum", "33 05 01 01 2a 00 00 ff"),
        # One effect with a style button.
        ("H6138", None, {"firmware": "1.04.00"}, "dynamic", None, "soft", "33 05 0e 01 2a 01 00 00 ff"),
        ("H6138", None, {"firmware": "1.07.00"}, "dynamic", None, "soft", "33 05 0e 01 2a 01 00 00 ff"),
        ("H613B", "65535/255", {"firmware": "1.04.00"}, "dynamic", None, "soft", "33 05 0e 01 2a 01 00 00 ff"),
        ("H6159", None, {"firmware": "1.04.00"}, "dynamic", None, "soft", "33 05 0e 01 2a 01 00 00 ff"),
        ("H6179", "1/1", {}, "dynamic", None, "soft", "33 05 0e 01 2a 01 00 00 ff"),
        ("H6195", "1/1", {}, "dynamic", None, "soft", "33 05 0e 01 2a 01 00 00 ff"),
        ("H6138", "10/1", {}, "dynamic", None, "soft", "33 05 13 01 2a 00 01 00 00 ff"),
        ("H6182", "2/1", {}, "dynamic", None, "soft", "33 05 13 01 2a 00 01 00 00 ff"),
        # Between the four effects of the bars, and not the style.
        ("H6046", "2/1", {}, "energetic", None, "impact", "33 05 13 08 2a 01 11 00 00 ff"),
        ("H6053", "1/1", {}, "energetic", None, "impact", "33 05 0c 06 2a 01 11 00 00 ff"),
    ],
)
def test_the_next_effect_keeps_what_the_reference_keeps(
    sku: str, protocol: str | None, facts: dict[str, str], first: str, style: bool | None, then: str, expected: str
) -> None:
    lamp = Picks(sku, protocol, **facts)
    lamp.pick(first, sensitivity=LEVEL, colour=BLUE, **({} if style is None else {"calm": style}))
    _is(lamp.pick(then), expected)


@pytest.mark.parametrize(
    ("sku", "protocol", "facts", "then", "expected"),
    [
        ("H6125", "1/1", {"firmware": "1.00.00"}, "spectrum", "33 05 0c 03 2a 00"),
        ("H612A", "2/1", {}, "spectrum", "33 05 13 04 2a 00"),
        ("H7025", "1/1", {}, "flow", "33 05 13 59 2a"),
        ("H705A", "1/1", {}, "shiny", "33 05 13 31 2a"),
        ("H6138", None, {"firmware": "1.07.00"}, "bloom", "33 05 0e 30 2a"),
    ],
)
def test_an_effect_of_the_new_menu_keeps_only_the_sensitivity(
    sku: str, protocol: str | None, facts: dict[str, str], then: str, expected: str
) -> None:
    lamp = Picks(sku, protocol, **facts)
    assert lamp.model.music
    first = max(lamp.model.music.modes, key=lambda mode: "specified" in mode.colour_modes)
    coloured = {"colour": BLUE} if "specified" in first.colour_modes else {}
    lamp.pick(first.slug, sensitivity=LEVEL, **coloured)
    sent = lamp.pick(then)
    # The last message, after any upload: the effect at its own starting values but for the level.
    assert sent.startswith(bytes.fromhex(expected)), sent.hex(" ")
    assert sent == Picks(sku, protocol, **facts).pick(then, sensitivity=LEVEL)


@pytest.mark.parametrize(("sku", "protocol"), [("H6072", "1/1"), ("H6076", "1/1")])
def test_the_floor_lamps_old_menu_keeps_the_style_and_colour(sku: str, protocol: str) -> None:
    lamp = Picks(sku, protocol, firmware="1.00.00")
    lamp.pick("rhythm", sensitivity=LEVEL, colour=BLUE, calm=True)
    lamp.pick("bounce")
    _is(lamp.pick("rhythm"), "33 05 0f 04 2a 00 01 00 00 ff")


@pytest.mark.parametrize(
    ("sku", "protocol", "reply", "expected"),
    [
        ("H6199", "2/1", "05 13 03 2a 01 01 00 00 ff", "33 05 13 04 2a 01 01 00 00 ff"),
        ("H6046", "2/1", "05 13 05 2a 01 00 00 ff 00 00 ff", "33 05 13 08 2a 01 11 00 00 ff"),
    ],
)
def test_a_reported_effect_passes_its_values_on(sku: str, protocol: str, reply: str, expected: str) -> None:
    lamp = Picks(sku, protocol)
    lamp.report(reply)
    _is(lamp.pick("impact" if sku == "H6046" else "spectrum"), expected)


@pytest.mark.parametrize(
    ("sku", "protocol", "expected"),
    [
        ("H605C", "1/1", "33 05 13 04 2a 01 01 00 00 ff"),
        ("H8604", "1/1", "33 05 13 04 2a 01 00 01 00 00 ff"),
    ],
)
def test_a_reply_without_style_or_colour_forgets_neither(sku: str, protocol: str, expected: str) -> None:
    lamp = Picks(sku, protocol)
    lamp.pick("rhythm", sensitivity=LEVEL, colour=BLUE, calm=True)
    lamp.pick("energetic")
    lamp.report("05 13 05 2a")
    _is(lamp.pick("spectrum"), expected)


@pytest.mark.parametrize(
    ("sku", "protocol", "facts"),
    [
        ("H6182", None, {}),
        *((sku, None, {"firmware": "1.00.00"}) for sku in ("H6138", "H6139", "H6159")),
        *((sku, "65535/255", {"firmware": "1.00.00"}) for sku in ("H613B", "H613C", "H613D", "H613E")),
    ],
)
def test_a_lamp_with_one_effect_keeps_it_as_it_was(sku: str, protocol: str | None, facts: dict[str, str]) -> None:
    lamp = Picks(sku, protocol, **facts)
    lamp.pick("dynamic", sensitivity=LEVEL, colour=BLUE)
    lamp.state.observe({"mode": ("static", None)})
    _is(lamp.pick("dynamic"), "33 05 03 01 2a 00 00 ff")


def test_the_oldest_h6102_repeats_the_level_it_reported() -> None:
    lamp = Picks("H6102", "1/1", firmware="1.00.00")
    lamp.report("05 01 02 00 00 00 ff")
    _is(lamp.pick("spectrum"), "33 05 01 01 00 00 00 ff")


def test_h7020_remembers_a_style_through_an_effect_that_has_none() -> None:
    lamp = Picks("H7020", "1/1")
    first = lamp.pick("rhythm", calm=True)
    lamp.pick("spectrum")
    assert lamp.pick("rhythm") == first != Picks("H7020", "1/1").pick("rhythm", calm=False)


def test_a_value_asked_for_wins_over_a_kept_one() -> None:
    lamp = Picks("H605C", "1/1")
    lamp.pick("rhythm", sensitivity=LEVEL, colour=BLUE, calm=True)
    _is(lamp.pick("spectrum", sensitivity=7, colour=RED), "33 05 13 04 07 01 01 ff")
    saved = MusicIntent("rolling", sensitivity=9, auto_colour=True)
    intent = complete(MusicIntent("rolling"), lamp.state.reported, lambda _: saved, model=lamp.model)
    assert (intent.sensitivity, intent.auto_colour, intent.colour) == (9, True, None)


@pytest.mark.parametrize(
    ("sku", "model"),
    [(sku, model) for sku, model in variants() if model.music],
)
def test_every_lamp_with_music_keeps_the_sensitivity(sku: str, model: Resolved) -> None:
    music = model.music
    assert music
    state = DeviceState(lambda: model, section_pages_report_static_appearance_in_any_mode=False)
    first, second = music.modes[0].slug, music.modes[-1].slug
    state.music_sent(first, sensitivity=LEVEL, calm=None, colour=None, auto_colour=False, target=None)
    sent = frames(model, complete(MusicIntent(second), state.reported, model=model))[-1]
    # The oldest H6102 sends back only what the lamp itself reported, and this one has reported nothing.
    # The H6042 puts the level before the effect's number.
    assert sent[3 if sku == "H6042" else 4] == (0 if sku == "H6102" and sent[2] == 0x01 else LEVEL)


def test_h6199_on_1_1_keeps_the_style_and_colour_its_energetic_does_not_report() -> None:
    lamp = Picks("H6199", "1/1")
    lamp.pick("rhythm", sensitivity=LEVEL, colour=BLUE, calm=True)
    lamp.report("05 0c 00 2a")
    _is(lamp.pick("spectrum"), "33 05 0c 03 2a 01 00 00 ff")


@pytest.mark.parametrize(
    ("sku", "protocol", "facts", "reply", "then", "expected"),
    [
        ("H605C", "1/1", {}, "05 13 04 2a 01 00", "rhythm", "33 05 13 03 2a 01 00 ff"),
        ("H6102", "1/1", {"firmware": "1.04.00"}, "05 11 10 2a 01 00 00 ff", "spectrum", "33 05 11 12 2a 01 00 00 ff"),
        ("H7020", "1/1", {}, "05 13 06 2a 00 01 00 00 ff", "rhythm", "33 05 13 03 2a 01 01 00 00 ff"),
        ("H7020", "1/1", {}, "05 13 05 2a 00 01 00 00 ff", "spectrum", "33 05 13 04 2a 00 01 00 00 ff"),
        ("H7020", "1/1", {}, "05 13 03 2a 00 01 00 00 ff", "rhythm", "33 05 13 03 2a 00 01 00 00 ff"),
        ("H7020", "1/1", {}, "05 13 04 2a 00 01 00 00 ff", "rolling", "33 05 13 06 2a 00 01 00 00 ff"),
    ],
)
def test_the_next_effect_takes_whatever_the_reply_carries(
    sku: str, protocol: str, facts: dict[str, str], reply: str, then: str, expected: str
) -> None:
    lamp = Picks(sku, protocol, **facts)
    lamp.report(reply)
    _is(lamp.pick(then), expected)


@pytest.mark.parametrize("first", ["energetic", "rhythm", "spectrum", "rolling"])
@pytest.mark.parametrize("then", ["energetic", "rhythm", "spectrum", "rolling"])
def test_h7020_echoing_what_it_was_sent_changes_nothing(first: str, then: str) -> None:
    lamp = Picks("H7020", "1/1")
    lamp.report(lamp.pick(first)[1:-1].hex(" "))
    assert lamp.pick(then) == Picks("H7020", "1/1").pick(then)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        # Spectrum's reply passes its style byte on.
        ("05 13 04 2a 00 01 00 00 ff", "33 05 13 03 2a 00 01 00 00 ff"),
        ("05 13 04 2a 01 01 00 00 ff", "33 05 13 03 2a 01 01 00 00 ff"),
        # So does Rhythm's.
        ("05 13 03 2a 00 01 00 00 ff", "33 05 13 03 2a 00 01 00 00 ff"),
        # Any other reply leaves the style as it was, here the starting one.
        ("05 13 06 2a 00 01 00 00 ff", "33 05 13 03 2a 01 01 00 00 ff"),
    ],
)
def test_h7020_takes_a_style_from_a_spectrum_or_rhythm_reply_alone(reply: str, expected: str) -> None:
    lamp = Picks("H7020", "1/1")
    lamp.report(reply)
    _is(lamp.pick("rhythm"), expected)


@pytest.mark.parametrize("calm", [True, False])
def test_h7020_keeps_its_style_when_the_lamp_confirms_spectrum(calm: bool) -> None:
    lamp = Picks("H7020", "1/1")
    first = lamp.pick("rhythm", calm=calm)
    echo = lamp.pick("spectrum")[1:-1].hex(" ")
    lamp.report(echo)
    lamp.report(echo)
    assert lamp.pick("rhythm") == first


@pytest.mark.parametrize(
    ("sku", "reply", "expected"),
    [
        ("H605C", "05 13 05 2a 00 01 ff 00 00", "33 05 13 04 2a 00 01 ff"),
        ("H8604", "05 13 05 2a 00 00 01 ff 00 00", "33 05 13 04 2a 00 00 01 ff"),
    ],
)
def test_an_energetic_reply_passes_on_what_follows_it_unless_it_confirms_our_pick(
    sku: str, reply: str, expected: str
) -> None:
    lamp = Picks(sku, "1/1")
    lamp.pick("rhythm", sensitivity=LEVEL, colour=BLUE, calm=True)
    lamp.report(reply)  # of an effect we did not pick
    _is(lamp.pick("spectrum"), expected)
    lamp.pick("rhythm", colour=BLUE, calm=True)
    lamp.pick("energetic")
    lamp.report(reply)
    kept = lamp.pick("spectrum")
    assert tuple(kept[kept.index(0x2A) + (3 if sku == "H605C" else 4) :][:3]) == BLUE, kept.hex(" ")
    lamp.pick("energetic")
    lamp.state.invalidate_mode()  # a new link: whoever picked it, the lamp's reply counts
    lamp.report(reply)
    _is(lamp.pick("spectrum"), expected)


BLUE_RHYTHM = MusicIntent("rhythm", sensitivity=42, calm=False, colour=(0, 0, 255))
H6199_LAMP = pytest.mark.parametrize("lamp", ["H6199"], indirect=True)  # protocol 2/1
WHOLE_MESSAGE = slice(2, 19)  # what the H6199 reports of a music command
PHONE_GREEN = bytes.fromhex("13 03 11 00 01 00 ff 00").ljust(17, b"\0")  # rhythm, 17, green


@pytest.mark.parametrize("unanswered", [False, True])
@H6199_LAMP
async def test_a_pick_that_opens_the_link_asks_what_the_lamp_plays(
    hass, lamp, monkeypatch, quick_reads, unanswered
) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))
    await device.submit(BLUE_RHYTHM)
    await device.link.release()
    lamp.mode = PHONE_GREEN
    if unanswered:
        lamp.drop[0x05] = 1
    assert await device.submit(MusicIntent("spectrum"))
    expected = "33 05 13 04 2a 00 01 00 00 ff" if unanswered else "33 05 13 04 11 00 01 00 ff 00"
    assert _last_music(lamp) == expected
    await device.link.release()


@H6199_LAMP
async def test_a_pick_that_was_not_acknowledged_is_left_to_the_lamps_reply(
    hass, lamp, monkeypatch, quick_reads
) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))
    await device.submit(BLUE_RHYTHM)
    lamp.ack_delay[0x05] = None
    lamp.drop[0x05] = 100
    with contextlib.suppress(UnansweredError):
        assert not await device.submit(MusicIntent("rhythm", sensitivity=7, colour=(255, 0, 0)))
    assert device.state.music_in_force.sensitivity == 42
    assert device.state.music_in_force.colour == BLUE
    lamp.ack_delay.clear()
    lamp.drop.clear()
    await device.refresh()
    assert device.state.music_in_force.sensitivity == 7
    assert device.state.music_in_force.colour == RED
    await device.link.release()


@pytest.mark.parametrize(
    ("lamp", "other", "expected"),
    [
        ("H7020", "spectrum", "33 05 13 03 2a 01"),
        ("H605C", "energetic", "33 05 13 03 2a 01"),
        ("H8604", "energetic", "33 05 13 03 2a 01"),
    ],
    indirect=["lamp"],
)
async def test_an_echo_of_a_pick_that_was_not_acknowledged_teaches_no_style(
    hass, lamp, monkeypatch, quick_reads, other: str, expected: str
) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS[lamp.speaks.model.sku]))
    await device.submit(MusicIntent("rhythm", sensitivity=42, calm=True))
    lamp.ack_delay[0x05] = None
    with contextlib.suppress(UnansweredError):
        await device.submit(MusicIntent(other))
    music = device.identity.current.music
    assert music is not None
    mode = music.mode(other)
    assert mode is not None
    assert device.state.field("mode").observed == ("music", mode.code)
    lamp.ack_delay.clear()
    await device.submit(MusicIntent("rhythm"))
    assert _last_music(lamp).startswith(expected)
    await device.link.release()


@pytest.mark.parametrize("lost", [False, True], ids=["refused", "lost"])
@pytest.mark.parametrize(
    ("lamp", "playing", "failed"),
    [("H7020", "spectrum", "energetic"), ("H605C", "energetic", "rolling"), ("H8604", "energetic", "rolling")],
    indirect=["lamp"],
)
async def test_a_pick_that_failed_leaves_the_one_playing_ours(
    hass, lamp, monkeypatch, quick_reads, playing: str, failed: str, lost: bool
) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS[lamp.speaks.model.sku]))
    await device.submit(MusicIntent("rhythm", sensitivity=42, calm=True, colour=BLUE))
    await device.submit(MusicIntent(playing))
    handle = lamp.handle

    def fail(client, packet):
        if packet[:2] != b"\x33\x05":
            handle(client, packet)
        elif not lost:
            client.notify(frame(0x33, 0x05, 0x01))

    monkeypatch.setattr(lamp, "handle", fail)
    with contextlib.suppress(UnansweredError, RejectedError):
        await device.submit(MusicIntent(failed))
    monkeypatch.setattr(lamp, "handle", handle)
    await device.commands.read([Query(Read.COLOUR_MODE)])
    await device.submit(MusicIntent("rhythm"))
    sent = [packet for packet in lamp.written if packet[:2] == b"\x33\x05"][-1]
    assert sent.startswith(bytes.fromhex("33 05 13 03 2a 01")), sent.hex(" ")
    assert bytes(BLUE) in sent, sent.hex(" ")
    await device.link.release()


@H6199_LAMP
async def test_a_pick_switched_off_while_the_mode_is_read_is_not_sent(hass, lamp) -> None:
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))

    def current() -> bool:
        return not any(packet[:2] == b"\xaa\x05" for packet in lamp.written)

    assert not await device.submit(MusicIntent("spectrum"), still_current=current)
    assert not current()
    assert not [packet for packet in lamp.written if packet[:2] == b"\x33\x05"]
    await device.link.release()


def _last_music(lamp) -> str:
    return [packet for packet in lamp.written if packet[:2] == b"\x33\x05"][-1][:10].hex(" ")


@H6199_LAMP
async def test_a_queued_music_pick_keeps_what_the_pick_before_it_sent(hass, lamp, monkeypatch) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    first = asyncio.create_task(device.submit(BLUE_RHYTHM))
    await asyncio.wait_for(lamp.write_started.wait(), 1)
    second = asyncio.create_task(device.submit(MusicIntent("spectrum")))
    await asyncio.sleep(0)
    lamp.write_gate.set()
    await asyncio.gather(first, second)
    assert _last_music(lamp) == "33 05 13 04 2a 00 01 00 00 ff"
    await device.link.release()


@H6199_LAMP
async def test_a_queued_music_pick_ignores_a_pick_that_was_never_sent(hass, lamp, monkeypatch) -> None:
    monkeypatch.setattr("tests.fake_lamp._MODE_ECHO", WHOLE_MESSAGE)
    device = heard(Device(hass, ADDRESS, MODELS["H6199"]))
    await device.submit(BLUE_RHYTHM)
    lamp.write_started, lamp.write_gate = asyncio.Event(), asyncio.Event()
    blocker = asyncio.create_task(device.submit(Power(True)))
    await asyncio.wait_for(lamp.write_started.wait(), 1)
    replaced = asyncio.create_task(device.submit(MusicIntent("rhythm", sensitivity=7, colour=(255, 0, 0))))
    await asyncio.sleep(0)
    second = asyncio.create_task(device.submit(MusicIntent("spectrum")))
    await asyncio.sleep(0)
    lamp.write_gate.set()
    assert list(await asyncio.gather(blocker, replaced, second)) == [True, False, True]
    assert _last_music(lamp) == "33 05 13 04 2a 00 01 00 00 ff"
    await device.link.release()


@pytest.mark.parametrize(
    ("sku", "protocol", "facts", "start"),
    [
        ("H6138", "10/1", {"firmware": "1.00.00"}, "soft"),
        ("H6138", "10/1", {"hardware": "2.01.00", "firmware": "2.04.00"}, "dynamic"),
        ("H6138", None, {"firmware": "1.03.00"}, "soft"),
        ("H6138", None, {"firmware": "1.07.00"}, "dynamic"),
        ("H6138", None, {"firmware": "1.02.00"}, "dynamic"),
        ("H6179", "1/1", {}, "soft"),
    ],
)
def test_a_new_design_starts_soft_only_on_the_older_two_style_picker(
    sku: str, protocol: str | None, facts: dict[str, str], start: str
) -> None:
    music = resolve_for(MODELS[sku], protocol=protocol, **facts).music
    assert music is not None and music.start_mode == start
