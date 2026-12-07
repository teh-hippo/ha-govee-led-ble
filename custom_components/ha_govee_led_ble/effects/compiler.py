"""Saved-effect content to one runtime intent, checked against the model's Studio facts."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from ..models.catalogue import Scene, scenes, studio
from ..models.vocab import BlankScreenPolicy, Model, outcomes
from ..protocol.converters import PERCENT_MAX
from ..protocol.frame import SharedValues, pack, parse
from ..protocol.writers.effect_bodies import FULL_WIDTH_TENTHS, EffectBodies, Layer, Movement
from ..runtime import intents
from . import native
from .content import PALETTE_DIY_KIND, VIDEO_KIND, EffectError, integer, rgb

COMPILER_VERSION = 14
_BYTE_MAX = 0xFF
_NIBBLE_MAX = 0x0F
_DIRECTION_MAX = 3  # movement_flags.direction is two bits
_DIY_CODE_MAX = 0xFFFF  # DIY codes travel as two bytes
_SECONDS_MAX = 0xFFFF  # blank-screen delays travel as two bytes
_BLANK_DETECTIONS = (1, 2)  # low brightness, same tone
_BLANK_POLICY = (
    "blank_screen_detection",
    "blank_screen_low_brightness_duration_seconds",
    "blank_screen_same_tone_duration_seconds",
)
# Settings other camera and HDMI lamps take; a profile carrying one cannot run on a model without them.
_OTHER_VIDEO_SETTINGS = (
    *("white_balance_value", "blank_screen_duration_seconds", "video_sensitivity", "hdmi_input", "hdmi_box_light"),
    *("hdmi_box_brightness", "hdmi_box_automatic", "hdmi_box_effect", "color_calibration"),
    *("whole_relative_brightness", "black_border", "hdr_enabled", "hdr_contrast"),
)


@dataclass(frozen=True)
class Compiled:
    intent: intents.Intent
    kind: str
    target_mode: str  # the colour mode the device reports once the effect runs
    code: int | None  # DIY or scene code the mode reply carries; None for music

    @property
    def signature(self) -> str:
        """What the lamp reports once the effect runs. Music is named by its mode, as earlier records name it: the
        code that mode reports differs between command languages."""
        if isinstance(self.intent, intents.MusicIntent):
            return music_signature(self.intent.mode)
        return f"{self.target_mode}:{self.code}"


def music_signature(mode: str) -> str:
    return f"music:{mode}"


def reported_signatures(model: Model, mode: tuple[str, int | None]) -> set[str]:
    """The signatures a compiled effect has that leaves the lamp reporting this mode: music by the name of each mode
    this lamp reports by that code."""
    if mode[0] == "music" and model.music is not None:
        return {music_signature(m.slug) for m in model.music.modes if m.code == mode[1]}
    return {f"{mode[0]}:{mode[1]}"}


def facts(model: Model) -> dict[str, Any]:
    data = studio(model.folder)
    if data is None:
        raise EffectError(f"{model.sku} has no Effect Studio")
    return data


def compile_content(model: Model, content: Mapping[str, Any], diy_code: int | None = None) -> Compiled:
    """The content as the model runs it; the record expects what the effect's route starts, where it has one."""
    compiled = _compile(model, content, diy_code)
    if (start := intents.started(model, compiled.intent)) is None:
        return compiled
    mode, code = start
    return replace(compiled, target_mode=mode, code=code)


def _compile(model: Model, content: Mapping[str, Any], diy_code: int | None) -> Compiled:
    data = facts(model)
    catalogue = data["catalogue"]
    kind = content["kind"]
    if not any(flow["content_kind"] == kind for flow in catalogue["workflows"]):
        raise EffectError(f"{model.sku} cannot run {kind} effects")
    limits = catalogue["limits"]
    if kind in data["diy_selectors"]:
        code = data["diy_selectors"][kind] if diy_code is None else diy_code
        if not 0 <= code <= _DIY_CODE_MAX:
            raise EffectError(f"DIY code must be an integer from 0 to {_DIY_CODE_MAX}")
        speed = integer(content, "speed", limits["speed_min"], limits["speed_max"])
        if "segments" in content:
            return Compiled(_paint(content, catalogue, model, speed, code), kind, "diy", code)
        return Compiled(_palette(content, catalogue, speed, code), kind, "diy", code)
    if kind == PALETTE_DIY_KIND:  # written to a DIY destination the user chooses, not a fixed selector
        low, high = catalogue["diy_destination_min"], catalogue["diy_destination_max"]
        if diy_code is None or not low <= diy_code <= high:
            raise EffectError(f"{model.sku} palette DIY needs a DIY destination from {low} to {high}")
        speed = integer(content, "speed", limits["speed_min"], limits["speed_max"])
        return Compiled(_palette(content, catalogue, speed, diy_code), kind, "diy", diy_code)
    if kind == "native_effect":
        return _native(model, content, data, diy_code)
    if kind == "scene_builtin":
        return _builtin_scene(model, content)
    if kind == "music_profile":
        return Compiled(_music(content, model, limits), kind, "music", None)
    if kind == "advanced":
        return _advanced(content, catalogue)
    if kind == VIDEO_KIND:
        intent = _video(content, model, catalogue["video_controls"])
        return Compiled(intent, kind, "video", intents.video_source(model, intent.mode))
    raise EffectError(f"{kind} effects cannot be applied by this release")


def _paint(content: Mapping[str, Any], catalogue: Mapping[str, Any], model: Model, speed: int, code: int) -> Any:
    names = {effect["id"] for effect in catalogue["painted_effects"]}
    if content.get("effect") not in names:
        raise EffectError(f"unknown painted effect {content.get('effect')!r}")
    level = integer(content, "brightness", catalogue["limits"]["brightness_min"], catalogue["limits"]["brightness_max"])
    segments = content.get("segments")
    if not isinstance(segments, Sequence) or len(segments) != model.commands.segments:
        raise EffectError(f"painted effects need {model.commands.segments} segments")
    groups: dict[tuple[int, int, int], list[int]] = {}
    for index, colour in enumerate(segments):
        if colour is not None:
            groups.setdefault(rgb(colour, "painted segment"), []).append(index)
    background = rgb(content.get("background", [0, 0, 0]), "painted background")
    return intents.PaintDiy(
        int(EffectBodies.PaintEffect[content["effect"]]),
        speed,
        level,
        background,
        tuple((fill, tuple(indices)) for fill, indices in groups.items()),
        code,
    )


def _palette(content: Mapping[str, Any], catalogue: Mapping[str, Any], speed: int, code: int) -> Any:
    limits = catalogue["limits"]
    combined = "effects" in content
    raw = content["effects"] if combined else [content]
    if not isinstance(raw, Sequence) or not 1 <= len(raw) <= (limits["multi_max"] if combined else 1):
        raise EffectError(f"Multi must contain 1 to {limits['multi_max']} effects")
    families = {effect["family"]: effect for effect in catalogue["effects"]}
    pairs = []
    for pair in raw:
        family = families.get(pair.get("family"))
        variants = {variation["variant"] for variation in family["variations"]} if family else set()
        if family is None or pair.get("variant") not in variants or (combined and not family["supports_multi"]):
            raise EffectError(f"effect {pair.get('family')}/{pair.get('variant')} is not in the catalogue")
        pairs.append((family["family"], int(pair["variant"])))
    palette = content.get("palette")
    maximum = min((families[f].get("palette_max", limits["palette_max"]) for f, _v in pairs), default=0)
    if not isinstance(palette, Sequence) or not limits["palette_min"] <= len(palette) <= maximum:
        raise EffectError(f"palette must contain {limits['palette_min']} to {maximum} colours")
    colours = tuple(rgb(colour, "palette colour") for colour in palette)
    return intents.PaletteDiy(tuple(pairs), speed, colours, combined, code)


def _music(content: Mapping[str, Any], model: Model, limits: Mapping[str, Any]) -> Any:
    # Content is compiled before identity is known; any identity's mode names it, and frames use the lamp's own.
    slugs = {mode.slug for resolved in outcomes(model) if resolved.music for mode in resolved.music.modes}
    if content.get("mode") not in slugs:
        raise EffectError(f"unknown music mode {content.get('mode')!r}")
    sensitivity = integer(content, "sensitivity", limits["music_sensitivity_min"], limits["music_sensitivity_max"])
    # shortcut: only the default companion body is built; edited music parameters need the music body writer.
    if content.get("parameters") or content.get("colour") is not None or content.get("palette") or content.get("zones"):
        raise EffectError("edited music settings cannot be applied by this release")
    return intents.MusicIntent(content["mode"], sensitivity)


def _video(content: Mapping[str, Any], model: Model, controls: Mapping[str, Any]) -> intents.VideoIntent:
    """A profile's settings; which ones the lamp takes depends on identity, so frames refuse the rest."""
    video = model.video
    if video is None or content.get("mode") not in {mode.slug for mode in video.modes}:
        raise EffectError(f"unknown video mode {content.get('mode')!r}")
    if other := [key for key in _OTHER_VIDEO_SETTINGS if content.get(key) is not None]:
        raise EffectError(f"{model.sku} has no video setting {', '.join(other)}")
    given: dict[str, Any] = {}
    if content.get("full_screen") is not None:
        given["whole_screen"] = _flag(content, "full_screen")
    if content.get("saturation") is not None:
        given["saturation"] = integer(content, "saturation", controls["saturation_min"], PERCENT_MAX)
    if content.get("sound_effects") is not None:
        given["sound_effects"] = _flag(content, "sound_effects")
    if content.get("sound_effects_softness") is not None:
        softness = (controls["softness_min"], controls["softness_max"])
        given["softness"] = integer(content, "sound_effects_softness", *softness)
    position = None
    if content.get("white_balance_position") is not None:
        scale = controls["white_balance"]
        position = integer(content, "white_balance_position", scale["minimum"], scale["maximum"])
    edges = None
    if (levels := content.get("relative_brightness")) is not None:
        if not isinstance(levels, Mapping):
            raise EffectError("relative brightness must give a level for each edge")
        edges = tuple(integer(levels, edge, 0, PERCENT_MAX) for edge in video.edges)
    blank = None if content.get("blank_screen") is None else _flag(content, "blank_screen")
    policy = None
    if any(content.get(key) is not None for key in _BLANK_POLICY):
        if blank is None:
            raise EffectError("a blank-screen policy needs blank_screen")
        detection, low, same = _BLANK_POLICY
        policy = BlankScreenPolicy(
            integer(content, detection, min(_BLANK_DETECTIONS), max(_BLANK_DETECTIONS)),
            integer(content, low, 0, _SECONDS_MAX),
            integer(content, same, 0, _SECONDS_MAX),
        )
    settings: list[intents.VideoSettingIntent] = []
    if position is not None:
        settings.append(intents.WhiteBalance(position))
    if edges is not None:
        settings.append(intents.EdgeBrightness(edges))
    if blank is not None:
        settings.append(intents.BlankScreen(blank, policy))
    return intents.VideoIntent(content["mode"], **given, settings=tuple(settings))


def _flag(raw: Mapping[str, Any], key: str) -> bool:
    value = raw[key]
    if not isinstance(value, bool):
        raise EffectError(f"{key} must be true or false")
    return value


def _advanced(content: Mapping[str, Any], catalogue: Mapping[str, Any]) -> Compiled:
    codes = {t["content"].get("native_diy") for t in catalogue["templates"] if t["content"]["kind"] == "advanced"}
    code = content.get("native_diy")
    if code is None or code not in codes:
        raise EffectError("advanced effects need one of the model's DIY scene codes")
    layers = content.get("layers")
    if not isinstance(layers, Sequence) or not layers:
        raise EffectError("advanced effects need layers")
    return Compiled(intents.LayeredEffect(tuple(_layer(layer) for layer in layers), code), "advanced", "scene", code)


def _byte(raw: Mapping[str, Any], key: str, high: int = _BYTE_MAX) -> int:
    return integer(raw, key, 0, high)


def _layer(raw: Mapping[str, Any]) -> Layer:
    try:
        area, selection, distribution = raw["area"], raw["selection"], raw["distribution"]
        return Layer(
            applied_area=pack(
                SharedValues.AppliedArea,
                0,
                width_tenths=_byte(area, "width_tenths", FULL_WIDTH_TENTHS),
                start_tenths=_byte(area, "start_tenths", _NIBBLE_MAX),
            ),
            select_type=_byte(selection, "type", max(SharedValues.SelectType)),
            select_params=(_byte(selection, "param_1"), _byte(selection, "param_2")),
            layer_flags=pack(
                SharedValues.LayerFlags,
                _byte(raw, "unknown_flags"),
                brightness_gradient=raw["brightness_gradient"] is True,
            ),
            brightness=tuple(
                (
                    _byte(p, "scope_high"),
                    _byte(p, "scope_low"),
                    _byte(p, "order", max(SharedValues.BrightnessOrder)),
                    _byte(p, "change_speed"),
                    _byte(p, "brightest_retention"),
                    _byte(p, "darkest_retention"),
                )
                for p in raw["brightness_patterns"]
            ),
            distribution=pack(
                SharedValues.Distribution,
                _extensions(distribution),
                backwards=distribution["backwards"] is True,
                method=_byte(distribution, "method", _NIBBLE_MAX),
            ),
            colour_speed=_byte(raw, "colour_speed"),
            colour_retention=_byte(raw, "colour_retention"),
            palette=tuple(rgb(colour, "layer colour") for colour in raw["palette"]),
            movements=(_movement(raw["selected_movement"]), _movement(raw["overall_movement"])),
            priority=_byte(raw, "priority"),
            excess=bytes.fromhex(raw["excess"]),
        )
    except (KeyError, TypeError, ValueError) as err:
        raise EffectError(f"advanced layer is invalid: {err}") from err


def _extensions(distribution: Mapping[str, Any]) -> int:
    """Distribution bits the document carries apart from direction and method; a set named bit is refused."""
    extensions = _byte(distribution, "extensions") if "extensions" in distribution else 0
    named = parse(SharedValues.Distribution, bytes((extensions,)))
    if named.backwards or named.method:
        raise EffectError("distribution extensions must not set the direction or method")
    return extensions


def _movement(raw: Mapping[str, Any]) -> Movement:
    flags = pack(
        SharedValues.MovementFlags,
        _byte(raw, "unknown_flags"),
        enabled=raw["enabled"] is True,
        enter_exit_effect=raw["enter_exit"] is True,
        direction=_byte(raw, "direction", _DIRECTION_MAX),
    )
    return Movement(flags, _byte(raw, "distance"), _byte(raw, "speed"))


def _builtin_scene(model: Model, content: Mapping[str, Any]) -> Compiled:
    """A saved built-in scene runs as the scene itself, at its saved speed option."""
    template = content.get("template")
    if model.scenes is None or not isinstance(template, Mapping):
        raise EffectError("a saved scene names its catalogue entry")
    found = _saved_scene(model.scenes.by_name.scenes, template)
    if found is None or not model.scenes.accepts(found[1]):
        raise EffectError("the saved scene is not in this lamp's catalogue")
    speed = content.get("speed_index")
    if speed is not None and (not isinstance(speed, int) or isinstance(speed, bool)):
        raise EffectError("a scene speed index must be an integer")
    return Compiled(intents.Scene(found[0], speed), "scene_builtin", "scene", model.scenes.selector(found[1]))


def _saved_scene(own: Mapping[str, Scene], template: Mapping[str, Any]) -> tuple[str, Scene] | None:
    """The lamp's scene a saved one names. Catalogue IDs name one scene whichever model lists it; a scene saved for
    another model whose IDs this lamp does not list is the one scene of this lamp's with the same body."""
    ids = (template.get("scene_id"), template.get("effect_id"))
    found = [(key, scene) for key, scene in own.items() if scene.template == ids]
    sku = template.get("sku")
    if not found and isinstance(sku, str) and sku.isalnum():
        try:
            saved = [scene for scene in scenes(sku.lower()).values() if scene.template == ids and scene.param]
        except OSError, ValueError, KeyError:
            saved = []
        bodies = {(scene.scene_type, scene.param) for scene in saved}
        found = [(key, scene) for key, scene in own.items() if (scene.scene_type, scene.param) in bodies]
    return found[0] if len(found) == 1 else None


def _native(model: Model, content: Mapping[str, Any], data: Mapping[str, Any], diy_code: int | None) -> Compiled:
    template = content.get("template")
    body = native.decode(model, content, data, scene=template is not None)
    family = int(content["family"])
    code = 0 if diy_code is None else diy_code
    if not isinstance(code, int) or isinstance(code, bool) or not 0 <= code <= _DIY_CODE_MAX:
        raise EffectError("native DIY code is outside its range")
    scene = template is not None
    kind = None if scene else intents.effect_kind(intents.NativeEffect(body, code, family))
    route = model.effects.get(kind) if kind is not None else None
    if route is not None and route.code is not None and diy_code not in (None, route.code):
        raise EffectError(f"{model.sku} runs saved native effects only from code {route.code}")
    speeds: tuple[int, ...] = ()
    if not scene and content.get("speed_index") is not None:
        raise EffectError("a native speed index needs a catalogue scene")
    if scene:
        if diy_code is not None:
            raise EffectError("native scenes do not take a DIY destination")
        if not isinstance(template, Mapping) or model.scenes is None:
            raise EffectError("native scene identity belongs to another catalogue")
        saved = _saved_scene(model.scenes.by_name.scenes, template)
        found = None if saved is None else saved[1]
        if found is None or found.native_family != content["family"] or not model.scenes.accepts(found):
            raise EffectError("native scene identity is not in the catalogue")
        code = model.scenes.selector(found)
        if content.get("speed_index") is not None:
            index = integer(content, "speed_index", 0, len(found.native_speeds) - 1)
            speeds = found.native_speeds[index]
    return Compiled(
        intents.NativeEffect(body, code, family, scene, speeds), "native_effect", "scene" if scene else "diy", code
    )
