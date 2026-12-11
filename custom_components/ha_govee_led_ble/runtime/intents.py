"""Intents and their translation into guarded frames through a model's mappings."""

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, fields, replace
from typing import Any

from ..models.authoring import check_music_parameters
from ..models.catalogue import SceneType
from ..models.vocab import (
    ACK,
    DISPLAY_SETTING_READS,
    NO_COLOUR,
    REGISTER_VALUES,
    BlankScreenPolicy,
    Capability,
    Control,
    EffectKind,
    EffectRoute,
    Evidence,
    Model,
    MusicPreset,
    NativeFamily,
    Part,
    Read,
    Register,
    Start,
    VideoSetting,
    VideoSettings,
)
from ..protocol.converters import KELVIN_DIRECT_RGB, PERCENT_MAX, Rgb
from ..protocol.frame import guard
from ..protocol.transport import Transfer, fragment_a3, fragment_a4
from ..protocol.writers import (
    bulk_status,
    camera_controls,
    dreamview,
    effect_bodies,
    native_bodies,
    standard_commands,
    standard_queries,
    video_settings,
)
from ..protocol.writers import (
    power_on as power_setting,
)
from .status import FieldKey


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
class PartPower:
    """Switch one part of the lamp on or off; the lamp's own power is separate."""

    key: str
    on: bool


@dataclass(frozen=True)
class Query:
    read: Read
    group: int = 0  # segment page, 1-based


@dataclass(frozen=True)
class Scene:
    key: str  # catalogue selector name
    speed: int | None = None  # a speed option the scene offers; None: its default
    body: bytes | None = None  # the user's own version of the scene; None: the catalogue's


@dataclass(frozen=True)
class MusicIntent:
    mode: str
    sensitivity: int | None = None  # None: the model's default
    calm: bool | None = None
    colour: Rgb | None = None
    palette: tuple[Rgb, ...] | None = None
    parameters: tuple[tuple[str, Any], ...] = ()
    auto_colour: bool = False
    power_on: bool = True


@dataclass(frozen=True)
class VideoIntent:
    """A setting left None keeps what the lamp last reported, or the model's default."""

    mode: str
    whole_screen: bool | None = None
    saturation: int | None = None
    sound_effects: bool | None = None
    softness: int | None = None
    brightness: int | None = None
    settings: tuple[VideoSettingIntent, ...] = ()


VIDEO_MODE_FIELDS = tuple(f.name for f in fields(VideoSettings))


@dataclass(frozen=True)
class WhiteBalance:
    position: int  # from 1


@dataclass(frozen=True)
class EdgeBrightness:
    levels: tuple[int, ...]  # in the model's edge order


@dataclass(frozen=True)
class BlankScreen:
    enabled: bool
    policy: BlankScreenPolicy | None = None


type VideoSettingIntent = WhiteBalance | EdgeBrightness | BlankScreen
DISPLAY_SETTING = "display_setting"
DREAMVIEW_MODULE, DREAMVIEW_SAME_BRIGHTNESS = "dreamview_module", "same_brightness"  # the query and its setting


@dataclass(frozen=True)
class DreamviewSwitch:
    enabled: bool


@dataclass(frozen=True)
class DreamviewSaturation:
    percent: int


@dataclass(frozen=True)
class DreamviewSample:
    area: str  # all, part
    content: str  # game, movie


@dataclass(frozen=True)
class DreamviewSound:
    enabled: bool
    softness: int


@dataclass(frozen=True)
class DreamviewSameBrightness:
    enabled: bool


@dataclass(frozen=True)
class DreamviewMemberBrightness:
    position: int  # 0 is the lamp itself, or the whole group with one brightness; members from 1
    level: int


@dataclass(frozen=True)
class DreamviewMemberConnection:
    member: int  # from 0, in group order
    connected: bool


type DreamviewIntent = (
    DreamviewSwitch
    | DreamviewSaturation
    | DreamviewSample
    | DreamviewSound
    | DreamviewSameBrightness
    | DreamviewMemberBrightness
    | DreamviewMemberConnection
)
DREAMVIEW_INTENTS = (
    DreamviewSwitch,
    DreamviewSaturation,
    DreamviewSample,
    DreamviewSound,
    DreamviewSameBrightness,
    DreamviewMemberBrightness,
    DreamviewMemberConnection,
)


@dataclass(frozen=True)
class SetRegister:
    register: Register
    value: int  # 0 or 1


@dataclass(frozen=True)
class SetLightCount:
    count: int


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


@dataclass(frozen=True)
class NativeEffect:
    body: native_bodies.Body
    code: int
    family: int
    scene: bool = False  # the lamp's own scene, started as a scene; else authored content, started as its route says
    speeds: tuple[int, ...] = ()


@dataclass(frozen=True)
class Snapshot:
    """What putting the lamp back writes: the effect it ran, where one request starts it again exactly, else its static
    appearance (a baseline); and the settings it reported, each written back where it has changed since."""

    appearance: Mapping[FieldKey, object] | None
    effect: Scene | MusicIntent | VideoIntent | None = None
    settings: Mapping[FieldKey, object] = field(default_factory=dict)
    exact: bool = True  # False: it ran an effect no request starts again, so its static appearance goes back instead


@dataclass(frozen=True)
class PutBack:
    """Leave whatever runs and put a snapshot back, as one request. Power is never touched."""

    snapshot: Snapshot


type Intent = (
    Power
    | Brightness
    | Colour
    | ColourTemp
    | SegmentColour
    | SegmentBrightness
    | SegmentColourTemp
    | PartPower
    | Query
    | Scene
    | MusicIntent
    | VideoIntent
    | WhiteBalance
    | EdgeBrightness
    | BlankScreen
    | SetRegister
    | SetLightCount
    | DreamviewIntent
    | PaintDiy
    | PaletteDiy
    | LayeredEffect
    | NativeEffect
    | PutBack
)
_SETTING_READS = {
    WhiteBalance: Read.WHITE_BALANCE,
    EdgeBrightness: Read.RELATIVE_BRIGHTNESS,
    BlankScreen: Read.BLANK_SCREEN,
}

# The lamp's saved default for the named effect a request runs: the user's own version of it, or None.
type Saved = Callable[[Intent], Intent | None]

CAPABILITIES = {
    Power: Capability.POWER,
    Brightness: Capability.BRIGHTNESS,
    Colour: Capability.RGB,
    ColourTemp: Capability.COLOUR_TEMP,
    SegmentColour: Capability.SEGMENT_RGB,
    SegmentBrightness: Capability.SEGMENT_BRIGHTNESS,
    SegmentColourTemp: Capability.SEGMENT_COLOUR_TEMP,
    Scene: Capability.SCENE,
    MusicIntent: Capability.MUSIC,
    VideoIntent: Capability.VIDEO,
    WhiteBalance: Capability.VIDEO,
    EdgeBrightness: Capability.VIDEO,
    BlankScreen: Capability.VIDEO,
}


def capability(intent: Intent) -> Capability | None:
    """The model capability this intent runs through."""
    return Capability.SCENE if isinstance(intent, NativeEffect) and intent.scene else CAPABILITIES.get(type(intent))


def effect_kind(intent: Intent) -> EffectKind | None:
    """The kind of uploaded effect an intent is, if it is one."""
    match intent:
        case NativeEffect(scene=True):
            return None
        case NativeEffect(body):
            return EffectKind.NATIVE_PAINT if isinstance(body, native_bodies.PaintBody) else EffectKind.NATIVE_DIY
        case PaintDiy():
            return EffectKind.PAINTED
        case PaletteDiy(combined=combined):
            return EffectKind.PALETTE_COMBINED if combined else EffectKind.PALETTE
        case LayeredEffect():
            return EffectKind.LAYERED
    return None


def leaves(m: Model, intent: Intent) -> tuple[str, int | None] | None:
    """The colour mode and code a request leaves the lamp reporting, where it starts an effect."""
    match intent:
        case SegmentColour():
            return "static", None
        case Scene(key) if m.scenes is not None and (scene := m.scenes.by_name.get(key)) is not None:
            return "scene", m.scenes.selector(scene)
        case MusicIntent(slug) if m.music is not None:
            code = next((mode.code for mode in m.music.modes if mode.slug == slug), None)
            return None if code is None else ("music", code)
        case VideoIntent(slug) if m.video is not None:
            return "video", video_source(m, slug)
        case NativeEffect(scene=True, code=code):
            return "scene", code
    kind = effect_kind(intent)
    route = m.effects.get(kind) if kind is not None else None
    if route is None or not isinstance(intent, PaintDiy | PaletteDiy | LayeredEffect | NativeEffect):
        return None
    return route.start.value, _start_code(m, route, intent)


def resumed(
    m: Model, mode: object, scene: str | None, reported: Callable[[FieldKey], object]
) -> Scene | MusicIntent | VideoIntent | None:
    """The request that starts what the lamp reports running again, where one names it exactly: a scene sharing its
    selector with others is the one last asked for."""
    match mode:
        case ("scene", int(code)) if m.scenes is not None and Capability.SCENE in m.capabilities:
            axis = m.scenes
            found = axis.by_name.items()
            keys = [key for key, each in found if axis.accepts(each) and axis.selector(each) == code]
            key = scene if scene in keys else keys[0] if len(keys) == 1 else None
            return None if key is None else Scene(key)
        case ("music", int(code)) if m.music is not None and Capability.MUSIC in m.capabilities:
            slug = next((each.slug for each in m.music.modes if each.code == code), None)
            return None if slug is None else MusicIntent(slug)
        case ("video", int(source)) if m.video is not None and Capability.VIDEO in m.capabilities:
            slug = next((each.slug for each in m.video.modes if each.source == source), None)
            return None if slug is None else complete(VideoIntent(slug), reported)
    return None


def settings(m: Model, reported: Callable[[FieldKey], object]) -> dict[FieldKey, object]:
    """What the lamp reports that putting it back writes again where it changed: its brightness, its registers and
    display settings, and the video mode's own settings."""
    keys = ["brightness", *(read.value for read in m.setting_reads)]
    found: dict[FieldKey, object] = {
        key: value for key in keys if (value := reported(key)) is not None and _written(key, value) is not None
    }
    video = (f"video_{name}" for name in VIDEO_MODE_FIELDS) if m.video is not None else ()
    return found | {key: value for key in video if (value := reported(key)) is not None}


def _written(key: FieldKey, value: Any) -> Intent | None:
    match key:
        case "brightness":
            return Brightness(value)
        case Read.WHITE_BALANCE.value:
            return WhiteBalance(value)
        case Read.RELATIVE_BRIGHTNESS.value:
            return EdgeBrightness(value)
        case Read.BLANK_SCREEN.value:
            return BlankScreen(*value)
        case str() if key in Register:
            register = Register(key)
            if isinstance(value, int) and not isinstance(value, bool) and value in REGISTER_VALUES[register]:
                return SetRegister(register, value)
    return None


def put_back(m: Model, snapshot: Snapshot, reported: Callable[[FieldKey], object]) -> list[Intent]:
    """The writes that put a snapshot back: the settings changed since, then the effect it ran or its static
    appearance. A video mode keeps its own settings, so where a preview changed them they are written back too."""
    writes = [
        write
        for key, value in snapshot.settings.items()
        if reported(key) != value and (write := _written(key, value)) is not None
    ]
    video: dict[str, Any] = {
        name: snapshot.settings[f"video_{name}"] for name in VIDEO_MODE_FIELDS if f"video_{name}" in snapshot.settings
    }
    running = resumed(m, reported("mode"), None, reported)
    changed = any(reported(f"video_{name}") != value for name, value in video.items())
    if changed and not isinstance(snapshot.effect, VideoIntent) and m.video is not None and m.video.modes:
        previous = (
            replace(running, **video)
            if isinstance(running, VideoIntent)
            else VideoIntent(m.video.modes[0].slug, **video)
        )
        writes.append(previous)
    if snapshot.effect is not None:
        effect = (
            replace(snapshot.effect, power_on=False) if isinstance(snapshot.effect, MusicIntent) else snapshot.effect
        )
        return [*writes, effect]
    if snapshot.appearance is None:
        raise ValueError(f"{m.sku} has nothing to put back")
    return [*writes, *restore(m, snapshot.appearance)]


def restore(m: Model, baseline: Mapping[Any, object]) -> list[Intent]:
    """Intents that write a complete static appearance back, keeping Kelvin intent as Kelvin."""
    if not m.capabilities & {Capability.RGB, Capability.SEGMENT_RGB, Capability.COLOUR_TEMP}:
        raise ValueError(f"{m.sku} with this identity has no static colour to leave an effect with")
    if Capability.SEGMENT_RGB not in m.capabilities and (whole := baseline.get(("colour", 1))) is not None:
        return [ColourTemp(whole) if isinstance(whole, int) else Colour(whole), *_parts(m, baseline)]  # type: ignore[arg-type]
    colours: dict[object, list[int]] = defaultdict(list)
    levels: dict[object, list[int]] = defaultdict(list)
    for key, value in baseline.items():
        if isinstance(key, tuple) and key[0] in ("colour", "level"):
            (colours if key[0] == "colour" else levels)[value].append(key[1])
    out: list[Intent] = []
    if Capability.SEGMENT_COLOUR_TEMP not in m.capabilities and any(isinstance(value, int) for value in colours):
        if len(colours) == 1:  # one Kelvin across the lamp goes back as whole-lamp Kelvin
            out.append(ColourTemp(next(iter(colours))))  # type: ignore[arg-type]
            colours = {}
        else:  # mixed: sections without their own Kelvin take its colour
            mixed: dict[object, list[int]] = defaultdict(list)
            for value, segments in colours.items():
                mixed[m.commands.kelvin(value)[1] if isinstance(value, int) else value] += segments
            colours = mixed
    out += [
        SegmentColourTemp(tuple(segments), value)
        if isinstance(value, int)
        else SegmentColour(((tuple(segments), value),))  # type: ignore[arg-type]
        for value, segments in colours.items()
    ]
    out += [SegmentBrightness(tuple(segments), value) for value, segments in levels.items()]  # type: ignore[arg-type]
    return out + _parts(m, baseline)


def _parts(m: Model, baseline: Mapping[Any, object]) -> list[Intent]:
    """The panel/ring-style part flags the baseline knows, put back as they were."""
    return [
        PartPower(part.key, bool(baseline["part", part.enable]))
        for part in m.parts
        if ("part", part.enable) in baseline
    ]


def also_changed(m: Model, intent: Intent, mode: object) -> list[Read]:
    """What a write may change besides what it names, read back after it: a static write leaves a running effect, a
    lit section may switch the lamp on, and a DreamView member write moves what the members report."""
    found = []
    static = Colour | ColourTemp | SegmentColour | SegmentColourTemp | SegmentBrightness
    if isinstance(intent, static) and isinstance(mode, tuple) and mode[0] != "static":
        found.append(Read.COLOUR_MODE)
    dark = isinstance(intent, SegmentColour) and all(rgb == (0, 0, 0) for _segments, rgb in intent.groups)
    if isinstance(intent, SegmentColour | SegmentColourTemp | SegmentBrightness) and not dark:
        found.append(Read.POWER)
    if isinstance(intent, DreamviewMemberBrightness):
        found.append(Read.DREAMVIEW_BRIGHTNESS)  # the positions are read back, not guessed
    if isinstance(intent, DreamviewMemberConnection):
        found.append(Read.DREAMVIEW_MEMBERS)
    if isinstance(intent, SetLightCount):
        found.extend((Read.POWER, Read.COLOUR_MODE))
        if Read.SEGMENTS not in m.status.bulk or Read.COLOUR_MODE not in m.reads:
            found.append(Read.SEGMENTS)
    return [read for read in found if read in m.reads]


def evidence(m: Model, intent: Intent) -> Evidence | None:
    """What confirms an intent. A video setting is confirmed by the lamp accepting it, as the reference does."""
    if isinstance(intent, SetRegister):
        return intent.register.read
    if isinstance(intent, SetLightCount):
        return Read.PHYSICAL_IC_COUNT
    if isinstance(intent, PartPower) and Read.PARTS in m.reads:
        return Read.PARTS  # the lamp's fresh part flags, not a bare acknowledgement
    if isinstance(intent, (PartPower, WhiteBalance, EdgeBrightness, BlankScreen, *DREAMVIEW_INTENTS)):
        return ACK
    if isinstance(intent, PutBack):  # the mode reply shows the effect left
        return Read.COLOUR_MODE if Read.COLOUR_MODE in m.reads else None
    cap = capability(intent) or effect_kind(intent)
    return m.evidence(cap) if cap is not None else None


def unsaved(_intent: Intent) -> Intent | None:
    return None


def complete[I: Intent](intent: I, reported: Callable[[FieldKey], object], saved: Saved = unsaved) -> I:
    """What a named effect means on this lamp (architecture §4): each setting the request leaves open comes from what
    the lamp last reported, then from the lamp's saved default, else stays open for the catalogue's."""
    match intent:
        case VideoIntent():
            default = saved(intent)
            kept = {}
            for name in VIDEO_MODE_FIELDS:
                if getattr(intent, name) is None:
                    value = reported(f"video_{name}")
                    kept[name] = getattr(default, name, None) if value is None else value
            given = intent.settings
            if not given and isinstance(default, VideoIntent):  # a setting the lamp reports keeps its value
                given = tuple(each for each in default.settings if reported(_SETTING_READS[type(each)].value) is None)
            settings = tuple(complete(setting, reported) for setting in given)
            return replace(intent, **kept, settings=settings)  # type: ignore[arg-type]
        case Scene(_key, speed, None) if isinstance(default := saved(intent), Scene):
            return replace(intent, speed=default.speed if speed is None else speed, body=default.body)
        case MusicIntent() if isinstance(default := saved(intent), MusicIntent):
            return replace(
                intent,
                sensitivity=intent.sensitivity if intent.sensitivity is not None else default.sensitivity,
                calm=intent.calm if intent.calm is not None else default.calm,
                colour=None if intent.auto_colour else intent.colour if intent.colour is not None else default.colour,
                palette=intent.palette if intent.palette is not None else default.palette,
                parameters=tuple({**dict(default.parameters), **dict(intent.parameters)}.items()),
            )
        case BlankScreen(_enabled, None) if isinstance(state := reported(Read.BLANK_SCREEN.value), tuple):
            return replace(intent, policy=state[1])
    return intent


def steps(
    m: Model, intent: Intent, reported: Callable[[FieldKey], object], saved: Saved = unsaved
) -> tuple[Intent, ...]:
    """The intents run in turn, each with its own evidence."""
    if isinstance(intent, PutBack):
        writes = put_back(m, intent.snapshot, reported)
        return tuple(step for write in writes for step in steps(m, complete(write, reported, saved), reported, saved))
    if isinstance(intent, VideoIntent) and intent.settings:
        return (replace(intent, settings=()), *intent.settings)
    return (intent,)


def setting_fields(m: Model, intent: Intent) -> dict[FieldKey, object]:
    match intent:
        case VideoIntent():
            return {key: value for setting in intent.settings for key, value in setting_fields(m, setting).items()}
        case WhiteBalance(position):
            return {Read.WHITE_BALANCE.value: position}
        case EdgeBrightness(levels):
            return {Read.RELATIVE_BRIGHTNESS.value: levels}
        case BlankScreen(enabled, policy):
            return {Read.BLANK_SCREEN.value: (enabled, policy or _blank_policy(m))}
        case DreamviewSwitch(enabled):
            return {Read.DREAMVIEW.value: enabled}
        case DreamviewSaturation(percent):
            return {Read.DREAMVIEW_SATURATION.value: percent}
        case DreamviewSample(area, content):
            return {Read.DREAMVIEW_SAMPLE.value: (area, content)}
        case DreamviewSound(enabled, softness):
            return {Read.DREAMVIEW_SOUND.value: (enabled, softness)}
        case DreamviewSameBrightness(enabled):
            return {Read.DREAMVIEW_SAME_BRIGHTNESS.value: enabled}
    return {}


def cancel_light_count(m: Model) -> bytes:
    """Build the guarded cancel frame that exits cuttable-strip calibration mode."""
    return guard(m.schema, [m.commands.writers.light_count_cancel()], m.transfers)[0]


def frames(m: Model, intent: Intent) -> list[bytes]:
    """Build an intent's frames for a model with its rules applied, refusing anything its schema rejects."""
    cap = capability(intent)
    if cap is not None and cap not in m.capabilities:
        raise ValueError(f"{m.sku} does not support {cap}")
    kind = effect_kind(intent)
    if kind is not None and kind not in m.effects:
        raise ValueError(f"{m.sku} with this identity takes no {kind.replace('_', ' ')} effects")
    return guard(m.schema, _build(m, intent), m.transfers)


def _build(m: Model, intent: Intent) -> list[bytes]:
    cmd = m.commands
    every = tuple(range(1, cmd.segments + 1))
    write = cmd.writers
    match intent:
        case Power(on):
            return [standard_commands.power(on)]
        case Brightness(percent):
            return [write.brightness(cmd.brightness(percent))]
        case Colour(rgb):
            return [write.static_colour(rgb, 0, (0, 0, 0), cmd.mask(every, cmd.segments))]
        case ColourTemp(kelvin):
            return [_kelvin(m, every, kelvin)]
        case SegmentColour(groups):
            return [
                write.static_colour(rgb, 0, (0, 0, 0), cmd.mask(segments, cmd.segments)) for segments, rgb in groups
            ]
        case SegmentBrightness(segments, percent):
            return [write.static_brightness(cmd.brightness(percent), cmd.mask(segments, cmd.segments))]
        case SegmentColourTemp(segments, kelvin):
            return [_kelvin(m, segments, kelvin)]
        case PartPower(key, on):
            return [write.part_enable(lamp_part(m, key).enable, on)]
        case Query(read, group):
            return [_query(m, read, group)]
        case Scene(key, speed, body):
            return _scene(m, key, speed, body)
        case MusicIntent(mode, sensitivity, calm, colour, palette, parameters, _auto_colour, turn_on):
            mode_code, value, preset, selector_calm, selector_colour = _music(
                m, mode, sensitivity, calm, colour, palette, dict(parameters)
            )
            upload = effect_bodies.music_body(mode_code, preset.palette, preset.settings) if preset else []
            return [
                *([standard_commands.power(True)] if turn_on else []),
                *upload,
                write.music_selector(mode_code, value, calm=selector_calm, colour=selector_colour),
            ]
        case VideoIntent():
            return [_video(m, intent)]
        case WhiteBalance(position):
            assert m.video is not None
            _require(m, VideoSetting.WHITE_BALANCE)
            if not 1 <= position <= len(m.video.white_balance):
                raise ValueError(f"white balance must be a position from 1 to {len(m.video.white_balance)}")
            return [video_settings.white_balance(*m.video.white_balance[position - 1])]
        case EdgeBrightness(levels):
            assert m.video is not None
            _require(m, VideoSetting.RELATIVE_BRIGHTNESS)
            if len(levels) != len(m.video.brightness_zones):
                raise ValueError(f"relative brightness needs a level for each of {', '.join(m.video.brightness_zones)}")
            return [video_settings.relative_brightness(levels)]
        case BlankScreen(enabled, policy):
            _require(m, VideoSetting.BLANK_SCREEN)
            policy = policy or _blank_policy(m)
            return [
                video_settings.blank_screen(
                    enabled, policy.detection, policy.low_brightness_seconds, policy.same_tone_seconds
                )
            ]
        case SetRegister(register, value):
            if register not in m.registers:
                raise ValueError(f"{m.sku} with this identity has no {register.replace('_', ' ')} setting")
            if isinstance(value, bool) or value not in REGISTER_VALUES[register]:
                raise ValueError(f"{register} does not accept {value}")
            if register is Register.GRADUAL:
                return [write.gradual(value)]
            return [_REGISTER_WRITERS[register](value)]
        case SetLightCount(count):
            if Control.LIGHT_COUNT not in m.controls:
                raise ValueError(f"{m.sku} with this identity has no light count setting")
            capacity = m.light_capacity
            if isinstance(count, bool) or capacity is None or not 1 <= count <= capacity:
                raise ValueError(f"light count must be between 1 and {capacity}")
            return write.light_count(count)
        case _ if isinstance(intent, DREAMVIEW_INTENTS):
            return [_dreamview(m, intent)]
        case NativeEffect():
            return _native(m, intent)
        case PaintDiy() | PaletteDiy() | LayeredEffect():
            return _uploaded(m, intent)
    raise ValueError(f"unknown intent {intent!r}")


def _uploaded(m: Model, intent: PaintDiy | PaletteDiy | LayeredEffect) -> list[bytes]:
    """An uploaded effect through the lamp's route for its kind: its body, then what starts it."""
    match intent:
        case PaintDiy(effect, speed, level, background, groups):
            route = _transferred(m, EffectKind.PAINTED, Transfer.A3)
            return [*effect_bodies.paint_diy(effect, speed, level, background, groups), _start(m, route, intent)]
        case PaletteDiy(pairs, speed, palette, combined):
            route = m.effects[EffectKind.PALETTE_COMBINED if combined else EffectKind.PALETTE]
            body = _PALETTE_UPLOADS[route.transfer](pairs, speed, palette, combined=combined)
            return [*body, _start(m, route, intent)]
    route = _transferred(m, EffectKind.LAYERED, Transfer.A3)
    geometry = m.scenes.geometry if m.scenes is not None else None
    return [*effect_bodies.layered_effect(intent.layers, geometry), _start(m, route, intent)]


def _query(m: Model, read: Read, group: int) -> bytes:
    if read not in m.reads:
        raise ValueError(f"{m.sku} cannot read {read}")
    if m.status.bulk and read in {Read.COLOUR_MODE, Read.BULK_STATUS}:
        return bulk_status.query(r.value for r in m.bulk_domains)
    if read in m.status.bulk:
        return bulk_status.query((read.value,))
    queries = m.status.queries
    if read is Read.COLOUR_MODE:
        return queries.colour_mode()
    if read is Read.SEGMENTS:
        return queries.segments(group)
    if read is Read.GRADUAL:
        return queries.gradual()
    if read is Read.POWER_ON_BEHAVIOUR:
        return queries.power_on_behaviour()
    if read in DISPLAY_SETTING_READS:
        return standard_queries.query(DISPLAY_SETTING, setting=read.value)
    if read is Read.DREAMVIEW_SAME_BRIGHTNESS:
        return standard_queries.query(DREAMVIEW_MODULE, setting=DREAMVIEW_SAME_BRIGHTNESS)
    return standard_queries.query(read.value, group)


_REGISTER_WRITERS: Mapping[Register, Callable[[int], bytes]] = {
    Register.POWER_ON_BEHAVIOUR: power_setting.setting,
    Register.STRIP_DIRECTION: lambda value: camera_controls.control(Register.STRIP_DIRECTION.value, value),
    Register.CAMERA_POSITION: lambda value: camera_controls.control(Register.CAMERA_POSITION.value, value),
}

_PALETTE_UPLOADS = {Transfer.A3: effect_bodies.palette_diy, Transfer.A1: effect_bodies.palette_diy_a1}


def _transferred(m: Model, kind: EffectKind, transfer: Transfer) -> EffectRoute:
    """The lamp's route for a kind whose only writer uses this transfer."""
    route = m.effects[kind]
    if route.transfer is not transfer:
        raise ValueError(f"{kind.replace('_', ' ')} effects have no {route.transfer} writer")
    return route


def _start(m: Model, route: EffectRoute, intent: PaintDiy | PaletteDiy | LayeredEffect | NativeEffect) -> bytes:
    code = _start_code(m, route, intent)
    return standard_commands.diy_selector(code) if route.start is Start.DIY else standard_commands.scene_selector(code)


def _start_code(m: Model, route: EffectRoute, intent: PaintDiy | PaletteDiy | LayeredEffect | NativeEffect) -> int:
    """The route's fixed code, else the one selector a lamp runs every uploaded layered scene through, else its own."""
    if route.fixed_code is not None:
        return route.fixed_code
    selectors = m.scenes.type_selectors if m.scenes is not None and isinstance(intent, LayeredEffect) else {}
    return selectors.get(SceneType.LAYERED, intent.code)


def lamp_part(m: Model, key: str) -> Part:
    found = next((part for part in m.parts if part.key == key), None)
    if found is None:
        raise ValueError(f"{m.sku} with this identity has no part {key}")
    return found


def _kelvin(m: Model, segments: tuple[int, ...], kelvin: int) -> bytes:
    value, preview = m.commands.kelvin(kelvin)
    mask = m.commands.mask(segments, m.commands.segments)
    return m.commands.writers.static_colour(KELVIN_DIRECT_RGB, value, preview, mask)


def _scene(m: Model, key: str, speed_option: int | None = None, body: bytes | None = None) -> list[bytes]:
    assert m.scenes is not None
    scene = m.scenes.by_name.get(key)
    if scene is None:
        raise ValueError(f"{m.sku} has no scene {key!r}")
    if not m.scenes.accepts(scene):
        raise ValueError(f"{m.sku} scene {key!r} needs a scene format this lamp lacks")
    upload: list[bytes] = []
    param = b"" if m.scenes.by_selector(scene) else (body or scene.param)
    if speed_option is not None and not 0 <= speed_option < scene.speed_options:
        raise ValueError(f"{m.sku} scene {key!r} has no speed option {speed_option}")
    speed = scene.speed_default if speed_option is None else speed_option
    if param and scene.scene_type is SceneType.LAYERED:
        layer_speed = None if body is not None and speed_option is None else speed
        upload = effect_bodies.layered_scene(param, scene.speed_pages, layer_speed)
    elif param and scene.scene_type is SceneType.NATIVE:
        family = m.native_families.get(scene.native_family) if scene.native_family is not None else None
        if family is None:
            raise ValueError("native scene has no family route on this identity")
        if scene.native_speeds and speed is not None:
            param = native_bodies.layer_speeds(param, scene.native_speeds[speed])
        upload = _native_upload(family, param)
    elif param and scene.scene_type is SceneType.PALETTE:
        upload = effect_bodies.palette_scene(param)
    elif param:
        raise ValueError(f"scene type {scene.scene_type} has no writer")
    return [*upload, standard_commands.scene_selector(m.scenes.selector(scene))]


def _dreamview(m: Model, intent: Intent) -> bytes:
    if m.dreamview is None or not m.dreamview.enabled:
        raise ValueError(f"{m.sku} with this identity has no DreamView")
    match intent:
        case DreamviewSwitch(enabled):
            return dreamview.switch(enabled)
        case DreamviewSaturation(percent):
            _percent(percent, "saturation")
            return dreamview.saturation(percent)
        case DreamviewSample(area, content):
            return dreamview.sample(area, content)
        case DreamviewSound(enabled, softness):
            _percent(softness, "softness")
            return dreamview.sound(enabled, softness)
        case DreamviewSameBrightness(enabled):
            if not m.dreamview.same_brightness:
                raise ValueError(f"{m.sku} with this identity has no single DreamView brightness")
            return dreamview.same_brightness(enabled)
        case DreamviewMemberBrightness(position, level):
            _percent(level, "brightness")
            if not 0 <= position <= m.dreamview.max_members:
                raise ValueError(f"position must be 0 for the lamp or 1 to {m.dreamview.max_members} for a member")
            return dreamview.member_brightness(position, level)
        case DreamviewMemberConnection(member, connected):
            if not 0 <= member < m.dreamview.max_members:
                raise ValueError(f"member must be from 0 to {m.dreamview.max_members - 1}")
            return dreamview.member_connection(member, connected)
    raise ValueError(f"not a DreamView intent: {intent}")


def _percent(value: int, name: str) -> None:
    if not 0 <= value <= PERCENT_MAX:
        raise ValueError(f"{name} must be from 0 to {PERCENT_MAX}")


def video_source(m: Model, slug: str) -> int:
    mode = next((mode for mode in m.video.modes if mode.slug == slug), None) if m.video is not None else None
    if mode is None:
        raise ValueError(f"{m.sku} has no video mode {slug}")
    return mode.source


def _require(m: Model, setting: VideoSetting) -> None:
    if setting not in m.video_settings:
        raise ValueError(f"{m.sku} with this firmware does not support video {setting}")


def _blank_policy(m: Model) -> BlankScreenPolicy:
    assert m.video is not None and m.video.blank_screen is not None
    return m.video.blank_screen


def _video(m: Model, intent: VideoIntent) -> bytes:
    assert m.video is not None
    defaults = m.video.defaults
    settings = replace(
        defaults, **{name: value for name in VIDEO_MODE_FIELDS if (value := getattr(intent, name)) is not None}
    )
    if settings.sound_effects:  # off is what a lamp without them does
        _require(m, VideoSetting.SOUND_EFFECTS)
    return standard_commands.video_selector(
        video_source(m, intent.mode),
        whole_screen=settings.whole_screen,
        saturation=settings.saturation,
        sound_effects=settings.sound_effects,
        softness=settings.softness,
        brightness=settings.brightness,
    )


def _music(
    m: Model,
    slug: str,
    sensitivity: int | None,
    calm: bool | None,
    colour: Rgb | None,
    palette: tuple[Rgb, ...] | None,
    parameters: Mapping[str, Any],
) -> tuple[int, int, MusicPreset | None, bool, Rgb | None]:
    """The mode's code, the sensitivity to send and its preset."""
    assert m.music is not None
    mode = next((mode for mode in m.music.modes if mode.slug == slug), None)
    if mode is None:
        raise ValueError(f"{m.sku} does not support music mode {slug}")
    if sensitivity is None:
        sensitivity = m.music.sensitivity
    if sensitivity < 0:
        raise ValueError("music sensitivity is outside model limits")
    if calm is not None and not mode.supports_calm:
        raise ValueError(f"music mode {slug} has no calm style")
    if colour is not None and "specified" not in mode.colour_modes:
        raise ValueError(f"music mode {slug} has no fixed colour")
    if palette is not None and mode.preset is None:
        raise ValueError(f"music mode {slug} has no editable palette")
    checked = check_music_parameters(slug, mode.parameters, parameters)
    preset = mode.preset
    changed_parameters = {
        name: value
        for name, value in checked.items()
        if preset is None or value != _preset_parameter(name, preset.settings, mode.parameters[name].default)
    }
    changed_palette = palette if palette != (preset.palette if preset is not None else None) else None
    if preset is not None and (calm is not None or changed_palette is not None or changed_parameters):
        preset = _edited_music_preset(mode.slug, preset, calm, changed_palette, changed_parameters, m.lights)
    # A lamp whose scale stops short of 100 runs a higher request at its top.
    return mode.code, min(sensitivity, m.music.sensitivity_max), preset, calm is True, colour


_RGBIC_LONG_STRIP_LIGHTS = 30


def _preset_parameter(name: str, settings: Mapping[str, int | Rgb], default: object) -> object:
    if name == "relative_brightness" and "rel_brightness" in settings:
        return settings["rel_brightness"]
    if name == "segment_count" and "piece_count" in settings:
        return settings["piece_count"]
    if name == "direction" and isinstance(point := settings.get("start_point"), int):
        return ("clockwise", "two_way", "counterclockwise")[point]
    if name == "background" and "background" in settings:
        return None if settings["background"] == NO_COLOUR else settings["background"]
    if name == "gradient" and "gradient" in settings:
        return bool(settings["gradient"])
    return settings.get(name, default)


def _edited_music_preset(
    slug: str,
    preset: MusicPreset,
    calm: bool | None,
    palette: tuple[Rgb, ...] | None,
    parameters: Mapping[str, Any],
    lights: int | None,
) -> MusicPreset:
    settings = dict(preset.settings)
    values = dict(parameters)
    settings |= {name: value for name, value in values.items() if name != "direction"}
    long = (lights or 0) >= _RGBIC_LONG_STRIP_LIGHTS
    if slug == "bloom":
        if calm is not None:
            settings |= {"no_rhythm_speed": 10, "rhythm_speed": 20 if calm else 80}
    elif slug == "shiny":
        if calm is not None:
            minimum, maximum = (20, 70) if calm else (5, 100)
            settings |= {"minimum_brightness": minimum, "maximum_brightness": maximum, "speed": 10}
    elif slug == "separation":
        if "gradient" in values:
            gradient = bool(settings["gradient"])
            settings["speed"] = (98 if gradient else 99) if long else (94 if gradient else 97)
    elif slug == "hopping":
        if "background" in values:
            settings["background"] = NO_COLOUR if values["background"] is None else values["background"]
        if "relative_brightness" in values:
            settings["rel_brightness"] = settings.pop("relative_brightness")
    elif slug == "piano_keys":
        if {"off_minimum", "key_count"} & values.keys():
            if lights is not None and "off_minimum" not in values:
                settings["speed"] = 35 if lights > _RGBIC_LONG_STRIP_LIGHTS else 10
                settings["off_minimum"] = 1 if long else max(1, (lights + 3) // 4)
            settings["off_maximum"] = max(
                _music_number(settings, "off_minimum"),
                _music_number(settings, "key_count") // 2,
            )
    elif slug == "fountain":
        if (direction := values.get("direction")) is not None:
            if not isinstance(direction, str):
                raise ValueError("music direction must be a string")
            start = {"clockwise": 0, "counterclockwise": 2, "two_way": 1}[direction]
            two = start == 1
            count = lights or 1
            settings["start_point"] = start
            settings["piece_len"] = (2 if two else 3) if long else 1
            settings["piece_num"] = max(
                1,
                ((count + 9) // 10 if two else (count * 8 + 49) // 50) if long else (count // 4 if two else count // 3),
            )
            if lights is not None:
                settings["speed"] = 85 if long else 80
    elif slug == "day_and_night":
        settings["piece_count"] = settings.pop("segment_count", settings["piece_count"])
    return MusicPreset(palette or preset.palette, settings)


def _music_number(settings: Mapping[str, int | Rgb], key: str) -> int:
    value = settings[key]
    if not isinstance(value, int):
        raise ValueError(f"music parameter {key} must be an integer")
    return value


def _native(m: Model, intent: NativeEffect) -> list[bytes]:
    family = m.native_families.get(intent.family)
    if family is None:
        raise ValueError(f"{m.sku} with this identity has no native family {intent.family}")
    if intent.scene:
        route = EffectRoute(family.transfer, Start.SCENE)
    elif (authored := m.effects.get(family.body)) is not None:
        route = authored
    else:
        raise ValueError(f"{m.sku} with this identity takes no authored content of family {intent.family}")
    body = native_bodies.encode(intent.body)
    if intent.speeds:
        body = native_bodies.layer_speeds(body, intent.speeds)
    return [*_native_upload(family, body), _start(m, route, intent)]


def _native_upload(family: NativeFamily, body: bytes) -> list[bytes]:
    if family.transfer is Transfer.A3:
        return fragment_a3(family.subtype, body)
    if family.transfer is Transfer.A4:
        return fragment_a4(family.subtype, body)
    raise ValueError("native body has no writer for this transfer")
