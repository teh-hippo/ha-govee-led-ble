"""Tools a lamp picks from, or replaces, to describe its steady colour: how to send it and what its replies mean."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ..protocol.converters import KelvinRange, Rgb
from ..protocol.writers import masked_colour, standard_commands, whole_colour, whole_colour_temperature_flag
from .status import ColourMode


@dataclass(frozen=True, slots=True)
class Reading:
    """What a steady-colour reply says, in the same terms for every lamp."""

    kelvin: int | None = None
    fields: Mapping[Any, object] = field(default_factory=dict)
    confirms_mode: bool = field(kw_only=True)  # False: the lamp answers this way outside steady colour too
    shown_only: bool = field(kw_only=True)  # the colour can be displayed but settles nothing


type Write = Callable[[Rgb, int, Rgb, int], bytes]
NO_KELVIN = 0  # the temperature field of a message that carries a colour alone
NO_PREVIEW: Rgb = (0x00, 0x00, 0x00)  # and its second colour field
type Read = Callable[[Any], Reading]
type Agrees = Callable[[object, object, KelvinRange | None], bool]


# Reading


def rgb(colour: Any) -> Rgb:
    return colour.red, colour.green, colour.blue


def _tag(data: Any) -> int:
    return int(getattr(data, "selector", data.mode))


def _kelvin(body: Any) -> int | None:
    value = getattr(body, "kelvin", None)
    return None if value is None else int(value)


def colour_from_section_pages(data: Any) -> Reading:
    """The colours are on the section pages; the mode reply names only the temperature."""
    return Reading(
        _kelvin(data.mode_body),
        confirms_mode=True,
        shown_only=False,
    )


def colour_from_section_pages_not_mode_0b(data: Any) -> Reading:
    """The same, but a mode reply of 0x0B does not confirm steady colour; the lamp also sends it in other modes."""
    body = getattr(data.mode_body, "colour_layout", data.mode_body)
    return Reading(
        _kelvin(body),
        confirms_mode=_tag(data) != ColourMode.static_0b.value,
        shown_only=False,
    )


def colour_from_mode_reply(data: Any) -> Reading:
    """The lamp has one colour, and the mode reply carries it."""
    return _whole(data, getattr(data.mode_body, "colour_layout", data.mode_body), None)


def colour_from_mode_reply_not_mode_0b(data: Any) -> Reading:
    """The mode reply carries the colour, but a mode reply of 0x0B does not confirm steady colour."""
    return replace(colour_from_mode_reply(data), confirms_mode=_tag(data) != ColourMode.static_0b.value)


def signed(data: Any) -> Reading:
    """A negative temperature selects the companion colour."""
    return _selected(data, "signed_kelvin", None)


@dataclass(frozen=True, slots=True)
class Flagged:
    """A flag, not a number, says that the companion colour stands for one of `whites`."""

    whites: KelvinRange

    def __call__(self, data: Any) -> Reading:
        return _selected(data, "flagged", self.whites)


def flagged(whites: KelvinRange) -> Read:
    return Flagged(whites)


@dataclass(frozen=True, slots=True)
class FlaggedOrLowest:
    """A flagged companion stands for a temperature; one outside the lamp's whites reads as its lowest."""

    whites: KelvinRange

    def __call__(self, data: Any) -> Reading:
        if data.mode != ColourMode.whole_static:
            return colour_from_mode_reply(data)
        body = data.mode_body.flagged
        companion = self.whites.kelvin_of(rgb(body.companion))
        colour = (self.whites.low if companion is None else companion) if body.is_kelvin else rgb(body.rgb)
        return Reading(
            None,
            {("colour", 1): colour},
            shown_only=getattr(data, "colour_only", False),
            confirms_mode=True,
        )


def flagged_or_lowest(whites: KelvinRange) -> Read:
    return FlaggedOrLowest(whites)


def _selected(data: Any, layout: str, flagged_whites: KelvinRange | None) -> Reading:
    if data.mode != ColourMode.whole_static:
        return colour_from_mode_reply(data)
    return replace(
        _whole(data, getattr(data.mode_body, layout), flagged_whites), shown_only=getattr(data, "colour_only", False)
    )


def _whole(data: Any, body: Any, flagged_whites: KelvinRange | None) -> Reading:
    kelvin = _kelvin(body)
    colour = _whole_colour(body, kelvin or 0, flagged_whites)
    supplied = colour is not None or data.mode == ColourMode.big_endian_static
    return Reading(
        kelvin,
        {("colour", 1): colour} if supplied else {},
        confirms_mode=True,
        shown_only=False,
    )


def _whole_colour(body: Any, kelvin: int, flagged_whites: KelvinRange | None) -> object:
    if kelvin > 0:
        return kelvin
    if kelvin < 0 and hasattr(body, "companion"):
        return rgb(body.companion)
    if flagged_whites and body.is_kelvin:
        return flagged_whites.kelvin_of(rgb(body.companion))
    return rgb(body.rgb) if hasattr(body, "rgb") else None


@dataclass(frozen=True, slots=True)
class WhiteBars:
    """The mode reply carries a temperature for each of two bars; their colours are on the section pages."""

    bars: tuple[tuple[int, ...], ...]

    def __call__(self, data: Any) -> Reading:
        body = getattr(data.mode_body, "colour_layout", data.mode_body)
        fields: dict[Any, object] = {}
        for n, (sections, value) in enumerate(zip(self.bars, (body.left_kelvin, body.right_kelvin), strict=True), 1):
            fields["bar_kelvin", n] = value
            if value > 0:
                fields.update((("colour", section), value) for section in sections)
        return Reading(
            fields=fields,
            confirms_mode=True,
            shown_only=False,
        )


# Agreeing


def exactly(requested: object, observed: object, _table: KelvinRange | None) -> bool:
    return requested == observed


def white_or_its_reported_rgb(requested: object, observed: object, table: KelvinRange | None) -> bool:
    """A lamp may report a white as the colour that stands for it."""
    if table and isinstance(requested, int) and isinstance(observed, tuple):
        if table.palette_aliases:
            return table.kelvin_of(observed) == requested
        return table.reported_rgb(requested) == observed
    return requested == observed


# Sending

send_section_rgb_and_kelvin = standard_commands.static_colour
send_section_rgb = masked_colour.static_colour
send_whole = whole_colour.static_colour
send_whole_preview_in_direct = whole_colour.companion_static_colour
send_whole_temperature_flag = whole_colour_temperature_flag.static_colour


@dataclass(frozen=True, kw_only=True, eq=False)
class BulbChoices:
    """What Studio offers for bulbs painted one by one."""

    brush: tuple[Rgb, ...]  # where a brush with a colour for each part starts, top first
    zones: tuple[str, ...]  # the parts of a bulb, top first
    looks: Mapping[str, str]  # the name of each look: off, one, three, moving and drawing

    def __post_init__(self) -> None:
        if len(self.brush) != len(self.zones):
            raise ValueError("the brush starts with a colour for each part of a bulb")


@dataclass(frozen=True, slots=True)
class StaticColour:
    """A lamp's steady colour."""

    write: Write
    read: Read
    agrees: Agrees
    swatches: KelvinRange | None = field(kw_only=True)  # the whites a picked colour is stored as; None: none
    write_bulbs: Callable[..., bytes] | None = None  # sets the parts of each bulb apart
    bulbs: BulbChoices | None = None

    def __post_init__(self) -> None:
        if (self.write_bulbs is None) is not (self.bulbs is None):
            raise ValueError("a lamp that paints bulbs apart states what Studio offers for them")

    white_bars: tuple[tuple[int, ...], ...] = ()  # the sections of each bar that reports its own temperature

    def plain(self, colour: Rgb, mask: int) -> bytes:
        """The message for a colour with no temperature beside it."""
        return self.write(colour, NO_KELVIN, NO_PREVIEW, mask)

    def white_of(self, colour: Rgb, _sections: int) -> int | None:
        """The white that a colour picked for this many sections is stored as."""
        return self.swatches.kelvin_of(colour) if self.swatches else None


@dataclass(frozen=True, slots=True)
class _WhiteSwatchSentAsKelvin:
    write: Write
    swatches: KelvinRange

    def __call__(self, direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
        return standard_commands.swatch_colour(direct, kelvin, preview, mask, swatches=self.swatches, writer=self.write)


@dataclass(frozen=True, slots=True)
class _WhiteSwatchSentWithKelvin:
    swatches: KelvinRange
    white_rgb_in_both_fields: bool

    def __call__(self, direct: Rgb, kelvin: int, preview: Rgb, mask: int) -> bytes:
        return whole_colour.picker_static_colour(
            direct,
            kelvin,
            preview,
            mask,
            swatches=self.swatches,
            white_rgb_in_both_fields=self.white_rgb_in_both_fields,
        )


def white_swatch_sent_as_kelvin(write: Write, white: KelvinRange, **parts: Any) -> StaticColour:
    """A picked colour from the white palette is sent as that white."""
    swatches = replace(white, palette_aliases=True)
    return StaticColour(_WhiteSwatchSentAsKelvin(write, swatches), swatches=swatches, **parts)


def white_swatch_sent_with_kelvin(white: KelvinRange, *, white_rgb_in_both_fields: bool, **parts: Any) -> StaticColour:
    """A picked colour from the white palette is sent unchanged, with its temperature alongside."""
    swatches = replace(white, palette_aliases=True)
    return StaticColour(_WhiteSwatchSentWithKelvin(swatches, white_rgb_in_both_fields), swatches=swatches, **parts)


def white_by_bar(write: Write, bars: Mapping[str, tuple[int, ...]], *, swatches: KelvinRange | None) -> StaticColour:
    """Each bar reports its own temperature, which stands until that bar is given a colour."""
    sections = tuple(bars.values())
    return StaticColour(write, WhiteBars(sections), exactly, swatches=swatches, white_bars=sections)
