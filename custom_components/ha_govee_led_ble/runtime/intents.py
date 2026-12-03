"""Intents and their translation into guarded frames through a model's mappings."""

from dataclasses import dataclass

from ..models.catalogue import scenes
from ..models.vocab import Cap, Model, Read, Revision, effective
from ..protocol.converters import KELVIN_DIRECT_RGB, Rgb
from ..protocol.frame import guard
from ..protocol.writers import effect_bodies, standard_commands, standard_queries


@dataclass(frozen=True)
class Power:
    on: bool


@dataclass(frozen=True)
class Brightness:
    percent: int


@dataclass(frozen=True)
class Colour:
    rgb: Rgb


@dataclass(frozen=True)
class ColourTemp:
    kelvin: int


@dataclass(frozen=True)
class SegmentColour:
    groups: tuple[tuple[tuple[int, ...], Rgb], ...]  # one write per (segments, colour) group


@dataclass(frozen=True)
class SegmentBrightness:
    segments: tuple[int, ...]
    percent: int


@dataclass(frozen=True)
class SegmentColourTemp:
    segments: tuple[int, ...]
    kelvin: int


@dataclass(frozen=True)
class Query:
    read: Read
    group: int = 0  # segment page, 1-based


@dataclass(frozen=True)
class Scene:
    key: str  # catalogue selector name


@dataclass(frozen=True)
class MusicIntent:
    mode: str
    sensitivity: int = 99


type Intent = (
    Power
    | Brightness
    | Colour
    | ColourTemp
    | SegmentColour
    | SegmentBrightness
    | SegmentColourTemp
    | Query
    | Scene
    | MusicIntent
)

_CAPS = {
    Power: Cap.POWER,
    Brightness: Cap.BRIGHTNESS,
    Colour: Cap.RGB,
    ColourTemp: Cap.COLOR_TEMP,
    SegmentColour: Cap.SEGMENT_RGB,
    SegmentBrightness: Cap.SEGMENT_BRIGHTNESS,
    SegmentColourTemp: Cap.SEGMENT_COLOR_TEMP,
    Scene: Cap.SCENE,
    MusicIntent: Cap.MUSIC,
}


def frames(model: Model, revision: Revision | None, intent: Intent) -> list[bytes]:
    """Build an intent's frames for one revision, refusing anything the model's schema rejects."""
    m = effective(model, revision)
    cap = _CAPS.get(type(intent))
    if cap is not None and cap not in m.caps:
        raise ValueError(f"{m.sku} does not support {cap}")
    return guard(m.schema, _build(m, intent))


def _build(m: Model, intent: Intent) -> list[bytes]:
    cmd = m.commands
    every = tuple(range(1, cmd.segments + 1))
    match intent:
        case Power(on):
            return [standard_commands.power(on)]
        case Brightness(percent):
            return [standard_commands.brightness(cmd.brightness(percent))]
        case Colour(rgb):
            return [standard_commands.static_colour(rgb, 0, (0, 0, 0), cmd.mask(every, cmd.segments))]
        case ColourTemp(kelvin):
            return [_kelvin(m, every, kelvin)]
        case SegmentColour(groups):
            return [
                standard_commands.static_colour(rgb, 0, (0, 0, 0), cmd.mask(segments, cmd.segments))
                for segments, rgb in groups
            ]
        case SegmentBrightness(segments, percent):
            return [standard_commands.static_brightness(cmd.brightness(percent), cmd.mask(segments, cmd.segments))]
        case SegmentColourTemp(segments, kelvin):
            return [_kelvin(m, segments, kelvin)]
        case Query(read, group):
            if read not in m.status.reads:
                raise ValueError(f"{m.sku} cannot read {read}")
            return [standard_queries.query(read.value, group)]
        case Scene(key):
            return _scene(m, key)
        case MusicIntent(mode, sensitivity):
            return _music(m, mode, sensitivity)
    raise ValueError(f"unknown intent {intent!r}")


def _kelvin(m: Model, segments: tuple[int, ...], kelvin: int) -> bytes:
    value, preview = m.commands.kelvin(kelvin)
    mask = m.commands.mask(segments, m.commands.segments)
    return standard_commands.static_colour(KELVIN_DIRECT_RGB, value, preview, mask)


def _scene(m: Model, key: str) -> list[bytes]:
    assert m.scenes is not None
    scene = scenes(m.scenes.catalogue).get(key)
    if scene is None:
        raise ValueError(f"{m.sku} has no scene {key!r}")
    if scene.command_version not in (m.scenes.command_versions if scene.scene_type == 2 else {0}):
        raise ValueError("Scene is not supported by this device profile")
    upload: list[bytes] = []
    if scene.param and scene.scene_type == 2:
        speed = scene.speed_default
        upload = effect_bodies.layered_scene(scene.param, scene.speed_pages, speed, m.scenes.geometry)
    elif scene.param and scene.scene_type == 1:
        upload = effect_bodies.palette_scene(scene.param)
    elif scene.param:
        raise ValueError(f"scene type {scene.scene_type} has no writer")
    return [*upload, standard_commands.scene_selector(scene.code)]


def _music(m: Model, slug: str, sensitivity: int) -> list[bytes]:
    assert m.music is not None
    mode = next((mode for mode in m.music.modes if mode.slug == slug), None)
    if mode is None:
        raise ValueError(f"{m.sku} does not support music mode {slug}")
    if not 0 <= sensitivity <= m.music.sensitivity_max:
        raise ValueError("music sensitivity is outside model limits")
    upload = effect_bodies.music_body(mode.body) if mode.body else []
    return [standard_commands.power(True), *upload, standard_commands.music_selector(mode.code, sensitivity)]
