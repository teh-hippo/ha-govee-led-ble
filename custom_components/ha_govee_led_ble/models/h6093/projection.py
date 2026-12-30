"""Projection effects, authored as motion presets or independent light sources."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from ...protocol.converters import Rgb
from ...protocol.frame import child, rgb_node, serialize
from ...protocol.writers.effect_bodies import Subtype
from ..editing import Editor, EffectError, integer, rgb
from .projector import Wire

PATTERNS = tuple(pattern.name for pattern in Wire.LightPattern)
# Each simple motion, and the change type its aurora uses.  Starry sky pairs two of them.
_MOTIONS = {"gradient": "gradient", "breathe": "breathe", "twinkle": "twinkle", "alternate": "rainbow"}
_SKY = "starry_sky"
DIRECTIONS = tuple(direction.name for direction in Wire.MovementDirection)


@dataclass(frozen=True)
class Aurora:
    enabled: bool
    brightness: int
    pattern: str
    speed: int
    colours: tuple[Rgb, ...]


@dataclass(frozen=True)
class Stars:
    enabled: bool
    brightness: int
    flicker: bool
    flicker_speed: int
    movement: bool
    movement_speed: int


def _source(layer: Any, source: Aurora) -> Any:
    node = child(Wire.Source, layer)
    node.enabled, node.brightness = int(source.enabled), source.brightness
    node.pattern = Wire.LightPattern[source.pattern]
    node.speed = source.speed
    palette = node.colours = child(Wire.Palette, node, False)
    palette.num_colours = len(source.colours)
    palette.colours = [rgb_node(palette, colour) for colour in source.colours]
    return node


def _body(speed: int, direction: str, stars: Stars, coarse: Aurora, fine: Aurora | None) -> bytes:
    scene = child(Wire.Scene, Wire())
    scene.num_layers = 1
    record = child(Wire.Record, scene)
    scene.layers = [record]
    layer = record.body = child(Wire.Layer, record)
    layer.movement, layer.direction = speed, Wire.MovementDirection[direction]
    layer.control = Wire.SourceSelection.unified if fine is None else Wire.SourceSelection.split
    layer.coarse = _source(layer, coarse)
    if fine is not None:
        layer.fine = _source(layer, fine)
    layer.stars, layer.brightness = int(stars.enabled), stars.brightness
    layer.flicker, layer.flicker_speed = int(stars.flicker), stars.flicker_speed
    layer.moving, layer.movement_speed = int(stars.movement), stars.movement_speed
    layer.duration, layer.tail = 0, b""
    record.len_body = layer.encoded_size
    return serialize(scene, scene.header_size + record.header_size + record.len_body)[1:]


_CHANNELS = ("unified", "coarse", "fine")
_STARS = ("flicker", "movement")
_LABELS = {
    "gradient": "Gradient",
    "breathe": "Breathe",
    "twinkle": "Twinkle",
    "rainbow": "Rainbow",
    "alternate": "Alternate",
    "starry_sky": "Starry Sky",
    "up": "Up",
    "down": "Down",
    "unified": "Unified",
    "coarse": "Waves",
    "fine": "Flows",
    "flicker": "Blink",
    "movement": "Orbit",
    "direction": "Direction of Flow",
    "flow_speed": "Flow Rate",
    "brightness": "Relative brightness",
    "pattern": "Change Mode",
    "change_speed": "Change Speed",
    "advanced": "Advanced",
}
_HEADINGS = {**dict.fromkeys(_STARS, "Stars"), **dict.fromkeys(_CHANNELS, "Aurora")}
# Everything the editor names: each choice and control, and the heading over each layer.
_CONTROLS = ("direction", "flow_speed", "brightness", "pattern", "change_speed", "advanced")
_NAMED = (*_MOTIONS, _SKY, *PATTERNS, *DIRECTIONS, *_CHANNELS, *_STARS, *_CONTROLS)
_MAX_COLOURS = 8
_SPEED = (0, 100)
_STAR_SPEED = (1, 100)
_LEVEL = (1, 100)
_RAINBOW = ((255, 0, 0), (255, 127, 0), (255, 255, 0), (0, 255, 0), (0, 0, 255), (0, 255, 255), (139, 0, 255))


def defaults() -> list[dict[str, Any]]:
    documents: list[dict[str, Any]] = []
    for motion in (*_MOTIONS, _SKY):
        for layer in _STARS if motion in ("alternate", _SKY) else _CHANNELS:
            document: dict[str, Any] = {
                "kind": "projection",
                "mode": "simple",
                "motion": motion,
                "layer": layer,
                "speed": 10,
                "colours": [[0, 0, 255]] if motion == _SKY else [list(c) for c in _RAINBOW],
            }
            if motion != _SKY:
                document["direction"] = "up"
            documents.append(document)
    channel = {"enabled": True, "brightness": 50, "pattern": "gradient", "speed": 50}
    documents.append(
        {
            "kind": "projection",
            "mode": "advanced",
            "stars": {
                "enabled": True,
                "brightness": 50,
                "flicker": True,
                "flicker_speed": 50,
                "movement": True,
                "movement_speed": 50,
            },
            "aurora": {
                "enabled": True,
                "speed": 50,
                "direction": "up",
                "coarse": {**channel, "colours": [[0, 255, 0], [0, 0, 255]]},
                "fine": {**channel, "colours": [[255, 255, 255]]},
            },
        }
    )
    return documents


def _fields(value: object, *keys: str) -> Mapping[str, Any]:
    if not isinstance(value, Mapping) or set(value) != set(keys):
        raise EffectError(f"expected projection fields: {', '.join(keys)}")
    return value


def _switch(value: Mapping[str, Any], key: str) -> bool:
    flag = value[key]
    if not isinstance(flag, bool):
        raise EffectError(f"{key} must be a boolean")
    return flag


def _choice(value: Mapping[str, Any], key: str, choices: tuple[str, ...]) -> str:
    option = value.get(key)
    if not isinstance(option, str) or option not in choices:
        raise EffectError(f"invalid projection {key}")
    return option


def _colours(value: object) -> tuple[Rgb, ...]:
    if not isinstance(value, list) or not 1 <= len(value) <= _MAX_COLOURS:
        raise EffectError(f"projection requires 1 to {_MAX_COLOURS} colours")
    return tuple(rgb(c, "colours") for c in value)


def _simple(content: Mapping[str, Any]) -> bytes:
    motion = _choice(content, "motion", (*_MOTIONS, _SKY))
    fields = ("kind", "mode", "motion", "layer", "speed", "colours")
    _fields(content, *(fields if motion == _SKY else (*fields, "direction")))
    direction = "up" if motion == _SKY else _choice(content, "direction", DIRECTIONS)
    speed = integer(content, "speed", *_SPEED)
    colours = _colours(content["colours"])
    if motion in ("alternate", _SKY):
        flicker = _choice(content, "layer", _STARS) == "flicker"
        stars = Stars(True, 100, flicker, speed if flicker else 10, not flicker, 1 if flicker else speed)
        if motion == "alternate":
            return _body(
                speed, direction, stars, Aurora(True, 100, _MOTIONS[motion], 99 if speed else 0, colours), None
            )
        patterns = ("gradient", "breathe") if flicker else ("breathe", "gradient")
        coarse, fine = (Aurora(True, 100, pattern, speed, colours) for pattern in patterns)
        return _body(speed, direction, stars, coarse, fine)

    layer = _choice(content, "layer", _CHANNELS)
    active = Aurora(True, 100, _MOTIONS[motion], speed, colours)
    stars = Stars(False, 1, True, 1, True, 1)
    if layer == "fine":
        coarse = Aurora(False, 100, "gradient", 10, ((0, 199, 203), (254, 241, 255)))
        return _body(speed, direction, stars, coarse, active)
    inactive = Aurora(False, 1, "gradient", 1, ()) if layer == "coarse" else None
    return _body(speed, direction, stars, active, inactive)


def _channel(value: object) -> Aurora:
    channel = _fields(value, "enabled", "brightness", "pattern", "speed", "colours")
    return Aurora(
        _switch(channel, "enabled"),
        integer(channel, "brightness", *_LEVEL),
        _choice(channel, "pattern", PATTERNS),
        integer(channel, "speed", *_SPEED),
        _colours(channel["colours"]),
    )


def encode(content: Mapping[str, Any]) -> bytes:
    if not isinstance(content, Mapping) or content.get("kind") != "projection":
        raise EffectError("expected projection content")
    if _choice(content, "mode", ("simple", "advanced")) == "simple":
        return _simple(content)
    _fields(content, "kind", "mode", "stars", "aurora")
    source = _fields(
        content["stars"], "enabled", "brightness", "flicker", "flicker_speed", "movement", "movement_speed"
    )
    stars = Stars(
        _switch(source, "enabled"),
        integer(source, "brightness", *_LEVEL),
        _switch(source, "flicker"),
        integer(source, "flicker_speed", *_STAR_SPEED),
        _switch(source, "movement"),
        integer(source, "movement_speed", *_STAR_SPEED),
    )
    aurora = _fields(content["aurora"], "enabled", "speed", "direction", "coarse", "fine")
    coarse, fine = _channel(aurora["coarse"]), _channel(aurora["fine"])
    enabled = _switch(aurora, "enabled")
    if enabled and not (coarse.enabled or fine.enabled):
        raise EffectError("select an aurora channel")
    if not enabled and not stars.enabled:
        raise EffectError("select a projection source")
    if not enabled:
        coarse, fine = replace(coarse, enabled=False), replace(fine, enabled=False)
    return _body(integer(aurora, "speed", *_SPEED), _choice(aurora, "direction", DIRECTIONS), stars, coarse, fine)


def names(labels: Mapping[str, str], headings: Mapping[str, str]) -> dict[str, Mapping[str, str]]:
    """The editor's names, refused unless all are stated."""
    missing = [*(set(_NAMED) - labels.keys()), *({*_CHANNELS, *_STARS} - headings.keys())]
    if missing:
        raise ValueError(f"the projection editor has no name for {', '.join(sorted(missing))}")
    return {"labels": labels, "headings": headings}


SHOWN_NAMES = names(_LABELS, _HEADINGS)

PROJECTION = Editor(
    lambda: {
        "projection": defaults(),
        "projection_controls": {
            "patterns": list(PATTERNS),
            "directions": list(DIRECTIONS),
            "palette": [1, _MAX_COLOURS],
            "speed": list(_SPEED),
            "star_speed": list(_STAR_SPEED),
            "level": list(_LEVEL),
            **SHOWN_NAMES,
        },
    },
    encode,
    subtype=Subtype.native_layers,
)
