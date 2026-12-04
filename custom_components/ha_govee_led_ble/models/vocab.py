"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from itertools import product
from typing import Any, Literal

from ..protocol.converters import KelvinTable, brightness_percent, segment_mask_lsb
from ..protocol.writers.effect_bodies import SceneGeometry as SceneGeometry
from .versions import Version, parse


class Cap(StrEnum):
    POWER = "power"
    BRIGHTNESS = "brightness"
    RGB = "rgb"
    COLOUR_TEMP = "colour_temp"
    SEGMENT_RGB = "segment_rgb"
    SEGMENT_BRIGHTNESS = "segment_brightness"
    SEGMENT_COLOUR_TEMP = "segment_colour_temp"
    SCENE = "scene"
    MUSIC = "music"
    DIY = "diy"  # uploaded paint or palette DIY bodies, activated by their DIY code
    LAYERED = "layered"  # uploaded authored layers, activated through a scene code


class Read(StrEnum):
    """Readable status domains; values are the standard query block's domain names."""

    POWER = "power"
    BRIGHTNESS = "brightness"
    COLOUR_MODE = "colour_mode"
    FIRMWARE = "firmware"
    HARDWARE = "hardware"
    SEGMENTS = "segments"


ACK: Literal["ack"] = "ack"
# What confirms a capability: an acknowledged write (write-only capabilities), or a fresh reply to a read.
type Evidence = Literal["ack"] | Read


@dataclass(frozen=True)
class Pacing:
    """Seconds to wait for a write's acknowledgement, a read's reply, and between frames."""

    reply: float = 0.5
    read: float = 2.0
    write_delay: float = 0.0
    idle_release: float = 3.0  # release mode: disconnect after this long unused
    # Hold mode: seconds between polls, which also keep the link busy. The H617A ends a link 10 s after our last frame;
    # the gap can reach this plus `read` (an unanswered last query) plus about 1 s of HA scheduling jitter.
    hold_poll: float = 5.0


@dataclass(frozen=True)
class StandardCommands:
    """Command axis: the standard "33" frame and its selectors."""

    segments: int
    kelvin: KelvinTable
    brightness: Callable[[int], int] = brightness_percent
    mask: Callable[[Iterable[int], int], int] = segment_mask_lsb


@dataclass(frozen=True)
class StandardStatus:
    """Status axis: standard "aa" queries; segment pages hold `segment_group_size` records."""

    reads: frozenset[Read]
    segment_group_size: int
    retained_palette: bool = False  # segment pages read during an effect report the retained static colours


@dataclass(frozen=True)
class Scenes:
    catalogue: str  # the model folder whose scenes.json this is: normally the model's own
    scene_formats: frozenset[int]  # scene formats the lamp accepts for type-2 catalogue scenes
    geometry: SceneGeometry | None = None


@dataclass(frozen=True)
class MusicMode:
    slug: str
    code: int
    body: bytes | None = None  # default companion body uploaded before the selector


@dataclass(frozen=True)
class Music:
    modes: tuple[MusicMode, ...]
    sensitivity_max: int = 99


type ProtocolId = tuple[int, int]  # protocol type, protocol code; always compared whole


@dataclass(frozen=True)
class When:
    """One alternative of a case: every condition given must hold."""

    firmware_at_least: str | None = None
    hardware_at_least: str | None = None

    def holds(self, firmware: Version | None, hardware: Version | None) -> bool:
        conditions = (("firmware", firmware, self.firmware_at_least), ("hardware", hardware, self.hardware_at_least))
        for name, value, least in conditions:
            if least is None:
                continue
            if value is None:
                raise ValueError(f"{name} version unknown")
            if value < parse(least):  # type: ignore[operator]  # check.py proves every bound parses
                return False
        return True


@dataclass(frozen=True)
class Case:
    when: tuple[When, ...]  # any one alternative holding is enough
    then: Mapping[str, Any]  # the Model settings this case gives; check.py proves the names


@dataclass(frozen=True)
class Rule:
    """Model settings that depend on identity: the first case that holds applies, else `otherwise`."""

    mirrors: str  # the reference check this copies, or the evidence for a labelled deviation
    cases: tuple[Case, ...]
    otherwise: Mapping[str, Any]


@dataclass(frozen=True)
class Model:
    sku: str
    protocol_ids: frozenset[ProtocolId]  # every one the reference lists for this model
    caps: frozenset[Cap]
    confirm: Mapping[Cap, Evidence]
    commands: StandardCommands
    status: StandardStatus
    # Effect Studio categories the model accepts besides scenes and music: effects, multi_layered, advanced.
    studio_categories: frozenset[str]
    rules: tuple[Rule, ...] = ()
    scenes: Scenes | None = None
    music: Music | None = None
    pacing: Pacing = Pacing()
    experimental: bool = False
    confirmation_issue: int | None = None  # the model's support request, linked from setup and Studio

    @property
    def folder(self) -> str:
        """models/<folder>/ holds the model's schema, scenes and Studio facts; it is named for the model."""
        return self.sku.lower()

    @property
    def schema(self) -> str:
        """The generated Kaitai module of models/<folder>/<folder>.ksy."""
        return self.folder


def apply_rules(model: Model, firmware: str | None, hardware: str | None) -> Model:
    """The model with each rule's outcome for this identity; ValueError when a version a rule needs is unknown."""
    fw, hw = parse(firmware), parse(hardware)
    settings: dict[str, Any] = {}
    for rule in model.rules:
        case = next((case for case in rule.cases if any(when.holds(fw, hw) for when in case.when)), None)
        settings.update(rule.otherwise if case is None else case.then)
    return replace(model, **settings)


def outcomes(model: Model) -> list[Model]:
    """The model under every combination of rule outcomes, for whatever must cover any identity."""
    choices = [(*(case.then for case in rule.cases), rule.otherwise) for rule in model.rules]
    return [replace(model, **{k: v for then in combo for k, v in then.items()}) for combo in product(*choices)]
