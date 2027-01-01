"""Tools a lamp picks from, or replaces, to say what its music replies mean."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ..protocol.converters import BarMask, Rgb
from .music import BLACK, MusicCode
from .static_colour import rgb
from .status import ColourMode


@dataclass(frozen=True)
class InlineMusicObservation:
    sensitivity: int
    colour: Rgb | None
    complete: bool = field(kw_only=True)
    style: int | None = field(kw_only=True)  # as the lamp sent it
    zero_is_calm: bool = field(kw_only=True)  # which style byte means calm
    forgets_colour: bool = field(kw_only=True)  # no colour is in force after this reply
    colours_by_target: Mapping[int | None, Rgb] | None = None  # by lights chosen; None: one colour for all of them
    # What the reply teaches the next effect, unless it only confirms our own pick; None: what it shows, always.
    taught: InlineMusicObservation | None = None


@dataclass(frozen=True, slots=True)
class MusicReading:
    """What a music reply says, in the same terms for every lamp."""

    mode: int | None
    detail: InlineMusicObservation | None = None
    fields: Mapping[Any, object] = field(default_factory=dict)


type ReadMusic = Callable[[Any], MusicReading]


def _code(body: Any) -> int | None:
    code = getattr(body, "mode_id", None)  # a record may stop before it
    return None if code is None else int(getattr(code, "value", code))


def _detail(body: Any, fixed: Any) -> InlineMusicObservation | None:
    if hasattr(body, "reported_sensitivity"):
        style = getattr(body, "style", None)
        return InlineMusicObservation(
            body.reported_sensitivity,
            None,
            complete=False,
            style=None if style is None else int(style),
            zero_is_calm=False,
            forgets_colour=False,
        )
    if getattr(body, "raw_sensitivity", None) is None or not any(
        hasattr(body, name) for name in ("uploaded", "has_colour_flag", "colour_flag", "has_fixed_colour", "has_rgb")
    ):
        return None
    colour = getattr(fixed, "rgb", None)
    return InlineMusicObservation(
        body.sensitivity,
        None if colour is None else rgb(colour),
        complete=colour is not None or getattr(fixed, "has_fixed_colour", None) == 0,
        style=getattr(body, "style", None),
        zero_is_calm=False,
        forgets_colour=False,
    )


def described(body: Any) -> MusicReading:
    return MusicReading(_code(body), _detail(body, body))


def zero_is_calm(reading: MusicReading) -> MusicReading:
    detail = reading.detail
    return reading if detail is None else replace(reading, detail=replace(detail, zero_is_calm=True))


def without_style(reading: MusicReading) -> MusicReading:
    """The reply's style byte says nothing about the style in force."""
    detail = reading.detail
    return reading if detail is None else replace(reading, detail=replace(detail, style=None))


def teaching(shown: MusicReading, taught: MusicReading) -> MusicReading:
    """Show one reading, and pass another on unless the reply only confirms our own pick."""
    detail = shown.detail
    return shown if detail is None else replace(shown, detail=replace(detail, taught=taught.detail))


def sensitivity_alone(reading: MusicReading) -> MusicReading:
    """Show nothing after the sensitivity; what follows it still passes on, unless it was our own pick."""
    detail = without_style(reading).detail
    if detail is None:
        return reading
    return teaching(replace(reading, detail=replace(detail, colour=None, complete=False)), reading)


def described_music(data: Any) -> MusicReading:
    """The lamp's schema names every field."""
    return described(data.mode_body)


def every_colour_inline(data: Any) -> MusicReading:
    """The same, on a lamp whose own music tag reports a fixed colour for every effect.

    That tag's style byte is 0 for calm.
    """
    body = data.mode_body
    fixed = body.rhythm_flag_colour if data.mode == ColourMode.rhythm_flag_music.value and body.uploaded else body
    return zero_is_calm(MusicReading(_code(body), _detail(body, fixed)))


@dataclass(frozen=True, slots=True)
class BarColours:
    """The reply names a colour for each bar, black for one without, so it names one only when they agree.

    The next effect takes the colour of the bars last chosen, the left one's for both, and `unlit` where
    that bar has none.
    """

    unlit: Rgb

    def __call__(self, data: Any) -> MusicReading:
        body = data.mode_body
        reading = described(body)
        detail = reading.detail
        if detail is None or not getattr(body, "has_fixed_colour", None):
            return reading
        left, right = (self.unlit if colour == BLACK else colour for colour in (rgb(each) for each in body.bar_colours))
        by_target = {None: left, BarMask.left_bar: left, BarMask.right_bar: right, BarMask.both: left}
        detail = replace(detail, colours_by_target=by_target)
        colours = {rgb(colour) for colour in body.bar_colours} - {BLACK}
        if len(colours) == 1:
            detail = replace(detail, colour=colours.pop(), complete=True)
        return replace(reading, detail=detail)


def _fixed(body: Any, fixed: Any, style: int) -> InlineMusicObservation:
    return InlineMusicObservation(
        body.sensitivity,
        rgb(fixed.rgb) if fixed.enabled else None,
        style=style,
        complete=True,
        zero_is_calm=False,
        forgets_colour=False,
    )


def _sensitivity_only(body: Any) -> InlineMusicObservation:
    return InlineMusicObservation(
        body.sensitivity,
        None,
        complete=False,
        style=0,
        zero_is_calm=False,
        forgets_colour=False,
    )


def single_music(data: Any) -> MusicReading:
    """The lamp has one effect, so the first byte is its colour flag."""
    body = data.mode_body
    colour = rgb(body.single_rgb) if body.code_or_flag else None
    return MusicReading(
        MusicCode.dynamic.value,
        InlineMusicObservation(
            body.sensitivity,
            colour,
            complete=True,
            style=0,
            zero_is_calm=False,
            forgets_colour=False,
        ),
    )


def styled_music(data: Any) -> MusicReading:
    body = data.mode_body
    code = int(body.code_or_flag)
    return MusicReading(code, _fixed(body, body.styled, 0) if code in (MusicCode.dynamic, MusicCode.soft) else None)


def style_and_sensitivity(data: Any) -> MusicReading:
    """Only Rhythm reports its colour."""
    body = data.mode_body
    code = int(body.code_or_flag)
    if code == MusicCode.rhythm:
        return MusicReading(code, _fixed(body, body.styled, 0))
    known = code in (MusicCode.dynamic, MusicCode.soft, MusicCode.bloom, MusicCode.shiny)
    return MusicReading(code, _sensitivity_only(body) if known else None)


def style_by_code(data: Any) -> MusicReading:
    """Uploaded effects report no colour."""
    body = data.mode_body
    code = int(body.code_or_flag)
    uploaded = code in (MusicCode.bloom, MusicCode.shiny)
    return MusicReading(code, _sensitivity_only(body) if uploaded else _fixed(body, body.picker, code))


def style_by_flag(data: Any) -> MusicReading:
    """A style byte, not the effect's code, tells Dynamic from Soft."""
    body = data.mode_body
    code = MusicCode.dynamic if body.style == 0 else MusicCode.soft
    return MusicReading(code.value, _fixed(body, body.picker, body.style))
