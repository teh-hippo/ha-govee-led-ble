"""Upload routes and native effect families."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final, Literal

from ..protocol.transport import Transfer
from ..protocol.writers.recolour import Recolour
from .editing import Editor, OwnBody
from .upload_terms import LayeredReply

_CATALOGUE_MARKER = b"\x50"


@dataclass(frozen=True)
class NativePreset:
    preset_id: int
    name: str
    family: int
    body: OwnBody
    template: str | None = None  # Studio's name for it, where the preset's number is not enough


class EffectKind(StrEnum):
    """An uploaded effect that shared code names."""

    NATIVE_DIY = "native_diy"
    NATIVE_PAINT = "native_paint"
    ACCUMULATION = "accumulation"
    DUAL_SECTION = "dual_section"
    SPATIAL = "spatial"
    PROJECTION = "projection"
    DRAWING = "drawing"
    GROUPED = "grouped"
    PAINTED = "painted"  # a colour for each segment
    PALETTE = "palette"  # one palette DIY effect
    PALETTE_COMBINED = "palette_combined"  # several palette DIY effects at once
    LAYERED = "layered"  # authored layers


type EffectName = str  # an `EffectKind`, or a name of the lamp's own


class Start(StrEnum):
    """The selector that starts an uploaded effect; values are the colour mode the lamp then reports."""

    DIY = "diy"
    SCENE = "scene"


@dataclass(frozen=True)
class EffectRoute:
    """How a lamp takes one kind of uploaded effect: the transfer its body travels in, and what starts it."""

    transfer: Transfer
    start: Start
    write_start: Callable[[int], bytes]  # starts the uploaded code
    default_code: int | None = field(default=None, kw_only=True)
    fixed_code: int | None = field(default=None, kw_only=True)
    destination_range: tuple[int, int] | None = field(default=None, kw_only=True)
    upload_destination: bool = field(kw_only=True)
    # The slot a counted body names, where it does not repeat the one it is saved in.
    body_destination: int | None = field(default=None, kw_only=True)
    upload_reply: LayeredReply = field(kw_only=True)
    confirm_start: bool = field(kw_only=True)
    before_write_interval: float = field(kw_only=True)  # seconds, the first write and the start included
    # Brightness algorithm sent in every layer of a layered effect not started from a preset; None: the content's own.
    authored_brightness_algorithm: int | None = field(default=None, kw_only=True)
    # Seconds for layers not started from a preset; a layers editor must state it.
    authored_before_write_interval: float | None = field(default=None, kw_only=True)
    editor: Editor | None = field(default=None, kw_only=True)

    def __post_init__(self) -> None:
        unnumbered = self.transfer is Transfer.COUNTED and not self.upload_destination
        if unnumbered is (self.body_destination is None):
            raise ValueError("a counted upload, and no other, names a slot in its body where it repeats none")

    def destination(self, code: int | None) -> int:
        assert self.destination_range is not None
        low, high = self.destination_range
        if type(code) is not int or not low <= code <= high:
            raise ValueError(f"needs a DIY destination from {low} to {high}")
        return code


@dataclass(frozen=True)
class SceneDirections:
    """The direction in a catalogue scene's body, for the scenes whose catalogue entry offers a choice."""

    of: Callable[[bytes], int]
    turned: Callable[[bytes, int], bytes]
    labels: Mapping[int, str]


WAIT_AS_SCENES: Final = "as scenes"  # a family with no wait of its own


@dataclass(frozen=True)
class NativeFamily:
    """How one native effect family's body travels, for the lamp's own scenes and for content authored for it."""

    body: EffectName  # the body's format
    transfer: Transfer
    subtype: int  # the upload subtype the body travels under
    read: Callable[[Any, Mapping[str, Any]], OwnBody] | None = None  # saved content to its body
    open_scene: Callable[[bytes], OwnBody] | None = None  # a catalogue scene's body, to edit
    set_speeds: Callable[[bytes, Any], bytes] | None = None  # in its catalogue scenes
    recolour: Recolour | None = None  # turns the colours of its catalogue scenes
    directions: SceneDirections | None = None
    rewrite_scene: Callable[[bytes], bytes] | None = None  # its catalogue body as the lamp's editor writes it
    marked: bool = field(kw_only=True)  # its catalogue bodies start with a marker that the lamp is never sent
    before_write_interval: float | Literal["as scenes"] = field(kw_only=True)  # for its catalogue scenes

    def from_catalogue(self, body: bytes) -> bytes:
        if not self.marked:
            return body
        if body[:1] != _CATALOGUE_MARKER:
            raise ValueError("native catalogue body has no marker")
        return body[1:]

    def to_catalogue(self, body: bytes) -> bytes:
        return _CATALOGUE_MARKER + body if self.marked else body


@dataclass(frozen=True)
class SectionEditor:
    """What a lamp states for editing its two sections separately."""

    first: int  # the preset Studio copies a first section from, when a design turns on one it lacks
    second: int
    first_name: str
    second_name: str
    basic_name: str
    advanced_name: str
    none_name: str  # the choice that leaves a section unused

    def __post_init__(self) -> None:
        if not all((self.first_name, self.second_name, self.basic_name, self.advanced_name, self.none_name)):
            raise ValueError("the section editor has an unnamed choice")


@dataclass(frozen=True)
class NativeEffects:
    """The native effect families a lamp's editors use, and the designs they start from."""

    families: Mapping[int, NativeFamily]
    presets: tuple[NativePreset, ...] = ()
    start: int | None = field(kw_only=True)  # the preset Studio starts a new design from, where it lists them
    sections: SectionEditor | None = field(kw_only=True)

    def __post_init__(self) -> None:
        if self.sections is None and any(family.body == EffectKind.DUAL_SECTION for family in self.families.values()):
            raise ValueError("two-section effects need a section editor")
        offered = {preset.preset_id for preset in self.presets}
        sources = (self.sections.first, self.sections.second) if self.sections else ()
        if any(preset_id is not None and preset_id not in offered for preset_id in (self.start, *sources)):
            raise ValueError("the starting preset is not offered")
