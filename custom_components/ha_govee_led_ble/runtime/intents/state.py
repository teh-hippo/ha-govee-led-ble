"""Resolve requests against saved settings, observations and model capabilities."""

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from ...models.appearance import PlayLook, SettingEdit, SourceEdit
from ...models.effects import WAIT_AS_SCENES
from ...models.music import KEPT, MusicInForce, passes
from ...models.product import Resolved
from ...models.scenes import SceneRoute
from ...models.upload_terms import UploadTerms
from ...models.vocab import (
    ACK,
    Capability,
    EffectKind,
    EffectName,
    EffectRoute,
    Evidence,
    Read,
    ReadName,
    Register,
    Start,
)
from ...protocol.converters import PaletteTemperature
from ..status import MUSIC_IN_FORCE, SCENE_ASSIGNMENTS, FieldKey
from .controls import as_sent, own_setting
from .effects import _start_code, _start_mode
from .requests import (
    DREAMVIEW_INTENTS,
    VIDEO_MODE_FIELDS,
    AuthoredUpload,
    BlackBorder,
    BlankScreen,
    Brightness,
    Colour,
    ColourTemp,
    DreamviewMemberBrightness,
    DreamviewMemberConnection,
    DreamviewSameBrightness,
    DreamviewSample,
    DreamviewSaturation,
    DreamviewSound,
    DreamviewSwitch,
    EdgeBrightness,
    Intent,
    LayeredEffect,
    MusicIntent,
    NativeEffect,
    PaintDiy,
    PaletteDiy,
    PartPower,
    Power,
    PutBack,
    RemotePairing,
    RunAction,
    Saved,
    Scene,
    SceneGroups,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SetLightCount,
    SetOwn,
    SetRegister,
    SetSceneGroupLayout,
    Uploaded,
    VideoIntent,
    VideoRegister,
    WhiteBalance,
    WholeRelativeBrightness,
)
from .scene_groups import resumed_groups
from .video import blank_screen, video_control, video_source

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
    WholeRelativeBrightness: Capability.VIDEO,
    BlackBorder: Capability.VIDEO,
    VideoRegister: Capability.VIDEO,
}


def capability(intent: Intent) -> Capability | None:
    """The model capability this intent runs through."""
    return Capability.SCENE if isinstance(intent, NativeEffect) and intent.scene else CAPABILITIES.get(type(intent))


def effect_kind(intent: Intent) -> EffectName | None:
    """The kind of uploaded effect an intent is, if it is one."""
    match intent:
        case AuthoredUpload(kind):
            return kind
        case NativeEffect(scene=True):
            return None
        case NativeEffect(spatial=True):
            return EffectKind.SPATIAL
        case NativeEffect(body):
            return body.kind
        case PaintDiy():
            return EffectKind.PAINTED
        case PaletteDiy(combined=combined):
            return EffectKind.PALETTE_COMBINED if combined else EffectKind.PALETTE
        case LayeredEffect():
            return EffectKind.LAYERED
    return None


def _route(m: Resolved, intent: Intent) -> EffectRoute | None:
    kind = effect_kind(intent)
    return m.effects.get(kind) if kind is not None else None


def upload_terms(m: Resolved, intent: Intent) -> UploadTerms | None:
    """How the lamp takes this request's packets, as its declaration states; None: its declaration states nothing."""
    match intent:
        case MusicIntent() if m.music_spec is not None:
            return UploadTerms(m.music_spec.upload_reply, m.music_spec.before_write_interval)
        case Scene(key):
            if m.scenes is None:
                return None
            scene = m.scenes.by_name.get(key)
            return _scene_terms(m, m.scenes, scene.native_family if scene is not None else None)
        case NativeEffect(scene=True, family=family):
            return _scene_terms(m, m.scenes, family) if m.scenes is not None else None
        case SceneGroups():
            if m.scenes is None or m.scene_grouping is None:
                return None
            return UploadTerms(m.scenes.upload_reply, m.scene_grouping.before_write_interval)
        case RunAction(name):
            action = m.action(name)
            return action.upload if action is not None else None
        case SourceEdit() | SettingEdit() | PlayLook():
            return m.appearance.upload if m.appearance is not None else None
    route = _route(m, intent)
    if route is None:
        return None
    if not isinstance(intent, LayeredEffect):
        return UploadTerms(route.upload_reply, route.before_write_interval)
    if intent.scene:
        return UploadTerms(intent.reply, route.before_write_interval)
    assert route.authored_before_write_interval is not None  # a layers editor always states it
    return UploadTerms(intent.reply, route.authored_before_write_interval)


def confirms_start(m: Resolved, intent: Intent) -> bool:
    """Whether the lamp must accept this request's upload before it is sent the start."""
    match intent:
        case Scene() | NativeEffect(scene=True) | LayeredEffect(scene=True):
            return m.scenes is not None and m.scenes.confirm_start
        case RunAction(name):
            action = m.action(name)
            return action is not None and action.confirm_start
        case SourceEdit() | SettingEdit() | PlayLook():
            return m.appearance is not None and m.appearance.confirm_start
    route = _route(m, intent)
    return route is not None and route.confirm_start


def _scene_terms(m: Resolved, scenes: SceneRoute, native_family: int | None) -> UploadTerms:
    family = m.native_families.get(native_family) if native_family is not None else None
    if family is None or family.before_write_interval == WAIT_AS_SCENES:
        return UploadTerms(scenes.upload_reply, scenes.before_write_interval)
    return UploadTerms(scenes.upload_reply, family.before_write_interval)


def leaves(m: Resolved, intent: Intent) -> tuple[str, int | None] | None:
    """The colour mode and code a request leaves the lamp reporting, where it starts an effect."""
    match intent:
        case Colour() | ColourTemp() | SegmentColour() | SegmentColourTemp() | SegmentBrightness():
            return "static", None
        case Scene(key) if m.scenes is not None and (scene := m.scenes.by_name.get(key)) is not None:
            return Start.SCENE, scene.code
        case SceneGroups():
            return Read.SCENE_GROUPS.value, 0
        case MusicIntent(slug) if m.music is not None:
            code = next((mode.code for mode in m.music.modes if mode.slug == slug), None)
            return None if code is None else ("music", code)
        case VideoIntent(slug) if m.video is not None:
            return "video", video_source(m, slug)
        case NativeEffect(scene=True, code=code):
            return Start.SCENE, code
    kind = effect_kind(intent)
    route = m.effects.get(kind) if kind is not None else None
    if route is None or not isinstance(intent, Uploaded):
        return None
    return _start_mode(route, intent), _start_code(route, intent)


def resumed(
    m: Resolved, mode: object, reported: Callable[[FieldKey], object]
) -> Scene | SceneGroups | MusicIntent | VideoIntent | None:
    """Return a request only when the reported mode identifies the effect unambiguously."""
    match mode:
        case (Read.SCENE_GROUPS, 0):
            return resumed_groups(m, reported(SCENE_ASSIGNMENTS))
        case (Start.SCENE, int(code)) if m.scenes is not None and Capability.SCENE in m.capabilities:
            axis = m.scenes
            keys = [key for key, each in axis.by_name.items() if each.code == code and axis.accepts(each)]
            return Scene(keys[0]) if len(keys) == 1 else None
        case ("music", int(code)) if m.music is not None and Capability.MUSIC in m.capabilities:
            slugs = [each.slug for each in m.music.modes if each.code == code]
            return MusicIntent(slugs[0]) if len(slugs) == 1 else None
        case ("video", int(source)) if m.video is not None and Capability.VIDEO in m.capabilities:
            slug = next((each.slug for each in m.video.modes if each.source == source), None)
            if slug is None:
                return None
            return VideoIntent(slug) if m.video.fresh else complete(VideoIntent(slug), reported, model=m)
    return None


def restore(m: Resolved, baseline: Mapping[Any, object]) -> list[Intent]:
    """Intents that write a complete static appearance back, keeping Kelvin intent as Kelvin."""
    if not m.capabilities & {Capability.RGB, Capability.SEGMENT_RGB, Capability.COLOUR_TEMP}:
        raise ValueError(f"{m.sku} with this identity has no static colour to leave an effect with")
    if Capability.SEGMENT_RGB not in m.capabilities and (whole := baseline.get(("colour", 1))) is not None:
        return [ColourTemp(whole) if isinstance(whole, int) else Colour(whole), *_parts(m, baseline)]  # type: ignore[arg-type]
    colours: dict[object, list[int]] = defaultdict(list)
    levels: dict[object, list[int]] = defaultdict(list)
    gradients: dict[object, list[int]] = defaultdict(list)
    for key, value in baseline.items():
        if isinstance(key, tuple) and key[0] == "gradient":
            gradients[value].append(key[1])
        elif isinstance(key, tuple) and (
            key[0] == "level" or (key[0] == "colour" and ("gradient", key[1]) not in baseline)
        ):
            (colours if key[0] == "colour" else levels)[value].append(key[1])
    out: list[Intent] = [
        SegmentColourTemp(tuple(colours.pop(colour)), colour.kelvin, colour.companion)
        for colour in tuple(colours)
        if isinstance(colour, PaletteTemperature)
    ]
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
    out += [SegmentColour(((tuple(segments), value),)) for value, segments in gradients.items()]  # type: ignore[arg-type]
    out += [
        SegmentBrightness(tuple(segments), value, reported=True)  # type: ignore[arg-type]
        for value, segments in levels.items()
    ]
    if not (put_back := m.status.part_status.put_back):
        return out + _parts(m, baseline)
    further: list[Intent] = []
    for key, name in put_back.items():
        if not isinstance(value := baseline.get(key), int):
            raise ValueError(f"missing {key[0]} to put back")
        further.append(SetOwn(name, {"value": value}))
    return [*_parts(m, baseline), *further, *out]


def _parts(m: Resolved, baseline: Mapping[Any, object]) -> list[PartPower]:
    """The panel/ring-style part flags the baseline knows, put back as they were."""
    switches = [
        PartPower(part.key, bool(baseline["part", part.enable]))
        for part in m.parts
        if ("part", part.enable) in baseline
    ]
    if (restore_order := m.status.part_status.restore_order) != "as listed":
        order = {part.key: restore_order.index(part.enable) for part in m.parts}
        switches.sort(key=lambda switch: (switch.on, order[switch.key]))
    return switches


def also_changed(m: Resolved, intent: Intent) -> list[ReadName]:
    """What a write may change besides what it names, read back after it: a lit section may switch the lamp on, and a
    DreamView member write moves what the members report."""
    found: list[ReadName] = []
    dark = (
        m.sections is not None
        and isinstance(intent, SegmentColour)
        and all(rgb == m.sections.unlit for _segments, rgb in as_sent(m, intent).groups)
    )
    if isinstance(intent, SegmentColour | SegmentColourTemp | SegmentBrightness) and not dark:
        found.append(Read.POWER)
    if isinstance(intent, DreamviewMemberBrightness) and evidence(m, intent) != Read.DREAMVIEW_BRIGHTNESS:
        found.append(Read.DREAMVIEW_BRIGHTNESS)  # the positions are read back, not guessed
    if isinstance(intent, DreamviewMemberConnection):
        found.append(Read.DREAMVIEW_MEMBERS)
    if isinstance(intent, SetSceneGroupLayout):
        assert m.scene_grouping is not None
        found.extend(m.scene_grouping.layout_reread)
    if isinstance(intent, SetLightCount):
        assert m.installation is not None
        found.extend(m.installation.reread)
    return [read for read in found if read in m.reads]


def evidence(m: Resolved, intent: Intent) -> Evidence | None:
    """What confirms an intent. A video setting is confirmed by the lamp accepting it, as the reference does."""
    if isinstance(intent, RunAction | RemotePairing):
        return ACK
    if isinstance(intent, SceneGroups):
        assert m.scene_grouping is not None
        return m.scene_grouping.confirm
    if isinstance(intent, SetSceneGroupLayout):
        assert m.scene_grouping is not None
        return m.scene_grouping.layout_confirm
    if isinstance(intent, SetRegister):
        if m.trusts_ack(intent.register):
            return ACK
        if intent.register == Register.CONFIGURED_STRINGS:
            assert m.installation is not None
            return m.installation.confirm
        return m.register_read(intent.register)
    if isinstance(intent, EdgeBrightness):
        return m.edge_evidence
    if isinstance(intent, WholeRelativeBrightness) and m.video_spec and m.video_spec.whole_brightness:
        return m.video_spec.whole_brightness.evidence
    if isinstance(intent, BlackBorder) and m.video and m.video.black_border:
        return m.video.black_border.evidence
    if isinstance(intent, VideoRegister):
        return video_control(m, intent.read).evidence
    if isinstance(intent, BlankScreen):
        return blank_screen(m).evidence
    if isinstance(intent, WhiteBalance) and m.video is not None and m.video.white_balance is not None:
        return m.video.white_balance.evidence
    if isinstance(intent, SetLightCount):
        assert m.installation is not None
        return m.installation.confirm
    if isinstance(intent, SetOwn):
        return own_setting(m, intent).confirm
    if isinstance(intent, PartPower):
        return m.status.part_status.confirm
    if isinstance(intent, DREAMVIEW_INTENTS):
        assert m.dreamview is not None
        return m.dreamview.confirm
    if isinstance(intent, PutBack):  # the mode reply shows the effect left
        return Read.COLOUR_MODE if Read.COLOUR_MODE in m.reads else None
    cap = capability(intent) or effect_kind(intent)
    return m.evidence(cap) if cap is not None else None


def unsaved(_intent: Intent) -> Intent | None:
    return None


def _carried[I: MusicIntent](intent: I, reported: Callable[[FieldKey], object], model: Resolved | None) -> I:
    """Fill what the request leaves open with the values in force that the lamp passes on to this effect."""
    music = model.music if model is not None else None
    mode = music.mode(intent.mode) if music is not None else None
    if music is None or mode is None or not isinstance(kept := reported(MUSIC_IN_FORCE), MusicInForce):
        return intent
    carry, slug = music.carry, mode.slug
    if carry.sensitivity == KEPT and intent.sensitivity is None and kept.sensitivity is not None:
        level = min(max(kept.sensitivity, music.sensitivity_min), music.sensitivity_max)
        intent = replace(intent, sensitivity=level)
    if intent.calm is None and kept.calm is not None and passes(carry.style, slug):
        intent = replace(intent, calm=kept.calm) if mode.supports_calm else replace(intent, kept_calm=kept.calm)
    automatic = kept.automatic if passes(carry.colour_mode, slug) else None
    colour = kept.colour if passes(carry.colour, slug) else None
    if "specified" not in mode.colour_modes:
        return replace(intent, unshown_colour=None if automatic else colour)
    if intent.colour is None and not intent.auto_colour and intent.colour_target is None:
        if automatic and "auto" in mode.colour_modes:
            intent = replace(intent, auto_colour=True)
        elif not automatic and colour is not None:
            target = kept.target if kept.target in mode.colour_targets else None
            intent = replace(intent, colour=colour, colour_target=target)
    if carry.colour_under_automatic and intent.colour is None:
        intent = replace(intent, kept_colour=colour)
    return intent


def leaves_open(m: Resolved, asked: MusicIntent, saved: Saved) -> bool:
    """Whether what the lamp plays can change what this pick sends."""
    if (music := m.music) is None:
        return False
    intent, carry, slug = complete(asked, lambda _key: None, saved, model=m), music.carry, asked.mode
    coloured = passes(carry.colour, slug)
    return (
        intent.sensitivity is None
        or carry.sensitivity != KEPT
        or (intent.calm is None and passes(carry.style, slug))
        or (
            intent.colour is None
            and (
                (coloured and carry.colour_under_automatic)
                or (not intent.auto_colour and (coloured or passes(carry.colour_mode, slug)))
            )
        )
    )


def complete[I: Intent](
    intent: I, reported: Callable[[FieldKey], object], saved: Saved = unsaved, *, model: Resolved | None = None
) -> I:
    """Fill omissions with reported settings or applicable saved defaults."""
    match intent:
        case VideoIntent():
            video = model.video if model is not None else None
            if video is not None and video.fresh:
                return replace(
                    intent, settings=tuple(complete(setting, reported, model=model) for setting in intent.settings)
                )
            apart = video.contract.moved if video else {}
            kept = {
                name: reported(f"video_{name}")
                for name in VIDEO_MODE_FIELDS
                if getattr(intent, name) is None and name not in apart
            }
            carried = tuple(
                (name, value)
                for name in (video.contract.carried if video else ())
                if (value := reported(f"video_{name}")) is not None
            )
            settings = tuple(complete(setting, reported, model=model) for setting in intent.settings)
            repeated = intent.reported | {name for name, value in kept.items() if value is not None}
            return replace(intent, **kept, settings=settings, carried=carried, reported=repeated)  # type: ignore[arg-type]
        case SceneGroups(keys):
            versions = (saved(Scene(key)) for key in keys)
            return replace(intent, saved=tuple(found if isinstance(found, Scene) else None for found in versions))
        case Scene(_key, speed, None, colour) if isinstance(default := saved(intent), Scene):
            return replace(
                intent,
                speed=default.speed if speed is None else speed,
                body=default.body,
                colour=default.colour if colour is None else colour,
            )
        case MusicIntent():
            if not isinstance(default := saved(intent), MusicIntent):
                return _carried(intent, reported, model)
            if intent.colour_target is not None and intent.colour is None:
                raise ValueError("a music colour target needs a fixed colour")
            merged = replace(
                intent,
                sensitivity=intent.sensitivity if intent.sensitivity is not None else default.sensitivity,
                calm=intent.calm if intent.calm is not None else default.calm,
                colour=(
                    None
                    if intent.auto_colour
                    or (intent.whole_colour and default.colour_target is not None and intent.colour is None)
                    else intent.colour
                    if intent.colour is not None
                    else default.colour
                ),
                colour_target=(
                    None
                    if (intent.auto_colour or intent.whole_colour) and intent.colour_target is None
                    else intent.colour_target
                    if intent.colour_target is not None
                    else default.colour_target
                ),
                auto_colour=intent.auto_colour or (intent.colour is None and default.auto_colour),
                palette=intent.palette if intent.palette is not None else default.palette,
                part_palettes=(
                    intent.part_palettes
                    if intent.palette is not None
                    else tuple({**dict(default.part_palettes), **dict(intent.part_palettes)}.items())
                ),
                parameters=tuple({**dict(default.parameters), **dict(intent.parameters)}.items()),
            )
            return _carried(merged, reported, model)
        case BlankScreen(_enabled, None) if isinstance(state := reported(Read.BLANK_SCREEN.value), tuple):
            return replace(intent, policy=state[1])
    return intent


def steps(m: Resolved, intent: Intent) -> tuple[Intent, ...]:
    """The intents run in turn, each with its own evidence."""
    if isinstance(intent, PutBack):
        return tuple(restore(m, intent.snapshot.appearance))
    if isinstance(intent, VideoIntent):
        apart = {
            item.key: control.read for control in (m.video.contract.apart if m.video else ()) for item in control.fields
        }
        moved = (
            VideoRegister(read, getattr(intent, name))
            for name, read in apart.items()
            if name not in intent.reported and getattr(intent, name) is not None
        )
        return (replace(intent, settings=(), **dict.fromkeys(apart)), *moved, *intent.settings)  # type: ignore[arg-type]
    return (intent,)


def setting_fields(m: Resolved, intent: Intent) -> dict[FieldKey, object]:
    match intent:
        case VideoIntent():
            values = {key: value for setting in intent.settings for key, value in setting_fields(m, setting).items()}
            if m.video:
                for name in m.video.contract.confirms:
                    if name not in m.video.contract.moved and (value := getattr(intent, name)) is not None:
                        values[f"video_{name}"] = value
            return values
        case WhiteBalance(position):
            return {Read.WHITE_BALANCE.value: position}
        case EdgeBrightness(levels):
            return {Read.RELATIVE_BRIGHTNESS.value: levels}
        case BlankScreen(enabled, policy):
            return {Read.BLANK_SCREEN.value: (enabled, policy or blank_screen(m).policy)}
        case WholeRelativeBrightness(level):
            return {Read.WHOLE_RELATIVE_BRIGHTNESS.value: level}
        case BlackBorder(enabled):
            return {Read.BLACK_BORDER.value: enabled}
        case VideoRegister(read, value):
            return {read: value}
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
