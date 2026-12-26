"""Editable effect templates derived from a model's capabilities and data."""

from copy import deepcopy
from typing import Any

from ..models.product import Resolved
from ..models.vocab import NativePreset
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
        "sensitivity": model.music.sensitivity_max if mode.default_sensitivity is None else mode.default_sensitivity,
        "colour": None if mode.default_colour is None else list(mode.default_colour),
        "calm": None,
        "parameters": {
            key: list(spec.default) if isinstance(spec.default, tuple) else spec.default
            for key, spec in mode.parameters.items()
        },
    }
    if mode.preset is not None and not mode.parts:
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
    templates = model.product.layer_templates
    if templates is not None and model.lights is not None:
        return templates.template(preset_id, model.lights)
    return {
        "kind": "layered",
        "preset_id": preset.preset_id,
        "layers": [preset_layer_content(layer) for layer in preset.layers],
    }


def native_template_id(model: Resolved, preset: NativePreset) -> str:
    if preset.template is not None:
        return f"template:{model.sku.lower()}:{preset.template}"
    return f"template:native:{preset.preset_id}"


def own_templates(model: Resolved) -> dict[str, dict[str, Any]]:
    """The starting points the lamp's own editors supply."""
    own = [route.editor.templates for route in model.effects.values() if route.editor is not None]
    if model.palette is not None:
        own.append(model.palette.templates)
    return {template_id: deepcopy(dict(content)) for templates in own for template_id, content in templates.items()}


def native_template(model: Resolved, template_id: str) -> dict[str, Any]:
    preset = next((p for p in model.native_presets if native_template_id(model, p) == template_id), None)
    if (
        preset is not None
        and (family := model.native_families.get(preset.family)) is not None
        and family.body in model.effects
    ):
        return native_content(preset.body, preset.family, preset_id=preset.preset_id)
    raise KeyError(f"{model.sku} has no editable template {template_id}")
