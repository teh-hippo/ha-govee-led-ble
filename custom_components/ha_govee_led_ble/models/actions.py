"""What a user can ask a lamp to do once, in the lamp's own commands."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from .status import Read, ReadName


@dataclass(frozen=True, slots=True)
class Action:
    name: str
    write: Callable[[], bytes | list[bytes]]
    then: tuple[ReadName, ...] = ()  # read back once it is done, where the lamp reports it
    shows: Mapping[str | tuple[str, int], object] = field(default_factory=dict)  # what those reads must report
    finished: Callable[[Any], bool] | None = None  # whether a report ends one that takes a while
    rearranges: bool = False  # the appearance known before no longer holds
    button: bool = True
    offered: bool = True  # whether its button shows without being asked for
    while_reported: str | None = None  # the field that must be reported true for its button to work

    @property
    def words(self) -> str:
        return self.name.replace("_", " ")

    @property
    def recounts(self) -> bool:
        """The lamp counts its installed lights again."""
        return Read.PHYSICAL_IC_COUNT in self.then

    def frames(self) -> list[bytes]:
        built = self.write()
        return built if isinstance(built, list) else [built]
