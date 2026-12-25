"""Editable effect templates derived from a model's capabilities and data."""

from typing import Any

from ..models.product import Resolved
from ..models.vocab import NO_COLOUR, EffectKind, NativePreset
from . import grouped
from .layers import preset_layer_content
from .native import content as native_content

_DEFAULT_PERCENT = 100


def music_template(model: Resolved, slug: str) -> dict[str, Any]:
    if model.music is None:
        raise KeyError(f"{model.sku} has no music template {slug}")
    mode = next((candidate for candidate in model.music.modes if candidate.slug == slug), None)
    if mode is None:
        raise KeyError(f"{model.sku} has no music template {slug}")
    content: dict[str, Any] = {
        "kind": "music",
        "mode": mode.slug,
        "sensitivity": model.music.sensitivity if mode.default_sensitivity is None else mode.default_sensitivity,
        "colour": None if mode.default_colour is None else list(mode.default_colour),
        "calm": None,
        "parameters": {
            key: list(spec.default) if isinstance(spec.default, tuple) else spec.default
            for key, spec in mode.parameters.items()
        },
    }
    if mode.preset is not None:
        content["palette"] = [list(colour) for colour in mode.preset.palette]
    return content


def video_template(model: Resolved, slug: str) -> dict[str, Any]:
    video = model.video
    if video is None:
        raise KeyError(f"{model.sku} has no video template {slug}")
    mode = next((candidate for candidate in video.modes if candidate.slug == slug), None)
    if mode is None:
        raise KeyError(f"{model.sku} has no video template {slug}")
    defaults = video.authoring_defaults
    settings = {setting.value for setting in model.video_settings}
    return {
        "kind": "video",
        "mode": mode.slug,
        **(
            {"capture_mode": None}
            if video.capture_modes
            else {"full_screen": None if video.fresh_mode else defaults.whole_screen}
        ),
        "saturation": None if video.fresh_mode else defaults.saturation,
        "sound_effects": None if video.fresh_mode else defaults.sound_effects,
        "sound_effects_softness": None if video.fresh_mode else defaults.softness,
        "white_balance_position": None,
        "relative_brightness": (
            dict.fromkeys(video.brightness_zones, _DEFAULT_PERCENT)
            if "relative_brightness" in settings and not video.fresh_mode
            else None
        ),
        "blank_screen": False if "blank_screen" in settings and not video.fresh_mode else None,
        **({"hdr_contrast": None} if "hdr_contrast" in settings else {}),
        **({"whole_relative_brightness": None} if "whole_relative_brightness" in settings else {}),
        **({"black_border": None} if "black_border" in settings else {}),
    }


def layered_template(model: Resolved, preset_id: int) -> dict[str, Any]:
    preset = next((candidate for candidate in model.layered_presets if candidate.preset_id == preset_id), None)
    if preset is None:
        raise KeyError(f"{model.sku} has no layered preset {preset_id}")
    if (draft := grouped.template(model, preset_id)) is not None:
        return draft
    return {
        "kind": "layered",
        "preset_id": preset.preset_id,
        "layers": [preset_layer_content(layer) for layer in preset.layers],
    }


def native_template_id(model: Resolved, preset: NativePreset) -> str:
    family = model.native_families.get(preset.family)
    if family is not None and family.body is EffectKind.DUAL_SECTION:
        index, number = divmod(preset.preset_id, 100)
        return f"template:{model.sku.lower()}:{index}:{number}"
    kind = "accumulation:" if family is not None and family.body is EffectKind.ACCUMULATION else ""
    return f"template:native:{kind}{preset.preset_id}"


def source_templates(model: Resolved) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    prefix = f"template:{model.sku.lower()}"
    for kind, suffix, target in (
        (EffectKind.SOURCE_FADE, "1:single:1", "whole"),
        (EffectKind.SOURCE_FADE, "1:1:1", "side"),
        (EffectKind.SECTION_FADE, "3:0:2", "top"),
        (EffectKind.SECTION_FADE, "3:1:2", "side"),
    ):
        if kind in model.effects:
            found[f"{prefix}:{suffix}"] = {
                "kind": kind.value,
                "target": target,
                "speed": 50,
                "palette": [[255, 0, 0], [0, 0, 255]],
            }
    if EffectKind.RIPPLE_COMPOSE in model.effects and model.scenes is not None:
        for key, scene in model.scenes.by_name.items():
            if model.scenes.accepts(scene) and scene.ripple:
                found[f"{prefix}:combined"] = {"kind": EffectKind.RIPPLE_COMPOSE.value, "target": key}
                break
    return found


def section_templates(model: Resolved) -> dict[str, dict[str, Any]]:
    palette = model.palette
    if not palette or not palette.section_families:
        return {}
    templates: dict[str, dict[str, Any]] = {}
    colours = [list(colour) for colour in palette.default_colours]
    for family in palette.families:
        for variant in family.substyles:
            content: dict[str, Any] = {
                "kind": "palette",
                "family": family.code,
                "variant": variant.code,
                "speed": family.fixed_speed or 50,
                "palette": colours[: family.palette_max],
            }
            if family.secondary_bounds:
                content["secondary"] = [list(NO_COLOUR)] if family.secondary_bounds[1] == 1 else colours.copy()
            templates[f"template:native:{family.code}:{variant.code}"] = content
    first = palette.section_families[0]
    templates["template:native:paired"] = {
        "kind": "palette_combined",
        "speed": 50,
        "palette": colours,
        "effects": [{"family": first.code, "variant": first.substyles[0].code} for _ in range(2)],
    }
    return templates


def native_template(model: Resolved, template_id: str) -> dict[str, Any]:
    if (section := section_templates(model).get(template_id)) is not None:
        return section
    preset = next((p for p in model.native_presets if native_template_id(model, p) == template_id), None)
    if (
        preset is not None
        and (family := model.native_families.get(preset.family)) is not None
        and family.body in model.effects
    ):
        return native_content(preset.body, preset.family, preset_id=preset.preset_id)
    raise KeyError(f"{model.sku} has no editable template {template_id}")
