"""What a user can ask a lamp to do once, in the lamp's own commands."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

from .status import Read, ReadName
from .upload_terms import UploadTerms


@dataclass(frozen=True, slots=True)
class Option:
    """A value an action is built with. The lamp cannot report it, so Home Assistant keeps it."""

    name: str
    default: int
    bounds: tuple[int, int] | None = None  # a switch without
    sets_brightness: bool = field(kw_only=True)  # choosing it also sets the lamp's brightness at once


@dataclass(frozen=True, slots=True)
class Completion:
    """How the lamp says a long action has ended, and the longest it takes to."""

    ended: Callable[[Any], bool]  # whether this report ends it
    within: float  # seconds


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    write: Callable[..., bytes | list[bytes]]  # takes its options by name
    then: tuple[ReadName, ...] = ()  # read back once it is done, where the lamp reports it
    completion: Completion | None = None  # for one that takes a while
    rearranges: bool = field(kw_only=True)  # the appearance known before no longer holds
    button: bool = field(kw_only=True)
    upload: UploadTerms | None = field(kw_only=True)  # None: it is a plain command
    # the lamp must accept every packet but the last before it is sent the last
    confirm_start: bool = field(kw_only=True)
    while_reported: str | None = None  # the field that must be reported true for its button to work
    options: tuple[Option, ...] = ()
    takes: tuple[str, ...] = ()  # further values a caller may give for one run; nothing keeps them

    @property
    def words(self) -> str:
        return self.name.replace("_", " ")

    @property
    def recounts(self) -> bool:
        """The lamp counts its installed lights again."""
        return Read.PHYSICAL_IC_COUNT in self.then

    def frames(self, chosen: Mapping[str, Any] = MappingProxyType({})) -> list[bytes]:
        given = {name: chosen[name] for name in self.takes if name in chosen}
        values = {option.name: chosen.get(option.name, option.default) for option in self.options}
        for option in self.options:
            if option.bounds and not option.bounds[0] <= values[option.name] <= option.bounds[1]:
                raise ValueError(f"{option.name} must be from {option.bounds[0]} to {option.bounds[1]}")
        built = self.write(**values, **given)
        return built if isinstance(built, list) else [built]
