"""Per-device Effect Studio facts derived from a resolved model."""

from dataclasses import asdict
from typing import Any

from ..effects.content import NATIVE_KINDS, SCENE_GROUPS_KIND, STATIC_RGB_KIND
from ..effects.layers import preset_layer_content
from ..effects.native import content as native_content
from ..effects.templates import native_template_id
from ..models.authoring import SAME_FAMILIES
from ..models.layered_presets import LayerLimits
from ..models.music import NO_MUSIC, Music, MusicMode, MusicParameterSpec, Repeated, passes
from ..models.product import Resolved
from ..models.refusals import VideoSettingWhileOn
from ..models.static_colour import BulbChoices
from ..models.video import VIDEO_ZONES, BlankScreenControl, Video, VideoControl
from ..models.vocab import (
    Capability,
    EffectKind,
    EffectName,
    OwnPaletteFamily,
    PaletteFamily,
    PaletteSpec,
    VideoSetting,
)
from ..protocol.writers import video_settings as video_wire

BlankScreenDetection = video_wire.Video.BlankScreenDetection
_VIDEO_SETTINGS = (
    VideoSetting.CAPTURE_REGION,
    VideoSetting.SOUND_EFFECTS,
    VideoSetting.BLANK_SCREEN,
    VideoSetting.BLACK_BORDER,
    VideoSetting.SATURATION,
    VideoSetting.WHITE_BALANCE,
    VideoSetting.RELATIVE_BRIGHTNESS,
    VideoSetting.WHOLE_RELATIVE_BRIGHTNESS,
)


def catalogue(model: Resolved) -> dict[str, Any]:
    groups = scene_groups(model)
    authored: dict[str, Any] = {}
    for route in model.effects.values():
        if route.editor is not None:
            authored.update(route.editor.studio())
    for preset in model.native_presets:
        if (offered := preset.body.studio()) is not None and preset.body.kind in model.effects:
            if preset in model.native_starts:
                authored[f"{preset.body.kind}_start"] = native_template_id(model, preset)
            for end, source in model.section_sources.items():
                if preset == source:
                    authored[f"{preset.body.kind}_{end}"] = native_template_id(model, preset)
                    sections = model.section_editor
                    assert sections is not None
                    authored[f"{preset.body.kind}_names"] = {
                        "first": sections.first_name,
                        "second": sections.second_name,
                        "basic": sections.basic_name,
                        "advanced": sections.advanced_name,
                        "none": sections.none_name,
                    }
            authored.setdefault(f"{preset.body.kind}s", []).append(
                {
                    "id": native_template_id(model, preset),
                    "label": preset.name,
                    **offered,
                    "content": native_content(preset.body, preset.family),
                }
            )
    if "drawing" in authored:
        if model.brush is None:
            raise ValueError(f"{model.sku} offers drawing without a brush colour")
        authored["drawing"] = {**authored["drawing"], "ink": list(model.brush)}
    custom_kinds = [
        str(kind)
        for kind in dict.fromkeys((*EffectKind, *model.effects))
        if kind in model.effects and _editable(model, kind, authored)
    ]
    if Capability.SEGMENT_RGB in model.capabilities and model.segments > 0:
        custom_kinds.append(STATIC_RGB_KIND)
    if groups is not None:
        custom_kinds.append(SCENE_GROUPS_KIND)
    return {
        "custom_kinds": custom_kinds,
        "painted": _painted(model),
        "palette": _palette(model),
        "layered": _layered(model),
        "layer_limits": _layer_limits(model.layer_limits),
        **({"bulbs": _bulbs(colour.bulbs)} if (colour := model.static_colour) and colour.bulbs else {}),
        **_brush(model, STATIC_RGB_KIND in custom_kinds),
        **authored,
        **({SCENE_GROUPS_KIND: groups} if groups is not None else {}),
        "music": _music(model),
        "video": _video(model),
    }


def _bulbs(bulbs: BulbChoices) -> dict[str, Any]:
    return {"brush": [list(c) for c in bulbs.brush], "zones": list(bulbs.zones), "looks": dict(bulbs.looks)}


def _brush(model: Resolved, segments: bool) -> dict[str, Any]:
    if not segments and _painted(model) is None:
        return {}
    if model.brush is None:
        raise ValueError(f"{model.sku} offers painting without a brush colour")
    return {"brush_colour": list(model.brush)}


def _editable(model: Resolved, kind: EffectName, authored: dict[str, Any]) -> bool:
    """Whether Studio can edit the kind from blank, rather than only from one of the lamp's templates."""
    if kind == EffectKind.PAINTED:
        return model.paint is not None
    editor = model.effects[kind].editor
    return bool(editor.studio()) if editor else kind not in NATIVE_KINDS or f"{kind}s" in authored


def scene_groups(model: Resolved) -> dict[str, Any] | None:
    if model.scene_grouping is None or not model.scene_groups or model.scenes is None:
        return None
    scenes = [
        {"scene_id": scene.template[0], "effect_id": scene.template[1], "name": scene.label}
        for scene in model.scenes.by_name.values()
        if scene.template is not None and model.scene_grouping.accepts(model.scenes, scene)
    ]
    if not scenes:
        return None
    return {
        "groups": [{"lights": lights, "reversed": reverse} for lights, reverse in model.scene_groups],
        "scenes": scenes,
        "directions": list(model.scene_grouping.direction_labels),
        "layout": {
            "max_groups": model.scene_grouping.most,
            "min_group_lights": model.scene_grouping.fewest_lights,
            "min_lights_to_split": model.scene_grouping.fewest_to_split,
        },
    }


def video_settings(model: Resolved) -> tuple[VideoSetting, ...]:
    if Capability.VIDEO not in model.capabilities or model.video is None:
        return ()
    return tuple(setting for setting in _VIDEO_SETTINGS if setting in model.video_settings)


def _painted(model: Resolved) -> dict[str, Any] | None:
    route = model.effects.get(EffectKind.PAINTED)
    if route is None or model.paint is None:
        return None
    paint = model.paint
    painted: dict[str, Any] = {
        "count": model.paint_count,
        "background": list(paint.background),
        "effects": [{"id": style.key, "label": style.label} for style in paint.styles],
        "defaults": {"effect": paint.default_style, "speed": paint.speed.start, "brightness": paint.brightness.start},
        "speed_min": paint.speed.low,
        "speed_max": paint.speed.high,
        "brightness_min": paint.brightness.low,
        "brightness_max": paint.brightness.high,
    }
    if paint.background_brightness is not None:
        painted["defaults"]["background_brightness"] = paint.background_brightness.start
        painted["background_brightness_min"] = paint.background_brightness.low
        painted["background_brightness_max"] = paint.background_brightness.high
    return painted


def _palette(model: Resolved) -> dict[str, Any] | None:
    kinds = {EffectKind.PALETTE, EffectKind.PALETTE_COMBINED}
    if not kinds.intersection(model.effects) or model.palette is None:
        return None
    return {
        "effects": _effects(model.palette, model.palette.families),
        "default_palette": [list(colour) for colour in model.palette.default_colours],
        "palette_min": min(family.palette_min for family in model.palette.families),
        "palette_max": max(family.palette_max for family in model.palette.families),
        "multi_max": model.palette.combined_max,
        **(
            {
                "sections": {
                    "names": list(model.palette.combined_names),
                    "effects": _effects(
                        model.palette,
                        model.palette.families
                        if model.palette.combined_families == SAME_FAMILIES
                        else model.palette.combined_families,
                    ),
                    "start_effect": model.palette.combined_start,
                }
            }
            if model.palette.combined_names
            else {}
        ),
        "start_effect": model.palette.start_effect,
        "speed_min": model.palette.combined_speed_min,
        "speed_max": model.palette.combined_speed_max,
    }


def _effects(palette: PaletteSpec, families: tuple[PaletteFamily, ...]) -> list[dict[str, Any]]:
    return [
        {
            "id": family.key,
            "label": family.label,
            "family": family.code,
            "category": "single_layer",
            "rate": family.rate,
            "rate_min": family.speed_min if family.fixed_speed is None else family.fixed_speed,
            "rate_default": family.speed_default,
            **({"palette_default": [*map(list, family.colours_default)]} if family.colours_default else {}),
            **(family.studio() if isinstance(family, OwnPaletteFamily) else {}),
            "rate_max": family.speed_max if family.fixed_speed is None else family.fixed_speed,
            **({"secondary": list(family.secondary_bounds)} if family.secondary_bounds else {}),
            **(
                {
                    "secondary_default": family.secondary_default
                    if family.secondary_default == "palette"
                    else list(family.secondary_default),
                    "secondary_label": family.secondary_label,
                }
                if family.secondary_default
                else {}
            ),
            "multi_rate_min": palette.combined_speed_min,
            "supports_multi": family.supports_multi,
            "palette_max": family.palette_max,
            "palette_min": family.palette_min,
            "start_style": family.start_style,
            "style_label": family.style_label,
            "styles": [
                {
                    "id": style.key,
                    "label": style.label,
                    "style": style.code,
                    **({"motion": style.motion} if style.motion else {}),
                    **({"palette_min": style.palette_min} if (style.palette_min or 0) > family.palette_min else {}),
                }
                for style in family.substyles
            ],
        }
        for family in families
    ]


def _layer_limits(limits: LayerLimits | None) -> dict[str, Any] | None:
    if limits is None:
        return None
    return {
        "effects": None if limits.effects is None else asdict(limits.effects),
        "scenes": None if limits.scenes is None else asdict(limits.scenes),
        "fewest_colours": limits.fewest_colours,
        "brightness_orders": list(limits.brightness_orders),
        "movement_directions": list(limits.movement_directions),
        "brightness_types": list(limits.brightness_types),
        "distributions": [
            {"label": label, "directions": list(directions)} for label, directions in limits.distributions
        ],
        "blank_layer": _blank_layer(limits),
        "move_distance": asdict(limits.move_distance),
        "fill_patterns": [asdict(pattern) for pattern in limits.fill_patterns],
        "editor_lights": limits.editor_lights,
    }


def _blank_layer(limits: LayerLimits) -> dict[str, Any]:
    """The lamp's blank layer, its fill pattern holding what that pattern starts with."""
    content = preset_layer_content(limits.blank)
    selection = content["selection"]
    for pattern in limits.fill_patterns:
        if pattern.type != selection["type"]:
            continue
        for parameter in pattern.parameters:
            value = parameter.opening(limits.editor_lights)
            if parameter.key == "quantity":  # spans both bytes
                selection["param_1"], selection["param_2"] = divmod(value, 256)
            else:
                selection[parameter.key] = value
    return content


def _layered(model: Resolved) -> dict[str, Any] | None:
    if EffectKind.LAYERED not in model.effects:
        return None
    assert model.layer_limits is not None
    return {
        "default_layer": _blank_layer(model.layer_limits),
        "templates": [
            {
                "id": f"template:native-diy:{preset.preset_id}",
                "label": preset.name,
                "category": preset.category,
                "settings": [setting.studio() for setting in preset.editor.settings],
            }
            for preset in model.layered_presets
        ],
    }


def _music(model: Resolved) -> dict[str, Any] | None:
    if Capability.MUSIC not in model.capabilities or model.music is None:
        return None
    return {
        "modes": [{"id": mode.slug, "label": mode.label} for mode in model.music.modes],
        "start_mode": model.music.start_mode,
        "settings": {mode.slug: _music_settings(mode) for mode in model.music.modes},
        "sensitivity_min": model.music.sensitivity_max
        if isinstance(model.music.carry.sensitivity, Repeated)
        else model.music.sensitivity_min,
        "sensitivity_max": model.music.sensitivity_max,
        "sensitivity_start": model.music.sensitivity_start,
        "carry": _carry(model.music),
    }


def _carry(music: Music) -> dict[str, Any]:
    carry = music.carry
    slugs = [mode.slug for mode in music.modes]
    return {
        name: [slug for slug in slugs if passes(among, slug)]
        for name, among in (("style", carry.style), ("colour_mode", carry.colour_mode), ("colour", carry.colour))
    }


def _music_settings(mode: MusicMode) -> dict[str, Any]:
    return {
        "available": True,
        "colour": "specified" in mode.colour_modes,
        **({"colour_default": list(mode.default_colour)} if mode.default_colour else {}),
        "starts_fixed": mode.default_colour_mode == "specified",
        **({"colour_fixed": True} if mode.colour_modes == ("specified",) else {}),
        **(
            {"colour_targets": [{"id": key, "label": mode.colour_target_labels[key]} for key in mode.colour_targets]}
            if mode.colour_targets
            else {}
        ),
        "palette_size": len(mode.preset.palette) if mode.preset else 0,
        **(
            {
                "part_palettes": {
                    part: {choice.slug: _music_palette(choice) for choice in choices if choice.code != NO_MUSIC}
                    for part, choices in mode.parts.items()
                }
            }
            if mode.parts
            else {}
        ),
        **({"palette": _music_palette(mode)} if mode.preset else {}),
        **({"style_labels": list(mode.style_labels)} if mode.style_labels else {}),
        "calm_default": mode.default_calm,
        "parameters": {key: _music_parameter(mode, key, spec) for key, spec in mode.parameters.items()},
    }


def _music_palette(mode: MusicMode) -> dict[str, Any]:
    assert mode.preset is not None and mode.palette_range is not None
    minimum, maximum = mode.palette_range
    return {"min": minimum, "max": maximum, "default": [list(colour) for colour in mode.preset.palette]}


def _music_parameter(mode: MusicMode, name: str, spec: MusicParameterSpec) -> dict[str, Any]:
    default = list(spec.default) if isinstance(spec.default, tuple) else spec.default
    if spec.kind == "colour":
        return {"kind": spec.kind, "label": spec.label, "default": default, "allow_none": spec.allow_none}
    parts = mode.parts.get(name)
    return {
        "kind": spec.kind,
        "label": spec.label,
        "default": default,
        "options": list(spec.options),
        "option_labels": [choice.label for choice in parts]
        if parts
        else [spec.labels[option] for option in spec.options],
        **({"min": spec.minimum, "max": spec.maximum, "counted": spec.counted} if spec.kind == "number" else {}),
    }


def _video(model: Resolved) -> dict[str, Any] | None:
    if Capability.VIDEO not in model.capabilities or model.video is None:
        return None
    return {
        "modes": [{"id": mode.slug, "label": mode.label} for mode in model.video.modes],
        "settings": [
            *(_video_setting(model.video, setting) for setting in video_settings(model)),
            *(_own_video_setting(model, control) for control in model.video.controls),
        ],
    }


def _own_video_setting(model: Resolved, control: VideoControl) -> dict[str, Any]:
    held = next((r for r in model.refusals if isinstance(r, VideoSettingWhileOn) and r.setting == control.read), None)
    return {
        "id": control.read,
        "label": control.label,
        "kind": "scalar",
        "fields": [
            {"key": item.key, "label": item.label, "section": "image", "control": item.control}
            for item in control.fields
        ],
        "blank_screen_policy": None,
        **({"partial": True} if control.partial else {}),
        **({"off_while": held.switch, "off_reason": held.message} if held else {}),
    }


def _detections(blank: BlankScreenControl) -> list[dict[str, Any]]:
    """Each way of telling the screen is blank, with the delay that goes with it."""
    timers = blank.timers
    assert timers is not None
    delays = {
        BlankScreenDetection.low_brightness: (
            "blank_screen_low_brightness_duration_seconds",
            timers.low_brightness,
            blank.policy.low_brightness_seconds,
        ),
        BlankScreenDetection.same_tone: (
            "blank_screen_same_tone_duration_seconds",
            timers.same_tone,
            blank.policy.same_tone_seconds,
        ),
    }
    offered = []
    for detection in timers.detections:
        key, choices, default = delays[BlankScreenDetection(detection.code)]
        delay = {"key": key, "label": detection.delay_label, "choices": choices, "default": default}
        offered.append({"value": detection.code, "label": detection.label, "delay": delay})
    return offered


def _video_setting(video: Video, setting: VideoSetting) -> dict[str, Any]:
    defaults = video.contract.authoring
    names = video.names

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

    def switch(key: str, label: str, section: str, *, default: bool) -> dict[str, Any]:
        return {"key": key, "label": label, "section": section, "control": {"kind": "switch", "default": default}}

    if setting is VideoSetting.CAPTURE_REGION:
        default: str | bool
        choices: tuple[tuple[str | bool, str], ...]
        if captures := video.contract.captures:
            label, field_label, partial = captures.title, captures.label, captures.partial
            choices = tuple((name, captures.labels[name]) for name, _value in captures.choices)
            key, default = "capture_mode", captures.start
        else:
            assert video.contract.areas
            areas = video.contract.areas
            label, field_label = areas.title, areas.label
            key, default, partial = "full_screen", bool(defaults.whole_screen), video.contract.partial_edits
            choices = ((True, areas.whole), (False, areas.part))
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
        assert names.sound_effects and names.softness
        return scalar(
            names.sound_effects,
            switch("sound_effects", names.sound_effects, "general", default=defaults.sound_effects),
            {
                "key": "sound_effects_softness",
                "label": names.softness,
                "section": "general",
                "when_true": "sound_effects",
                "control": {
                    "kind": "number",
                    "default": defaults.softness,
                    "min": video.contract.levels[0],
                    "max": video.contract.levels[1],
                },
            },
            partial=video.contract.partial_edits,
        )
    if setting is VideoSetting.WHOLE_RELATIVE_BRIGHTNESS:
        level = video.contract.brightness or video.whole_brightness
        assert level is not None
        assert names.whole_relative_brightness
        return scalar(
            names.whole_relative_brightness,
            number(setting.value, names.whole_relative_brightness, level.start, level.low, level.high),
            partial=True,
        )
    if setting is VideoSetting.BLACK_BORDER:
        border = video.black_border
        assert border is not None
        assert names.black_border
        return scalar(
            names.black_border,
            switch("black_border", names.black_border, "image", default=border.start),
        )
    if setting is VideoSetting.BLANK_SCREEN:
        blank = video.blank_screen
        if blank is None:
            raise ValueError("blank screen needs a default policy")
        assert names.blank_screen
        policy = blank.policy
        if blank.delay is not None:
            return scalar(
                names.blank_screen,
                switch("blank_screen", names.blank_screen, "general", default=blank.start),
                {
                    "key": blank.delay.key,
                    "label": blank.delay.label,
                    "section": "general",
                    "when_true": "blank_screen",
                    "control": blank.delay.control,
                },
            )
        return scalar(
            names.blank_screen,
            switch("blank_screen", names.blank_screen, "general", default=blank.start),
            policy={"default_detection": policy.detection, "detections": _detections(blank)},
        )
    if setting is VideoSetting.SATURATION:
        return scalar(
            names.saturation,
            number(setting.value, names.saturation, defaults.saturation, *video.contract.levels),
            partial=video.contract.partial_edits,
        )
    if setting is VideoSetting.WHITE_BALANCE:
        balance = video.white_balance
        if balance is None:
            raise ValueError("white balance needs its positions")
        assert names.white_balance
        return scalar(
            names.white_balance,
            {
                "key": "white_balance_position",
                "label": names.white_balance,
                "section": "image",
                "control": {
                    "kind": "number",
                    "min": balance.positions.start,
                    "max": balance.positions.stop - 1,
                    **balance.control,
                },
            },
        )
    if setting is not VideoSetting.RELATIVE_BRIGHTNESS:
        raise ValueError(f"unknown video setting {setting}")
    edges = video.edge_editor
    assert edges is not None and names.relative_brightness and names.edges
    return {
        "id": setting.value,
        "label": names.relative_brightness,
        "kind": "zones",
        "key": "relative_brightness",
        "zones": list(VIDEO_ZONES),
        "zone_labels": dict(zip(VIDEO_ZONES, names.edges, strict=True)),
        "min": edges.low,
        "max": edges.high,
        "default": edges.start,
    }
