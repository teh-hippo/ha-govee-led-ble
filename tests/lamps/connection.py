"""The connection the made-up lamps share: each names it, or states its own differences."""

from custom_components.ha_govee_led_ble.models.product import Observation, Reports
from custom_components.ha_govee_led_ble.models.status import (
    EVERY_SECTION,
    REREAD_EVERYTHING,
    Addresses,
    Connection,
    Pacing,
    Read,
)

PACING = Pacing(
    identity_interval=0.0,
    reply=6.0,
    read=3.0,
    idle_release=3.0,
    hold_poll=2.0,
    state_poll=15.0,
    segment_poll=60.0,
    handshake=6.0,
)
PLAIN = Connection(
    addresses=Addresses(
        service="00010203-0405-0607-0809-0a0b0c0d1910",
        write="00010203-0405-0607-0809-0a0b0c0d2b11",
        read="00010203-0405-0607-0809-0a0b0c0d2b10",
    ),
    section_pages_report_static_appearance_in_any_mode=False,
    pacing=PACING,
    power_refresh=REREAD_EVERYTHING,
    sections_to_read=EVERY_SECTION,
)


def scheduled(read: Reports, *values: Read) -> tuple[Observation, Observation]:
    """A made-up lamp's connection reads, and the same values on each poll's usual clock."""
    state = tuple(value for value in values if value in (Read.BRIGHTNESS, Read.COLOUR_MODE))
    segments = tuple(value for value in values if value is Read.SEGMENTS)
    return (
        read.on_connect(*values),
        read.polled(every_poll=(Read.POWER,), state=state, segments=segments),
    )
