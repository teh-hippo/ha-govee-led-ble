"""Versioned, wire-independent custom-effect definitions."""

from __future__ import annotations

import copy
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, Self, assert_never, cast
from uuid import UUID, uuid4

from .const import MODEL_PROFILES
from .effect_content_ids import (
    MULTI_EFFECT_CONTENT_KIND,
    PAINTED_EFFECT_CONTENT_KIND,
    SINGLE_EFFECT_CONTENT_KIND,
    TYPED_MIXED_DIY_CONTENT_KIND,
    TYPED_SINGLE_DIY_CONTENT_KIND,
)
from .effect_limits import (
    MAX_EFFECT_DOCUMENT_BYTES,
    MAX_EFFECT_KIND_LENGTH,
    MAX_EFFECT_NAME_LENGTH,
    MAX_IDENTIFIER_LENGTH,
    MAX_JSON_COLLECTION_ITEMS,
    validate_bounded_string,
    validate_json_document,
    validate_revision,
    validate_timestamp,
)
from .layered_scene import AppliedArea as AppliedArea
from .layered_scene import BrightnessOrder as BrightnessOrder
from .layered_scene import BrightnessPattern as BrightnessPattern
from .layered_scene import CatalogueRef as CatalogueRef
from .layered_scene import Distribution as Distribution
from .layered_scene import EffectLayer as EffectLayer
from .layered_scene import LayeredEffect as LayeredEffect
from .layered_scene import LayeredScene as LayeredScene
from .layered_scene import LayeredSceneValidationError as LayeredSceneValidationError
from .layered_scene import Movement as Movement
from .layered_scene import Selection as Selection
from .layered_scene import SelectionType as SelectionType
from .layered_scene import (
    _as_mapping,
    _hex_bytes,
    _optional_int,
    _required_bool,
    _required_int,
    _required_mapping,
    _required_sequence,
    _required_str,
    _validate_bool,
    layered_effect_from_value,
    layered_effect_to_value,
    layered_scene_from_value,
    layered_scene_to_value,
)
from .layered_scene import (
    _catalogue_ref_from_value as _catalogue_ref_from_dict,
)
from .layered_scene import (
    _catalogue_ref_to_value as _catalogue_ref_to_dict,
)
from .music_semantics import MusicZone
from .native_effect import NativeEffect as NativeEffect
from .native_effect import native_effect_from_value, native_effect_to_value
from .protocol_core import MAX_SCENE_PARAM_BYTES

if TYPE_CHECKING:
    from .effect_contracts import ReleaseCapability

EFFECT_SCHEMA_VERSION = 2
MAX_PALETTE_COLOURS = 0xFF // 3  # DIY palettes encode their RGB byte length in one byte.
MAX_MULTI_EFFECTS = 4
PALETTE_CONFIG_RESERVED_MASK = 0x08

type RGB = tuple[int, int, int]
type JsonValue = str | int | float | bool | None | list["JsonValue"] | dict[str, "JsonValue"]


EffectValidationError = LayeredSceneValidationError


class UnsupportedEffectSchemaError(EffectValidationError):
    """The document uses a schema version this integration cannot read."""


class SourceKind(StrEnum):
    AUTHORED = "authored"
    IMPORTED = "imported"
    CATALOGUE_TEMPLATE = "catalogue_template"
    MIGRATED = "migrated"


@dataclass(frozen=True, slots=True)
class Origin:
    kind: SourceKind = SourceKind.AUTHORED
    source_id: str | None = None

    def __post_init__(self) -> None:
        validate_bounded_string(
            self.source_id or "",
            "source ID",
            maximum=MAX_IDENTIFIER_LENGTH,
            error_type=EffectValidationError,
            allow_empty=True,
        )


@dataclass(frozen=True, slots=True)
class TargetHint:
    model: str
    segment_count: int | None = None

    def __post_init__(self) -> None:
        validate_bounded_string(
            self.model,
            "target model",
            maximum=MAX_IDENTIFIER_LENGTH,
            error_type=EffectValidationError,
        )
        if self.segment_count is not None and self.segment_count < 1:
            raise EffectValidationError("target segment count must be positive")


@dataclass(frozen=True, slots=True)
class StaticRgbComposition:
    segments: tuple[RGB | None, ...]
    rgb_scale: int = 100

    def __post_init__(self) -> None:
        if not 1 <= len(self.segments) <= MAX_JSON_COLLECTION_ITEMS:
            raise EffectValidationError(
                f"static RGB composition must contain 1 to {MAX_JSON_COLLECTION_ITEMS} segments"
            )
        _validate_percent(self.rgb_scale, "RGB scale")
        for colour in self.segments:
            if colour is not None:
                _validate_rgb(colour, "static segment")


@dataclass(frozen=True, slots=True)
class PaintedEffect:
    effect: str
    speed: int
    brightness: int
    segments: tuple[RGB | None, ...]
    background: RGB = (0, 0, 0)
    addressing: str = "segments"
    model: str | None = None

    def __post_init__(self) -> None:
        if self.model is not None:
            _validate_supported_model(self.model, "painted effect")
        validate_bounded_string(
            self.effect,
            "painted effect name",
            maximum=MAX_EFFECT_KIND_LENGTH,
            error_type=EffectValidationError,
        )
        _validate_percent(self.speed, "speed")
        _validate_percent(self.brightness, "brightness")
        _validate_rgb(self.background, "painted background")
        if self.addressing not in {"segments", "physical_ic"}:
            raise EffectValidationError("unknown painted addressing")
        if not 1 <= len(self.segments) <= 255:
            raise EffectValidationError("painted effect must contain 1 to 255 segments")
        for segment in self.segments:
            if segment is not None:
                _validate_rgb(segment, "painted segment")


@dataclass(frozen=True, slots=True)
class SingleEffect:
    family: int
    variant: int
    speed: int
    palette: tuple[RGB, ...]

    def __post_init__(self) -> None:
        _validate_byte(self.family, "family")
        if self.family == 0xFF:
            raise EffectValidationError("family 255 is reserved for Multi")
        _validate_byte(self.variant, "variant")
        _validate_percent(self.speed, "speed")
        _validate_palette(self.palette)


@dataclass(frozen=True, slots=True)
class PaletteDiyEffect:
    model: str
    family: int
    variant: int
    speed: int
    palette: tuple[RGB, ...]

    def __post_init__(self) -> None:
        _validate_identifier(self.model, "model")
        _validate_byte(self.family, "family")
        _validate_byte(self.variant, "variant")
        _validate_percent(self.speed, "speed")
        _validate_palette(self.palette)


@dataclass(frozen=True, slots=True)
class MusicProfile:
    model: str
    mode: str
    sensitivity: int
    colour: RGB | None = None
    calm: bool | None = None
    parameters: Mapping[str, JsonValue] = field(default_factory=dict)
    palette: tuple[RGB, ...] | None = None
    zones: tuple[MusicZone, ...] | None = None

    def __post_init__(self) -> None:
        _validate_identifier(self.model, "model")
        _validate_identifier(self.mode, "mode")
        if self.palette is not None:
            if not isinstance(self.palette, tuple) or not 1 <= len(self.palette) <= 8:
                raise EffectValidationError("music palette must contain 1 to 8 RGB tuples")
            for rgb in self.palette:
                _validate_rgb(rgb, "music palette colour")
                if any(type(channel) is not int for channel in rgb):
                    raise EffectValidationError("music palette channels must be integers")
        profile = MODEL_PROFILES.get(self.model)
        if profile is None:
            raise EffectValidationError(f"unsupported music-profile model {self.model!r}")
        _validate_range(
            self.sensitivity,
            "sensitivity",
            minimum=profile.music_sensitivity_min,
            maximum=profile.music_sensitivity_max,
        )
        if self.colour is not None:
            _validate_rgb(self.colour, "colour")
        if self.calm is not None and not isinstance(self.calm, bool):
            raise EffectValidationError("calm must be a boolean or null")
        if not isinstance(self.parameters, Mapping):
            raise EffectValidationError("parameters must be a mapping")
        parameters = copy.deepcopy(dict(self.parameters))
        validate_json_document(
            parameters,
            "parameters",
            maximum_bytes=MAX_EFFECT_DOCUMENT_BYTES,
            error_type=EffectValidationError,
        )
        object.__setattr__(self, "parameters", MappingProxyType(parameters))
        if self.zones is not None:
            from .native_effect_codecs import native_effect_codec_for_target

            codec = native_effect_codec_for_target(self.model)
            zone_geometry = (
                tuple((name, 0, 0) for name in codec.combined_music_zones[0])
                if codec is not None and self.mode == "combined" and codec.combined_music_zones
                else profile.native_zones
            )
            if not isinstance(self.zones, tuple) or not zone_geometry or len(self.zones) != len(zone_geometry):
                raise EffectValidationError("music zones must match the model's native geometry")
            for zone, (name, _, _) in zip(self.zones, zone_geometry, strict=True):
                if not isinstance(zone, MusicZone) or zone.id != name:
                    raise EffectValidationError("music zone identity or order is invalid")
                if zone.calm is not None and type(zone.calm) is not bool:
                    raise EffectValidationError("music zone style must be a boolean")
                if zone.calm is not None and (codec is None or not codec.allows_zone_style):
                    raise EffectValidationError("music source style is not qualified for this model")
                _validate_identifier(zone.mode, "music zone mode")
                if not isinstance(zone.parameters, Mapping):
                    raise EffectValidationError("music zone parameters must be a mapping")
                if zone.palette is not None:
                    if not isinstance(zone.palette, tuple) or not 1 <= len(zone.palette) <= 8:
                        raise EffectValidationError("music zone palette must contain 1 to 8 RGB tuples")
                    for rgb in zone.palette:
                        _validate_rgb(rgb, "music zone palette colour")
                        if any(type(channel) is not int for channel in rgb):
                            raise EffectValidationError("music zone palette channels must be integers")
                if zone.body is not None and (not isinstance(zone.body, bytes) or not 1 <= len(zone.body) <= 256):
                    raise EffectValidationError("music zone body must contain 1 to 256 bytes")
                validate_json_document(
                    dict(zone.parameters),
                    "music zone parameters",
                    maximum_bytes=MAX_EFFECT_DOCUMENT_BYTES,
                    error_type=EffectValidationError,
                )

    def __deepcopy__(self, memo: dict[int, Any]) -> Self:
        return replace(
            self,
            parameters=copy.deepcopy(dict(self.parameters), memo),
            zones=None if self.zones is None else copy.deepcopy(self.zones, memo),
        )


def _validate_supported_model(value: str, feature: str) -> None:
    _validate_identifier(value, f"{feature} model")
    if value not in MODEL_PROFILES:
        raise EffectValidationError(f"unsupported {feature} model {value!r}")


def _validate_video_setting(value: object | None, name: str, *, supported: bool) -> None:
    if not supported and value is not None:
        raise EffectValidationError(f"{name} is not supported for this model")


@dataclass(frozen=True, slots=True)
class RelativeBrightness:
    left: int
    top: int
    right: int
    bottom: int
    strip_left: int | None = None
    strip_right: int | None = None

    def __post_init__(self) -> None:
        _validate_range(self.left, "left", minimum=1, maximum=100)
        _validate_range(self.top, "top", minimum=1, maximum=100)
        _validate_range(self.right, "right", minimum=1, maximum=100)
        _validate_range(self.bottom, "bottom", minimum=1, maximum=100)
        for value in (self.strip_left, self.strip_right):
            if value is not None:
                _validate_range(value, "strip brightness", minimum=1, maximum=100)


@dataclass(frozen=True, slots=True)
class VideoProfile:
    model: str
    mode: str
    full_screen: bool | None
    saturation: int | None
    sound_effects: bool | None
    sound_effects_softness: int | None
    white_balance_position: int | None
    relative_brightness: RelativeBrightness | None
    blank_screen: bool | None
    blank_screen_duration_seconds: int | None = None
    white_balance_value: int | None = None
    black_border: bool | None = None
    hdr_enabled: bool | None = None
    hdr_contrast: int | None = None
    blank_screen_detection: int | None = None
    blank_screen_low_brightness_duration_seconds: int | None = None
    blank_screen_same_tone_duration_seconds: int | None = None
    whole_relative_brightness: int | None = None
    video_sensitivity: int | None = None
    hdmi_input: int | None = None
    hdmi_box_light: bool | None = None
    hdmi_box_brightness: int | None = None
    hdmi_box_automatic: bool | None = None
    hdmi_box_effect: int | None = None
    color_calibration: tuple[int, ...] | None = None

    def __post_init__(self) -> None:
        _validate_identifier(self.model, "model")
        _validate_identifier(self.mode, "mode")
        profile = MODEL_PROFILES.get(self.model)
        if profile is None or not profile.supports_video_mode:
            raise EffectValidationError(f"unsupported video-profile model {self.model!r}")
        if self.mode not in profile.video_modes:
            raise EffectValidationError(f"{self.model} does not support video mode {self.mode}")
        for value, name, supported in (
            (self.full_screen, "full_screen", profile.supports_video_capture_region),
            (self.saturation, "saturation", profile.supports_video_saturation),
            (self.sound_effects, "sound_effects", profile.supports_video_sound_effects),
            (self.sound_effects_softness, "sound_effects_softness", profile.supports_video_sound_effects),
            (self.video_sensitivity, "video_sensitivity", profile.supports_video_sensitivity),
            (self.hdmi_input, "hdmi_input", profile.supports_hdmi_input),
            (self.hdmi_box_light, "hdmi_box_light", profile.supports_hdmi_box_light),
            (self.hdmi_box_brightness, "hdmi_box_brightness", profile.supports_hdmi_box_light),
            (self.hdmi_box_automatic, "hdmi_box_automatic", profile.supports_hdmi_box_light),
            (self.hdmi_box_effect, "hdmi_box_effect", profile.supports_hdmi_box_light),
            (self.color_calibration, "color_calibration", profile.supports_video_color_calibration),
            (self.white_balance_position, "white_balance_position", profile.supports_white_balance),
            (self.white_balance_value, "white_balance_value", profile.supports_white_balance),
            (
                self.relative_brightness,
                "relative_brightness",
                profile.supports_relative_brightness or profile.video_embeds_relative_brightness,
            ),
            (self.whole_relative_brightness, "whole_relative_brightness", profile.supports_whole_relative_brightness),
            (self.blank_screen, "blank_screen", profile.supports_blank_screen),
            (self.black_border, "black_border", profile.supports_black_border),
            (self.hdr_enabled, "hdr_enabled", profile.supports_hdr_contrast),
            (self.hdr_contrast, "hdr_contrast", profile.supports_hdr_contrast),
        ):
            _validate_video_setting(value, name, supported=supported)
        if self.full_screen is not None:
            _validate_bool(self.full_screen, "full_screen")
        if self.saturation is not None:
            _validate_range(self.saturation, "saturation", minimum=profile.video_saturation_min, maximum=100)
        if self.sound_effects is not None:
            _validate_bool(self.sound_effects, "sound_effects")
        if self.sound_effects_softness is not None:
            _validate_range(
                self.sound_effects_softness,
                "sound_effects_softness",
                minimum=profile.video_softness_min,
                maximum=profile.video_softness_max,
            )
        if self.video_sensitivity is not None:
            _validate_range(
                self.video_sensitivity,
                "video_sensitivity",
                minimum=profile.video_sensitivity_min,
                maximum=profile.video_sensitivity_max,
            )
        if self.hdmi_input is not None:
            _validate_range(
                self.hdmi_input,
                "hdmi_input",
                minimum=1,
                maximum=profile.hdmi_input_count,
            )
        box_values = (
            self.hdmi_box_light,
            self.hdmi_box_brightness,
            self.hdmi_box_automatic,
            self.hdmi_box_effect,
        )
        if any(value is not None for value in box_values) and any(value is None for value in box_values):
            raise EffectValidationError("HDMI box light requires enabled, brightness, automatic and effect")
        if self.hdmi_box_light is not None:
            assert self.hdmi_box_brightness is not None
            assert self.hdmi_box_automatic is not None
            assert self.hdmi_box_effect is not None
            _validate_bool(self.hdmi_box_light, "hdmi_box_light")
            _validate_range(self.hdmi_box_brightness, "hdmi_box_brightness", minimum=1, maximum=100)
            _validate_bool(self.hdmi_box_automatic, "hdmi_box_automatic")
            _validate_range(
                self.hdmi_box_effect,
                "hdmi_box_effect",
                minimum=0,
                maximum=profile.hdmi_box_effect_max,
            )
        if self.color_calibration is not None:
            if not isinstance(self.color_calibration, tuple) or len(self.color_calibration) not in {3, 4}:
                raise EffectValidationError("color_calibration must contain three or four channels")
            for value in self.color_calibration:
                _validate_range(
                    value,
                    "color-calibration channel",
                    minimum=profile.video_color_calibration_min,
                    maximum=profile.video_color_calibration_max,
                )
        if self.whole_relative_brightness is not None:
            _validate_range(self.whole_relative_brightness, "whole_relative_brightness", minimum=0, maximum=100)
        if self.white_balance_position is not None:
            if profile.video_white_balance_representation != "position":
                raise EffectValidationError("white_balance_position requires position calibration")
            _validate_range(
                self.white_balance_position,
                "white_balance_position",
                minimum=profile.video_white_balance_min,
                maximum=profile.video_white_balance_max,
            )
        if self.white_balance_value is not None:
            if profile.video_white_balance_representation != "scalar":
                raise EffectValidationError("white_balance_value requires scalar calibration")
            _validate_range(
                self.white_balance_value,
                "white_balance_value",
                minimum=profile.video_white_balance_min,
                maximum=profile.video_white_balance_max,
            )
        if self.relative_brightness is not None and not isinstance(self.relative_brightness, RelativeBrightness):
            raise EffectValidationError("relative_brightness must be a relative-brightness mapping")
        if self.relative_brightness is not None:
            for zone in ("left", "top", "right", "bottom", "strip_left", "strip_right"):
                if (getattr(self.relative_brightness, zone) is not None) != (zone in profile.video_brightness_zones):
                    raise EffectValidationError("relative brightness must match the model topology")
        if self.blank_screen is not None:
            _validate_bool(self.blank_screen, "blank_screen")
        if self.blank_screen_duration_seconds is not None:
            if profile.blank_screen_representation != "hdmi":
                raise EffectValidationError("blank_screen_duration_seconds requires HDMI blank-screen policy")
            if self.blank_screen is None:
                raise EffectValidationError("blank-screen duration requires the toggle")
            _validate_range(
                self.blank_screen_duration_seconds,
                "blank_screen_duration_seconds",
                minimum=profile.blank_screen_duration_min,
                maximum=profile.blank_screen_duration_max,
            )
        if self.black_border is not None:
            _validate_bool(self.black_border, "black_border")
        if (self.hdr_enabled is None) != (self.hdr_contrast is None):
            raise EffectValidationError("HDR requires both enabled and contrast values")
        if self.hdr_enabled is not None:
            _validate_bool(self.hdr_enabled, "hdr_enabled")
        if self.hdr_contrast is not None:
            _validate_range(
                self.hdr_contrast,
                "hdr_contrast",
                minimum=profile.video_hdr_contrast_min,
                maximum=profile.video_hdr_contrast_max,
            )
        policy = (
            self.blank_screen_detection,
            self.blank_screen_low_brightness_duration_seconds,
            self.blank_screen_same_tone_duration_seconds,
        )
        if any(value is not None for value in policy):
            if profile.blank_screen_representation != "camera":
                raise EffectValidationError("camera blank-screen policy is not supported for this model")
            if self.blank_screen is None or any(value is None for value in policy):
                raise EffectValidationError("blank-screen policy requires the toggle, detection and both durations")
            assert policy[0] is not None
            _validate_range(policy[0], "blank_screen_detection", minimum=1, maximum=2)
            for value in policy[1:]:
                assert value is not None
                _validate_range(value, "blank-screen duration seconds", minimum=0, maximum=65535)


@dataclass(frozen=True, slots=True)
class EffectPair:
    family: int
    variant: int

    def __post_init__(self) -> None:
        _validate_byte(self.family, "effect family")
        if self.family == 0xFF:
            raise EffectValidationError("effect family 255 is reserved for Multi")
        _validate_byte(self.variant, "effect variant")


def _typed_diy_capability(model: str, workflow: str) -> ReleaseCapability:
    _validate_identifier(model, "typed DIY model")
    from .effect_contracts import CapabilityWorkflow, ContentProjection, release_capability

    capability_workflow = CapabilityWorkflow(workflow)
    capability = release_capability(model, capability_workflow)
    if capability is None or capability.content_projection is not ContentProjection.TYPED_DIY:
        raise EffectValidationError("typed DIY content requires an admitted release capability")
    return capability


def _validate_typed_diy_pair(model: str, workflow: str, family: int, variant: int) -> None:
    _validate_byte(family, "family")
    _validate_byte(variant, "variant")
    if (family, variant) not in _typed_diy_capability(model, workflow).typed_diy_pairs:
        raise EffectValidationError(f"unsupported {model} typed DIY family/variant pair ({family}, {variant})")


@dataclass(frozen=True, slots=True)
class TypedSingleDiyEffect:
    model: str
    family: int
    variant: int
    speed: int
    palette: tuple[RGB, ...]

    def __post_init__(self) -> None:
        _validate_typed_diy_pair(self.model, "single", self.family, self.variant)
        _validate_percent(self.speed, "speed")
        _validate_palette(self.palette)


@dataclass(frozen=True, slots=True)
class TypedMixedDiyEffect:
    model: str
    components: tuple[EffectPair, ...]
    speed: int
    palette: tuple[RGB, ...]

    def __post_init__(self) -> None:
        _typed_diy_capability(self.model, "multi")
        if not 1 <= len(self.components) <= MAX_MULTI_EFFECTS:
            raise EffectValidationError(f"mixed DIY must contain 1 to {MAX_MULTI_EFFECTS} components")
        if any(not isinstance(component, EffectPair) for component in self.components):
            raise EffectValidationError("mixed DIY components must be effect pairs")
        for component in self.components:
            _validate_typed_diy_pair(self.model, "multi", component.family, component.variant)
        _validate_percent(self.speed, "speed")
        _validate_palette(self.palette)


@dataclass(frozen=True, slots=True)
class MultiEffect:
    effects: tuple[EffectPair, ...]
    speed: int
    palette: tuple[RGB, ...]

    def __post_init__(self) -> None:
        if not 1 <= len(self.effects) <= MAX_MULTI_EFFECTS:
            raise EffectValidationError(f"Multi must contain 1 to {MAX_MULTI_EFFECTS} effects")
        _validate_percent(self.speed, "speed")
        _validate_palette(self.palette)


_RETAINED_SCENE_KINDS = {
    ("workshop", "rgb"): "workshop_rgb",
    ("workshop", "rgbic_v1"): "workshop",
    ("workshop", "rgbic_v2"): "workshop_rgbic_v2",
    ("shared_scene", "rgb"): "shared_scene_rgb",
    ("shared_scene", "rgbic_v1"): "shared_scene_rgbic_v1",
}


@dataclass(frozen=True, slots=True)
class RetainedSceneEffect:
    model: str
    template: str
    effect: LayeredEffect | None
    raw_param: bytes = b""
    trailing_padding: int = 0
    carrier: str = "rgbic_v1"
    application: str = "workshop"

    def __post_init__(self) -> None:
        _validate_supported_model(self.model, "Retained scene")
        _validate_identifier(self.template, "Retained scene template")
        if (self.application, self.carrier) not in _RETAINED_SCENE_KINDS:
            raise EffectValidationError("Unknown retained scene application or carrier")
        if self.carrier == "rgb":
            if self.effect is not None or not self.raw_param or self.trailing_padding:
                raise EffectValidationError("RGB Workshop requires retained source bytes without layered content")
        elif not isinstance(self.effect, LayeredEffect):
            raise EffectValidationError("Workshop effect must be layered content")
        if not isinstance(self.raw_param, bytes):
            raise EffectValidationError("Workshop source parameter must be bytes")
        if (
            not isinstance(self.trailing_padding, int)
            or isinstance(self.trailing_padding, bool)
            or not 0 <= self.trailing_padding <= MAX_SCENE_PARAM_BYTES
        ):
            raise EffectValidationError(
                f"Workshop trailing padding must be an integer from 0 to {MAX_SCENE_PARAM_BYTES}"
            )


@dataclass(frozen=True, slots=True)
class BuiltinScene:
    template: CatalogueRef
    speed_index: int | None = None

    def __post_init__(self) -> None:
        if self.speed_index is not None:
            _validate_byte(self.speed_index, "scene speed index")


@dataclass(frozen=True, slots=True)
class SceneStep:
    value: int
    colour: RGB
    inline_colour: RGB | None = None
    inline_extra: int | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.value, int) or isinstance(self.value, bool) or not 0 <= self.value <= 0xFFFF:
            raise EffectValidationError("scene step value must be from 0 to 65535")
        _validate_rgb(self.colour, "scene step colour")
        if self.inline_colour is not None:
            _validate_rgb(self.inline_colour, "scene inline colour")
        if self.inline_extra is not None:
            if self.inline_colour is None:
                raise EffectValidationError("scene inline extra requires inline colour")
            if (
                not isinstance(self.inline_extra, int)
                or isinstance(self.inline_extra, bool)
                or not 0 <= self.inline_extra <= 0xFFFF
            ):
                raise EffectValidationError("scene inline extra must be from 0 to 65535")


@dataclass(frozen=True, slots=True)
class PaletteScene:
    template: CatalogueRef
    layout: int
    brightness_flag: bool
    steps: tuple[SceneStep, ...]
    palette: tuple[RGB, ...] = ()
    speed_index: int | None = None
    config_flags: int = 0
    trailing_padding: int = 0

    def __post_init__(self) -> None:
        if self.layout not in (0, 1):
            raise EffectValidationError("type-1 scene layout must be 0 or 1")
        _validate_palette_scene_count(self.steps, "steps")
        if self.layout == 0:
            _validate_palette_scene_palette(self.palette)
            if any(step.inline_colour is not None for step in self.steps):
                raise EffectValidationError("layout 0 steps must not have inline colours")
        elif self.palette:
            raise EffectValidationError("layout 1 scenes must not have a shared palette")
        elif any(step.inline_colour is None for step in self.steps):
            raise EffectValidationError("layout 1 steps require inline colours")
        elif len({step.inline_extra is None for step in self.steps}) > 1:
            raise EffectValidationError("layout 1 steps must agree on inline extra presence")
        if self.speed_index is not None:
            _validate_byte(self.speed_index, "scene speed index")
        if self.config_flags & ~PALETTE_CONFIG_RESERVED_MASK:
            raise EffectValidationError("type-1 scene config flags must only set reserved config bits")
        if (
            not isinstance(self.trailing_padding, int)
            or isinstance(self.trailing_padding, bool)
            or not 0 <= self.trailing_padding <= MAX_SCENE_PARAM_BYTES
        ):
            raise EffectValidationError(
                f"type-1 scene trailing padding must be an integer from 0 to {MAX_SCENE_PARAM_BYTES}"
            )


@dataclass(frozen=True, slots=True)
class OpaqueContent:
    kind: str
    body: Mapping[str, JsonValue]

    def __post_init__(self) -> None:
        validate_bounded_string(
            self.kind,
            "opaque content kind",
            maximum=MAX_EFFECT_KIND_LENGTH,
            error_type=EffectValidationError,
        )
        validate_json_document(
            dict(self.body),
            "opaque content",
            maximum_bytes=MAX_EFFECT_DOCUMENT_BYTES,
            error_type=EffectValidationError,
        )


type EffectContent = (
    StaticRgbComposition
    | PaintedEffect
    | NativeEffect
    | SingleEffect
    | PaletteDiyEffect
    | MusicProfile
    | VideoProfile
    | TypedSingleDiyEffect
    | TypedMixedDiyEffect
    | MultiEffect
    | LayeredEffect
    | RetainedSceneEffect
    | BuiltinScene
    | PaletteScene
    | LayeredScene
    | OpaqueContent
)


def effect_content_workflow(content: EffectContent) -> str | None:
    match content:
        case NativeEffect():
            return content.workflow
        case PaintedEffect():
            return "painted"
        case SingleEffect() | TypedSingleDiyEffect():
            return "single"
        case MultiEffect() | TypedMixedDiyEffect():
            return "multi"
        case PaletteDiyEffect():
            return "palette_diy"
        case LayeredEffect():
            return "advanced"
        case RetainedSceneEffect():
            return (
                "workshop"
                if content.application == "workshop"
                else "native_scenes"
                if content.carrier == "rgb"
                else "layered_scenes"
            )
        case BuiltinScene():
            return "native_scenes"
        case PaletteScene():
            return "edited_palette_scenes"
        case LayeredScene():
            return "layered_scenes"
        case MusicProfile():
            return "native_music"
        case VideoProfile():
            return "video"
        case StaticRgbComposition() | OpaqueContent():
            return None
        case _:
            assert_never(content)


def effect_content_to_dict(content: EffectContent) -> dict[str, JsonValue]:
    return _content_to_dict(content)


def effect_content_from_dict(raw: Mapping[str, Any]) -> EffectContent:
    return _content_from_dict(raw)


_LEGACY_HDMI_CAMERA_FIELDS = frozenset(
    {
        "blank_screen_detection",
        "blank_screen_low_brightness_duration_seconds",
        "blank_screen_same_tone_duration_seconds",
    }
)


def migrate_persisted_effect_content(raw: Mapping[str, Any]) -> tuple[EffectContent, bool]:
    model = raw.get("model")
    profile = MODEL_PROFILES.get(model) if isinstance(model, str) else None
    if (
        raw.get("kind") == "video_profile"
        and profile is not None
        and profile.blank_screen_representation == "hdmi"
        and _LEGACY_HDMI_CAMERA_FIELDS & raw.keys()
    ):
        migrated = {key: value for key, value in raw.items() if key not in _LEGACY_HDMI_CAMERA_FIELDS}
        return _content_from_dict(migrated), True
    return _content_from_dict(raw), False


@dataclass(frozen=True, slots=True)
class LibraryItem:
    id: UUID
    version: int
    updated_at: str
    name: str
    content: EffectContent
    content_hash: str = ""
    origin: Origin = field(default_factory=Origin)
    target_hint: TargetHint | None = None
    extensions: Mapping[str, JsonValue] = field(default_factory=dict)
    schema_version: int = EFFECT_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.schema_version != EFFECT_SCHEMA_VERSION:
            raise UnsupportedEffectSchemaError(f"unsupported effect schema version {self.schema_version}")
        validate_revision(
            self.version,
            "version",
            minimum=1,
            error_type=EffectValidationError,
        )
        validate_timestamp(
            self.updated_at,
            "effect updated timestamp",
            error_type=EffectValidationError,
        )
        if not self.name.strip():
            raise EffectValidationError("effect name must not be empty")
        if len(self.name) > MAX_EFFECT_NAME_LENGTH:
            raise EffectValidationError(f"effect name must not exceed {MAX_EFFECT_NAME_LENGTH} characters")
        resolved_hash = effect_content_hash(self.content)
        if self.content_hash and self.content_hash != resolved_hash:
            raise EffectValidationError("effect content hash does not match content")
        object.__setattr__(self, "content_hash", resolved_hash)
        validate_json_document(
            self.to_dict(),
            "effect document",
            maximum_bytes=MAX_EFFECT_DOCUMENT_BYTES,
            error_type=EffectValidationError,
        )

    @classmethod
    def new(
        cls,
        name: str,
        content: EffectContent,
        *,
        origin: Origin | None = None,
        target_hint: TargetHint | None = None,
        updated_at: str | None = None,
        extensions: Mapping[str, JsonValue] | None = None,
    ) -> LibraryItem:
        return cls(
            id=uuid4(),
            version=1,
            updated_at=updated_at or datetime.now(UTC).isoformat(),
            name=name,
            content=content,
            origin=origin or Origin(),
            target_hint=target_hint,
            extensions={} if extensions is None else extensions,
        )

    def to_dict(self) -> dict[str, JsonValue]:
        document: dict[str, JsonValue] = {
            "schema_version": self.schema_version,
            "id": str(self.id),
            "version": self.version,
            "updated_at": self.updated_at,
            "name": self.name,
            "content": _content_to_dict(self.content),
            "content_hash": self.content_hash,
            "origin": _origin_to_dict(self.origin),
            "extensions": dict(self.extensions),
        }
        if self.target_hint is not None:
            document["target_hint"] = {
                "model": self.target_hint.model,
                "segment_count": self.target_hint.segment_count,
            }
        return document

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any]) -> LibraryItem:
        validate_json_document(
            raw,
            "effect document",
            maximum_bytes=MAX_EFFECT_DOCUMENT_BYTES,
            error_type=EffectValidationError,
        )
        schema_version = _required_int(raw, "schema_version")
        if schema_version != EFFECT_SCHEMA_VERSION:
            raise UnsupportedEffectSchemaError(f"unsupported effect schema version {schema_version}")
        try:
            item_id = UUID(_required_str(raw, "id"))
        except ValueError as exc:
            raise EffectValidationError("effect ID must be a UUID") from exc
        origin_raw = _required_mapping(raw, "origin")
        target_raw = raw.get("target_hint")
        extensions_raw = raw.get("extensions", {})
        if not isinstance(extensions_raw, Mapping):
            raise EffectValidationError("extensions must be a mapping")
        content_raw = _required_mapping(raw, "content")
        content = _content_from_dict(content_raw)
        content_hash = resolve_normalised_content_hash(content, content_raw, _required_str(raw, "content_hash"))
        origin = _origin_from_dict(origin_raw)
        if (
            origin.kind is SourceKind.CATALOGUE_TEMPLATE
            and origin.source_id is not None
            and isinstance(content, MusicProfile)
        ):
            from .music_protocol import canonical_music_template_id

            origin = Origin(origin.kind, canonical_music_template_id(content.model, origin.source_id))
        return cls(
            id=item_id,
            version=_required_int(raw, "version"),
            updated_at=_required_str(raw, "updated_at"),
            name=_required_str(raw, "name"),
            content=content,
            content_hash=content_hash,
            origin=origin,
            target_hint=(
                None
                if target_raw is None
                else TargetHint(
                    model=_required_str(_as_mapping(target_raw, "target_hint"), "model"),
                    segment_count=_optional_int(
                        _as_mapping(target_raw, "target_hint"),
                        "segment_count",
                    ),
                )
            ),
            extensions=cast(dict[str, JsonValue], dict(extensions_raw)),
            schema_version=schema_version,
        )


def _validate_percent(value: int, name: str) -> None:
    _validate_range(value, name, minimum=0, maximum=100)


def _validate_byte(value: int, name: str) -> None:
    _validate_range(value, name, minimum=0, maximum=0xFF)


def _validate_range(value: int, name: str, *, minimum: int, maximum: int) -> None:
    if not isinstance(value, int) or isinstance(value, bool) or not minimum <= value <= maximum:
        raise EffectValidationError(f"{name} must be an integer from {minimum} to {maximum}")


def _validate_identifier(value: str, name: str) -> None:
    validate_bounded_string(
        value,
        name,
        maximum=MAX_IDENTIFIER_LENGTH,
        error_type=EffectValidationError,
    )


def _validate_rgb(value: RGB, name: str) -> None:
    if (
        not isinstance(value, tuple)
        or len(value) != 3
        or any(not isinstance(channel, int) or not 0 <= channel <= 0xFF for channel in value)
    ):
        raise EffectValidationError(f"{name} must be an RGB tuple with channels from 0 to 255")


def _validate_palette(palette: Sequence[RGB]) -> None:
    if not 1 <= len(palette) <= MAX_PALETTE_COLOURS:
        raise EffectValidationError(f"palette must contain 1 to {MAX_PALETTE_COLOURS} colours")
    for colour in palette:
        _validate_rgb(colour, "palette colour")


def _validate_palette_scene_count(values: Sequence[object], name: str) -> None:
    if len(values) > 0xFF:
        raise EffectValidationError(f"type-1 scene {name} must contain 0 to 255 items")


def _validate_palette_scene_palette(palette: Sequence[RGB]) -> None:
    _validate_palette_scene_count(palette, "palette")
    for colour in palette:
        _validate_rgb(colour, "palette colour")


def _content_to_dict(content: EffectContent) -> dict[str, JsonValue]:
    if isinstance(content, StaticRgbComposition):
        return {
            "kind": "static_rgb",
            "segments": [None if colour is None else list(colour) for colour in content.segments],
            "rgb_scale": content.rgb_scale,
        }
    if isinstance(content, NativeEffect):
        return native_effect_to_value(content)
    if isinstance(content, PaintedEffect):
        return {
            "kind": PAINTED_EFFECT_CONTENT_KIND,
            "effect": content.effect,
            "speed": content.speed,
            "brightness": content.brightness,
            "segments": [None if segment is None else list(segment) for segment in content.segments],
            **({"background": list(content.background)} if content.background != (0, 0, 0) else {}),
            **({"addressing": content.addressing} if content.addressing != "segments" else {}),
            **({"model": content.model} if content.model is not None else {}),
        }
    if isinstance(content, SingleEffect):
        return {
            "kind": SINGLE_EFFECT_CONTENT_KIND,
            "family": content.family,
            "variant": content.variant,
            "speed": content.speed,
            "palette": [list(colour) for colour in content.palette],
        }
    if isinstance(content, PaletteDiyEffect):
        return {
            "kind": "palette_diy",
            "model": content.model,
            "family": content.family,
            "variant": content.variant,
            "speed": content.speed,
            "palette": [list(colour) for colour in content.palette],
        }
    if isinstance(content, TypedSingleDiyEffect):
        return {
            "kind": TYPED_SINGLE_DIY_CONTENT_KIND,
            "model": content.model,
            "family": content.family,
            "variant": content.variant,
            "speed": content.speed,
            "palette": [list(colour) for colour in content.palette],
        }
    if isinstance(content, TypedMixedDiyEffect):
        return {
            "kind": TYPED_MIXED_DIY_CONTENT_KIND,
            "model": content.model,
            "components": [
                {"family": component.family, "variant": component.variant} for component in content.components
            ],
            "speed": content.speed,
            "palette": [list(colour) for colour in content.palette],
        }
    if isinstance(content, MusicProfile):
        return {
            "kind": "music_profile",
            "model": content.model,
            "mode": content.mode,
            "sensitivity": content.sensitivity,
            "colour": None if content.colour is None else list(content.colour),
            "calm": content.calm,
            "parameters": dict(content.parameters),
            **({"palette": [list(rgb) for rgb in content.palette]} if content.palette is not None else {}),
            **(
                {
                    "zones": [
                        {
                            "id": zone.id,
                            "mode": zone.mode,
                            "parameters": dict(zone.parameters),
                            **({"calm": zone.calm} if zone.calm is not None else {}),
                            **({"palette": [list(rgb) for rgb in zone.palette]} if zone.palette is not None else {}),
                            **({"body": zone.body.hex()} if zone.body is not None else {}),
                        }
                        for zone in content.zones
                    ]
                }
                if content.zones is not None
                else {}
            ),
        }
    if isinstance(content, VideoProfile):
        return {
            "kind": "video_profile",
            "model": content.model,
            "mode": content.mode,
            "full_screen": content.full_screen,
            "saturation": content.saturation,
            "sound_effects": content.sound_effects,
            "sound_effects_softness": content.sound_effects_softness,
            **({"video_sensitivity": content.video_sensitivity} if content.video_sensitivity is not None else {}),
            **({"hdmi_input": content.hdmi_input} if content.hdmi_input is not None else {}),
            **({"hdmi_box_light": content.hdmi_box_light} if content.hdmi_box_light is not None else {}),
            **({"hdmi_box_brightness": content.hdmi_box_brightness} if content.hdmi_box_brightness is not None else {}),
            **({"hdmi_box_automatic": content.hdmi_box_automatic} if content.hdmi_box_automatic is not None else {}),
            **({"hdmi_box_effect": content.hdmi_box_effect} if content.hdmi_box_effect is not None else {}),
            **({"color_calibration": list(content.color_calibration)} if content.color_calibration is not None else {}),
            "white_balance_position": content.white_balance_position,
            **({"white_balance_value": content.white_balance_value} if content.white_balance_value is not None else {}),
            "relative_brightness": (
                None
                if content.relative_brightness is None
                else _relative_brightness_to_dict(content.relative_brightness)
            ),
            "blank_screen": content.blank_screen,
            **(
                {"blank_screen_duration_seconds": content.blank_screen_duration_seconds}
                if content.blank_screen_duration_seconds is not None
                else {}
            ),
            **(
                {"whole_relative_brightness": content.whole_relative_brightness}
                if content.whole_relative_brightness is not None
                else {}
            ),
            **({"black_border": content.black_border} if content.black_border is not None else {}),
            **({"hdr_enabled": content.hdr_enabled} if content.hdr_enabled is not None else {}),
            **({"hdr_contrast": content.hdr_contrast} if content.hdr_contrast is not None else {}),
            **(
                {
                    "blank_screen_detection": content.blank_screen_detection,
                    "blank_screen_low_brightness_duration_seconds": (
                        content.blank_screen_low_brightness_duration_seconds
                    ),
                    "blank_screen_same_tone_duration_seconds": content.blank_screen_same_tone_duration_seconds,
                }
                if content.blank_screen_detection is not None
                else {}
            ),
        }
    if isinstance(content, MultiEffect):
        return {
            "kind": MULTI_EFFECT_CONTENT_KIND,
            "effects": [{"family": effect.family, "variant": effect.variant} for effect in content.effects],
            "speed": content.speed,
            "palette": [list(colour) for colour in content.palette],
        }
    if isinstance(content, RetainedSceneEffect):
        return {
            "kind": _RETAINED_SCENE_KINDS[content.application, content.carrier],
            "model": content.model,
            "template": content.template,
            "effect": layered_effect_to_value(content.effect) if content.effect is not None else None,
            "raw_param": content.raw_param.hex(),
            "trailing_padding": content.trailing_padding,
        }
    if isinstance(content, LayeredEffect):
        return {"kind": "advanced", **layered_effect_to_value(content)}
    if isinstance(content, BuiltinScene):
        return {
            "kind": "scene_builtin",
            "template": _catalogue_ref_to_dict(content.template),
            "speed_index": content.speed_index,
        }
    if isinstance(content, PaletteScene):
        return {
            "kind": "scene_palette",
            "template": _catalogue_ref_to_dict(content.template),
            "layout": content.layout,
            "brightness_flag": content.brightness_flag,
            "steps": [
                {
                    "value": step.value,
                    "colour": list(step.colour),
                    "inline_colour": (list(step.inline_colour) if step.inline_colour is not None else None),
                    **({"inline_extra": step.inline_extra} if step.inline_extra is not None else {}),
                }
                for step in content.steps
            ],
            "palette": [list(colour) for colour in content.palette],
            "speed_index": content.speed_index,
            "config_flags": content.config_flags,
            "trailing_padding": content.trailing_padding,
        }
    if isinstance(content, LayeredScene):
        return {"kind": "scene_layered", **layered_scene_to_value(content)}
    return {"kind": content.kind, **dict(content.body)}


def _content_from_dict(raw: Mapping[str, Any]) -> EffectContent:
    kind = _required_str(raw, "kind")
    if kind == "static_rgb":
        return StaticRgbComposition(
            segments=_painted_segments_from_value(raw.get("segments")),
            rgb_scale=_required_int(raw, "rgb_scale"),
        )
    if kind == "native_effect":
        return native_effect_from_value(raw)
    if kind == PAINTED_EFFECT_CONTENT_KIND:
        return PaintedEffect(
            effect=_required_str(raw, "effect"),
            speed=_required_int(raw, "speed"),
            brightness=_required_int(raw, "brightness"),
            segments=_painted_segments_from_value(raw.get("segments")),
            background=_rgb_from_value(raw.get("background", [0, 0, 0]), "painted background"),
            addressing=_optional_str(raw, "addressing") or "segments",
            model=_optional_str(raw, "model"),
        )
    if kind == SINGLE_EFFECT_CONTENT_KIND:
        return SingleEffect(
            family=_required_int(raw, "family"),
            variant=_required_int(raw, "variant"),
            speed=_required_int(raw, "speed"),
            palette=_palette_from_value(raw.get("palette")),
        )
    if kind == "palette_diy":
        return PaletteDiyEffect(
            model=_required_str(raw, "model"),
            family=_required_int(raw, "family"),
            variant=_required_int(raw, "variant"),
            speed=_required_int(raw, "speed"),
            palette=_palette_from_value(raw.get("palette")),
        )
    if kind == TYPED_SINGLE_DIY_CONTENT_KIND:
        return TypedSingleDiyEffect(
            model=_required_str(raw, "model"),
            family=_required_int(raw, "family"),
            variant=_required_int(raw, "variant"),
            speed=_required_int(raw, "speed"),
            palette=_palette_from_value(raw.get("palette")),
        )
    if kind == TYPED_MIXED_DIY_CONTENT_KIND:
        return TypedMixedDiyEffect(
            model=_required_str(raw, "model"),
            components=tuple(
                EffectPair(
                    family=_required_int(_as_mapping(component, "DIY component"), "family"),
                    variant=_required_int(_as_mapping(component, "DIY component"), "variant"),
                )
                for component in _required_sequence(raw, "components")
            ),
            speed=_required_int(raw, "speed"),
            palette=_palette_from_value(raw.get("palette")),
        )
    if kind == "music_profile":
        from .music_protocol import canonical_music_mode_slug

        model = _required_str(raw, "model")
        return MusicProfile(
            model=model,
            mode=canonical_music_mode_slug(model, _required_str(raw, "mode")),
            sensitivity=_required_int(raw, "sensitivity"),
            colour=_required_optional_rgb(raw, "colour"),
            calm=_required_optional_bool(raw, "calm"),
            parameters=cast(dict[str, JsonValue], dict(_required_mapping(raw, "parameters"))),
            palette=_palette_from_value(raw["palette"]) if "palette" in raw else None,
            zones=tuple(
                MusicZone(
                    id=_required_str(zone, "id"),
                    mode=canonical_music_mode_slug(model, _required_str(zone, "mode")),
                    parameters=dict(_required_mapping(zone, "parameters")),
                    palette=_palette_from_value(zone["palette"]) if "palette" in zone else None,
                    body=_hex_bytes(zone["body"], "music zone body") if "body" in zone else None,
                    calm=_required_optional_bool(zone, "calm") if "calm" in zone else None,
                )
                for zone in (_as_mapping(value, "music zone") for value in _required_sequence(raw, "zones"))
            )
            if "zones" in raw
            else None,
        )
    if kind == "video_profile":
        return VideoProfile(
            model=_required_str(raw, "model"),
            mode=_required_str(raw, "mode"),
            full_screen=_optional_bool(raw, "full_screen"),
            saturation=_optional_int(raw, "saturation"),
            sound_effects=_optional_bool(raw, "sound_effects"),
            sound_effects_softness=_optional_int(raw, "sound_effects_softness"),
            video_sensitivity=_optional_int(raw, "video_sensitivity"),
            hdmi_input=_optional_int(raw, "hdmi_input"),
            hdmi_box_light=_optional_bool(raw, "hdmi_box_light"),
            hdmi_box_brightness=_optional_int(raw, "hdmi_box_brightness"),
            hdmi_box_automatic=_optional_bool(raw, "hdmi_box_automatic"),
            hdmi_box_effect=_optional_int(raw, "hdmi_box_effect"),
            color_calibration=(
                tuple(
                    _required_int({"value": value}, "value") for value in _required_sequence(raw, "color_calibration")
                )
                if "color_calibration" in raw
                else None
            ),
            white_balance_position=_optional_int(raw, "white_balance_position"),
            white_balance_value=_optional_int(raw, "white_balance_value"),
            relative_brightness=_optional_relative_brightness(raw, "relative_brightness"),
            whole_relative_brightness=_optional_int(raw, "whole_relative_brightness"),
            blank_screen=_optional_bool(raw, "blank_screen"),
            blank_screen_duration_seconds=_optional_int(raw, "blank_screen_duration_seconds"),
            black_border=_optional_bool(raw, "black_border"),
            hdr_enabled=_optional_bool(raw, "hdr_enabled"),
            hdr_contrast=_optional_int(raw, "hdr_contrast"),
            blank_screen_detection=_optional_int(raw, "blank_screen_detection"),
            blank_screen_low_brightness_duration_seconds=_optional_int(
                raw, "blank_screen_low_brightness_duration_seconds"
            ),
            blank_screen_same_tone_duration_seconds=_optional_int(raw, "blank_screen_same_tone_duration_seconds"),
        )
    if kind == MULTI_EFFECT_CONTENT_KIND:
        return MultiEffect(
            effects=tuple(
                EffectPair(
                    family=_required_int(_as_mapping(effect, "effect pair"), "family"),
                    variant=_required_int(_as_mapping(effect, "effect pair"), "variant"),
                )
                for effect in _required_sequence(raw, "effects")
            ),
            speed=_required_int(raw, "speed"),
            palette=_palette_from_value(raw.get("palette")),
        )
    if kind in _RETAINED_SCENE_KINDS.values():
        application, carrier = next(key for key, value in _RETAINED_SCENE_KINDS.items() if value == kind)
        return RetainedSceneEffect(
            model=_required_str(raw, "model"),
            template=_required_str(raw, "template"),
            effect=layered_effect_from_value(_required_mapping(raw, "effect"))
            if raw.get("effect") is not None
            else None,
            raw_param=_hex_bytes(raw.get("raw_param", ""), "Workshop source parameter"),
            trailing_padding=_optional_int(raw, "trailing_padding") or 0,
            carrier=carrier,
            application=application,
        )
    if kind == "advanced":
        return layered_effect_from_value(raw)
    if kind == "scene_builtin":
        return BuiltinScene(
            template=_catalogue_ref_from_dict(_required_mapping(raw, "template")),
            speed_index=_optional_int(raw, "speed_index"),
        )
    if kind == "scene_palette":
        return PaletteScene(
            template=_catalogue_ref_from_dict(_required_mapping(raw, "template")),
            layout=_required_int(raw, "layout"),
            brightness_flag=_required_bool(raw, "brightness_flag"),
            steps=tuple(
                _scene_step_from_dict(_as_mapping(step, "scene step")) for step in _required_sequence(raw, "steps")
            ),
            palette=_palette_from_value(raw.get("palette")),
            speed_index=_optional_int(raw, "speed_index"),
            config_flags=_optional_int(raw, "config_flags") or 0,
            trailing_padding=_optional_int(raw, "trailing_padding") or 0,
        )
    if kind == "scene_layered":
        return layered_scene_from_value(raw)
    body = dict(raw)
    body.pop("kind")
    return OpaqueContent(kind=kind, body=cast(dict[str, JsonValue], body))


def _painted_segments_from_value(value: object) -> tuple[RGB | None, ...]:
    if not isinstance(value, Sequence) or isinstance(value, str | bytes):
        raise EffectValidationError("painted segments must be a list")
    return tuple(None if segment is None else _rgb_from_value(segment, "painted segment") for segment in value)


def _relative_brightness_to_dict(relative_brightness: RelativeBrightness) -> dict[str, JsonValue]:
    return {
        "left": relative_brightness.left,
        "top": relative_brightness.top,
        "right": relative_brightness.right,
        "bottom": relative_brightness.bottom,
        **(
            {"strip_left": relative_brightness.strip_left, "strip_right": relative_brightness.strip_right}
            if relative_brightness.strip_left is not None
            else {}
        ),
    }


def _relative_brightness_from_dict(raw: Mapping[str, Any]) -> RelativeBrightness:
    return RelativeBrightness(
        left=_required_int(raw, "left"),
        top=_required_int(raw, "top"),
        right=_required_int(raw, "right"),
        bottom=_required_int(raw, "bottom"),
        strip_left=_optional_int(raw, "strip_left"),
        strip_right=_optional_int(raw, "strip_right"),
    )


def _optional_bool(raw: Mapping[str, Any], key: str) -> bool | None:
    value = raw.get(key)
    if value is None:
        return None
    if not isinstance(value, bool):
        raise EffectValidationError(f"{key} must be a boolean or null")
    return value


def _optional_relative_brightness(raw: Mapping[str, Any], key: str) -> RelativeBrightness | None:
    value = raw.get(key)
    return None if value is None else _relative_brightness_from_dict(_as_mapping(value, key))


def _scene_step_from_dict(raw: Mapping[str, Any]) -> SceneStep:
    inline = raw.get("inline_colour")
    return SceneStep(
        value=_required_int(raw, "value"),
        colour=_rgb_from_value(raw.get("colour"), "scene step colour"),
        inline_colour=(None if inline is None else _rgb_from_value(inline, "scene inline colour")),
        inline_extra=_optional_int(raw, "inline_extra"),
    )


def _rgb_from_value(value: object, name: str) -> RGB:
    if (
        not isinstance(value, Sequence)
        or isinstance(value, str | bytes)
        or len(value) != 3
        or any(not isinstance(channel, int) for channel in value)
    ):
        raise EffectValidationError(f"{name} must contain three integer channels")
    rgb = cast(tuple[int, int, int], tuple(value))
    _validate_rgb(rgb, name)
    return rgb


def _palette_from_value(value: object) -> tuple[RGB, ...]:
    if not isinstance(value, Sequence) or isinstance(value, str | bytes):
        raise EffectValidationError("palette must be a list")
    return tuple(_rgb_from_value(colour, "palette colour") for colour in cast(Sequence[object], value))


def _canonical_json_sha256(document: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        document,
        allow_nan=False,
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode()
    return sha256(encoded).hexdigest()


def resolve_normalised_content_hash(
    content: EffectContent,
    content_raw: Mapping[str, Any],
    content_hash: str,
) -> str:
    """Verify the pre-upgrade hash before accepting lossless content normalization."""
    resolved = effect_content_hash(content)
    if not content_hash or content_hash == resolved:
        return content_hash
    if isinstance(content, LayeredEffect | LayeredScene | RetainedSceneEffect) and (
        not isinstance(content, RetainedSceneEffect) or content.effect is not None
    ):
        legacy = _content_to_dict(content)
        body = legacy if isinstance(content, LayeredEffect) else cast(dict[str, Any], legacy["effect"])
        for layer in cast(list[dict[str, Any]], body["layers"]):
            distribution = layer["distribution"]
            distribution["method"] |= distribution.pop("extensions", 0)
        if content_hash == _canonical_json_sha256(legacy):
            return resolved
    if isinstance(content, MusicProfile):
        from .music_protocol import canonical_music_mode_slug

        legacy = _content_to_dict(content)
        changed = False
        raw_mode = content_raw.get("mode")
        if (
            isinstance(raw_mode, str)
            and raw_mode != content.mode
            and canonical_music_mode_slug(content.model, raw_mode) == content.mode
        ):
            legacy["mode"] = raw_mode
            changed = True
        raw_zones = content_raw.get("zones")
        if (
            content.zones is not None
            and isinstance(raw_zones, Sequence)
            and not isinstance(raw_zones, str | bytes)
            and len(raw_zones) == len(content.zones)
        ):
            legacy_zones = cast(list[dict[str, Any]], legacy["zones"])
            for legacy_zone, raw_zone, zone in zip(legacy_zones, raw_zones, content.zones, strict=True):
                if isinstance(raw_zone, Mapping):
                    raw_zone_mode = raw_zone.get("mode")
                    if (
                        isinstance(raw_zone_mode, str)
                        and raw_zone_mode != zone.mode
                        and canonical_music_mode_slug(content.model, raw_zone_mode) == zone.mode
                    ):
                        legacy_zone["mode"] = raw_zone_mode
                        changed = True
        if changed and content_hash == _canonical_json_sha256(legacy):
            return resolved
    if isinstance(content, VideoProfile):
        profile = MODEL_PROFILES.get(content.model)
        if (
            profile is not None
            and profile.blank_screen_representation == "hdmi"
            and _LEGACY_HDMI_CAMERA_FIELDS & content_raw.keys()
        ):
            legacy = _content_to_dict(content)
            for key in _LEGACY_HDMI_CAMERA_FIELDS:
                if key in content_raw:
                    raw_value = content_raw[key]
                    if raw_value is None or isinstance(raw_value, int) and not isinstance(raw_value, bool):
                        legacy[key] = raw_value
                    else:
                        return content_hash
            if content_hash == _canonical_json_sha256(legacy):
                return resolved
    return content_hash


def effect_content_hash(content: EffectContent) -> str:
    return _canonical_json_sha256(_content_to_dict(content))


def _origin_to_dict(origin: Origin) -> dict[str, JsonValue]:
    return {
        "kind": origin.kind.value,
        "source_id": origin.source_id,
    }


def _origin_from_dict(raw: Mapping[str, Any]) -> Origin:
    try:
        kind = SourceKind(_required_str(raw, "kind"))
    except ValueError as exc:
        raise EffectValidationError("unknown origin kind") from exc
    return Origin(
        kind=kind,
        source_id=_optional_str(raw, "source_id"),
    )


def _optional_str(raw: Mapping[str, Any], key: str) -> str | None:
    value = raw.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise EffectValidationError(f"{key} must be a string or null")
    return value


def _required_optional_rgb(raw: Mapping[str, Any], key: str) -> RGB | None:
    if key not in raw:
        raise EffectValidationError(f"missing required field {key!r}")
    value = raw[key]
    return None if value is None else _rgb_from_value(value, key)


def _required_optional_bool(raw: Mapping[str, Any], key: str) -> bool | None:
    if key not in raw:
        raise EffectValidationError(f"missing required field {key!r}")
    value = raw[key]
    if value is None:
        return None
    if not isinstance(value, bool):
        raise EffectValidationError(f"{key} must be a boolean or null")
    return value
