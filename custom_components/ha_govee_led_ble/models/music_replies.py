"""Tools a lamp picks from, or replaces, to say what its music replies mean."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from ..protocol.converters import Rgb
from .music import MusicCode
from .static_colour import rgb
from .status import ColourMode

_BLACK: Rgb = (0, 0, 0)


@dataclass(frozen=True)
class InlineMusicObservation:
    sensitivity: int
    colour: Rgb | None
    complete: bool = field(kw_only=True)
    style: int | None = field(kw_only=True)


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
            body.reported_sensitivity, None, complete=False, style=None if style is None else int(style)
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
    )


def described(body: Any) -> MusicReading:
    return MusicReading(_code(body), _detail(body, body))


def keeping_choices(reading: MusicReading, *, colour: bool) -> MusicReading:
    """Note the rhythm style, and any fixed colour, for the next effect to start with."""
    detail, fields = reading.detail, dict(reading.fields)
    if detail is None:
        return reading
    if reading.mode == MusicCode.rhythm and detail.style is not None:
        fields["music_calm"] = bool(detail.style)
    if colour and detail.colour is not None:
        fields["music_colour_kept"] = detail.colour
    return replace(reading, fields=fields)


def described_music(data: Any) -> MusicReading:
    """The lamp's schema names every field."""
    return described(data.mode_body)


def every_colour_inline(data: Any) -> MusicReading:
    """The same, on a lamp whose own music tag reports a fixed colour for every effect."""
    body = data.mode_body
    fixed = body.rhythm_flag_colour if data.mode == ColourMode.rhythm_flag_music.value and body.uploaded else body
    return MusicReading(_code(body), _detail(body, fixed))


@dataclass(frozen=True, slots=True)
class BarColours:
    """The reply names a colour for each bar, black for one without, so it names one only when they agree.

    The next effect starts in the left bar's colour, `black_left` where that bar has none, or in automatic colour
    if that is what the lamp reports.
    """

    black_left: Rgb

    def __call__(self, data: Any) -> MusicReading:
        body = data.mode_body
        reading = described(body)
        detail = reading.detail
        fixed = getattr(body, "has_fixed_colour", None)
        if detail is None or fixed is None:
            return reading
        if not fixed:
            return replace(reading, fields={"music_colour_kept": None})
        left = rgb(body.bar_colours[0])
        reading = replace(reading, fields={"music_colour_kept": self.black_left if left == _BLACK else left})
        colours = {rgb(colour) for colour in body.bar_colours} - {_BLACK}
        if len(colours) != 1:
            return reading
        return replace(reading, detail=replace(detail, colour=colours.pop(), complete=True))


def _fixed(body: Any, fixed: Any, style: int) -> InlineMusicObservation:
    return InlineMusicObservation(
        body.sensitivity,
        rgb(fixed.rgb) if fixed.enabled else None,
        style=style,
        complete=True,
    )


def _sensitivity_only(body: Any) -> InlineMusicObservation:
    return InlineMusicObservation(
        body.sensitivity,
        None,
        complete=False,
        style=0,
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
