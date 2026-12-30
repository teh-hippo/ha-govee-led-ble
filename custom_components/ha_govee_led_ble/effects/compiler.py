"""Saved-effect content to one runtime intent, checked against the model's Studio facts."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..models.authoring import Slider
from ..models.catalogue import Scene
from ..models.editing import EffectError, NativeDesign, integer, rgb
from ..models.layered_presets import LayerCounts, LayeredLayerSpec, LayeredPreset
from ..models.music import MusicMode, bind_music, check_music_palette, check_music_parameters
from ..models.product import Resolved
from ..models.video import VIDEO_ZONES, BlankScreenControl, Video, VideoNumber
from ..models.vocab import (
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Capability,
    EffectKind,
    EffectRoute,
    OwnPaletteFamily,
    Start,
)
from ..protocol.converters import Rgb
from ..protocol.transport import Transfer
from ..protocol.writers.effect_bodies import Layer
from ..runtime import intents
from . import native, scenes
from .content import (
    LAYERED_KIND,
    MUSIC_KIND,
    NATIVE_KINDS,
    PAINTED_KIND,
    PALETTE_COMBINED_KIND,
    PALETTE_KIND,
    SCENE_BUILTIN_KIND,
    SCENE_GROUPS_KIND,
    SCENE_LAYERED_KIND,
    STATIC_RGB_KIND,
    VIDEO_KIND,
)
from .layers import preset_layer_content

_PAINT_COUNT_MAX = 0xFF
_DIY_CODE_MAX = 0xFFFF  # DIY codes travel as two bytes
_PALETTE_CONTENT = frozenset({"kind", "family", "style", "effects", "speed", "palette", "secondary"})
_SECONDS_MAX = 0xFFFF  # blank-screen delays travel as two bytes
_BLANK_POLICY = (
    "blank_screen_detection",
    "blank_screen_low_brightness_duration_seconds",
    "blank_screen_same_tone_duration_seconds",
)
_ALLOWED_VIDEO_KEYS = frozenset(
    {
        "kind",
        "mode",
        "full_screen",
        "capture_mode",
        "saturation",
        "sound_effects",
        "sound_effects_softness",
        "white_balance_position",
        "relative_brightness",
        "blank_screen",
        "black_border",
        "whole_relative_brightness",
        *_BLANK_POLICY,
    }
)


@dataclass(frozen=True)
class Compiled:
    intent: intents.Intent
    kind: str
    mode: tuple[str, int | None]  # the colour mode and code the lamp reports once the effect runs
    scene_assignments: tuple[int, ...] = ()

    @property
    def signature(self) -> str:
        """What the lamp reports once the effect runs. Music is named by its mode, as earlier records name it: the
        code that mode reports differs between command languages."""
        if isinstance(self.intent, intents.MusicIntent):
            return music_signature(self.intent.mode)
        if self.scene_assignments:
            return _group_signature(self.mode[1], self.scene_assignments)
        return self.mode[0] if self.mode[0] == "static" else f"{self.mode[0]}:{self.mode[1]}"

    @property
    def diy_code(self) -> int | None:
        return self.mode[1] if self.mode[0] == Start.DIY else None


def music_signature(mode: str) -> str:
    return f"music:{mode}"


def _group_signature(composite_id: int | None, codes: tuple[int, ...]) -> str:
    return f"{SCENE_GROUPS_KIND}:{composite_id}:" + ",".join(map(str, codes))


def reported_signatures(model: Resolved, mode: tuple[str, int | None], *, scene_assignments: object = None) -> set[str]:
    """The signatures a compiled effect has that leaves the lamp reporting this mode: music by the name of each mode
    this lamp reports by that code."""
    if mode[0] == "music" and model.music is not None:
        return {music_signature(m.slug) for m in model.music.modes if m.code == mode[1]}
    if mode[0] == "static":
        return {"static"}
    if mode[0] == SCENE_GROUPS_KIND:
        return (
            {_group_signature(mode[1], scene_assignments)}
            if model.scene_groups_enabled and model.scene_groups and isinstance(scene_assignments, tuple)
            else set()
        )
    return {f"{mode[0]}:{mode[1]}"}


def content_route(model: Resolved, content: Mapping[str, Any]) -> EffectRoute | None:
    """The upload route content uses, excluding catalogue scenes that start by their catalogue identity."""
    kind = content.get("kind")
    if not isinstance(kind, str):
        return None
    if kind not in NATIVE_KINDS:
        return model.effects.get(kind)
    family_id = content.get("family")
    family = model.native_families.get(family_id) if isinstance(family_id, int) else None
    if family is not None and family.body == kind and content.get("template") is None:
        return model.effects.get(kind)
    return None


def compile_content(
    model: Resolved, content: Mapping[str, Any], diy_code: int | None = None, *, draft: bool = False
) -> Compiled:
    """The content as the model runs it, with the mode its start leaves the lamp reporting."""
    intent = _compile(model, content, diy_code, draft=draft)
    if (mode := intents.leaves(model, intent)) is None:
        raise EffectError(f"{model.sku} cannot start {content['kind']} effects")
    assignments = intents.group_codes(model, intent) if isinstance(intent, intents.SceneGroups) else ()
    return Compiled(intent, content["kind"], mode, assignments)


def _compile(model: Resolved, content: Mapping[str, Any], diy_code: int | None, *, draft: bool) -> intents.Intent:
    kind = content["kind"]
    route = content_route(model, content)
    if route is not None and route.editor is not None:
        code = _diy_code(model, route, diy_code)
        design = route.editor.encode(content)
        if isinstance(design, NativeDesign):
            return intents.NativeEffect(design.body, code, design.family, spatial=True)
        return intents.AuthoredUpload(kind, code, design)
    uploaded = {
        PAINTED_KIND: EffectKind.PAINTED,
        PALETTE_KIND: EffectKind.PALETTE,
        PALETTE_COMBINED_KIND: EffectKind.PALETTE_COMBINED,
    }.get(kind)
    if uploaded is not None:
        if route is None or (uploaded is not EffectKind.PAINTED and model.palette is None):
            raise EffectError(f"{model.sku} cannot run {kind} effects")
        code = _diy_code(model, route, diy_code)
        if uploaded is EffectKind.PAINTED:
            return _paint(content, model, code)
        assert model.palette is not None
        low, high = model.palette.combined_speed_min, model.palette.combined_speed_max
        if uploaded is EffectKind.PALETTE:
            families = model.palette.families
            chosen = [option for option in families if option.code == content.get("family")]
            chosen = chosen or list(families)  # an unknown effect is refused below
            low, high = min(option.speed_min for option in chosen), max(option.speed_max for option in chosen)
        speed = integer(content, "speed", low, high)
        if uploaded is EffectKind.PALETTE and model.palette:
            for option in model.palette.families:
                if option.code == content.get("family") and option.sent_speed is not None:
                    speed = option.sent_speed
        return _palette(content, model, speed, code)
    if kind in NATIVE_KINDS:
        return _native(model, content, diy_code)
    if kind == SCENE_BUILTIN_KIND:
        return _scene(model, content, editable=False)
    if kind == SCENE_GROUPS_KIND:
        return _scene_groups(model, content, diy_code)
    if kind in {"scene_palette", "scene_layered"}:
        return _scene(model, content, editable=True)
    if kind == MUSIC_KIND:
        return _music(content, model)
    if kind == LAYERED_KIND:
        return _advanced(model, content, diy_code, draft=draft)
    if kind == VIDEO_KIND:
        return _video(content, model)
    if kind == STATIC_RGB_KIND:
        return _static_rgb(content, model)
    if kind in EffectKind:
        raise EffectError(f"{model.sku} has no upload route for this effect")
    raise EffectError(f"{kind} effects cannot be applied by this release")


def _paint(content: Mapping[str, Any], model: Resolved, code: int) -> intents.PaintDiy:
    paint = model.paint
    if paint is None:
        raise EffectError(f"{model.sku} has no paint authoring specification")
    names = {style.key: style.code for style in paint.styles}
    if content.get("effect") not in names:
        raise EffectError(f"unknown painted effect {content.get('effect')!r}")
    speed = integer(content, "speed", paint.speed.low, paint.speed.high)
    level = integer(content, "brightness", paint.brightness.low, paint.brightness.high)
    lit = paint.background_brightness
    background_level = None if lit is None else integer(content, "background_brightness", lit.low, lit.high)
    segments = content.get("segments")
    capacity = model.paint_count
    if not isinstance(segments, Sequence) or len(segments) != capacity:
        raise EffectError(f"painted effects need {capacity} lights")
    groups: dict[tuple[int, int, int], list[int]] = {}
    for index, colour in enumerate(segments):
        if colour is not None:
            groups.setdefault(rgb(colour, "painted segment"), []).append(
                paint.wire_indices[index] if paint.wire_indices else index
            )
    if (
        model.effects[EffectKind.PAINTED].transfer is Transfer.BYTE_INDEX
        and not paint.counts_wrap
        and (len(groups) > _PAINT_COUNT_MAX or any(len(indices) > _PAINT_COUNT_MAX for indices in groups.values()))
    ):
        raise EffectError("Paint supports at most 255 colours and 255 positions per colour")
    background = rgb(content.get("background"), "painted background")
    return intents.PaintDiy(
        names[str(content["effect"])],
        speed,
        level,
        background,
        background_level,
        tuple((fill, tuple(indices)) for fill, indices in groups.items()),
        code,
    )


def _palette(content: Mapping[str, Any], model: Resolved, speed: int, code: int) -> intents.PaletteDiy:
    palette = model.palette
    if palette is None:
        raise EffectError(f"{model.sku} has no palette authoring specification")
    kind = content["kind"]
    raw: Sequence[Any]
    if kind == PALETTE_KIND:
        if "effects" in content:
            raise EffectError("single palette effects do not take an effects list")
        combined, raw = False, (content,)
    elif kind == PALETTE_COMBINED_KIND:
        effects = content.get("effects")
        if not isinstance(effects, Sequence) or isinstance(effects, str):
            raise EffectError("combined palette effects need an effects sequence")
        combined, raw = True, effects
    else:
        raise EffectError("palette content has an unknown kind")
    maximum = palette.combined_max if combined else 1
    if not isinstance(raw, Sequence) or not 1 <= len(raw) <= maximum:
        raise EffectError(f"Multi must contain 1 to {maximum} effects")
    if palette.encode is not None:
        design = palette.encode(content, raw)
        return intents.PaletteDiy(design.pairs, speed, design.palette, combined, code, own_body=design.body)
    families = {family.code: family for family in palette.families}
    pairs = []
    for pair in raw:
        family_code = pair.get("family") if isinstance(pair, Mapping) else None
        family = families.get(family_code) if type(family_code) is int else None
        style = pair.get("style") if isinstance(pair, Mapping) else None
        styles = {option.code for option in family.substyles} if family else set()
        if family is None or type(style) is not int or style not in styles or (combined and not family.supports_multi):
            raise EffectError(f"effect {family_code}/{style} is not in the catalogue")
        pairs.append((family.code, int(style)))
    colours_raw = content.get("palette")
    palette_min, palette_max = palette.colour_bounds(tuple(pairs))
    if not isinstance(colours_raw, Sequence) or not palette_min <= len(colours_raw) <= palette_max:
        raise EffectError(f"palette must contain {palette_min} to {palette_max} colours")
    colours = tuple(rgb(colour, "palette colour") for colour in colours_raw)
    selected_family = families[pairs[0][0]]
    own = selected_family if isinstance(selected_family, OwnPaletteFamily) else None
    if extra := content.keys() - _PALETTE_CONTENT - (own.controls if own else frozenset()):
        raise EffectError(f"this palette effect has no {', '.join(sorted(extra)).replace('_', ' ')}")
    if combined and palette.own_body(tuple(pairs)):
        raise EffectError("this palette family cannot be combined")
    if own:
        body = own.body(pairs[0][1], speed, colours, content)
        return intents.PaletteDiy(tuple(pairs), speed, colours, False, code, own_body=body)
    return intents.PaletteDiy(tuple(pairs), speed, colours, combined, code)


def _music(content: Mapping[str, Any], model: Resolved) -> intents.MusicIntent:
    # Content is compiled before identity is known; any identity's mode names it, and frames use the lamp's own.
    menus = [menu for variant in model.product.variants if (menu := bind_music(variant, lights=model.lights))]
    modes = [mode for menu in menus for mode in menu.modes if mode.slug == content.get("mode")]
    if not modes:
        raise EffectError(f"unknown music mode {content.get('mode')!r}")
    lowest = min(menu.sensitivity_min for menu in menus)
    sensitivity = integer(content, "sensitivity", lowest, max(menu.sensitivity_max for menu in menus))
    errors = []
    for mode in modes:
        try:
            return _music_for_mode(content, mode, sensitivity)
        except EffectError as error:
            errors.append(error)
    raise errors[0]


def _part_palettes(
    content: Mapping[str, Any],
    mode: MusicMode,
    parameters: Mapping[str, Any],
    shared: tuple[Rgb, ...] | None,
) -> tuple[tuple[str, tuple[Rgb, ...]], ...]:
    raw = content.get("part_palettes", {})
    if not mode.parts:
        if "part_palettes" in content:
            raise EffectError("part palettes require music with separate parts")
        return ()
    if not isinstance(raw, Mapping) or raw.keys() - mode.parts.keys():
        raise EffectError("invalid music palette targets")
    result = []
    for target, choices in mode.parts.items():
        selected = parameters.get(target, mode.parameters[target].default)
        child = next(choice for choice in choices if choice.slug == selected)
        values = raw.get(target, shared)
        if values is None and target not in raw:
            continue
        if not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
            raise EffectError(f"invalid {target} music palette")
        try:
            check_music_palette(child, values)
        except ValueError as error:
            raise EffectError(f"{target}: {error}") from error
        if target in raw:
            result.append((target, tuple(rgb(value, "music palette colour") for value in values)))
    return tuple(result)


def _music_for_mode(content: Mapping[str, Any], mode: MusicMode, sensitivity: int) -> intents.MusicIntent:
    calm = content.get("calm")
    if calm is not None and not isinstance(calm, bool):
        raise EffectError("calm must be true, false or null")
    if calm is not None and not mode.supports_calm:
        raise EffectError(f"{mode.slug} has no calm style")
    colour = None if content.get("colour") is None else rgb(content.get("colour"), "music colour")
    if colour is not None and "specified" not in mode.colour_modes:
        raise EffectError(f"{mode.slug} has no fixed colour")
    target = content.get("colour_target")
    if target is not None:
        if not isinstance(target, str) or target not in mode.colour_targets:
            raise EffectError(f"{mode.slug} has no colour target {target!r}")
        if colour is None:
            raise EffectError("a music colour target needs a fixed colour")
    palette_raw = content.get("palette")
    palette = None
    if palette_raw is not None:
        if not isinstance(palette_raw, Sequence) or isinstance(palette_raw, (str, bytes)):
            raise EffectError("music palette must be a sequence of colours")
        try:
            check_music_palette(mode, palette_raw)
        except ValueError as error:
            raise EffectError(str(error)) from error
        palette = tuple(rgb(value, "music palette colour") for value in palette_raw)
    parameters = content.get("parameters", {})
    if not isinstance(parameters, Mapping):
        raise EffectError("music parameters must be a mapping")
    try:
        checked = check_music_parameters(mode.slug, mode.parameters, parameters)
    except ValueError as error:
        raise EffectError(str(error)) from error
    return intents.MusicIntent(
        mode.slug,
        sensitivity,
        calm,
        colour,
        palette,
        tuple(checked.items()),
        auto_colour="colour" in content and content["colour"] is None,
        colour_target=target,
        whole_colour=target is None,
        part_palettes=_part_palettes(content, mode, checked, palette),
    )


def _capture_mode(model: Resolved, video: Video, capture: object) -> object:
    if (offered := video.contract.captures) is None:
        raise EffectError(f"{model.sku} has no video capture mode")
    options = dict(offered.choices)
    if not isinstance(capture, str) or capture not in options:
        raise EffectError(f"{model.sku} does not support video capture mode {capture!r}")
    return options[capture]


def _blank_policy(content: Mapping[str, Any], choices: BlankScreenTimerChoices | None) -> BlankScreenPolicy | None:
    if not any(content.get(key) is not None for key in _BLANK_POLICY):
        return None
    if content.get("blank_screen") is None:
        raise EffectError("a blank-screen policy needs blank_screen")
    if choices is None:
        raise EffectError("this lamp has no blank-screen timers")
    detection, low, same = _BLANK_POLICY
    codes = [offered.code for offered in choices.detections]
    policy = BlankScreenPolicy(
        integer(content, detection, min(codes), max(codes)),
        integer(content, low, 0, _SECONDS_MAX),
        integer(content, same, 0, _SECONDS_MAX),
    )
    if policy.detection not in codes:
        raise EffectError(f"{detection} is not an offered detection")
    if policy.low_brightness_seconds not in choices.low_brightness:
        raise EffectError(f"{low} is not an offered duration")
    if policy.same_tone_seconds not in choices.same_tone:
        raise EffectError(f"{same} is not an offered duration")
    return policy


def _own_settings(content: Mapping[str, Any], video: Video) -> list[intents.VideoSettingIntent]:
    settings: list[intents.VideoSettingIntent] = []
    for control in video.controls:
        given = [content.get(item.key) for item in control.fields]
        if all(value is None for value in given):
            continue
        if None in given:
            raise EffectError(f"{control.label} needs all its settings")
        values = tuple(
            integer(content, item.key, item.minimum, item.maximum)
            if isinstance(item, VideoNumber)
            else _flag(content, item.key)
            for item in control.fields
        )
        settings.append(intents.VideoRegister(control.read, values[0] if len(values) == 1 else values))
    return settings


def _video_blank_policy(content: Mapping[str, Any], blank: BlankScreenControl | None) -> BlankScreenPolicy | None:
    if blank is None or blank.delay is None:
        return _blank_policy(content, None if blank is None else blank.timers)
    if any(content.get(key) is not None for key in _BLANK_POLICY):
        raise EffectError("this blank screen takes a single delay")
    if content.get(blank.delay.key) is None:
        return None
    if content.get("blank_screen") is None:
        raise EffectError("a blank-screen delay needs blank_screen")
    seconds = integer(content, blank.delay.key, blank.delay.minimum, blank.delay.maximum)
    if not blank.delay.accepts(seconds):
        raise EffectError(f"{blank.delay.key} must be one of {', '.join(map(str, blank.delay.choices))}")
    return replace(blank.policy, low_brightness_seconds=seconds)


def _video_zones(levels: object, limits: Slider | None) -> tuple[int | None, ...] | None:
    if levels is None or levels == {}:
        return None
    if not isinstance(levels, Mapping):
        raise EffectError("relative brightness must give a level for each zone")
    if any(zone not in VIDEO_ZONES for zone in levels):
        raise EffectError("relative brightness contains an unknown zone")
    if limits is None:
        raise EffectError("this light does not support relative brightness")
    return tuple(integer(levels, zone, limits.low, limits.high) if zone in levels else None for zone in VIDEO_ZONES)


def _video(content: Mapping[str, Any], model: Resolved) -> intents.VideoIntent:
    """A profile's settings; which ones the lamp takes depends on identity, so frames refuse the rest."""
    video = model.video
    if video is None or content.get("mode") not in {mode.slug for mode in video.modes}:
        raise EffectError(f"unknown video mode {content.get('mode')!r}")
    allowed = _ALLOWED_VIDEO_KEYS | {item.key for control in video.controls for item in control.fields}
    if video.blank_screen is not None and video.blank_screen.delay is not None:
        allowed |= {video.blank_screen.delay.key}
    unknown = sorted(key for key in content if key not in allowed and content[key] is not None)
    if unknown:
        raise EffectError(f"{model.sku} has no video setting {', '.join(unknown)}")
    given: dict[str, Any] = {}
    if content.get("full_screen") is not None:
        given["whole_screen"] = _flag(content, "full_screen")
    if (capture := content.get("capture_mode")) is not None:
        given["capture"] = _capture_mode(model, video, capture)
    if content.get("saturation") is not None:
        given["saturation"] = integer(content, "saturation", *video.contract.levels)
    if content.get("sound_effects") is not None:
        given["sound_effects"] = _flag(content, "sound_effects")
    if content.get("sound_effects_softness") is not None:
        given["softness"] = integer(content, "sound_effects_softness", *video.contract.levels)
    zones = _video_zones(content.get("relative_brightness"), video.edge_editor)
    blank = None if content.get("blank_screen") is None else _flag(content, "blank_screen")
    policy = _video_blank_policy(content, video.blank_screen)
    settings = _own_settings(content, video)
    if content.get("white_balance_position") is not None:
        if video.white_balance is None or not video.white_balance.adjustable:
            raise EffectError("this light does not support manual white balance")
        positions = video.white_balance.positions
        settings.append(
            intents.WhiteBalance(integer(content, "white_balance_position", positions.start, positions.stop - 1))
        )
    if zones is not None:
        if video.inline_zones:
            given["zones"] = zones
        else:
            settings.append(intents.EdgeBrightness(zones))
    if blank is not None:
        settings.append(intents.BlankScreen(blank, policy))
    if content.get("whole_relative_brightness") is not None:
        limits = video.contract.brightness or video.whole_brightness
        if limits is None:
            raise EffectError("this light does not support whole-strip video brightness")
        level = integer(content, "whole_relative_brightness", limits.low, limits.high)
        if video.contract.brightness is not None:
            given["brightness"] = level
        else:
            settings.append(intents.WholeRelativeBrightness(level))
    if content.get("black_border") is not None:
        settings.append(intents.BlackBorder(_flag(content, "black_border")))
    return intents.VideoIntent(content["mode"], **given, settings=tuple(settings))


def _flag(raw: Mapping[str, Any], key: str) -> bool:
    value = raw[key]
    if not isinstance(value, bool):
        raise EffectError(f"{key} must be true or false")
    return value


def _advanced(
    model: Resolved, content: Mapping[str, Any], diy_code: int | None, *, draft: bool
) -> intents.LayeredEffect:
    route = model.effects.get(EffectKind.LAYERED)
    if route is None:
        raise EffectError(f"{model.sku} cannot run layered effects")
    content_code = content.get("preset_id")
    preset = next((p for p in model.layered_presets if p.preset_id == content_code), None)
    if content_code is not None and preset is None:
        raise EffectError("layered effects need one of the model's preset identifiers")
    if model.segments < 1 and (model.lights is None or model.lights < 1):
        raise EffectError("advanced effects need light geometry")
    scene_code = None if preset is None else preset.scene_code
    if draft and preset is not None and preset.editor_scene_code is not None:
        scene_code = preset.editor_scene_code
    code = scene_code if scene_code is not None else _diy_code(model, route, diy_code)
    template = "template" in content
    if template:
        records = _template_layers(model, preset, content)
    else:
        layers = content.get("layers")
        if not isinstance(layers, Sequence) or not layers:
            raise EffectError("advanced effects need layers")
        records = [scenes.layer_from_content(layer) for layer in layers]
        source = [] if preset is None else _records(preset.layers)
        template = preset is not None and records == source
        if not template:
            limits = None if model.layer_limits is None else model.layer_limits.effects
            _check_layers(records, limits, source, colours=0 if preset is None else preset.editor.most_colours)
    if preset is None and route.authored_brightness_algorithm is not None:
        records = [scenes.with_brightness_algorithm(record, route.authored_brightness_algorithm) for record in records]
    return intents.LayeredEffect(
        tuple(records),
        code,
        scene_code is not None,
        reply=preset.reply if preset and preset.reply else route.upload_reply,
    )


def _records(layers: Sequence[LayeredLayerSpec]) -> list[Layer]:
    return [scenes.layer_from_content(preset_layer_content(layer)) for layer in layers]


def _template_layers(model: Resolved, preset: LayeredPreset | None, content: Mapping[str, Any]) -> list[Layer]:
    """The layers a template's saved settings make on this lamp."""
    template = content["template"]
    if preset is None or not isinstance(template, Mapping) or template.get("name") != preset.name:
        raise EffectError(f"{model.sku} does not offer this template")
    if content.get("layers"):
        raise EffectError("a template carries its settings, not its layers")
    return _records(preset.editor.layers(template.get("settings")))


def _check_layers(
    layers: Sequence[Layer], limits: LayerCounts | None, source: Sequence[Layer] = (), *, colours: int = 0
) -> None:
    """Hold edited layers to the lamp's limits, or to what their template allows if that is more."""
    if limits is None:
        raise EffectError("this lamp states no limits for these layers")
    most = max(limits.layers, len(source))
    if len(layers) > most:
        raise EffectError(f"layered effects have at most {most} layers")
    most = max(limits.colours, colours, *(len(layer.palette) for layer in source))
    if any(len(layer.palette) > most for layer in layers):
        raise EffectError(f"each layer has at most {most} colours")
    most = max(limits.brightness_patterns, *(len(layer.brightness) for layer in source), 0)
    if any(len(layer.brightness) > most for layer in layers):
        raise EffectError(f"each layer has at most {most} brightness patterns")


def _scene(model: Resolved, content: Mapping[str, Any], *, editable: bool) -> intents.Scene:
    """A saved scene runs at its saved speed option, with edited payload bytes when the kind is editable."""
    template = content.get("template")
    if model.scenes is None or not isinstance(template, Mapping):
        raise EffectError("a saved scene names its catalogue entry")
    found = _saved_scene(model.scenes.by_name, template)
    if found is None or not model.scenes.accepts(found[1]):
        raise EffectError("the saved scene is not in this lamp's catalogue")
    speed = content.get("speed_index")
    if speed is not None and (not isinstance(speed, int) or not found[1].accepts_speed(speed)):
        raise EffectError("scene speed index is outside its catalogue range")
    colour = _scene_colour(model, content, found[1])
    body = (
        scenes.encode(model, content, found[1])
        if editable
        else scenes.turned(model, found[1], content.get("direction"))
    )
    if content["kind"] == SCENE_LAYERED_KIND:
        limits = None if model.layer_limits is None else model.layer_limits.scenes
        _check_layers([scenes.layer_from_content(layer) for layer in content["layers"]], limits)
    return intents.Scene(found[0], speed, body, colour)


def _scene_colour(model: Resolved, content: Mapping[str, Any], scene: Scene) -> int | None:
    """The hue turn the content runs at; None: the lamp offers none on this scene.  Content that names none runs at
    the lamp's start, not at the saved default's."""
    colour = content.get("colour_offset")
    if model.scene_recolour(scene) is None:
        if colour is not None:
            raise EffectError("the scene offers no colour shift")
        return None
    assert model.scenes is not None and model.scenes.recolouring is not None
    offered = model.scenes.recolouring
    if colour is None:
        return offered.start
    if type(colour) is not int or colour not in offered.offsets:
        raise EffectError("the scene does not offer this colour shift")
    return colour


def _saved_scene(own: Mapping[str, Scene], template: Mapping[str, Any]) -> tuple[str, Scene] | None:
    """The one scene in this lamp's catalogue that a saved item names."""
    ids = (template.get("scene_id"), template.get("effect_id"))
    found = [(key, scene) for key, scene in own.items() if scene.template == ids]
    return found[0] if len(found) == 1 else None


def _scene_groups(model: Resolved, content: Mapping[str, Any], diy_code: int | None) -> intents.SceneGroups:
    if model.scene_grouping is None or model.scenes is None:
        raise EffectError(f"{model.sku} does not support scene groups")
    if not model.scene_groups:
        raise EffectError("scene groups require a fresh layout")
    if diy_code is not None:
        raise EffectError("scene groups do not use DIY destinations")
    assignments = content.get("assignments")
    if not isinstance(assignments, list) or len(assignments) != len(model.scene_groups):
        raise EffectError("assign one scene to every observed group")
    keys = []
    for assignment in assignments:
        if not isinstance(assignment, Mapping) or any(
            type(assignment.get(key)) is not int for key in ("scene_id", "effect_id")
        ):
            raise EffectError("a scene group assignment names a catalogue scene")
        found = _saved_scene(model.scenes.by_name, assignment)
        if found is None or not model.scene_grouping.accepts(model.scenes, found[1]):
            raise EffectError("the assigned scene cannot run on this lamp's scene groups")
        keys.append(found[0])
    return intents.SceneGroups(tuple(keys))


def _native(model: Resolved, content: Mapping[str, Any], diy_code: int | None) -> intents.NativeEffect | intents.Scene:
    template = content.get("template")
    body = native.decode(model, content, scene=template is not None)
    family = int(content["family"])
    scene = template is not None
    kind = None if scene else intents.effect_kind(intents.NativeEffect(body, 0, family))
    route = model.effects.get(kind) if kind is not None else None
    code = 0 if scene else _diy_code(model, route, diy_code)
    speeds: tuple[int, ...] = ()
    colour: int | None = None
    speed = content.get("speed_index")
    if speed is not None and (not isinstance(speed, int) or isinstance(speed, bool)):
        raise EffectError("a native scene speed index must be an integer")
    if not scene and speed is not None:
        raise EffectError("a native speed index needs a catalogue scene")
    if scene:
        if diy_code is not None:
            raise EffectError("native scenes do not take a DIY destination")
        if not isinstance(template, Mapping) or model.scenes is None:
            raise EffectError("native scene identity belongs to another catalogue")
        saved = _saved_scene(model.scenes.by_name, template)
        if saved is None:
            raise EffectError("native scene identity is not in the catalogue")
        key, found = saved
        if found.native_family != content["family"] or not model.scenes.accepts(found):
            raise EffectError("native scene identity is not in the catalogue")
        code = found.code
        colour = _scene_colour(model, content, found)
        if speed is not None:
            index = integer(content, "speed_index", 0, found.speed_options - 1)
            speeds = tuple(found.native_speeds[index])
        if model.scenes.by_selector(found) and found.param == model.native_families[family].to_catalogue(body.upload()):
            return intents.Scene(key, colour=colour)
    return intents.NativeEffect(body, code, family, scene, speeds, colour=colour)


def _segment_colour(model: Resolved, value: object, scale: int) -> Rgb | intents.BulbColours:
    def scaled(colour: object) -> Rgb:
        red, green, blue = rgb(colour, "static RGB segment")
        return (red * scale + 50) // 100, (green * scale + 50) // 100, (blue * scale + 50) // 100

    if not isinstance(value, Sequence) or not value or not isinstance(value[0], Sequence):
        return scaled(value)
    if not (bulbs := model.settable_colour.bulbs):
        raise EffectError(f"{model.sku} takes one colour for each segment")
    if len(value) != len(bulbs.zones):
        raise EffectError(f"a bulb needs one colour or {len(bulbs.zones)}")
    colours = tuple(map(scaled, value))
    return colours[0] if len(set(colours)) == 1 else colours


def _static_rgb(content: Mapping[str, Any], model: Resolved) -> intents.SegmentColour:
    if Capability.SEGMENT_RGB not in model.capabilities:
        raise EffectError(f"{model.sku} cannot render static RGB segments")
    segments = content.get("segments")
    if not isinstance(segments, Sequence) or len(segments) != model.segments:
        raise EffectError(f"static RGB needs {model.segments} segments")
    scale = integer(content, "rgb_scale", 0, 100)
    groups: dict[Rgb | intents.BulbColours, list[int]] = {}
    for index, value in enumerate(segments, 1):
        if value is not None:
            groups.setdefault(_segment_colour(model, value, scale), []).append(index)
    if not groups:
        raise EffectError("static RGB needs at least one segment")
    return intents.SegmentColour(tuple((tuple(indices), colour) for colour, indices in groups.items()))


def _diy_code(model: Resolved, route: EffectRoute | None, supplied: int | None) -> int:
    if route is None:
        raise EffectError(f"{model.sku} has no upload route for this effect")
    if route.fixed_code is not None:
        if supplied not in (None, 0, route.fixed_code):
            raise EffectError(f"{model.sku} runs this effect only from code {route.fixed_code}")
        return route.fixed_code
    if route.destination_range is not None:
        try:
            return route.destination(supplied)
        except ValueError as err:
            raise EffectError(f"{model.sku} {err}") from err
    code = supplied if supplied is not None else route.default_code
    if code is None or isinstance(code, bool) or not 0 <= code <= _DIY_CODE_MAX:
        raise EffectError(f"DIY code must be an integer from 0 to {_DIY_CODE_MAX}")
    return code
