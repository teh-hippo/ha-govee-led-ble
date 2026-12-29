"""A stored look whose light sources a lamp can switch and edit separately."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .status import ReadName
from .vocab import NumberSpec, SelectSpec, SwitchSpec

if TYPE_CHECKING:
    from .layered_presets import LayeredReply


@dataclass(frozen=True)
class SourceEdit:
    source: str
    enabled: bool
    brightness: int | None = None
    colour: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class SettingEdit:
    """One control's new value, leaving the rest of the look as it is."""

    name: str
    value: int


type AppearanceEdit = SourceEdit | SettingEdit


@dataclass(frozen=True, slots=True)
class AppearanceControl:
    """A switch, select or number whose register is the name `observe` reports."""

    spec: SwitchSpec | SelectSpec | NumberSpec
    shown_when: Mapping[str, object] = field(default_factory=dict)  # beside what any edit needs


@dataclass(frozen=True, slots=True)
class LightSource:
    """One source, by the names `observe` reports it under. A source without a colour field has a fixed colour."""

    key: str
    brightness: str
    colour: str | None = None
    shown_when: Mapping[str, object] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Appearance:
    sources: tuple[LightSource, ...]
    editable: Mapping[Any, object]  # what the lamp must report for an edit
    reads: tuple[ReadName, ...]  # these say so
    query: Callable[[], bytes]
    observe: Callable[[bytes], Mapping[str, object]]
    edit: Callable[[bytes, AppearanceEdit], bytes]
    activate: Callable[[bytes], list[bytes]]
    upload_reply: LayeredReply = field(kw_only=True)  # the acknowledgement of the upload an edit starts
    # Unreadable: edits change Home Assistant's copy, which starts as this.
    remembered: Callable[[], bytes] | None = None
    controls: Mapping[str, AppearanceControl] = field(default_factory=dict)
