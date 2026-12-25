"""What a lamp's own effect editor supplies: its Studio defaults and the body its content becomes."""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from ..protocol.writers import native_bodies

_CHANNELS = 3
_CHANNEL_MAX = 0xFF


class EffectError(ValueError):
    """Effect data is malformed or cannot run on the target."""


@dataclass(frozen=True, slots=True)
class NativeDesign:
    """An authored body that travels as one of the lamp's native families."""

    family: int
    body: native_bodies.Body


@dataclass(frozen=True, slots=True)
class Editor:
    studio: Callable[[], dict[str, Any]]  # what Studio offers before anything is edited
    encode: Callable[[Mapping[str, Any]], bytes | NativeDesign]
    subtype: int = native_bodies.SUBTYPE


def _int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def rgb(value: object, name: str) -> tuple[int, int, int]:
    if (
        not isinstance(value, Sequence)
        or isinstance(value, str)
        or len(value) != _CHANNELS
        or not all(_int(channel) and 0 <= channel <= _CHANNEL_MAX for channel in value)
    ):
        raise EffectError(f"{name} must contain three integer channels from 0 to {_CHANNEL_MAX}")
    return (value[0], value[1], value[2])


def integer(raw: Mapping[str, Any], key: str, low: int, high: int) -> int:
    value = raw.get(key)
    if not isinstance(value, int) or isinstance(value, bool) or not low <= value <= high:
        raise EffectError(f"{key} must be an integer from {low} to {high}")
    return value
