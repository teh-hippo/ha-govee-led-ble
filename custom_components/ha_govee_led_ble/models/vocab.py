"""Shared vocabulary for model files. Data shapes only; a typo fails at import."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, fields, replace
from enum import StrEnum
from typing import Literal

from ..protocol.converters import KelvinTable, brightness_percent, segment_mask_lsb
from ..protocol.writers.effect_bodies import SceneGeometry as SceneGeometry
from .firmware_version import FirmwareVersion


class Cap(StrEnum):
    POWER = "power"
    BRIGHTNESS = "brightness"
    RGB = "rgb"
    COLOR_TEMP = "color_temp"
    SEGMENT_RGB = "segment_rgb"
    SEGMENT_BRIGHTNESS = "segment_brightness"
    SEGMENT_COLOR_TEMP = "segment_color_temp"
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
    LIGHT_COUNT = "light_count"
    SEGMENTS = "segments"
    PROTOCOL_ID = "protocol_id"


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
    command_versions: frozenset[int]  # accepted versions of type-2 catalogue scenes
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


type Range = tuple[str | None, str | None]  # [min, max) device versions such as "1.06.00"


@dataclass(frozen=True)
class Match:
    fw: Range = (None, None)
    hw: Range = (None, None)
    identified: bool | None = None  # True: firmware and hardware both known

    def matches(self, fw: str | None, hw: str | None) -> bool:
        known = FirmwareVersion.parse(fw), FirmwareVersion.parse(hw)
        if self.identified is not None and self.identified != (None not in known):
            return False
        for value, (low, high) in zip(known, (self.fw, self.hw), strict=True):
            if low is None and high is None:
                continue
            if value is None or low is not None and value < FirmwareVersion.parse(low):  # type: ignore[operator]
                return False
            if high is not None and value >= FirmwareVersion.parse(high):  # type: ignore[operator]
                return False
        return True


@dataclass(frozen=True)
class Revision:
    """A protocol partition. Axes left as None default from the model."""

    name: str
    match: Match
    scenes: Scenes | None = None
    pacing: Pacing | None = None


@dataclass(frozen=True)
class Model:
    sku: str
    schema: str  # generated Kaitai module of models/<sku>/<sku>.ksy
    caps: frozenset[Cap]
    confirm: Mapping[Cap, Evidence]
    commands: StandardCommands
    status: StandardStatus
    revisions: tuple[Revision, ...]  # ordered, first match wins; the last is a catch-all
    scenes: Scenes | None = None
    music: Music | None = None
    pacing: Pacing = Pacing()
    # Effect Studio categories the model accepts besides scenes and music: effects, multi_layered, advanced.
    studio_categories: frozenset[str] = frozenset()
    experimental: bool = False
    confirmation_issue: int | None = None  # the model's support request, linked from setup and Studio


def revision_for(model: Model, fw: str | None, hw: str | None) -> Revision:
    return next(revision for revision in model.revisions if revision.match.matches(fw, hw))


def effective(model: Model, revision: Revision | None) -> Model:
    """The model with a revision's axes applied."""
    if revision is None:
        return model
    overrides = {
        f.name: value
        for f in fields(revision)
        if f.name not in ("name", "match") and (value := getattr(revision, f.name)) is not None
    }
    return replace(model, **overrides)
