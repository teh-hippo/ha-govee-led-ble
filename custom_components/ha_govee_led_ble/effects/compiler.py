"""Saved-effect content to one runtime intent, checked against the model's Studio facts."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from hashlib import sha256
from typing import Any

from ..models.catalogue import Scene
from ..models.music import MusicMode, check_music_palette, check_music_parameters
from ..models.vocab import (
    BLUE,
    HDMI_INPUTS,
    HDR_POSITIONS,
    INLINE_VIDEO_ZONES,
    BlankScreenPolicy,
    BlankScreenTimerChoices,
    Capability,
    ChromaticFamily,
    EffectKind,
    EffectRoute,
    Model,
    PaletteFamily,
    PictureStyle,
    Read,
    Recipe,
    Start,
    Video,
    VideoSetting,
    VideoSubmode,
    outcomes,
)
from ..protocol.converters import PERCENT_MAX, Rgb
from ..protocol.writers import dual_section, effect_bodies
from ..protocol.writers.effect_bodies import BulbPalette, BulbSettings, ChromaticSettings, QuantitySelection
from ..protocol.writers.section_palette import Section
from ..runtime import intents
from . import drawing, grouped, matrix_motion, native, optics, scenes, spatial
from .content import (
    LAYERED_KIND,
    MUSIC_KIND,
    NATIVE_KINDS,
    PAINTED_KIND,
    PALETTE_COMBINED_KIND,
    PALETTE_KIND,
    SCENE_BUILTIN_KIND,
    SCENE_GROUPS_KIND,
    STATIC_RGB_KIND,
    VIDEO_KIND,
    EffectError,
    integer,
    rgb,
)

_DIY_CODE_MAX = 0xFFFF  # DIY codes travel as two bytes
_BLOOM_SCENE = 506
_BLOOM_LAYERS = 4
_SECTION_LIMIT = 2
_BULB_COLOURS = 3
_SOURCE_KINDS = frozenset({EffectKind.SOURCE_FADE, EffectKind.SECTION_FADE, EffectKind.RIPPLE_COMPOSE})
_MIN_SOURCE_COLOURS, _MAX_SOURCE_COLOURS = 2, 8
_SECONDS_MAX = 0xFFFF  # blank-screen delays travel as two bytes
_BLANK_DETECTIONS = (1, 2)  # low brightness, same tone
_BLANK_POLICY = (
    "blank_screen_detection",
    "blank_screen_low_brightness_duration_seconds",
    "blank_screen_same_tone_duration_seconds",
)
_BOX_KEYS = ("box_enabled", "box_brightness", "box_automatic", "box_selection")
_CALIBRATION_KEYS = ("calibration_yellow", "calibration_blue", "calibration_purple", "calibration_red")
_HDMI_KEYS = frozenset(
    {"hdmi_input", "video_sensitivity", "blank_screen_duration_seconds", *_BOX_KEYS, *_CALIBRATION_KEYS}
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
        "hdr_contrast",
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


def reported_signatures(model: Model, mode: tuple[str, int | None], *, scene_assignments: object = None) -> set[str]:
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


def content_route(model: Model, content: Mapping[str, Any]) -> EffectRoute | None:
    """The upload route content uses, excluding catalogue scenes that start by their catalogue identity."""
    kind = content.get("kind")
    if not isinstance(kind, str):
        return None
    if kind in _SOURCE_KINDS or kind in (EffectKind.SPATIAL, EffectKind.PROJECTION, EffectKind.DRAWING):
        return model.effects.get(EffectKind(kind))
    uploaded = {
        "grouped": EffectKind.GROUPED,
        PAINTED_KIND: EffectKind.PAINTED,
        PALETTE_KIND: EffectKind.PALETTE,
        PALETTE_COMBINED_KIND: EffectKind.PALETTE_COMBINED,
        LAYERED_KIND: EffectKind.LAYERED,
    }.get(kind)
    if uploaded is not None:
        return model.effects.get(uploaded)
    if kind in NATIVE_KINDS:
        family_id = content.get("family")
        family = model.native_families.get(family_id) if isinstance(family_id, int) else None
        if family is not None and family.body.value == kind and content.get("template") is None:
            return model.effects.get(family.body)
    return None


def automatic_code(model: Model, content: Mapping[str, Any], key: str) -> int | None:
    """The DIY number an effect always uses, derived from its key; the light only needs one to start the upload by."""
    route = content_route(model, content)
    if route is None or route.destination_range is None:
        return None
    low, high = route.destination_range
    return low + int.from_bytes(sha256(key.encode()).digest()[:4]) % (high - low + 1)


def compile_content(
    model: Model, content: Mapping[str, Any], diy_code: int | None = None, *, draft: bool = False
) -> Compiled:
    """The content as the model runs it, with the mode its start leaves the lamp reporting."""
    intent = _compile(model, content, diy_code, draft=draft)
    if (mode := intents.leaves(model, intent)) is None:
        raise EffectError(f"{model.sku} cannot start {content['kind']} effects")
    assignments = intents.group_codes(model, intent) if isinstance(intent, intents.SceneGroups) else ()
    return Compiled(intent, content["kind"], mode, assignments)


def _compile(model: Model, content: Mapping[str, Any], diy_code: int | None, *, draft: bool) -> intents.Intent:
    kind = content["kind"]
    if kind == EffectKind.GROUPED:
        code = _diy_code(model, content_route(model, content), diy_code)
        return _bulb_groups(model, content, code)
    if kind in (EffectKind.SPATIAL, EffectKind.PROJECTION, EffectKind.DRAWING):
        route = content_route(model, content)
        code = _diy_code(model, route, diy_code)
        assert route is not None
        if route.encoding == "projection":
            return intents.AuthoredUpload(EffectKind.PROJECTION, code, optics.encode(content))
        if route.encoding == "matrix_motion":
            return intents.AuthoredUpload(EffectKind.SPATIAL, code, matrix_motion.encode(content))
        if route.encoding in ("coordinates", "raster", "curtain", "bulb"):
            return intents.AuthoredUpload(
                EffectKind.DRAWING, code, drawing.encode(route.encoding, content, model.schema)
            )
        family, payload = spatial.compile_body(model, content)
        return intents.NativeEffect(payload, code, family, spatial=True)
    if kind in _SOURCE_KINDS:
        return _source(model, content, diy_code)
    uploaded = {
        PAINTED_KIND: EffectKind.PAINTED,
        PALETTE_KIND: EffectKind.PALETTE,
        PALETTE_COMBINED_KIND: EffectKind.PALETTE_COMBINED,
    }.get(kind)
    if uploaded is not None:
        route = content_route(model, content)
        if route is None:
            raise EffectError(f"{model.sku} cannot run {kind} effects")
        code = _diy_code(model, route, diy_code)
        low = (
            0
            if uploaded is EffectKind.PAINTED
            else (model.palette.basic_speed_min if uploaded is EffectKind.PALETTE else model.palette.combined_speed_min)
            if model.palette is not None
            else 0
        )
        if uploaded is EffectKind.PALETTE and model.palette:
            for option in model.palette.families:
                if option.code == content.get("family"):
                    low = model.palette.minimum_speed(option)
                    break
        speed = integer(content, "speed", low, route.speed_max)
        if uploaded is EffectKind.PAINTED:
            return _paint(content, model, speed, code)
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
    raise EffectError(f"{kind} effects cannot be applied by this release")


def _source(model: Model, content: Mapping[str, Any], diy_code: int | None) -> intents.SourceEffect:
    kind = EffectKind(content["kind"])
    code = _diy_code(model, model.effects.get(kind), diy_code)
    target = content.get("target")
    if not isinstance(target, str):
        raise EffectError("source effects require a target")
    if kind is EffectKind.RIPPLE_COMPOSE:
        scene = model.scenes.by_name.get(target) if model.scenes else None
        if scene is None or not scene.ripple:
            raise EffectError("a ripple effect requires a combined scene")
        speed = content.get("speed")
        if speed is not None and not scene.accepts_speed(speed):
            raise EffectError("unsupported ripple speed index")
        return intents.SourceEffect(kind, target, code, speed)
    if target not in ({"top", "side"} if kind is EffectKind.SECTION_FADE else {"whole", "side"}):
        raise EffectError("unsupported source fade target")
    palette = content.get("palette")
    if not isinstance(palette, list) or not _MIN_SOURCE_COLOURS <= len(palette) <= _MAX_SOURCE_COLOURS:
        raise EffectError("source fades need two to eight colours")
    return intents.SourceEffect(
        kind,
        target,
        code,
        integer(content, "speed", 1, PERCENT_MAX),
        tuple(rgb(item, "fade colour") for item in palette),
    )


def _paint(content: Mapping[str, Any], model: Model, speed: int, code: int) -> intents.PaintDiy:
    paint = model.paint
    if paint is None:
        raise EffectError(f"{model.sku} has no paint authoring specification")
    names = {style.key: style.code for style in paint.styles}
    if content.get("effect") not in names:
        raise EffectError(f"unknown painted effect {content.get('effect')!r}")
    level = integer(content, "brightness", 0, PERCENT_MAX)
    segments = content.get("segments")
    capacity = model.lights if paint.addressing == "lights" else model.segments
    if not isinstance(capacity, int) or capacity < 1:
        raise EffectError("painted effects need addressing capacity")
    if not isinstance(segments, Sequence) or len(segments) != capacity:
        raise EffectError(f"painted effects need {capacity} {'lights' if paint.addressing == 'lights' else 'segments'}")
    groups: dict[tuple[int, int, int], list[int]] = {}
    for index, colour in enumerate(segments):
        if colour is not None:
            groups.setdefault(rgb(colour, "painted segment"), []).append(
                paint.wire_indices[index] if paint.wire_indices else index
            )
    background = rgb(content.get("background", [0, 0, 0]), "painted background")
    return intents.PaintDiy(
        names[str(content["effect"])],
        speed,
        level,
        background,
        tuple((fill, tuple(indices)) for fill, indices in groups.items()),
        code,
    )


def _section(data: Mapping[str, Any], families: tuple[PaletteFamily, ...], defaults: Mapping[str, Any]) -> Section:
    code = integer(data, "family", 0, 255)
    family = next((item for item in families if item.code == code), None)
    variant = integer(data, "variant", 0, 255)
    if family is None or not any(style.code == variant for style in family.substyles):
        raise EffectError("unknown section palette effect or variant")
    speed = integer(data if "speed" in data else defaults, "speed", 1, 100)
    if family.fixed_speed is not None and speed != family.fixed_speed:
        raise EffectError(f"{family.label} requires speed {family.fixed_speed}")
    colours = data.get("palette", defaults.get("palette"))
    if not isinstance(colours, list) or not family.palette_min <= len(colours) <= family.palette_max:
        raise EffectError("invalid section palette size")
    secondary = data.get("secondary", [])
    low, high = family.secondary_bounds or (0, 0)
    if not isinstance(secondary, list) or not low <= len(secondary) <= high:
        raise EffectError("invalid secondary palette size")
    return Section(
        family.code,
        variant,
        speed,
        tuple(rgb(value, "palette") for value in colours),
        tuple(rgb(value, "secondary") for value in secondary),
    )


def _chromatic_settings(content: Mapping[str, Any], family: ChromaticFamily) -> ChromaticSettings:
    if "enabled" in content and family.switch is None:
        raise EffectError("this bulb effect has no switch")
    enabled = content.get("enabled", family.enabled)
    if not isinstance(enabled, bool):
        raise EffectError("the bulb effect switch must be true or false")
    if "secondary" in content and family.secondary_bounds is None:
        raise EffectError("this bulb effect has no secondary palette")
    background = content.get("secondary", [family.secondary_default or BLUE])
    if not isinstance(background, list) or len(background) != 1:
        raise EffectError("this bulb effect requires one background colour")
    width = integer(content, "line_width", 1, 3) if "line_width" in content else family.width
    return ChromaticSettings(family.effect, family.style, enabled, width, rgb(background[0], "secondary"))


def _bulb_settings(content: Mapping[str, Any], family: PaletteFamily) -> BulbSettings | ChromaticSettings:
    if isinstance(family, ChromaticFamily):
        return _chromatic_settings(content, family)
    effect = BulbPalette.Effect(family.code)
    settings = BulbSettings()
    if effect == BulbPalette.Effect.star_flash:
        secondary = content.get("secondary", [family.secondary_default])
        if not isinstance(secondary, list) or len(secondary) != 1:
            raise EffectError("Star Flash requires one secondary colour")
        return replace(settings, background=rgb(secondary[0], "secondary"))
    if "secondary" in content:
        raise EffectError("this bulb effect has no secondary palette")
    if effect == BulbPalette.Effect.retrace:
        return replace(settings, quantity=integer(content, "quantity", 1, 10)) if "quantity" in content else settings
    if effect == BulbPalette.Effect.spray:
        return replace(
            settings,
            spray_width=integer(content, "spray_width", 1, 5) if "spray_width" in content else settings.spray_width,
            spray_gap=integer(content, "spray_gap", 2, 5) if "spray_gap" in content else settings.spray_gap,
        )
    if effect == BulbPalette.Effect.glimmer:
        return replace(settings, density=integer(content, "density", 0, 2)) if "density" in content else settings
    return replace(settings, direction=integer(content, "direction", 1, 2)) if "direction" in content else settings


def _palette(content: Mapping[str, Any], model: Model, speed: int, code: int) -> intents.PaletteDiy:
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
    maximum = 4 if combined else 1
    if not isinstance(raw, Sequence) or not 1 <= len(raw) <= maximum:
        raise EffectError(f"Multi must contain 1 to {maximum} effects")
    if palette.section_families:
        if len(raw) > _SECTION_LIMIT or not all(isinstance(pair, Mapping) for pair in raw):
            raise EffectError("a section palette takes at most two effects")
        options = palette.section_families if combined else palette.families
        sections = tuple(_section(pair, options, content) for pair in raw)
        keys = tuple((section.family, section.variant) for section in sections)
        return intents.PaletteDiy(keys, speed, sections[0].palette, combined, code, sections=sections)
    families = {family.code: family for family in palette.families}
    pairs = []
    for pair in raw:
        family_code = pair.get("family") if isinstance(pair, Mapping) else None
        family = families.get(family_code) if type(family_code) is int else None
        variant = pair.get("variant") if isinstance(pair, Mapping) else None
        variants = {style.code for style in family.substyles} if family else set()
        if (
            family is None
            or type(variant) is not int
            or variant not in variants
            or (combined and not family.supports_multi)
        ):
            raise EffectError(f"effect {family_code}/{variant} is not in the catalogue")
        pairs.append((family.code, int(variant)))
    colours_raw = content.get("palette")
    palette_min, palette_max = palette.colour_bounds(tuple(pairs))
    if not isinstance(colours_raw, Sequence) or not palette_min <= len(colours_raw) <= palette_max:
        raise EffectError(f"palette must contain {palette_min} to {palette_max} colours")
    colours = tuple(rgb(colour, "palette colour") for colour in colours_raw)
    selected_family = families[pairs[0][0]]
    if "enabled" in content and not isinstance(selected_family, ChromaticFamily):
        raise EffectError("this palette effect has no switch")
    if "line_width" in content and not (
        isinstance(selected_family, ChromaticFamily) and selected_family.adjustable_width
    ):
        raise EffectError("this palette effect has no line width")
    if combined and any(families[family_code].layout != "standard" for family_code, _variant in pairs):
        raise EffectError("this palette family cannot be combined")
    if selected_family.layout == "bulb":
        return intents.PaletteDiy(
            tuple(pairs), speed, colours, False, code, "bulb", bulb=_bulb_settings(content, selected_family)
        )
    return intents.PaletteDiy(
        tuple(pairs), speed, colours, combined, code, selected_family.layout, selected_family.tail
    )


def _bulb_groups(model: Model, content: Mapping[str, Any], code: int) -> intents.AuthoredUpload:
    groups = content.get("groups")
    if not isinstance(groups, list) or not groups:
        raise EffectError("select at least one bulb group")
    positions = model.effects[EffectKind.GROUPED].positions
    assert positions is not None
    assignments = []
    for group in groups:
        if not isinstance(group, Mapping) or not isinstance(group.get("bulbs"), list):
            raise EffectError("expected a bulb selection")
        child = group.get("child")
        if not isinstance(child, Mapping) or child.get("kind") not in (PALETTE_KIND, EffectKind.DRAWING):
            raise EffectError("expected a palette or drawing for the selected bulbs")
        intent = _compile(model, child, code, draft=False)
        if isinstance(intent, intents.PaletteDiy) and intent.layout == "bulb":
            assert model.palette is not None
            family = next(item for item in model.palette.families if item.code == intent.pairs[0][0])
            if isinstance(family, ChromaticFamily) and not family.grouped:
                raise EffectError(f"{family.label} cannot be used in bulb groups")
            body = effect_bodies.bulb_body(*intent.pairs[0], intent.speed, intent.palette, intent.bulb)
        elif isinstance(intent, intents.AuthoredUpload) and intent.kind is EffectKind.DRAWING:
            body = intent.payload
        else:
            raise EffectError("unsupported bulb effect")
        assignments.append((group["bulbs"], body))
    try:
        payload = effect_bodies.grouped_body(positions, assignments)
    except ValueError as err:
        raise EffectError(str(err)) from err
    return intents.AuthoredUpload(EffectKind.GROUPED, code, payload)


def _music(content: Mapping[str, Any], model: Model) -> intents.MusicIntent:
    # Content is compiled before identity is known; any identity's mode names it, and frames use the lamp's own.
    modes = [
        (mode, resolved.music.modes)
        for resolved in outcomes(model)
        if resolved.music
        for mode in resolved.music.modes
        if mode.slug == content.get("mode")
    ]
    if not modes:
        raise EffectError(f"unknown music mode {content.get('mode')!r}")
    sensitivity_max = max((m.music.sensitivity_max for m in outcomes(model) if m.music is not None), default=0)
    sensitivity = integer(content, "sensitivity", 0, sensitivity_max)
    errors = []
    for mode, choices in modes:
        try:
            return _music_for_mode(content, mode, sensitivity, choices)
        except EffectError as error:
            errors.append(error)
    raise errors[0]


def _part_palettes(
    content: Mapping[str, Any],
    mode: MusicMode,
    choices: tuple[MusicMode, ...],
    parameters: Mapping[str, Any],
    shared: tuple[Rgb, ...] | None,
) -> tuple[tuple[str, tuple[Rgb, ...]], ...]:
    raw = content.get("part_palettes", {})
    if not mode.paired or mode.preset is None:
        if "part_palettes" in content:
            raise EffectError("part palettes require paired music")
        return ()
    if not isinstance(raw, Mapping) or raw.keys() - mode.parameters.keys():
        raise EffectError("invalid music palette targets")
    selected = {choice.slug: choice for choice in choices if not choice.paired}
    result = []
    for target, spec in mode.parameters.items():
        child = selected.get(str(parameters.get(target, spec.default)))
        values = raw.get(target, shared if shared is not None else mode.preset.palette)
        if child is None or not isinstance(values, Sequence) or isinstance(values, (str, bytes)):
            raise EffectError(f"invalid {target} music palette")
        try:
            check_music_palette(child, values)
        except ValueError as error:
            raise EffectError(f"{target}: {error}") from error
        if target in raw:
            result.append((target, tuple(rgb(value, "music palette colour") for value in values)))
    return tuple(result)


def _music_for_mode(
    content: Mapping[str, Any], mode: MusicMode, sensitivity: int, choices: tuple[MusicMode, ...]
) -> intents.MusicIntent:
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
        part_palettes=_part_palettes(content, mode, choices, checked, palette),
    )


def _capture_mode(model: Model, capture: object) -> VideoSubmode | PictureStyle:
    video = model.video
    if video is None or not video.capture_modes:
        raise EffectError(f"{model.sku} has no three-value video capture mode")
    options = video.capture_modes
    if not isinstance(capture, str) or capture not in options:
        raise EffectError(f"{model.sku} does not support video capture mode {capture!r}")
    return options[capture]


def _blank_policy(content: Mapping[str, Any], choices: BlankScreenTimerChoices | None) -> BlankScreenPolicy | None:
    if not any(content.get(key) is not None for key in _BLANK_POLICY):
        return None
    if content.get("blank_screen") is None:
        raise EffectError("a blank-screen policy needs blank_screen")
    detection, low, same = _BLANK_POLICY
    policy = BlankScreenPolicy(
        integer(content, detection, min(_BLANK_DETECTIONS), max(_BLANK_DETECTIONS)),
        integer(content, low, 0, _SECONDS_MAX),
        integer(content, same, 0, _SECONDS_MAX),
    )
    if choices is not None:
        if policy.low_brightness_seconds not in choices.low_brightness:
            raise EffectError(f"{low} is not an offered duration")
        if policy.same_tone_seconds not in choices.same_tone:
            raise EffectError(f"{same} is not an offered duration")
    return policy


def _hdmi_settings(content: Mapping[str, Any], video: Video) -> list[intents.VideoSettingIntent]:
    settings: list[intents.VideoSettingIntent] = []
    if any(content.get(key) is not None for key in _BOX_KEYS):
        if not all(content.get(key) is not None for key in _BOX_KEYS):
            raise EffectError("HDMI box light needs all four settings")
        box = (
            _flag(content, "box_enabled"),
            integer(content, "box_brightness", 1, PERCENT_MAX),
            _flag(content, "box_automatic"),
            integer(content, "box_selection", 1, 10),
        )
        settings.append(intents.HdmiSetting(Read.HDMI_BOX_LIGHT, box))
    if content.get("hdmi_input") is not None:
        settings.append(
            intents.HdmiSetting(Read.HDMI_INPUT, integer(content, "hdmi_input", HDMI_INPUTS.start, HDMI_INPUTS[-1]))
        )
    if content.get("video_sensitivity") is not None:
        settings.append(
            intents.HdmiSetting(Read.VIDEO_SENSITIVITY, integer(content, "video_sensitivity", 1, PERCENT_MAX))
        )
    if any(content.get(key) is not None for key in _CALIBRATION_KEYS):
        if not video.hdmi_hdr and content.get("calibration_red") is not None:
            raise EffectError("HDMI red calibration requires HDR")
        keys = _CALIBRATION_KEYS if video.hdmi_hdr else _CALIBRATION_KEYS[:-1]
        channels = tuple(integer(content, key, 1, PERCENT_MAX) for key in keys)
        settings.append(intents.HdmiSetting(Read.COLOUR_CALIBRATION, channels))
    return settings


def _video_blank_policy(content: Mapping[str, Any], video: Video) -> BlankScreenPolicy | None:
    policy = _blank_policy(content, video.blank_screen_timer_choices)
    if not video.hdmi:
        return policy
    if policy is not None:
        raise EffectError("HDMI blank screen takes a single delay")
    if content.get("blank_screen_duration_seconds") is None:
        return None
    if content.get("blank_screen") is None:
        raise EffectError("a blank-screen delay needs blank_screen")
    return BlankScreenPolicy(1, integer(content, "blank_screen_duration_seconds", 1, _SECONDS_MAX), 0)


def _video_zones(video: Video, levels: object) -> tuple[int | None, ...] | None:
    if levels is None:
        return None
    if not isinstance(levels, Mapping):
        raise EffectError("relative brightness must give a level for each zone")
    if video.inline_zones and any(zone not in video.brightness_zones for zone in levels):
        raise EffectError("relative brightness contains an unknown zone")
    return tuple(
        None if video.inline_zones and zone not in levels else integer(levels, zone, 1, PERCENT_MAX)
        for zone in video.brightness_zones
    )


def _video(content: Mapping[str, Any], model: Model) -> intents.VideoIntent:
    """A profile's settings; which ones the lamp takes depends on identity, so frames refuse the rest."""
    video = model.video
    if video is None or content.get("mode") not in {mode.slug for mode in video.modes}:
        raise EffectError(f"unknown video mode {content.get('mode')!r}")
    allowed = _ALLOWED_VIDEO_KEYS | _HDMI_KEYS if video.hdmi else _ALLOWED_VIDEO_KEYS
    unknown = sorted(key for key in content if key not in allowed and content[key] is not None)
    if unknown:
        raise EffectError(f"{model.sku} has no video setting {', '.join(unknown)}")
    given: dict[str, Any] = {}
    if content.get("full_screen") is not None:
        given["whole_screen"] = _flag(content, "full_screen")
    if (capture := content.get("capture_mode")) is not None:
        selection = _capture_mode(model, capture)
        given["picture_style" if isinstance(selection, PictureStyle) else "submode"] = selection
    if content.get("saturation") is not None:
        given["saturation"] = integer(content, "saturation", *video.saturation_bounds)
    if content.get("sound_effects") is not None:
        given["sound_effects"] = _flag(content, "sound_effects")
    if content.get("sound_effects_softness") is not None:
        given["softness"] = integer(content, "sound_effects_softness", *video.softness_bounds)
    zones = _video_zones(video, content.get("relative_brightness"))
    blank = None if content.get("blank_screen") is None else _flag(content, "blank_screen")
    policy = _video_blank_policy(content, video)
    settings = _hdmi_settings(content, video) if video.hdmi else []
    if content.get("white_balance_position") is not None:
        if video.white_balance_read_only:
            raise EffectError("this light does not support manual white balance")
        settings.append(
            intents.WhiteBalance(
                integer(
                    content,
                    "white_balance_position",
                    video.white_balance_positions.start,
                    video.white_balance_positions.stop - 1,
                )
            )
        )
    if zones is not None:
        if video.inline_zones:
            if len(zones) != len(INLINE_VIDEO_ZONES):
                raise EffectError("inline video needs four zones")
            given["inline_zones"] = (zones[0], zones[1], zones[2], zones[3])
        else:
            settings.append(intents.EdgeBrightness(tuple(level for level in zones if level is not None)))
    if blank is not None:
        settings.append(intents.BlankScreen(blank, policy))
    if content.get("whole_relative_brightness") is not None:
        level = integer(content, "whole_relative_brightness", 1, PERCENT_MAX)
        if video.mode_brightness:
            given["brightness"] = level
        elif VideoSetting.WHOLE_RELATIVE_BRIGHTNESS in video.registers:
            settings.append(intents.WholeRelativeBrightness(level))
        else:
            raise EffectError("this light does not support whole-strip video brightness")
    if content.get("hdr_contrast") is not None:
        settings.append(intents.HdrContrast(integer(content, "hdr_contrast", HDR_POSITIONS.start, HDR_POSITIONS[-1])))
    if content.get("black_border") is not None:
        settings.append(intents.BlackBorder(_flag(content, "black_border")))
    return intents.VideoIntent(content["mode"], **given, settings=tuple(settings))


def _flag(raw: Mapping[str, Any], key: str) -> bool:
    value = raw[key]
    if not isinstance(value, bool):
        raise EffectError(f"{key} must be true or false")
    return value


def _advanced(model: Model, content: Mapping[str, Any], diy_code: int | None, *, draft: bool) -> intents.LayeredEffect:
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
    if (draft or "grouped" in content) and preset is not None and preset.editor_scene_code is not None:
        scene_code = preset.editor_scene_code
    if scene_code is not None:
        code = scene_code
    elif content_code is not None:
        if diy_code not in (None, 0, content_code):
            raise EffectError(f"layered preset {content_code} runs only from code {content_code}")
        code = int(content_code)
    else:
        code = _diy_code(model, route, diy_code)
    layers = grouped.materialise(content, model).get("layers")
    if not isinstance(layers, Sequence) or not layers:
        raise EffectError("advanced effects need layers")
    records = [scenes.layer_from_content(layer) for layer in layers]
    if (
        preset is not None
        and preset.scene_code == _BLOOM_SCENE
        and model.layered_recipe is not Recipe.GROUPED_METEORS
        and model.lights
        and len(records) >= _BLOOM_LAYERS
    ):
        widths = (model.lights // 2,) * 2 if records[2].applied_area else (model.lights, 1)
        for index, width in enumerate(widths, start=2):
            records[index] = replace(records[index], selection=QuantitySelection(width, continuous=True))
    return intents.LayeredEffect(
        tuple(records),
        code,
        scene_code is not None,
        preset.reply if preset and preset.reply else route.upload_reply,
    )


def _scene(model: Model, content: Mapping[str, Any], *, editable: bool) -> intents.Scene:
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
    return intents.Scene(found[0], speed, scenes.encode(model, content, found[1]) if editable else None)


def _saved_scene(own: Mapping[str, Scene], template: Mapping[str, Any]) -> tuple[str, Scene] | None:
    """The one scene in this lamp's catalogue that a saved item names."""
    ids = (template.get("scene_id"), template.get("effect_id"))
    found = [(key, scene) for key, scene in own.items() if scene.template == ids]
    return found[0] if len(found) == 1 else None


def _scene_groups(model: Model, content: Mapping[str, Any], diy_code: int | None) -> intents.SceneGroups:
    if not model.scene_groups_enabled or model.scenes is None:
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
        if found is None or not model.scenes.accepts_group(found[1]):
            raise EffectError("the assigned scene cannot run on this lamp's scene groups")
        keys.append(found[0])
    return intents.SceneGroups(tuple(keys))


def _native(model: Model, content: Mapping[str, Any], diy_code: int | None) -> intents.NativeEffect | intents.Scene:
    template = content.get("template")
    body = native.decode(model, content, scene=template is not None)
    family = int(content["family"])
    scene = template is not None
    kind = None if scene else intents.effect_kind(intents.NativeEffect(body, 0, family))
    route = model.effects.get(kind) if kind is not None else None
    code = 0 if scene else _diy_code(model, route, diy_code)
    speeds: tuple[int, ...] = ()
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
        if speed is not None:
            index = integer(content, "speed_index", 0, found.speed_options - 1)
            speeds = found.native_speeds[index]
        if (
            isinstance(body, dual_section.DualBody)
            and model.scenes.by_selector(found)
            and found.param == dual_section.catalogue_body(body)
        ):
            return intents.Scene(key)
    return intents.NativeEffect(body, code, family, scene, speeds)


def _segment_colour(model: Model, value: object, scale: int) -> Rgb | intents.BulbColours:
    def scaled(colour: object) -> Rgb:
        red, green, blue = rgb(colour, "static RGB segment")
        return (red * scale + 50) // 100, (green * scale + 50) // 100, (blue * scale + 50) // 100

    if not isinstance(value, Sequence) or not value or not isinstance(value[0], Sequence):
        return scaled(value)
    if not model.commands.bulb_colours:
        raise EffectError(f"{model.sku} takes one colour for each segment")
    if len(value) != _BULB_COLOURS:
        raise EffectError(f"a bulb needs one colour or {_BULB_COLOURS}")
    top, middle, bottom = map(scaled, value)
    return top if top == middle == bottom else (top, middle, bottom)


def _static_rgb(content: Mapping[str, Any], model: Model) -> intents.SegmentColour:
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


def _diy_code(
    model: Model,
    route: EffectRoute | None,
    supplied: int | None,
    *,
    fallback: int | None = None,
    caller_required: bool = True,
) -> int:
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
    code = supplied if supplied is not None else fallback if fallback is not None else route.default_code
    if code is None:
        code = supplied if supplied is not None and caller_required else fallback
    if code is None or isinstance(code, bool) or not 0 <= code <= _DIY_CODE_MAX:
        raise EffectError(f"DIY code must be an integer from 0 to {_DIY_CODE_MAX}")
    return code
