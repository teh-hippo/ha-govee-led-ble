"""Simulated lamps with behaviour of their own."""

from typing import Any, ClassVar

from tests.fake_lamp import Domain, Lamp
from tests.frames import frame

_WHITE, _TOP, _SECTIONS = 3, 1, 5  # H60B0's source numbers
_BRIGHTNESS, _RIPPLE = 2, 3  # what a write to a source sets


class SpeakerLamp(Lamp):
    """The base and top follow the main switch, and one record carries every device switch."""

    FLAGS: ClassVar = {
        2: (1, 0x40),
        3: (1, 0x10),
        4: (1, 0x20),
        6: (1, 0x80),
        7: (1, 0x04),
        8: (1, 0x02),
        0x0A: (3, 0x80),
        0x0B: (3, 0x40),
    }

    def device_details(self) -> bytes:
        flags = self.bulk_settings[Domain.source_parts]
        lit = sum(0x40 >> index for index, on in enumerate(self.parts) if on) if self.power else 0
        return bytes([flags[0] & ~0x60 | lit]) + flags[1:]

    def apply_register(self, command: Any, data: bytes) -> None:
        number, on = data[2:4]
        if number < len(self.parts):
            if not self.power:
                self.parts = [False] * len(self.parts)
            self.parts[number] = bool(on)
            self.power = any(self.parts)
        else:
            flags = bytearray(self.bulk_settings[Domain.source_parts])
            index, mask = self.FLAGS[number]
            flags[index] = flags[index] & ~mask | (mask if on else 0)
            self.bulk_settings[Domain.source_parts] = bytes(flags)

    def apply_power(self, on: bool) -> None:
        super().apply_power(on)
        self.parts = [on] * len(self.parts)


class SourceLamp(Lamp):
    """Three light sources, each with its own writes; one reply carries them all."""

    first_part = 1
    white_kelvin, white_level, ripple_speed = 6500, 80, 50

    def device_details(self) -> bytes:
        flags = int(self.power) << 7 | sum(0x40 >> i for i, enabled in enumerate(self.parts) if enabled)
        return bytes([flags, 0, 0, self.ripple_speed]) + self.white_kelvin.to_bytes(2) + bytes([self.white_level])

    def static_reply(self) -> bytes:
        return b"\x2c"

    def query_reply(self, domain: int, group: int) -> bytes | None:
        if domain == Domain.source_parts:
            return frame(0xAA, domain, self.device_details())
        return super().query_reply(domain, group)

    def apply_source(self, body: Any) -> None:
        if self.ignore_writes:
            return
        self.mode = None
        if body.source == _SECTIONS and getattr(body, "levels", None) is not None:
            self.segments = [(level, rgb) for level, (_old, rgb) in zip(body.levels, self.segments, strict=True)]
            return
        if body.source == _SECTIONS:
            for n, rgb in enumerate(body.colours, (body.group - 1) * len(body.colours)):
                if n < len(self.segments):
                    self.segments[n] = (self.segments[n][0], (rgb.red, rgb.green, rgb.blue))
            return
        if body.source == _WHITE:
            if body.operation == _BRIGHTNESS:
                self.white_level = body.level
            else:
                self.white_kelvin = body.kelvin
            return
        if body.operation == _RIPPLE:
            self.ripple_speed = body.level
            return
        mask = 1 << 8 if body.source == _TOP else body.mask
        for index, (level, rgb) in enumerate(self.segments):
            if mask & (1 << index):
                self.segments[index] = (
                    (body.level, rgb)
                    if body.operation == _BRIGHTNESS
                    else (level, (body.rgb.red, body.rgb.green, body.rgb.blue))
                )


class NumberedLevelsLamp(Lamp):
    numbered_levels = 14


class NumberedOrPlainLevelsLamp(NumberedLevelsLamp):
    plain_levels_after_named_sections = True


SIMULATED: dict[str, type[Lamp]] = {
    "H6020": SpeakerLamp,
    "H60B0": SourceLamp,
    **dict.fromkeys(("H1771", "H1AB2", "H60A4", "H60A6", "H61F5"), NumberedLevelsLamp),
    **dict.fromkeys(("H607C", "H6099", "H66A0", "H705F", "H8604"), NumberedOrPlainLevelsLamp),
}
