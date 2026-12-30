"""Check an editable matrix drawing against the rules of the lamp it is for."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

from ..protocol.converters import Rgb
from ..protocol.transport import BODY_SIZE
from ..protocol.writers.drawing import DrawingMode, Layer, Text
from .authoring import Slider
from .editing import Editor, EffectError, integer, rgb

_UPLOAD_HEADER = 3  # marker, frame count and subtype
_MODES = {mode.name: mode for mode in DrawingMode}


@dataclass(frozen=True, slots=True)
class Canvas:
    width: int
    height: int
    layers: int
    speed_min: int
    max_upload_frames: int | None = None
    cells: int | None = None
    rows: tuple[int, ...] = ()  # the cells on each row, centred, where rows differ in length

    @property
    def positions(self) -> tuple[int, ...]:
        """The grid index of each cell, in cell order."""
        if self.rows:
            return tuple(row * self.width + column for row, count in enumerate(self.rows) for column in range(count))
        return tuple(range(self.cells or self.width * self.height))


@dataclass(frozen=True, slots=True)
class Direction:
    label: str
    shape: str  # how the editor lays the colours out
    groups: tuple[tuple[int, ...], ...] = ()  # the cells each colour takes, in cell order, for a shape of groups


@dataclass(frozen=True, slots=True)
class Area:
    """Cells one gradient can cover."""

    left: int
    top: int
    columns: int
    rows: int
    smallest: tuple[int, int] | None  # columns and rows; None where a gradient fills the area
    directions: tuple[Direction, ...]  # the first is the starting one


@dataclass(frozen=True, slots=True)
class Gradient:
    colours: tuple[Rgb, ...]  # the colours a new gradient starts with
    fewest: int
    most: int
    areas: tuple[Area, ...]

    def studio(self, positions: tuple[int, ...]) -> dict[str, Any]:
        return {
            "colours": [list(colour) for colour in self.colours],
            "fewest": self.fewest,
            "most": self.most,
            "areas": [
                {
                    "left": area.left,
                    "top": area.top,
                    "columns": area.columns,
                    "rows": area.rows,
                    "smallest": list(area.smallest) if area.smallest else None,
                    "directions": [
                        {
                            "label": direction.label,
                            "shape": direction.shape,
                            "groups": [[positions[cell] for cell in group] for group in direction.groups],
                        }
                        for direction in area.directions
                    ],
                }
                for area in self.areas
            ],
        }


@dataclass(frozen=True, slots=True)
class Targets:
    """The parts of the canvas a layer can be given."""

    cells: Mapping[str, tuple[int, int]]  # the cells painting changes on each part, first and end
    kept_on_move: bool  # a layer moved to another part keeps its action and paint


@dataclass(frozen=True, slots=True)
class TextRules:
    """The text layers a lamp draws."""

    characters: str
    hint: str  # what those characters are, in words
    max_length: int
    sizes: tuple[str, ...]
    size: str  # where a new text layer starts
    positions: tuple[str, ...]
    position: str
    actions: tuple[int, ...]  # in menu order
    action: int
    colour: Rgb
    size_names: Mapping[str, str] = field(kw_only=True)
    position_names: Mapping[str, str] = field(kw_only=True)

    def __post_init__(self) -> None:
        if not (set(self.sizes) <= self.size_names.keys() and set(self.positions) <= self.position_names.keys()):
            raise ValueError("drawing text names each size and position it offers")
        if self.size not in self.sizes or self.position not in self.positions:
            raise ValueError("new drawing text starts at a size or position that is not offered")

    def studio(self) -> dict[str, Any]:
        return {
            "characters": self.characters,
            "hint": self.hint,
            "max_length": self.max_length,
            "sizes": list(self.sizes),
            "size": self.size,
            "positions": list(self.positions),
            "size_names": dict(self.size_names),
            "position_names": dict(self.position_names),
            "position": self.position,
            "actions": list(self.actions),
            "action": self.action,
            "colour": list(self.colour),
        }

    def read(self, value: object) -> Text:
        raw = _fields(value, "value", "colour", "size", "position")
        words, size, position = raw["value"], raw["size"], raw["position"]
        if not isinstance(words, str) or len(words) > self.max_length or not set(words) <= set(self.characters):
            raise EffectError(f"drawing text takes up to {self.max_length} of the characters this light can show")
        if size not in self.sizes or position not in self.positions:
            raise EffectError("invalid drawing text size or position")
        return Text(words.encode("ascii"), _colour(raw["colour"]), size, position)


def _fields(value: object, *keys: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(keys):
        raise EffectError(f"expected drawing fields: {', '.join(keys)}")
    return value


def _colour(value: object) -> Rgb:
    if not isinstance(value, list):
        raise EffectError("drawing colours must be RGB arrays")
    return rgb(value, "drawing colour")


def _pixels(value: object, canvas: Canvas, covers: tuple[int, int] | None) -> tuple[Rgb | None, ...]:
    if not isinstance(value, list) or len(value) != canvas.width * canvas.height:
        raise EffectError("drawing pixel count does not match the canvas")
    pixels = tuple(None if item is None else _colour(item) for item in value)
    if not any(pixels):
        raise EffectError("each drawing layer needs a painted cell")
    if covers and any(pixels[: covers[0]] + pixels[covers[1] :]):
        raise EffectError("painted cell outside drawing target")
    return pixels


@dataclass(frozen=True, slots=True)
class Drawing:
    canvas: Canvas
    write: Callable[[Canvas, Rgb, int, int, tuple[Layer, ...]], bytes]
    duration: Slider  # in milliseconds
    duration_step: int = field(kw_only=True)
    actions: Mapping[str, tuple[int, ...]]  # by target, in menu order
    speed: int
    start_action: int = field(kw_only=True)  # what a new layer does
    slowest: int  # the speeds the editor offers
    fastest: int = field(kw_only=True)
    modes: tuple[str, ...]
    start_mode: str = field(kw_only=True)  # what a new drawing is
    mode_names: Mapping[str, str] = field(kw_only=True)
    role_names: Mapping[str, str] = field(kw_only=True)  # what a layer is called in each role
    target_names: Mapping[str, str] = field(kw_only=True)
    colour: Rgb  # of the first painted cell, over the background
    background: Rgb
    brightness: Slider
    gradient: Gradient = field(kw_only=True)
    durations: tuple[int, ...] = ()  # the only durations the lamp offers, where it lists them
    action_names: Mapping[int, str] = field(kw_only=True)  # what the lamp calls each action it offers
    targets: Targets | None = None
    # The speed a still layer takes when it starts moving; None where the lamp has no still layers.
    moving_speed: int | None = field(kw_only=True)
    layer_brightness: Slider | None = None  # where each layer has its own brightness
    mixed: Mapping[str, int] = field(default_factory=dict)  # the layers each role holds, where they are limited
    mixed_roles: tuple[str, ...] = ()  # the roles of a mixed drawing
    ordered: tuple[tuple[str, str], ...] = ()  # the modes and roles whose layers take a priority
    single_actions: frozenset[int] = frozenset()  # actions only one overlay may use
    subtype: int = field(kw_only=True)
    text: TextRules | None = None
    pictures: bool = field(kw_only=True)  # a still picture can fill a painted layer
    apply_to_all: bool = field(kw_only=True)  # one layer's speed, action and duration can be copied to all

    def __post_init__(self) -> None:
        offered = {action for actions in self.actions.values() for action in actions}
        offered.update(self.text.actions if self.text else ())
        if self.start_action not in self.actions["all"]:
            raise ValueError("a new drawing layer starts with an action it is not offered")
        if unnamed := offered - self.action_names.keys():
            raise ValueError(f"drawing actions {sorted(unnamed)} have no name")
        if ("mixed" in self.modes) != bool(self.mixed_roles):
            raise ValueError("a lamp with a mixed drawing, and no other, states its roles")
        if self.start_mode not in self.modes:
            raise ValueError(f"a new drawing starts in mode {self.start_mode!r}, which is not offered")
        roles = {role for mode in self.modes for role in self._roles(mode)}
        for offered_names, stated in (
            (set(self.modes), self.mode_names),
            (roles, self.role_names),
            (set(self.actions), self.target_names),
        ):
            if not offered_names <= stated.keys():
                raise ValueError(f"drawing choices {sorted(offered_names - stated.keys())} have no name")

    @property
    def editor(self) -> Editor:
        return Editor(self.studio, self.encode, self.subtype)

    def studio(self) -> dict[str, Any]:
        canvas = self.canvas
        layer = {
            "role": self._roles(self.start_mode)[0],
            "target": "all",
            "action": self.start_action,
            "speed": self.speed,
            "duration": self.duration.start,
            "priority": 1,
            "pixels": [list(self.colour), *([None] * (canvas.width * canvas.height - 1))],
        } | ({"brightness": self.layer_brightness.start} if self.layer_brightness else {})
        return {
            "drawing": {
                "width": canvas.width,
                "height": canvas.height,
                "max_layers": canvas.layers,
                "duration_min": self.duration.low,
                "duration_max": self.duration.high,
                "duration_step": self.duration_step,
                "durations": list(self.durations) or None,
                "speed_min": self.slowest,
                "speed_max": self.fastest,
                "brightness_min": self.brightness.low,
                "brightness_max": self.brightness.high,
                "moving_speed": self.moving_speed,
                "layer_brightness": [levels.low, levels.high] if (levels := self.layer_brightness) else None,
                "cells": canvas.cells,
                "gradient": self.gradient.studio(canvas.positions),
                "rows": list(canvas.rows) or None,
                "modes": list(self.modes),
                "mode_names": dict(self.mode_names),
                "role_names": dict(self.role_names),
                "target_names": dict(self.target_names),
                "roles": dict(self.mixed),
                "mixed_roles": list(self.mixed_roles),
                "actions": {target: list(actions) for target, actions in self.actions.items()},
                "action_names": {str(action): name for action, name in self.action_names.items()},
                "targets": {target: list(cells) for target, cells in self.targets.cells.items()}
                if self.targets
                else {},
                "kept_on_move": self.targets is not None and self.targets.kept_on_move,
                "single_actions": sorted(self.single_actions),
                "ordered": [list(pair) for pair in self.ordered],
                "text": self.text.studio() if self.text else None,
                "pictures": self.pictures,
                "apply_to_all": self.apply_to_all,
                "content": {
                    "kind": "drawing",
                    "mode": self.start_mode,
                    "background": list(self.background),
                    "brightness": self.brightness.start,
                    "layers": [layer],
                },
            }
        }

    def _roles(self, mode: str) -> tuple[str, ...]:
        """The layer roles the mode takes."""
        return {"overlay": ("overlay",), "animation": ("frame",)}.get(mode, self.mixed_roles)

    def _layer(self, value: object, mode: str) -> Layer:
        written = self.text is not None and isinstance(value, Mapping) and "text" in value
        keys = ("role", "target", "action", "speed", "duration", "priority", "pixels", *(("text",) if written else ()))
        raw = _fields(value, *keys, *(("brightness",) if (levels := self.layer_brightness) else ()))
        role, target = raw["role"], raw["target"]
        if role not in self._roles(mode):
            raise EffectError("invalid drawing layer role")
        if not isinstance(target, str) or target not in self.actions:
            raise EffectError("invalid drawing target")
        text = self.text.read(raw["text"]) if self.text and written else None
        kept = self.targets is not None and self.targets.kept_on_move
        if self.text and written:
            actions = self.text.actions
        elif kept:
            actions = tuple({action for offered in self.actions.values() for action in offered})
        else:
            actions = self.actions[target]
        covers = self.targets.cells.get(target) if self.targets and not kept else None
        action = integer(raw, "action", 0, max(actions))
        if action not in actions:
            raise EffectError("invalid drawing action")
        duration = integer(raw, "duration", self.duration.low, self.duration.high)
        if self.durations and duration not in self.durations:
            raise EffectError("This light does not offer that drawing duration")
        if duration % self.duration_step:
            raise EffectError(f"drawing duration must use {self.duration_step} ms steps")
        if written and raw["pixels"] != []:
            raise EffectError("a text layer has no painted cells")
        return Layer(
            role,
            target,
            action,
            integer(raw, "speed", self.canvas.speed_min, self.fastest),
            duration,
            integer(raw, "priority", 1, self.canvas.layers if (mode, role) in self.ordered else 1),
            () if written else _pixels(raw["pixels"], self.canvas, covers),
            integer(raw, "brightness", levels.low, levels.high) if levels else None,
            text,
        )

    def encode(self, content: Mapping[str, Any]) -> bytes:
        canvas = self.canvas
        raw = _fields(content, "kind", "mode", "background", "brightness", "layers")
        mode = raw["mode"]
        if raw["kind"] != "drawing" or not isinstance(mode, str) or mode not in _MODES:
            raise EffectError("invalid drawing kind or mode")
        if mode not in self.modes:
            raise EffectError(f"this drawing requires {' or '.join(self.modes)}")
        items = raw["layers"]
        capacity = self.mixed if mode == "mixed" else {}
        limit = sum(capacity.values()) or canvas.layers
        if not isinstance(items, list) or not 1 <= len(items) <= limit:
            raise EffectError("invalid drawing layer count")
        layers = tuple(self._layer(item, mode) for item in items)
        background = _colour(raw["background"])
        brightness = integer(raw, "brightness", self.brightness.low, self.brightness.high)
        outside = set(range(canvas.width * canvas.height)).difference(canvas.positions)
        if any(layer.pixels[index] for layer in layers if layer.pixels for index in outside):
            raise EffectError(f"this drawing has only {len(canvas.positions)} cells")
        if (mode != "overlay" or len(layers) != 1) and any(layer.action in self.single_actions for layer in layers):
            raise EffectError("this movement works only on a drawing of one overlay")
        for role, maximum in capacity.items():
            if sum(layer.role == role for layer in layers) > maximum:
                raise EffectError(f"too many drawing layers for {role}")
        payload = self.write(canvas, background, brightness, _MODES[mode], layers)
        if canvas.max_upload_frames and len(payload) + _UPLOAD_HEADER > canvas.max_upload_frames * BODY_SIZE:
            raise EffectError(
                f"drawing exceeds {canvas.max_upload_frames} upload frames; use fewer colours, cells or layers"
            )
        return payload
