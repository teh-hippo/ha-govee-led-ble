"""What a lamp's own effect editor supplies: its Studio defaults and the body its content becomes."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, ClassVar

from ..protocol.frame import WRITE_ERRORS

_CHANNELS = 3
_CHANNEL_MAX = 0xFF


class EffectError(ValueError):
    """Effect data is malformed or cannot run on the target."""


class RefusedValueError(ValueError):
    """A value outside what the lamp takes; the message is shown to the user."""


class OwnBody(ABC):
    """A body whose format belongs to one lamp."""

    kind: ClassVar[str]

    @abstractmethod
    def encode(self) -> bytes: ...

    @abstractmethod
    def content(self) -> dict[str, Any]:
        """The saved fields, without its kind and family."""

    def studio(self) -> dict[str, Any] | None:
        """What Studio needs beside a preset's name and content; None offers it only as a template."""
        return None

    def upload(self) -> bytes:
        try:
            return self.encode()
        except WRITE_ERRORS as error:
            raise ValueError(f"invalid native body: {error}") from error


@dataclass(frozen=True, slots=True)
class NativeDesign:
    """An authored body that travels as one of the lamp's native families."""

    family: int
    body: OwnBody


@dataclass(frozen=True, slots=True)
class Editor:
    studio: Callable[[], dict[str, Any]]  # what Studio offers before anything is edited
    encode: Callable[[Mapping[str, Any]], bytes | NativeDesign]
    subtype: int
    templates: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)  # Studio's starting points, by template ID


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
