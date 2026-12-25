"""Upload routes and native effect families."""

from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Literal

from ..protocol.transport import Transfer
from ..protocol.writers import native_bodies
from ..protocol.writers.single_palette_diy import SIZED_PALETTE_MAX, SIZED_VARIANT_MAX, SizedVariant
from .layered_presets import LayeredReply

_CATALOGUE_MARKER = b"\x50"


@dataclass(frozen=True)
class NativePreset:
    preset_id: int
    name: str
    family: int
    body: native_bodies.Body


class EffectKind(StrEnum):
    """An effect the lamp takes as an upload."""

    NATIVE_DIY = "native_diy"
    NATIVE_PAINT = "native_paint"
    ACCUMULATION = "accumulation"
    SIZED_PALETTE = "sized_palette"
    DUAL_SECTION = "dual_section"
    SOURCE_FADE = "source_fade"
    SPATIAL = "spatial"
    PROJECTION = "projection"
    DRAWING = "drawing"
    GROUPED = "grouped"
    SECTION_FADE = "section_fade"
    RIPPLE_COMPOSE = "ripple_compose"
    PAINTED = "painted"  # a colour for each segment
    PALETTE = "palette"  # one palette DIY effect
    PALETTE_COMBINED = "palette_combined"  # several palette DIY effects at once
    LAYERED = "layered"  # authored layers


class Start(StrEnum):
    """The selector that starts an uploaded effect; values are the colour mode the lamp then reports."""

    DIY = "diy"
    SCENE = "scene"


type Encoding = Literal["matrix_motion", "raster", "coordinates", "curtain", "projection", "bulb"]


@dataclass(frozen=True, slots=True)
class Canvas:
    width: int
    height: int
    layers: int
    speed_min: int = 0
    max_upload_frames: int | None = None
    cells: int | None = None


BULB_CANVAS = Canvas(10, 6, 3, cells=55)


@dataclass(frozen=True)
class EffectRoute:
    """How a lamp takes one kind of uploaded effect: the transfer its body travels in, and what starts it."""

    transfer: Transfer
    start: Start
    speed_max: int = field(default=100, kw_only=True)
    default_code: int | None = field(default=None, kw_only=True)
    fixed_code: int | None = field(default=None, kw_only=True)
    destination_range: tuple[int, int] | None = field(default=None, kw_only=True)
    upload_destination: bool = field(default=False, kw_only=True)
    positions: int | None = field(default=None, kw_only=True)  # the bulbs a group's mask covers
    upload_reply: LayeredReply = field(default="status", kw_only=True)
    before_write_interval: float | None = field(default=None, kw_only=True)
    encoding: Encoding | None = field(default=None, kw_only=True)
    canvas: Canvas | None = field(default=None, kw_only=True)

    def destination(self, code: int | None) -> int:
        assert self.destination_range is not None
        low, high = self.destination_range
        if type(code) is not int or not low <= code <= high:
            raise ValueError(f"needs a DIY destination from {low} to {high}")
        return code


@dataclass(frozen=True)
class SizedPaletteVariant:
    variant: SizedVariant
    label: str
    palette_min: int

    def __post_init__(self) -> None:
        if (
            not 0 <= self.variant <= SIZED_VARIANT_MAX
            or not self.label.strip()
            or not 1 <= self.palette_min <= SIZED_PALETTE_MAX
        ):
            raise ValueError("a sized palette variant needs a label and a valid palette minimum")


@dataclass(frozen=True)
class NativeFamily:
    """How one native effect family's body travels, for the lamp's own scenes and for content authored for it."""

    body: EffectKind  # the body's format
    transfer: Transfer
    subtype: int  # the upload subtype the body travels under
    variants: tuple[SizedPaletteVariant, ...] = ()
    spatial_variants: tuple[int, ...] = ()
    marked: bool = False  # its catalogue bodies start with a marker that the lamp is never sent

    def from_catalogue(self, body: bytes) -> bytes:
        if not self.marked:
            return body
        if body[:1] != _CATALOGUE_MARKER:
            raise ValueError("native catalogue body has no marker")
        return body[1:]

    def to_catalogue(self, body: bytes) -> bytes:
        return _CATALOGUE_MARKER + body if self.marked else body

    def __post_init__(self) -> None:
        if self.body is EffectKind.SIZED_PALETTE:
            if self.transfer is not Transfer.BYTE_INDEX or self.subtype != native_bodies.SUBTYPE:
                raise ValueError("sized palette families use A3/58")
            if not self.variants or len({variant.variant for variant in self.variants}) != len(self.variants):
                raise ValueError("sized palette families need distinct variants")
        elif self.variants:
            raise ValueError("only sized palette families take variant metadata")


def native_body_kind(body: native_bodies.Body) -> EffectKind:
    match body:
        case native_bodies.DualBody():
            return EffectKind.DUAL_SECTION
        case native_bodies.SizedPaletteBody():
            return EffectKind.SIZED_PALETTE
        case native_bodies.AccumulationBody():
            return EffectKind.ACCUMULATION
        case native_bodies.PaintBody():
            return EffectKind.NATIVE_PAINT
        case native_bodies.DiyBody():
            return EffectKind.NATIVE_DIY


DIY_ROUTE = EffectRoute(Transfer.BYTE_INDEX, Start.DIY)
EDITOR_ROUTE = replace(DIY_ROUTE, destination_range=(1, 240))
EARLY_EDITOR_ROUTE = replace(EDITOR_ROUTE, transfer=Transfer.EARLY)
WORKSHOP_ROUTE = EffectRoute(Transfer.BYTE_INDEX, Start.SCENE, default_code=402, upload_reply="prefix_status")
FIXED_WORKSHOP_ROUTE = EffectRoute(Transfer.BYTE_INDEX, Start.SCENE, fixed_code=402, upload_reply="prefix_status")


@dataclass(frozen=True)
class NativeEffects:
    """The native effect families a lamp's editors use, and the designs they start from."""

    families: Mapping[int, NativeFamily]
    presets: tuple[NativePreset, ...] = ()
