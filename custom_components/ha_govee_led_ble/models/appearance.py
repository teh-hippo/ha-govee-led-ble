"""A stored look whose light sources a lamp can switch and edit separately."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .status import ReadName
from .vocab import NumberSpec, SelectSpec, SwitchSpec

if TYPE_CHECKING:
    from .upload_terms import UploadTerms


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


@dataclass(frozen=True)
class PlayLook:
    """Play the look as it is, overall brightness first, to leave an effect."""

    brightness: int | None = None  # a percentage asked for with it, which replaces the one held


type AppearanceEdit = SourceEdit | SettingEdit | PlayLook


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
    mode: tuple[str, int | None]  # reported while the look plays
    reads: tuple[ReadName, ...]  # these say so
    query: Callable[[], bytes]
    observe: Callable[[bytes], Mapping[str, object]]
    edit: Callable[[bytes, AppearanceEdit], bytes]
    activate: Callable[[bytes], list[bytes]]
    upload: UploadTerms = field(kw_only=True)  # an edit's
    confirm_start: bool = field(kw_only=True)  # an edit's last packet waits for the others to be accepted
    # Seconds from one message to the next when the look is played; no answer is waited for between them.
    look_gap: float = field(kw_only=True)
    # Unreadable: edits change Home Assistant's copy, which starts as this.
    remembered: Callable[[], bytes] | None = None
    controls: Mapping[str, AppearanceControl] = field(default_factory=dict)
