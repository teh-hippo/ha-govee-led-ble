"""A fake H617A at the BLE boundary: acknowledges writes and answers queries from its own state."""

import asyncio
from functools import reduce
from typing import Any

from pytest_homeassistant.components.bluetooth import MockBleakClient

ADDRESS = "AA:BB:CC:DD:EE:FF"
NAME = "ihoment_H617A_EEFF"
WHITE = (255, 255, 255)


def frame(*parts: int | bytes) -> bytes:
    body = b"".join(bytes([part]) if isinstance(part, int) else part for part in parts).ljust(19, b"\0")
    return body + bytes([reduce(lambda a, b: a ^ b, body)])


class Lamp:
    """Scriptable faults: delayed or dropped replies, ignored writes and failing GATT calls."""

    def __init__(self) -> None:
        self.power, self.brightness, self.kelvin = False, 100, 0
        self.mode: bytes | None = None  # colour-mode reply body for scene or music; None while static
        self.segments: list[tuple[int, tuple[int, ...]]] = [(100, WHITE)] * 15
        self.versions = {0x06: b"1.06.10", 0x07: b"\x031.00.05"}
        self.delay: dict[int, float] = {}  # query domain -> reply delay
        self.drop: dict[int, int] = {}  # query domain -> replies to drop
        self.ignore_writes = False  # acknowledge, update only the colour-mode echo
        self.fail: dict[str, BaseException] = {}  # "notify" or "write" -> error
        self.clients: list[FakeClient] = []
        self.written: list[bytes] = []
        self._upload = 0

    def handle(self, client: FakeClient, data: bytes) -> None:
        self.written.append(data)
        if data[0] == 0xA3:
            if data[1] == 0x00:
                self._upload = data[4]
            elif data[1] == 0xFF:  # upload status sits one byte later for music bodies
                client.notify(frame(0xA3, self._upload, *([0] if self._upload == 0x41 else [])))
            return None
        if data[0] == 0x33:
            self._apply(data)
            return client.notify(frame(0x33, data[1]))
        domain = data[1]
        if self.drop.get(domain):
            self.drop[domain] -= 1
            return None
        reply = self._reply(domain, data[2])
        asyncio.get_running_loop().call_later(self.delay.get(domain, 0), client.notify, reply)
        return None

    def _apply(self, data: bytes) -> None:
        if data[1:4] == b"\x05\x15\x01":
            self.kelvin = int.from_bytes(data[7:9])
        if self.ignore_writes:
            return
        mask = int.from_bytes(data[12:14] if data[3] == 1 else data[5:7], "little")
        hit = [n for n in range(15) if mask >> n & 1]
        if data[1] == 0x01:
            self.power = bool(data[2])
        elif data[1] == 0x04:
            self.brightness = data[2]
        elif data[1:3] in (b"\x05\x04", b"\x05\x13", b"\x05\x0a"):
            self.mode = data[2:5]
        elif data[1:4] == b"\x05\x15\x01":
            self.mode = None
            rgb = tuple(data[9:12] if self.kelvin else data[4:7])  # a Kelvin write stores its companion
            for n in hit:
                self.segments[n] = (self.segments[n][0], rgb)
        elif data[1:4] == b"\x05\x15\x02":
            self.mode = None
            for n in hit:
                self.segments[n] = (data[4], self.segments[n][1])

    def _reply(self, domain: int, group: int) -> bytes:
        if domain == 0xA5:
            records = b"".join(bytes([level, *rgb]) for level, rgb in self.segments[(group - 1) * 3 : group * 3])
            return frame(0xAA, 0xA5, group, records)
        values = {
            0x01: bytes([self.power]),
            0x04: bytes([self.brightness]),
            0x05: self.mode or b"\x15\x01" + self.kelvin.to_bytes(2),
        }
        return frame(0xAA, domain, values.get(domain) or self.versions[domain])


class FakeClient(MockBleakClient):  # type: ignore[misc]
    lamp: Lamp

    def __init__(self, device, *args, disconnected_callback=None, **kwargs) -> None:
        # Skip the platform backend; this client only talks to the fake lamp.
        self.lost = disconnected_callback
        self.connected, self.cache_cleared = True, False
        self.callback: Any = None
        self.lamp.clients.append(self)

    @property
    def is_connected(self) -> bool:
        return self.connected

    async def disconnect(self, *args, **kwargs) -> None:
        self.connected = False

    async def clear_cache(self, *args, **kwargs) -> bool:
        self.cache_cleared = True
        return True

    async def start_notify(self, _uuid, callback, **kwargs) -> None:
        if error := self.lamp.fail.get("notify"):
            raise error
        self.callback = callback

    async def write_gatt_char(self, _uuid, data, response=False) -> None:
        if error := self.lamp.fail.get("write"):
            raise error
        self.lamp.handle(self, bytes(data))

    def notify(self, data: bytes) -> None:
        if self.connected:
            self.callback(None, bytearray(data))
