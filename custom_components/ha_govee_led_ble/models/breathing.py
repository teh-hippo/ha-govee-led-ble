"""Guided breathing programmes a lamp takes whole and plays by itself."""

from dataclasses import dataclass, replace
from functools import partial
from typing import Any

from ..protocol.converters import Rgb
from ..protocol.frame import child, rgb_node, schema_root, serialize
from ..protocol.transport import Transfer, Upload
from ..protocol.writers import standard_commands
from ..protocol.writers.effect_bodies import Subtype
from .actions import Action, Option
from .status import Read
from .upload_terms import UploadTerms

_WIRE = schema_root("breathing")
StepKind = _WIRE.StepKind
ProgrammeCode = _WIRE.ProgrammeCode

_MS_PER_SECOND = 1000
_SECONDS_PER_MINUTE = 60
_UNKNOWN_HEAD = 2
_RGB = 3
_STEP_COLOURS = ("inhale_color", "hold_color", "exhale_color", "second_hold_color")  # in the order steps are played
_PROGRAMME_HEAD = 8  # brightness to num_steps
_STEP_HEAD = 5  # kind, seconds, two unknown bytes, num_colours
_STEP_TAIL = 5


@dataclass(frozen=True)
class Step:
    kind: int
    seconds: int
    colours: tuple[Rgb, ...]
    pause_ms: int  # before the next step; counted into the length of a round, never sent


def inhale(seconds: int, *colours: Rgb, pause_ms: int) -> Step:
    return Step(StepKind.inhale, seconds, colours, pause_ms)


def hold(seconds: int, *colours: Rgb, pause_ms: int) -> Step:
    return Step(StepKind.hold, seconds, colours, pause_ms)


def exhale(seconds: int, *colours: Rgb) -> Step:
    return Step(StepKind.exhale, seconds, colours, 0)


@dataclass(frozen=True)
class Programme:
    code: int
    steps: tuple[Step, ...]


@dataclass(frozen=True)
class Session:
    """The settings a programme is uploaded with, until others are chosen."""

    minutes: int
    brightness: int
    keeps_light_on: bool
    unknown_first: int
    unknown_second: int


def rounds(programme: Programme, minutes: int) -> int:
    """How many whole rounds fill the time, to the nearest."""
    round_ms = sum(step.seconds * _MS_PER_SECOND + step.pause_ms for step in programme.steps)
    whole, rest = divmod(minutes * _SECONDS_PER_MINUTE * _MS_PER_SECOND, round_ms)
    return whole + (rest >= round_ms // 2)


def upload(programme: Programme, session: Session) -> Upload:
    root = _WIRE.Upload()
    body = root.programme = child(_WIRE.Programme, root)
    body.brightness, body.rounds = session.brightness, rounds(programme, session.minutes)
    body.unknown_first, body.unknown_second = session.unknown_first, session.unknown_second
    body.keeps_light_on = int(session.keeps_light_on)
    body.code, body.num_steps = programme.code, len(programme.steps)
    body.steps, size = [], _PROGRAMME_HEAD
    for step in programme.steps:
        record = child(_WIRE.StepRecord, body)
        detail = record.step = child(_WIRE.Step, record)
        detail.kind, detail.seconds = step.kind, step.seconds
        detail.unknown_head, detail.unknown_tail = [0] * _UNKNOWN_HEAD, [0] * _STEP_TAIL
        detail.num_colours = len(step.colours)
        detail.colours = [rgb_node(detail, colour) for colour in step.colours]
        record.len_step = _STEP_HEAD + _RGB * len(step.colours) + _STEP_TAIL
        body.steps.append(record)
        size += 2 + record.len_step
    root.len_programme, root.padding = size, []
    return Upload(
        Subtype.breathing,
        serialize(root, 2 + size),
        Transfer.BYTE_INDEX,
    )


def _recoloured(programme: Programme, chosen: dict[str, Any]) -> Programme:
    """A step has one chosen colour, which takes the place of each of its own."""
    if any(chosen.get(name) for name in _STEP_COLOURS[len(programme.steps) :]):
        raise ValueError("this breathing programme has no second hold")
    steps = tuple(
        replace(step, colours=(colour,) * len(step.colours)) if (colour := chosen.get(name)) else step
        for name, step in zip(_STEP_COLOURS, programme.steps, strict=False)
    )
    return replace(programme, steps=steps)


def _start(programme: Programme, session: Session, **chosen: Any) -> list[bytes]:
    programme = _recoloured(programme, chosen)
    session = replace(
        session,
        minutes=chosen["breathing_duration"],
        brightness=chosen["breathing_brightness"],
        keeps_light_on=not chosen["breathing_light_off"],
    )
    return [*upload(programme, session).frames, standard_commands.breathing(start=True)]


def stop() -> bytes:
    return standard_commands.breathing(start=False)


def start_action(
    name: str,
    programme: Programme,
    session: Session,
    *,
    minutes: tuple[int, int],
    brightness: tuple[int, int],
    then: tuple[Read, ...],
    rearranges: bool,
    button: bool,
    upload: UploadTerms,
    confirm_start: bool,
) -> Action:
    options = (
        Option("breathing_duration", session.minutes, minutes, sets_brightness=False),
        Option("breathing_brightness", session.brightness, brightness, sets_brightness=True),
        Option("breathing_light_off", int(not session.keeps_light_on), sets_brightness=False),
    )
    return Action(
        name,
        partial(_start, programme, session),
        then=then,
        options=options,
        takes=_STEP_COLOURS,
        rearranges=rearranges,
        button=button,
        upload=upload,
        confirm_start=confirm_start,
    )
