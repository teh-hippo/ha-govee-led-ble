"""Per-device Effect Studio facts derived from a resolved model."""

from typing import Any

from ..effects.content import STATIC_RGB_KIND
from ..models.authoring import MUSIC_PALETTE_MAX, MusicParameterSpec, layer_content, layered_template
from ..models.native_presets import native_preset_content
from ..models.vocab import DEFAULT_BLANK_LAYER, Capability, EffectKind, Model, VideoSetting

_DEFAULT_WHITE_BALANCE = 17
_DEFAULT_PERCENT = 100
_BLANK_DETECTION = 2
_BLANK_LOW_BRIGHTNESS_SECONDS = 10
_BLANK_SAME_TONE_SECONDS = 120
_BLANK_DURATION_MAX = 0xFFFF
_VIDEO_SETTINGS = (
    VideoSetting.CAPTURE_REGION,
    VideoSetting.SOUND_EFFECTS,
    VideoSetting.BLANK_SCREEN,
    VideoSetting.SATURATION,
    VideoSetting.WHITE_BALANCE,
    VideoSetting.RELATIVE_BRIGHTNESS,
)


def catalogue(model: Model) -> dict[str, Any]:
    custom_kinds = [
        kind.value
        for kind in EffectKind
        if kind in model.effects and kind not in {EffectKind.NATIVE_DIY, EffectKind.NATIVE_PAINT}
    ]
    if Capability.SEGMENT_RGB in model.capabilities and model.commands.segments > 0:
        custom_kinds.append(STATIC_RGB_KIND)
    return {
        "custom_kinds": custom_kinds,
        "destinations": {
            kind.value: {"min": route.destination_range[0], "max": route.destination_range[1]}
            for kind, route in model.effects.items()
            if route.destination_range is not None
        },
        "painted": _painted(model),
        "palette": _palette(model),
        "layered": _layered(model),
        "music": _music(model),
        "video": _video(model),
    }


def templates(model: Model) -> dict[str, dict[str, Any]]:
    found = {
        f"template:native-diy:{preset.preset_id}": layered_template(model, preset.preset_id)
        for preset in model.layered_presets
    }
    found.update(
        {f"template:native:{preset.preset_id}": native_preset_content(preset) for preset in model.native_presets}
    )
    return found


def video_settings(model: Model) -> tuple[VideoSetting, ...]:
    if Capability.VIDEO not in model.capabilities or model.video is None:
        return ()
    return tuple(setting for setting in _VIDEO_SETTINGS if setting in model.video_settings)


def _painted(model: Model) -> dict[str, Any] | None:
    route = model.effects.get(EffectKind.PAINTED)
    if route is None or model.paint is None:
        return None
    count = model.lights if model.paint.addressing == "lights" and model.lights is not None else model.commands.segments
    return {
        "count": count,
        "addressing": model.paint.addressing,
        "background": list(model.paint.background),
        "effects": [{"id": style.key, "label": style.label} for style in model.paint.styles],
        "defaults": {
            "effect": model.paint.default_style,
            "speed": model.paint.default_speed,
            "brightness": model.paint.default_brightness,
        },
        "speed_min": 0,
        "speed_max": route.speed_max,
        "brightness_min": 0,
        "brightness_max": 100,
    }


def _palette(model: Model) -> dict[str, Any] | None:
    kinds = {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED}
    routes = [
        model.effects[kind] for kind in (EffectKind.PALETTE, EffectKind.PALETTE_COMBINED) if kind in model.effects
    ]
    if not kinds.intersection(model.effects) or model.palette is None:
        return None
    return {
        "effects": _effects(model),
        "default_palette": [list(colour) for colour in model.palette.default_colours],
        "palette_min": 1,
        "palette_max": max((family.palette_max for family in model.palette.families), default=MUSIC_PALETTE_MAX),
        "multi_max": 4,
        "speed_min": 0,
        "speed_max": max((route.speed_max for route in routes), default=100),
    }


def _effects(model: Model) -> list[dict[str, Any]]:
    if model.palette is None:
        return []
    speed_max = min(
        (route.speed_max for kind, route in model.effects.items() if kind is EffectKind.PALETTE),
        default=100,
    )
    return [
        {
            "id": family.key,
            "label": family.label,
            "family": family.code,
            "category": "single_layer",
            "rate": "sensitivity" if family.key == "music" else "speed",
            "rate_min": model.palette.basic_speed_min,
            "rate_max": speed_max,
            "multi_rate_min": model.palette.combined_speed_min,
            "supports_multi": family.supports_multi,
            "palette_max": family.palette_max,
            "variations": [
                {"id": style.key, "label": style.label, "variant": style.code} for style in family.substyles
            ],
        }
        for family in model.palette.families
    ]


def _layered(model: Model) -> dict[str, Any] | None:
    if EffectKind.LAYERED not in model.effects:
        return None
    return {
        "default_layer": layer_content(DEFAULT_BLANK_LAYER),
        "templates": [
            {
                "id": f"template:native-diy:{preset.preset_id}",
                "label": preset.name,
                "category": preset.category,
            }
            for preset in model.layered_presets
        ],
    }


def _music(model: Model) -> dict[str, Any] | None:
    if Capability.MUSIC not in model.capabilities or model.music is None:
        return None
    return {
        "modes": [{"id": mode.slug, "label": mode.slug.replace("_", " ").title()} for mode in model.music.modes],
        "settings": _music_settings(model),
        "sensitivity_min": 0,
        "sensitivity_max": model.music.sensitivity_max,
    }


def _music_settings(model: Model) -> dict[str, Any]:
    if model.music is None:
        return {}
    return {
        mode.slug: {
            "available": True,
            "colour": "specified" in mode.colour_modes,
            "palette_size": len(mode.preset.palette) if mode.preset else 0,
            **(
                {"palette": {"min": 1, "max": MUSIC_PALETTE_MAX, "default": [list(c) for c in mode.preset.palette]}}
                if mode.preset
                else {}
            ),
            "style": mode.supports_calm,
            "calm_default": False,
            "parameters": {key: _music_parameter(spec) for key, spec in mode.parameters.items()},
            "evidence": "model music preset",
        }
        for mode in model.music.modes
    }


def _music_parameter(spec: MusicParameterSpec) -> dict[str, Any]:
    default = list(spec.default) if isinstance(spec.default, tuple) else spec.default
    if spec.kind == "colour":
        return {"kind": spec.kind, "default": default, "allow_none": spec.allow_none}
    return {
        "kind": spec.kind,
        "default": default,
        "min": spec.minimum,
        "max": spec.maximum,
        "options": list(spec.options),
    }


def _video(model: Model) -> dict[str, Any] | None:
    if Capability.VIDEO not in model.capabilities or model.video is None:
        return None
    return {
        "modes": [{"id": mode.slug, "label": mode.slug.replace("_", " ").title()} for mode in model.video.modes],
        "settings": [_video_setting(model, setting) for setting in video_settings(model)],
    }


def _video_setting(model: Model, setting: VideoSetting) -> dict[str, Any]:
    video = model.video
    if video is None:
        raise ValueError("video settings need a video specification")
    defaults = video.authoring_defaults
    if setting is VideoSetting.CAPTURE_REGION:
        return {
            "id": setting.value,
            "label": "Capture region",
            "kind": "scalar",
            "fields": [
                {
                    "key": "full_screen",
                    "label": "Capture area",
                    "section": "general",
                    "control": {
                        "kind": "select",
                        "default": defaults.whole_screen,
                        "options": [
                            {"value": True, "label": "Full screen"},
                            {"value": False, "label": "Part screen"},
                        ],
                    },
                }
            ],
            "blank_screen_policy": None,
        }
    if setting is VideoSetting.SOUND_EFFECTS:
        return {
            "id": setting.value,
            "label": "Sound effects",
            "kind": "scalar",
            "fields": [
                {
                    "key": "sound_effects",
                    "label": "Sound effects",
                    "section": "general",
                    "control": {"kind": "switch", "default": defaults.sound_effects},
                },
                {
                    "key": "sound_effects_softness",
                    "label": "Softness",
                    "section": "general",
                    "when_true": "sound_effects",
                    "control": {
                        "kind": "number",
                        "default": defaults.softness,
                        "min": 1,
                        "max": 100,
                    },
                },
            ],
            "blank_screen_policy": None,
        }
    if setting is VideoSetting.BLANK_SCREEN:
        policy = video.blank_screen
        return {
            "id": setting.value,
            "label": "Blank screen",
            "kind": "scalar",
            "fields": [
                {
                    "key": "blank_screen",
                    "label": "Blank screen",
                    "section": "general",
                    "control": {"kind": "switch", "default": False},
                }
            ],
            "blank_screen_policy": {
                "default_detection": policy.detection if policy else _BLANK_DETECTION,
                "default_low_brightness_seconds": (
                    policy.low_brightness_seconds if policy else _BLANK_LOW_BRIGHTNESS_SECONDS
                ),
                "default_same_tone_seconds": policy.same_tone_seconds if policy else _BLANK_SAME_TONE_SECONDS,
                "duration_min": 0,
                "duration_max": _BLANK_DURATION_MAX,
            },
        }
    if setting is VideoSetting.SATURATION:
        return {
            "id": setting.value,
            "label": "Saturation",
            "kind": "scalar",
            "fields": [
                {
                    "key": "saturation",
                    "label": "Saturation",
                    "section": "image",
                    "control": {
                        "kind": "number",
                        "default": defaults.saturation,
                        "min": 0,
                        "max": 100,
                    },
                }
            ],
            "blank_screen_policy": None,
        }
    if setting is VideoSetting.WHITE_BALANCE:
        return {
            "id": setting.value,
            "label": "White balance",
            "kind": "scalar",
            "fields": [
                {
                    "key": "white_balance_position",
                    "label": "White balance",
                    "section": "image",
                    "control": {
                        "kind": "number",
                        "default": (
                            1 if not video.white_balance else min(_DEFAULT_WHITE_BALANCE, len(video.white_balance))
                        ),
                        "min": 1,
                        "max": max(1, len(video.white_balance)),
                        "endpoints": ["Cool", "Warm"],
                    },
                }
            ],
            "blank_screen_policy": None,
        }
    return {
        "id": setting.value,
        "label": "Relative brightness",
        "kind": "zones",
        "key": "relative_brightness",
        "zones": list(video.edges),
        "min": 1,
        "max": _DEFAULT_PERCENT,
        "default": _DEFAULT_PERCENT,
    }
