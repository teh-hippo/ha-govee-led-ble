"""Per-device Effect Studio facts derived from a resolved model."""

from typing import Any

from ..effects import drawing, matrix_motion, optics, spatial
from ..effects.content import SCENE_GROUPS_KIND, STATIC_RGB_KIND
from ..effects.layers import preset_layer_content
from ..effects.native import content as native_content
from ..effects.templates import layered_template, native_template_id, section_templates, source_templates
from ..models.music import MUSIC_PALETTE_MAX, MusicParameterSpec
from ..models.product import Resolved
from ..models.vocab import (
    DEFAULT_BLANK_LAYER,
    HDMI_INPUTS,
    HDR_POSITIONS,
    NATIVE_BODIES,
    Capability,
    ChromaticFamily,
    EffectKind,
    VideoLayout,
    VideoSetting,
    WhiteBalanceScale,
)
from ..protocol.writers import single_palette_diy as single
from ..protocol.writers.scene_groups import MAX_GROUPS
from ..runtime.intents.scene_groups import MIN_GROUP_LIGHTS

_DEFAULT_PERCENT = 100
_BLANK_DURATION_MAX = 0xFFFF
_VIDEO_SETTINGS = (
    VideoSetting.CAPTURE_REGION,
    VideoSetting.SOUND_EFFECTS,
    VideoSetting.BLANK_SCREEN,
    VideoSetting.HDR_CONTRAST,
    VideoSetting.BLACK_BORDER,
    VideoSetting.SATURATION,
    VideoSetting.WHITE_BALANCE,
    VideoSetting.RELATIVE_BRIGHTNESS,
    VideoSetting.WHOLE_RELATIVE_BRIGHTNESS,
    VideoSetting.HDMI_INPUT,
    VideoSetting.HDMI_BOX_LIGHT,
    VideoSetting.VIDEO_SENSITIVITY,
    VideoSetting.COLOUR_CALIBRATION,
)


def catalogue(model: Resolved) -> dict[str, Any]:
    sized_palette = _sized_palette(model)
    groups = scene_groups(model)
    canvas = model.effects.get(EffectKind.DRAWING)
    motion = model.effects.get(EffectKind.SPATIAL)
    grouped = model.effects.get(EffectKind.GROUPED)
    custom_kinds = [
        kind.value
        for kind in EffectKind
        if kind in model.effects
        and kind
        not in {
            EffectKind.NATIVE_DIY,
            EffectKind.NATIVE_PAINT,
            EffectKind.RIPPLE_COMPOSE,
        }
        and (kind is not EffectKind.SIZED_PALETTE or sized_palette is not None)
    ]
    if Capability.SEGMENT_RGB in model.capabilities and model.segments > 0:
        custom_kinds.append(STATIC_RGB_KIND)
    if groups is not None:
        custom_kinds.append(SCENE_GROUPS_KIND)
    fades = [
        {"id": template_id, "label": f"{content['target'].title()} fade"}
        for template_id, content in source_templates(model).items()
        if content["kind"] in {EffectKind.SOURCE_FADE, EffectKind.SECTION_FADE}
    ]
    accumulation = [
        {"id": native_template_id(model, preset), "label": preset.name}
        for preset in model.native_presets
        if (family := model.native_families.get(preset.family)) is not None
        and family.body is EffectKind.ACCUMULATION
        and family.body in model.effects
    ]
    dual_sections = []
    for preset in model.native_presets:
        if not isinstance(preset.body, NATIVE_BODIES.DualBody) or EffectKind.DUAL_SECTION not in model.effects:
            continue
        section = preset.body.first or preset.body.second
        assert section is not None
        dual_sections.append(
            {
                "id": native_template_id(model, preset),
                "label": preset.name,
                "speed_min": section.speed_min(first=preset.body.first is not None),
                "content": native_content(preset.body, preset.family),
            }
        )
    return {
        "custom_kinds": custom_kinds,
        "painted": _painted(model),
        "palette": _palette(model),
        "layered": _layered(model),
        **({"accumulation": accumulation} if accumulation else {}),
        **({"fades": fades} if fades else {}),
        **(
            {"drawing": drawing.defaults(canvas.encoding, canvas.canvas)}
            if canvas and canvas.encoding and canvas.canvas
            else {}
        ),
        **({"bulb_colours": True} if model.commands.bulb_colours else {}),
        **({"grouped_positions": grouped.positions} if grouped else {}),
        **(
            {"spatial": matrix_motion.defaults(), "spatial_controls": matrix_motion.controls()}
            if motion and motion.encoding == "matrix_motion"
            else {"spatial": spatial.defaults(model)}
            if motion
            else {}
        ),
        **({"projection": optics.defaults()} if EffectKind.PROJECTION in model.effects else {}),
        **({"dual_sections": dual_sections} if dual_sections else {}),
        **({"sized_palette": sized_palette} if sized_palette is not None else {}),
        **({SCENE_GROUPS_KIND: groups} if groups is not None else {}),
        "music": _music(model),
        "video": _video(model),
    }


def scene_groups(model: Resolved) -> dict[str, Any] | None:
    if not model.scene_groups_enabled or not model.scene_groups or model.scenes is None:
        return None
    scenes = [
        {"scene_id": scene.template[0], "effect_id": scene.template[1], "name": scene.label}
        for scene in model.scenes.by_name.values()
        if scene.template is not None and model.scenes.accepts_group(scene)
    ]
    if not scenes:
        return None
    return {
        "groups": [{"lights": lights, "reversed": reverse} for lights, reverse in model.scene_groups],
        "scenes": scenes,
        "layout": {"max_groups": MAX_GROUPS, "min_group_lights": MIN_GROUP_LIGHTS},
    }


def _sized_palette(model: Resolved) -> dict[str, Any] | None:
    if EffectKind.SIZED_PALETTE not in model.effects:
        return None
    variants = [
        {
            "family": family_id,
            "variant": variant.variant,
            "label": variant.label,
            "palette_min": variant.palette_min,
            "directions": list(single.sized_directions(variant.variant)),
        }
        for family_id, family in model.native_families.items()
        if family.body is EffectKind.SIZED_PALETTE
        for variant in family.variants
    ]
    return (
        {
            "variants": variants,
            "palette_max": single.SIZED_PALETTE_MAX,
            "speed_min": single.SIZED_SPEED_MIN,
            "speed_max": single.SIZED_SPEED_MAX,
            "default_speed": single.SIZED_SPEED_DEFAULT,
        }
        if variants
        else None
    )


def templates(model: Resolved) -> dict[str, dict[str, Any]]:
    found = {
        f"template:native-diy:{preset.preset_id}": layered_template(model, preset.preset_id)
        for preset in model.layered_presets
    }
    found.update(
        {
            native_template_id(model, preset): native_content(preset.body, preset.family, preset_id=preset.preset_id)
            for preset in model.native_presets
        }
    )
    found.update(section_templates(model))
    found.update(source_templates(model))
    return found


def video_settings(model: Resolved) -> tuple[VideoSetting, ...]:
    if Capability.VIDEO not in model.capabilities or model.video is None:
        return ()
    return tuple(setting for setting in _VIDEO_SETTINGS if setting in model.video_settings)


def _painted(model: Resolved) -> dict[str, Any] | None:
    route = model.effects.get(EffectKind.PAINTED)
    if route is None or model.paint is None:
        return None
    return {
        "count": model.paint_count,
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


def _palette(model: Resolved) -> dict[str, Any] | None:
    kinds = {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED}
    routes = [
        model.effects[kind] for kind in (EffectKind.PALETTE, EffectKind.PALETTE_COMBINED) if kind in model.effects
    ]
    if not kinds.intersection(model.effects) or model.palette is None:
        return None
    return {
        "effects": _effects(model),
        "default_palette": [list(colour) for colour in model.palette.default_colours],
        "palette_min": min(family.palette_min for family in model.palette.families),
        "palette_max": max((family.palette_max for family in model.palette.families), default=MUSIC_PALETTE_MAX),
        "multi_max": 2 if model.palette.section_families else 4,
        **({"section_effects": _effects(model, sections=True)} if model.palette.section_families else {}),
        "speed_min": 0,
        "speed_max": max((route.speed_max for route in routes), default=100),
    }


def _effects(model: Resolved, *, sections: bool = False) -> list[dict[str, Any]]:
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
            "rate_min": family.fixed_speed or model.palette.minimum_speed(family),
            **(
                {"grouped": family.grouped, "rate_default": family.speed_default}
                if isinstance(family, ChromaticFamily)
                else {}
            ),
            **(
                {"switch_label": family.switch, "switch_default": family.enabled}
                if isinstance(family, ChromaticFamily) and family.switch
                else {}
            ),
            "rate_max": family.fixed_speed or speed_max,
            **({"line_width": True} if isinstance(family, ChromaticFamily) and family.adjustable_width else {}),
            **({"secondary": list(family.secondary_bounds)} if family.secondary_bounds else {}),
            **({"secondary_default": list(family.secondary_default)} if family.secondary_default else {}),
            "multi_rate_min": model.palette.combined_speed_min,
            "supports_multi": family.supports_multi,
            "palette_max": family.palette_max,
            "palette_min": family.palette_min,
            "variations": [
                {
                    "id": style.key,
                    "label": style.label,
                    "variant": style.code,
                    **({"palette_min": style.palette_min} if style.palette_min > family.palette_min else {}),
                }
                for style in family.substyles
            ],
        }
        for family in (model.palette.section_families if sections else model.palette.families)
    ]


def _layered(model: Resolved) -> dict[str, Any] | None:
    if EffectKind.LAYERED not in model.effects:
        return None
    return {
        "default_layer": preset_layer_content(DEFAULT_BLANK_LAYER),
        "templates": [
            {
                "id": f"template:native-diy:{preset.preset_id}",
                "label": preset.name,
                "category": preset.category,
            }
            for preset in model.layered_presets
        ],
    }


def _music(model: Resolved) -> dict[str, Any] | None:
    if Capability.MUSIC not in model.capabilities or model.music is None:
        return None
    return {
        "modes": [{"id": mode.slug, "label": mode.slug.replace("_", " ").title()} for mode in model.music.modes],
        "settings": _music_settings(model),
        "sensitivity_min": model.music.sensitivity_max if model.status.reuse_music_colour else 0,
        "sensitivity_max": model.music.sensitivity_max,
    }


def _music_settings(model: Resolved) -> dict[str, Any]:
    if model.music is None:
        return {}
    return {
        mode.slug: {
            "available": True,
            "colour": "specified" in mode.colour_modes,
            **({"colour_default": list(mode.default_colour)} if mode.default_colour else {}),
            **(
                {"colour_targets": [{"id": key, "label": key.replace("_", " ").title()} for key in mode.colour_targets]}
                if mode.colour_targets
                else {}
            ),
            "palette_size": len(mode.preset.palette) if mode.preset else 0,
            **({"palette_targets": list(mode.parameters)} if mode.paired else {}),
            **(
                {
                    "palette": {
                        "min": mode.palette_range[0],
                        "max": mode.palette_range[1],
                        "default": [list(c) for c in mode.preset.palette],
                    }
                }
                if mode.preset
                else {}
            ),
            "style": mode.supports_calm,
            "calm_default": mode.default_calm,
            **(
                {"positional_day_and_night": True}
                if mode.slug == "day_and_night" and model.music.rgbic.positional_day_and_night
                else {}
            ),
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


def _video(model: Resolved) -> dict[str, Any] | None:
    if Capability.VIDEO not in model.capabilities or model.video is None:
        return None
    return {
        "modes": [{"id": mode.slug, "label": mode.slug.replace("_", " ").title()} for mode in model.video.modes],
        "settings": [_video_setting(model, setting) for setting in video_settings(model)],
    }


def _video_setting(model: Resolved, setting: VideoSetting) -> dict[str, Any]:
    video = model.video
    if video is None:
        raise ValueError("video settings need a video specification")
    defaults = video.authoring_defaults

    def scalar(
        label: str, *fields: dict[str, Any], partial: bool = False, policy: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        return {
            "id": setting.value,
            "label": label,
            "kind": "scalar",
            "fields": list(fields),
            "blank_screen_policy": policy,
            **({"partial": True} if partial else {}),
        }

    def number(key: str, label: str, default: int, minimum: int, maximum: int) -> dict[str, Any]:
        return {
            "key": key,
            "label": label,
            "section": "image",
            "control": {"kind": "number", "min": minimum, "max": maximum, "default": default},
        }

    def switch(key: str, label: str, section: str, *, default: bool = False) -> dict[str, Any]:
        return {"key": key, "label": label, "section": section, "control": {"kind": "switch", "default": default}}

    if setting is VideoSetting.HDMI_INPUT:
        return scalar("HDMI input", number(setting.value, "Input", 1, HDMI_INPUTS.start, HDMI_INPUTS[-1]))
    if setting is VideoSetting.VIDEO_SENSITIVITY:
        return scalar("Sensitivity", number(setting.value, "Sensitivity", 50, 1, _DEFAULT_PERCENT))
    if setting is VideoSetting.HDMI_BOX_LIGHT:
        return scalar(
            "Box light",
            switch("box_enabled", "Box light", "image"),
            number("box_brightness", "Box brightness", 50, 1, _DEFAULT_PERCENT),
            switch("box_automatic", "Automatic", "image", default=True),
            number("box_selection", "Selection", 9, 1, 10),
        )
    if setting is VideoSetting.COLOUR_CALIBRATION:
        channels = ("yellow", "blue", "purple", "red") if video.hdmi_hdr else ("yellow", "blue", "purple")
        return scalar(
            "Colour calibration",
            *(number(f"calibration_{colour}", colour.title(), 50, 1, _DEFAULT_PERCENT) for colour in channels),
        )
    if setting is VideoSetting.CAPTURE_REGION:
        default: str | bool
        choices: tuple[tuple[str | bool, str], ...]
        label = "Capture region"
        if modes := video.capture_modes:
            partial = video.layout is VideoLayout.FOUR_STYLE
            field_label = "Capture mode"
            if partial:
                label = field_label = "Picture style"
            key, default = "capture_mode", next(iter(modes))
            choices = tuple((value, value.title()) for value in modes)
        else:
            field_label = "Capture area"
            key, default, partial = "full_screen", bool(defaults.whole_screen), video.fresh_mode
            choices = ((True, "Full screen"), (False, "Part screen"))
        return scalar(
            label,
            {
                "key": key,
                "label": field_label,
                "section": "general",
                "control": {
                    "kind": "select",
                    "default": default,
                    "options": [{"value": value, "label": name} for value, name in choices],
                },
            },
            partial=partial,
        )
    if setting is VideoSetting.SOUND_EFFECTS:
        return scalar(
            "Sound effects",
            switch("sound_effects", "Sound effects", "general", default=defaults.sound_effects),
            {
                "key": "sound_effects_softness",
                "label": "Softness",
                "section": "general",
                "when_true": "sound_effects",
                "control": {
                    "kind": "number",
                    "default": defaults.softness,
                    "min": video.softness_bounds[0],
                    "max": video.softness_bounds[1],
                },
            },
            partial=video.fresh_mode,
        )
    if setting is VideoSetting.WHOLE_RELATIVE_BRIGHTNESS:
        return scalar(
            "Whole-strip brightness",
            number(setting.value, "Whole-strip brightness", 50, 1, _DEFAULT_PERCENT),
            partial=True,
        )
    if setting is VideoSetting.HDR_CONTRAST:
        return scalar(
            "HDR contrast",
            number(setting.value, "HDR contrast", HDR_POSITIONS.start, HDR_POSITIONS.start, HDR_POSITIONS[-1]),
            partial=True,
        )
    if setting is VideoSetting.BLACK_BORDER:
        return scalar(
            "Black bar elimination",
            switch("black_border", "Black bar elimination", "image"),
        )
    if setting is VideoSetting.BLANK_SCREEN:
        policy = video.blank_screen
        if policy is None:
            raise ValueError("blank screen needs a default policy")
        if video.hdmi:
            return scalar(
                "Blank screen",
                switch("blank_screen", "Blank screen", "general"),
                {
                    "key": "blank_screen_duration_seconds",
                    "label": "Delay (seconds)",
                    "section": "general",
                    "when_true": "blank_screen",
                    "control": {
                        "kind": "number",
                        "min": 1,
                        "max": _BLANK_DURATION_MAX,
                        "default": policy.low_brightness_seconds,
                    },
                },
            )
        return scalar(
            "Blank screen",
            switch("blank_screen", "Blank screen", "general"),
            policy={
                "default_detection": policy.detection,
                "default_low_brightness_seconds": policy.low_brightness_seconds,
                "default_same_tone_seconds": policy.same_tone_seconds,
                "duration_min": 0,
                "duration_max": _BLANK_DURATION_MAX,
                **(
                    {"timer_choices": video.blank_screen_timer_choices._asdict()}
                    if video.blank_screen_timer_choices is not None
                    else {}
                ),
            },
        )
    if setting is VideoSetting.SATURATION:
        return scalar(
            "Saturation",
            number(setting.value, "Saturation", defaults.saturation, *video.saturation_bounds),
            partial=video.fresh_mode,
        )
    if setting is VideoSetting.WHITE_BALANCE:
        positions = video.white_balance_positions
        direct = video.white_balance is WhiteBalanceScale.DIRECT_POSITION
        return scalar(
            "White balance",
            {
                "key": "white_balance_position",
                "label": "White balance",
                "section": "image",
                "control": {
                    "kind": "number",
                    "default": None if direct else max(1, (len(positions) + 1) // 2),
                    "min": positions.start,
                    "max": max(1, positions.stop - 1),
                    **({} if direct else {"endpoints": ["Cool", "Warm"]}),
                },
            },
        )
    if setting is not VideoSetting.RELATIVE_BRIGHTNESS:
        raise ValueError(f"unknown video setting {setting}")
    return {
        "id": setting.value,
        "label": "Relative brightness",
        "kind": "zones",
        "key": "relative_brightness",
        "zones": list(video.brightness_zones),
        "min": 1,
        "max": _DEFAULT_PERCENT,
        "default": _DEFAULT_PERCENT,
        **({"partial": True} if video.inline_zones else {}),
    }
