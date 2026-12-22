"""Resolve requests against saved settings, observations and model capabilities."""

from collections import defaultdict
from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from ...models.vocab import (
    ACK,
    HDMI_INPUTS,
    HDR_POSITIONS,
    RETAINED_MUSIC,
    Capability,
    EffectKind,
    Evidence,
    Model,
    PartDialect,
    Read,
    Register,
    Start,
    VideoSetting,
    WhiteBalanceScale,
    native_body_kind,
)
from ...protocol.converters import PERCENT_MAX, PaletteTemperature
from ..status import SCENE_ASSIGNMENTS, FieldKey
from .effects import _start_code, _start_mode
from .requests import (
    _DREAMVIEW_EVIDENCE,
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
    HdmiSetting,
    HdrContrast,
    InitialiseProjector,
    Intent,
    LayeredEffect,
    MusicIntent,
    NativeEffect,
    PaintDiy,
    PaletteDiy,
    PartPower,
    Power,
    PutBack,
    RefreshInstallation,
    RippleSpeed,
    Saved,
    Scene,
    SceneGroups,
    SegmentBrightness,
    SegmentColour,
    SegmentColourTemp,
    SegmentGradient,
    SetLightCount,
    SetLogo,
    SetLowBlueLight,
    SetRegister,
    SetSceneGroupLayout,
    Snapshot,
    SourceEffect,
    SwapParts,
    Uploaded,
    VideoIntent,
    WhiteBalance,
    WhiteSource,
    WholeRelativeBrightness,
)
from .scene_groups import resumed_groups
from .video import _blank_policy, video_source

CAPABILITIES = {
    Power: Capability.POWER,
    Brightness: Capability.BRIGHTNESS,
    Colour: Capability.RGB,
    ColourTemp: Capability.COLOUR_TEMP,
    SegmentColour: Capability.SEGMENT_RGB,
    SegmentGradient: Capability.SEGMENT_RGB,
    SegmentBrightness: Capability.SEGMENT_BRIGHTNESS,
    SegmentColourTemp: Capability.SEGMENT_COLOUR_TEMP,
    Scene: Capability.SCENE,
    MusicIntent: Capability.MUSIC,
    VideoIntent: Capability.VIDEO,
    WhiteBalance: Capability.VIDEO,
    EdgeBrightness: Capability.VIDEO,
    BlankScreen: Capability.VIDEO,
    HdrContrast: Capability.VIDEO,
    WholeRelativeBrightness: Capability.VIDEO,
    BlackBorder: Capability.VIDEO,
    HdmiSetting: Capability.VIDEO,
}


def capability(intent: Intent) -> Capability | None:
    """The model capability this intent runs through."""
    return Capability.SCENE if isinstance(intent, NativeEffect) and intent.scene else CAPABILITIES.get(type(intent))


def effect_kind(intent: Intent) -> EffectKind | None:
    """The kind of uploaded effect an intent is, if it is one."""
    match intent:
        case SourceEffect(kind) | AuthoredUpload(kind):
            return kind
        case NativeEffect(scene=True):
            return None
        case NativeEffect(spatial=True):
            return EffectKind.SPATIAL
        case NativeEffect(body):
            return native_body_kind(body)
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
        case SegmentColour() | SegmentGradient():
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
    m: Model, mode: object, reported: Callable[[FieldKey], object]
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
            return VideoIntent(slug) if m.video.fresh_mode else complete(VideoIntent(slug), reported, model=m)
    return None


def settings(m: Model, reported: Callable[[FieldKey], object]) -> dict[FieldKey, object]:
    """What the lamp reports that putting it back writes again where it changed: its brightness, its registers and
    display settings, and the video mode's own settings."""
    keys = ["brightness", *(read.value for read in m.setting_reads)]
    found: dict[FieldKey, object] = {
        key: value for key in keys if (value := reported(key)) is not None and _written(m, key, value) is not None
    }
    video = (f"video_{name}" for name in VIDEO_MODE_FIELDS) if m.video is not None else ()
    return found | {key: value for key in video if (value := reported(key)) is not None}


def _separate_saturation(m: Model) -> bool:
    """An HDR HDMI lamp keeps saturation in a register of its own, not in its video mode."""
    return m.video is not None and m.video.hdmi_hdr


def _written(m: Model, key: FieldKey, value: Any) -> Intent | None:
    """The write that puts a reported setting back; None where the reference never sends that value."""
    match key:
        case "brightness":
            return Brightness(value)
        case Read.WHITE_BALANCE.value if VideoSetting.WHITE_BALANCE in m.video_settings:
            return WhiteBalance(value)
        case Read.RELATIVE_BRIGHTNESS.value if m.video is not None and len(value) == len(m.video.brightness_zones):
            return EdgeBrightness(value, reported=True)
        case Read.WHOLE_RELATIVE_BRIGHTNESS.value if type(value) is int and 1 <= value <= PERCENT_MAX:
            return WholeRelativeBrightness(value)
        case Read.BLANK_SCREEN.value:
            return BlankScreen(*value)
        case Read.HDR_CONTRAST.value if type(value) is int and value in HDR_POSITIONS:
            return HdrContrast(value)
        case Read.BLACK_BORDER.value if isinstance(value, bool):
            return BlackBorder(value)
        case Read.HDMI_BOX_LIGHT.value:
            return HdmiSetting(Read.HDMI_BOX_LIGHT, value, reported=True)
        case Read.COLOUR_CALIBRATION.value:
            return HdmiSetting(Read.COLOUR_CALIBRATION, tuple(min(PERCENT_MAX, max(1, level)) for level in value))
        case Read.HDMI_INPUT.value if value in HDMI_INPUTS:
            return HdmiSetting(Read.HDMI_INPUT, value)
        case Read.VIDEO_SENSITIVITY.value if 1 <= value <= PERCENT_MAX:
            return HdmiSetting(Read.VIDEO_SENSITIVITY, value)
        case Read.VIDEO_SATURATION.value if _separate_saturation(m) and 1 <= value <= PERCENT_MAX:
            return HdmiSetting(Read.VIDEO_SATURATION, value)
        case str() if key in Register:
            register = Register(key)
            if isinstance(value, int) and not isinstance(value, bool) and value in m.register_values(register):
                return SetRegister(register, value)
    return None


def put_back(m: Model, snapshot: Snapshot, reported: Callable[[FieldKey], object]) -> list[Intent]:
    """The writes that put a snapshot back: the settings changed since, then the effect it ran or its static
    appearance. A video mode keeps its own settings, so where a preview changed them they are written back too."""
    writes: list[Intent] = []
    for key, value in snapshot.settings.items():
        current = reported(key)
        if current is None and (
            (key == Read.GRADUAL and m.status.part_dialect is PartDialect.INDEXED_PALETTE)
            or (key == Read.RELATIVE_BRIGHTNESS and m.supplementary_zones)
        ):
            continue
        if current != value and (write := _written(m, key, value)) is not None:
            writes.append(write)
    video: dict[str, Any] = {
        name: snapshot.settings[f"video_{name}"]
        for name in VIDEO_MODE_FIELDS
        if f"video_{name}" in snapshot.settings and not (name == "saturation" and _separate_saturation(m))
    }
    running = resumed(m, reported("mode"), reported)
    changed = any(reported(f"video_{name}") != value for name, value in video.items())
    if changed and not isinstance(snapshot.effect, VideoIntent) and m.video is not None and m.video.modes:
        previous = (
            replace(running, **video, reported=frozenset(video))
            if isinstance(running, VideoIntent)
            else VideoIntent(m.video.modes[0].slug, **video, reported=frozenset(video))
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


def _is_percentage(value: object) -> bool:
    return isinstance(value, int) and 0 <= value <= PERCENT_MAX


def restore(m: Model, baseline: Mapping[Any, object]) -> list[Intent]:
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
            if key[0] == "level" and not (m.commands.repeats_section_levels or _is_percentage(value)):
                continue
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
    out += [SegmentGradient(tuple(segments), value) for value, segments in gradients.items()]  # type: ignore[arg-type]
    out += [
        SegmentBrightness(tuple(segments), value, reported=True)  # type: ignore[arg-type]
        for value, segments in levels.items()
    ]
    if m.status.part_dialect is PartDialect.SOURCE:
        temperature = baseline.get(("white_kelvin", 3))
        level = baseline.get(("white_level", 3))
        speed = baseline.get(("ripple_speed", 1))
        if not isinstance(temperature, int) or not isinstance(level, int) or not isinstance(speed, int):
            raise ValueError("missing white source appearance")
        return [
            *_parts(m, baseline),
            WhiteSource(kelvin=temperature),
            WhiteSource(level=level),
            RippleSpeed(speed),
            *out,
        ]
    return out + _parts(m, baseline)


def _parts(m: Model, baseline: Mapping[Any, object]) -> list[PartPower]:
    """The panel/ring-style part flags the baseline knows, put back as they were."""
    switches = [
        PartPower(part.key, bool(baseline["part", part.enable]))
        for part in m.parts
        if ("part", part.enable) in baseline
    ]
    if m.status.part_dialect is PartDialect.SOURCE:
        # Free a source before enabling its replacement: only two may be on at once.
        switches.sort(key=lambda switch: switch.on)
    return switches


def also_changed(m: Model, intent: Intent, mode: object) -> list[Read]:
    """What a write may change besides what it names, read back after it: a static write leaves a running effect, a
    lit section may switch the lamp on, and a DreamView member write moves what the members report."""
    found = []
    static = Colour | ColourTemp | SegmentColour | SegmentColourTemp | SegmentGradient | SegmentBrightness
    if isinstance(intent, static) and isinstance(mode, tuple) and mode[0] != "static":
        found.append(Read.COLOUR_MODE)
    dark = isinstance(intent, SegmentColour) and all(rgb == (0, 0, 0) for _segments, rgb in intent.groups)
    if isinstance(intent, SegmentColour | SegmentColourTemp | SegmentGradient | SegmentBrightness) and not dark:
        found.append(Read.POWER)
    if isinstance(intent, DreamviewMemberBrightness) and evidence(m, intent) != Read.DREAMVIEW_BRIGHTNESS:
        found.append(Read.DREAMVIEW_BRIGHTNESS)  # the positions are read back, not guessed
    if isinstance(intent, DreamviewMemberConnection):
        found.append(Read.DREAMVIEW_MEMBERS)
    if isinstance(intent, SetSceneGroupLayout):
        found.append(Read.COLOUR_MODE)
    if isinstance(intent, SetLightCount):
        found.extend((Read.POWER, Read.COLOUR_MODE))
        if Read.SEGMENTS not in m.status.bulk or Read.COLOUR_MODE not in m.reads:
            found.append(Read.SEGMENTS)
    return [read for read in found if read in m.reads]


def evidence(m: Model, intent: Intent) -> Evidence | None:
    """What confirms an intent. A video setting is confirmed by the lamp accepting it, as the reference does."""
    if isinstance(intent, DREAMVIEW_INTENTS) and m.dreamview is not None and m.dreamview.max_members is None:
        return _DREAMVIEW_EVIDENCE[type(intent)]
    if isinstance(intent, InitialiseProjector):
        return ACK
    if isinstance(intent, SceneGroups):
        return Read.COLOUR_MODE
    if isinstance(intent, SetSceneGroupLayout):
        return Read.SCENE_GROUPS
    if isinstance(intent, RefreshInstallation):
        return Read.PHYSICAL_IC_COUNT
    if isinstance(intent, SetRegister):
        if intent.register is Register.BRIGHTNESS_MODE or intent.register in m.write_only_registers:
            return ACK
        if intent.register is Register.CONFIGURED_STRINGS and Read.PHYSICAL_IC_COUNT in m.reads:
            return ACK
        return intent.register.read
    if isinstance(intent, EdgeBrightness):
        return m.edge_evidence
    if isinstance(intent, WholeRelativeBrightness):
        return Read.WHOLE_RELATIVE_BRIGHTNESS
    if isinstance(intent, HdrContrast):
        return Read.HDR_CONTRAST
    if isinstance(intent, BlackBorder):
        return Read.BLACK_BORDER
    if isinstance(intent, HdmiSetting):
        return intent.read
    if isinstance(intent, BlankScreen) and m.video and m.video.hdmi:
        return Read.BLANK_SCREEN
    if (
        isinstance(intent, WhiteBalance)
        and m.video is not None
        and m.video.white_balance is WhiteBalanceScale.DIRECT_POSITION
    ):
        return Read.WHITE_BALANCE
    if isinstance(intent, SetLightCount):
        return Read.PHYSICAL_IC_COUNT
    if isinstance(intent, WhiteSource | RippleSpeed):
        return Read.PARTS
    if isinstance(intent, PartPower) and m.status.part_dialect is PartDialect.INDEXED:
        return ACK
    if isinstance(intent, PartPower) and Read.PARTS in m.reads:
        return Read.PARTS  # the lamp's fresh part flags, not a bare acknowledgement
    if isinstance(
        intent, (PartPower, SwapParts, WhiteBalance, BlankScreen, SetLogo, SetLowBlueLight, *DREAMVIEW_INTENTS)
    ):
        return ACK
    if isinstance(intent, PutBack):  # the mode reply shows the effect left
        return Read.COLOUR_MODE if Read.COLOUR_MODE in m.reads else None
    cap = capability(intent) or effect_kind(intent)
    return m.evidence(cap) if cap is not None else None


def unsaved(_intent: Intent) -> Intent | None:
    return None


def complete[I: Intent](
    intent: I, reported: Callable[[FieldKey], object], saved: Saved = unsaved, *, model: Model | None = None
) -> I:
    """Fill omissions with reported settings or applicable saved defaults."""
    if (
        isinstance(intent, MusicIntent)
        and intent.colour is None
        and model is not None
        and model.commands.writers.music_selector is RETAINED_MUSIC
        and model.music is not None
        and any(mode.slug == intent.mode and "specified" in mode.colour_modes for mode in model.music.modes)
        and isinstance(colour := reported("music_colour"), tuple)
    ):
        intent = replace(intent, colour=colour)
    match intent:
        case VideoIntent():
            video = model.video if model is not None else None
            kept = {
                name: reported(f"video_{name}")
                for name in VIDEO_MODE_FIELDS
                if getattr(intent, name) is None
                and (video is None or not (video.fresh_mode or (video.hdmi_hdr and name == "saturation")))
            }
            if video is not None and video.hdmi_hdr and intent.mode_saturation is None:
                kept["mode_saturation"] = reported("video_mode_saturation")
            settings = tuple(complete(setting, reported, model=model) for setting in intent.settings)
            repeated = intent.reported | {name for name, value in kept.items() if value is not None}
            return replace(intent, **kept, settings=settings, reported=repeated)  # type: ignore[arg-type]
        case Scene(_key, speed, None) if isinstance(default := saved(intent), Scene):
            return replace(intent, speed=default.speed if speed is None else speed, body=default.body)
        case MusicIntent() if isinstance(default := saved(intent), MusicIntent):
            if intent.colour_target is not None and intent.colour is None:
                raise ValueError("a music colour target needs a fixed colour")
            return replace(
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
                palette=intent.palette if intent.palette is not None else default.palette,
                part_palettes=(
                    intent.part_palettes
                    if intent.palette is not None
                    else tuple({**dict(default.part_palettes), **dict(intent.part_palettes)}.items())
                ),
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
        return tuple(step for write in writes for step in steps(m, write, reported))
    if isinstance(intent, VideoIntent) and m.video and m.video.hdmi_hdr and intent.saturation is not None:
        return (
            replace(intent, settings=(), saturation=None),
            HdmiSetting(Read.VIDEO_SATURATION, intent.saturation),
            *intent.settings,
        )
    if isinstance(intent, VideoIntent) and intent.settings:
        return (replace(intent, settings=()), *intent.settings)
    return (intent,)


def setting_fields(m: Model, intent: Intent) -> dict[FieldKey, object]:
    match intent:
        case VideoIntent():
            values = {key: value for setting in intent.settings for key, value in setting_fields(m, setting).items()}
            if m.video and m.video.mode_brightness and intent.brightness is not None:
                values["video_brightness"] = intent.brightness
            if m.video and m.video.hdmi:
                for name in ("whole_screen", "softness", "sound_effects", "saturation"):
                    if (value := getattr(intent, name)) is not None and not (name == "saturation" and m.video.hdmi_hdr):
                        values[f"video_{name}"] = value
            return values
        case WhiteBalance(position):
            return {Read.WHITE_BALANCE.value: position}
        case EdgeBrightness(levels):
            return {Read.RELATIVE_BRIGHTNESS.value: levels}
        case BlankScreen(enabled, policy):
            return {Read.BLANK_SCREEN.value: (enabled, policy or _blank_policy(m))}
        case WholeRelativeBrightness(level):
            return {Read.WHOLE_RELATIVE_BRIGHTNESS.value: level}
        case HdrContrast(position):
            return {Read.HDR_CONTRAST.value: position}
        case BlackBorder(enabled):
            return {Read.BLACK_BORDER.value: enabled}
        case HdmiSetting(read, value):
            return {read.value: value}
        case DreamviewMemberBrightness(0, level) if m.dreamview is not None and m.dreamview.max_members is None:
            return {("dreamview_brightness", 0): level}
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
