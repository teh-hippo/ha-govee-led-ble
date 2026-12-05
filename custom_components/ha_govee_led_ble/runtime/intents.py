"""Intents and their translation into guarded frames through a model's mappings."""

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from ..models.catalogue import SceneType, scenes
from ..models.vocab import (
    BlankScreenPolicy,
    CameraControl,
    Cap,
    Evidence,
    Model,
    Read,
    VideoSetting,
    VideoSettings,
)
from ..protocol.converters import KELVIN_DIRECT_RGB, Rgb
from ..protocol.frame import guard
from ..protocol.writers import (
    camera_controls,
    early_commands,
    effect_bodies,
    standard_commands,
    standard_queries,
    video_settings,
)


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
    sensitivity: int | None = None  # None: the model's default


@dataclass(frozen=True)
class VideoIntent:
    """A video mode, and the settings a profile gives with it; None leaves a setting as the lamp has it."""

    mode: str  # a video mode slug
    settings: VideoSettings | None = None  # what the mode command carries; None: the model's defaults
    white_balance: int | None = None  # a position on the model's scale, from 1
    edges: tuple[int, ...] | None = None  # relative brightness of each edge, in the model's edge order
    blank_screen: bool | None = None
    blank_policy: BlankScreenPolicy | None = None  # None: the model's default policy


@dataclass(frozen=True)
class CameraSetting:
    control: CameraControl
    value: int  # 0 or 1: the option's position


@dataclass(frozen=True)
class PaintDiy:
    """A painted DIY body: zero-based segment groups sharing one fill, activated by `code`."""

    effect: int
    speed: int
    brightness: int
    background: Rgb
    groups: tuple[tuple[Rgb, tuple[int, ...]], ...]
    code: int


@dataclass(frozen=True)
class PaletteDiy:
    """A palette DIY body: one family and variant, or a combination of them, activated by `code`."""

    pairs: tuple[tuple[int, int], ...]
    speed: int
    palette: tuple[Rgb, ...]
    combined: bool
    code: int


@dataclass(frozen=True)
class LayeredEffect:
    """Authored layers uploaded like a layered scene and activated through scene `code`."""

    layers: tuple[effect_bodies.Layer, ...]
    code: int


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
    | VideoIntent
    | CameraSetting
    | PaintDiy
    | PaletteDiy
    | LayeredEffect
)

CAPS = {
    Power: Cap.POWER,
    Brightness: Cap.BRIGHTNESS,
    Colour: Cap.RGB,
    ColourTemp: Cap.COLOUR_TEMP,
    SegmentColour: Cap.SEGMENT_RGB,
    SegmentBrightness: Cap.SEGMENT_BRIGHTNESS,
    SegmentColourTemp: Cap.SEGMENT_COLOUR_TEMP,
    Scene: Cap.SCENE,
    MusicIntent: Cap.MUSIC,
    VideoIntent: Cap.VIDEO,
    PaintDiy: Cap.DIY,
    PaletteDiy: Cap.DIY,
    LayeredEffect: Cap.LAYERED,
}


def restore(baseline: Mapping[Any, object]) -> list[Intent]:
    """Intents that write a complete static appearance back, keeping Kelvin intent as Kelvin."""
    colours: dict[object, list[int]] = defaultdict(list)
    levels: dict[object, list[int]] = defaultdict(list)
    for key, value in baseline.items():
        if isinstance(key, tuple):
            (colours if key[0] == "colour" else levels)[value].append(key[1])
    out: list[Intent] = [
        SegmentColourTemp(tuple(segments), value)
        if isinstance(value, int)
        else SegmentColour(((tuple(segments), value),))  # type: ignore[arg-type]
        for value, segments in colours.items()
    ]
    out += [SegmentBrightness(tuple(segments), value) for value, segments in levels.items()]  # type: ignore[arg-type]
    return out


def evidence(m: Model, intent: Intent) -> Evidence | None:
    """What confirms an intent: its capability's evidence, or for a camera control the register it wrote."""
    if isinstance(intent, CameraSetting):
        return intent.control.register
    cap = CAPS.get(type(intent))
    return m.evidence(cap) if cap is not None else None


def frames(m: Model, intent: Intent) -> list[bytes]:
    """Build an intent's frames for a model with its rules applied, refusing anything its schema rejects."""
    cap = CAPS.get(type(intent))
    if cap is not None and cap not in m.caps:
        raise ValueError(f"{m.sku} does not support {cap}")
    return guard(m.schema, _build(m, intent))


def _build(m: Model, intent: Intent) -> list[bytes]:
    cmd = m.commands
    every = tuple(range(1, cmd.segments + 1))
    if cmd.language == "early" and (early := _build_early(m, intent)) is not None:
        return early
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
            if read not in m.reads:
                raise ValueError(f"{m.sku} cannot read {read}")
            domain = m.status.segment_query if read is Read.SEGMENTS else read.value
            return [standard_queries.query(domain, group, m.status.colour_mode_selector)]
        case Scene(key):
            return _scene(m, key)
        case MusicIntent(mode, sensitivity):
            mode_code, value, body = _music(m, mode, sensitivity)
            upload = effect_bodies.music_body(body) if body else []
            return [standard_commands.power(True), *upload, standard_commands.music_selector(mode_code, value)]
        case VideoIntent():
            return _video(m, intent)
        case CameraSetting(control, value):
            if not m.camera_controls:
                raise ValueError(f"{m.sku} with this identity has no camera controls")
            if value not in (0, 1):
                raise ValueError(f"{control} must be 0 or 1")
            return [camera_controls.control(control.register.value, value)]
        case PaintDiy(effect, speed, level, background, groups, code):
            return [
                *effect_bodies.paint_diy(effect, speed, level, background, groups),
                standard_commands.diy_selector(code),
            ]
        case PaletteDiy(pairs, speed, palette, combined, code):
            return [
                *effect_bodies.palette_diy(pairs, speed, palette, combined=combined),
                standard_commands.diy_selector(code),
            ]
        case LayeredEffect(layers, code):
            geometry = m.scenes.geometry if m.scenes is not None else None
            selector = m.scenes.type_selectors.get(SceneType.LAYERED, code) if m.scenes is not None else code
            return [*effect_bodies.layered_effect(layers, geometry), standard_commands.scene_selector(selector)]
    raise ValueError(f"unknown intent {intent!r}")


def _build_early(m: Model, intent: Intent) -> list[bytes] | None:
    """Frames the early language writes its own way; None where it shares the standard frames."""
    cmd = m.commands
    every = tuple(range(1, cmd.segments + 1))
    match intent:
        case Brightness(percent):
            return [early_commands.brightness(cmd.brightness(percent))]
        case Colour(rgb):
            return [early_commands.static_colour(rgb, 0, cmd.mask(every, cmd.segments))]
        case ColourTemp(kelvin):
            value, preview = cmd.kelvin(kelvin)
            return [early_commands.static_colour(preview, value, cmd.mask(every, cmd.segments))]
        case SegmentColour(groups):
            return [early_commands.static_colour(rgb, 0, cmd.mask(segments, cmd.segments)) for segments, rgb in groups]
        case MusicIntent(mode, sensitivity):
            mode_code, value, _body = _music(m, mode, sensitivity)
            return [standard_commands.power(True), early_commands.music_selector(mode_code, value)]
        case PaletteDiy(pairs, speed, palette, combined, code) if not combined:
            return [*effect_bodies.palette_diy_a1(pairs, speed, palette), standard_commands.diy_selector(code)]
        case PaletteDiy():
            raise ValueError(f"{m.sku} takes one palette DIY effect at a time")
    return None


def _kelvin(m: Model, segments: tuple[int, ...], kelvin: int) -> bytes:
    value, preview = m.commands.kelvin(kelvin)
    mask = m.commands.mask(segments, m.commands.segments)
    return standard_commands.static_colour(KELVIN_DIRECT_RGB, value, preview, mask)


def _scene(m: Model, key: str) -> list[bytes]:
    assert m.scenes is not None
    scene = scenes(m.scenes.catalogue).get(key)
    if scene is None:
        raise ValueError(f"{m.sku} has no scene {key!r}")
    if not m.scenes.accepts(scene):
        raise ValueError(f"{m.sku} scene {key!r} needs a scene format this lamp lacks")
    upload: list[bytes] = []
    param = scene.param if m.scenes.selector_codes is None else b""  # selector-only scenes upload nothing
    if param and scene.scene_type is SceneType.LAYERED:
        speed = scene.speed_default
        upload = effect_bodies.layered_scene(param, scene.speed_pages, speed, m.scenes.geometry)
    elif param and scene.scene_type is SceneType.PALETTE:
        upload = effect_bodies.palette_scene(param)
    elif param:
        raise ValueError(f"scene type {scene.scene_type} has no writer")
    return [*upload, standard_commands.scene_selector(m.scenes.selector(scene))]


def video_source(m: Model, slug: str) -> int:
    mode = next((mode for mode in m.video.modes if mode.slug == slug), None) if m.video is not None else None
    if mode is None:
        raise ValueError(f"{m.sku} has no video mode {slug}")
    return mode.source


def _video(m: Model, intent: VideoIntent) -> list[bytes]:
    assert m.video is not None
    video, supported = m.video, m.video_settings
    settings = intent.settings or video.defaults
    asked = {
        VideoSetting.SOUND_EFFECTS: settings.sound_effects,  # off is what a lamp without them does
        VideoSetting.WHITE_BALANCE: intent.white_balance is not None,
        VideoSetting.RELATIVE_BRIGHTNESS: intent.edges is not None,
        VideoSetting.BLANK_SCREEN: intent.blank_screen is not None,
    }
    if refused := sorted(setting for setting, wanted in asked.items() if wanted and setting not in supported):
        raise ValueError(f"{m.sku} with this firmware does not support video {', '.join(refused)}")
    out = [
        standard_commands.video_selector(
            video_source(m, intent.mode),
            whole_screen=settings.whole_screen,
            saturation=settings.saturation,
            sound_effects=settings.sound_effects,
            softness=settings.softness,
            relative_brightness=settings.relative_brightness,
        )
    ]
    if intent.white_balance is not None:
        if not 1 <= intent.white_balance <= len(video.white_balance):
            raise ValueError(f"white balance must be a position from 1 to {len(video.white_balance)}")
        out.append(video_settings.white_balance(*video.white_balance[intent.white_balance - 1]))
    if intent.edges is not None:
        if len(intent.edges) != len(video.edges):
            raise ValueError(f"relative brightness needs a level for each of {', '.join(video.edges)}")
        out.append(video_settings.relative_brightness(intent.edges))
    if intent.blank_screen is not None:
        policy = intent.blank_policy or video.blank_screen
        assert policy is not None  # check.py: a model with blank screen support names its default policy
        out.append(
            video_settings.blank_screen(
                intent.blank_screen, policy.detection, policy.low_brightness_seconds, policy.same_tone_seconds
            )
        )
    return out


def _music(m: Model, slug: str, sensitivity: int | None) -> tuple[int, int, bytes | None]:
    """The mode's code, the sensitivity to send and its companion body."""
    assert m.music is not None
    mode = next((mode for mode in m.music.modes if mode.slug == slug), None)
    if mode is None:
        raise ValueError(f"{m.sku} does not support music mode {slug}")
    if sensitivity is None:
        sensitivity = m.music.sensitivity
    if sensitivity < 0:
        raise ValueError("music sensitivity is outside model limits")
    # A lamp whose scale stops short of 100 runs a higher request at its top, as the previous release did.
    return mode.code, min(sensitivity, m.music.sensitivity_max), mode.body
