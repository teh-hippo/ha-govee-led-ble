"""Shared, wire-neutral effect authoring vocabulary."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from .vocab import Model

type Rgb = tuple[int, int, int]
_DEFAULT_WHITE_BALANCE = 17
_DEFAULT_PERCENT = 100
MUSIC_PALETTE_MAX = 8


@dataclass(frozen=True)
class MusicParameterSpec:
    kind: Literal["number", "switch", "select", "colour"]
    default: int | bool | str | Rgb | None
    minimum: int = 0
    maximum: int = 0
    options: tuple[str, ...] = ()
    allow_none: bool = False


def music_template(model: Model, slug: str) -> dict[str, Any]:
    if model.music is None:
        raise KeyError(f"{model.sku} has no music template {slug}")
    mode = next((candidate for candidate in model.music.modes if candidate.slug == slug), None)
    if mode is None:
        raise KeyError(f"{model.sku} has no music template {slug}")
    content: dict[str, Any] = {
        "kind": "music",
        "mode": mode.slug,
        "sensitivity": model.music.sensitivity if mode.default_sensitivity is None else mode.default_sensitivity,
        "colour": None,
        "calm": None,
        "parameters": {
            key: list(spec.default) if isinstance(spec.default, tuple) else spec.default
            for key, spec in mode.parameters.items()
        },
    }
    if mode.preset is not None:
        content["palette"] = [list(colour) for colour in mode.preset.palette]
    return content


def video_template(model: Model, slug: str) -> dict[str, Any]:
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
        "full_screen": defaults.whole_screen,
        "saturation": defaults.saturation,
        "sound_effects": defaults.sound_effects,
        "sound_effects_softness": defaults.softness,
        "white_balance_position": (
            None
            if "white_balance" not in settings
            else 1
            if not video.white_balance
            else min(_DEFAULT_WHITE_BALANCE, len(video.white_balance))
        ),
        "relative_brightness": (
            dict.fromkeys(video.edges, _DEFAULT_PERCENT) if "relative_brightness" in settings else None
        ),
        "blank_screen": False if "blank_screen" in settings else None,
    }


def layer_content(layer: Any) -> dict[str, Any]:
    return {
        "area": asdict(layer.area),
        "selection": asdict(layer.selection),
        "brightness_algorithm": layer.brightness_algorithm,
        "brightness_gradient": layer.brightness_gradient,
        "unknown_type_high": layer.unknown_type_high,
        "unknown_type_low": layer.unknown_type_low,
        "brightness_patterns": [asdict(pattern) for pattern in layer.brightness_blocks],
        "distribution": asdict(layer.distribution),
        "colour_speed": layer.colour_speed,
        "colour_retention": layer.colour_retention,
        "palette": [list(colour) for colour in layer.palette],
        "selected_movement": asdict(layer.selected_movement),
        "overall_movement": asdict(layer.overall_movement),
        "priority": layer.priority,
        "excess": layer.excess.hex(),
    }


def layered_template(model: Model, preset_id: int) -> dict[str, Any]:
    preset = next((candidate for candidate in model.layered_presets if candidate.preset_id == preset_id), None)
    if preset is None:
        raise KeyError(f"{model.sku} has no layered preset {preset_id}")
    return {
        "kind": "layered",
        "preset_id": preset.preset_id,
        "layers": [layer_content(layer) for layer in preset.layers],
    }


@dataclass(frozen=True)
class PaintStyle:
    code: int
    key: str
    label: str


STANDARD_PAINT_STYLES = (
    PaintStyle(2, "cycle", "Cycle"),
    PaintStyle(9, "clockwise", "Clockwise"),
    PaintStyle(10, "counter_clockwise", "Counterclockwise"),
    PaintStyle(15, "twinkle", "Twinkle"),
    PaintStyle(19, "gradient", "Gradient"),
    PaintStyle(20, "breathe", "Breathe"),
)


@dataclass(frozen=True)
class PaintSpec:
    addressing: Literal["segments", "lights"] = "segments"
    background: Rgb = (0, 0, 0)
    styles: tuple[PaintStyle, ...] = STANDARD_PAINT_STYLES
    default_style: str = "clockwise"
    default_speed: int = 50
    default_brightness: int = 100


STANDARD_PAINT = PaintSpec()
PHYSICAL_IC_PAINT = PaintSpec(addressing="lights", background=(255, 255, 255))


@dataclass(frozen=True)
class PaletteSubstyle:
    code: int
    key: str
    label: str


@dataclass(frozen=True)
class PaletteFamily:
    code: int
    key: str
    label: str
    substyles: tuple[PaletteSubstyle, ...] = ()
    palette_max: int = 8
    supports_multi: bool = True


STANDARD_PALETTE_FAMILIES = (
    PaletteFamily(
        0,
        "fade",
        "Fade",
        (
            PaletteSubstyle(0, "whole", "Whole strip"),
            PaletteSubstyle(1, "sections", "Sections"),
            PaletteSubstyle(2, "cycle", "Cycle"),
        ),
    ),
    PaletteFamily(
        1,
        "jumping",
        "Jumping",
        (
            PaletteSubstyle(0, "whole", "Whole strip"),
            PaletteSubstyle(2, "cycle", "Cycle"),
        ),
    ),
    PaletteFamily(
        2,
        "blinking",
        "Blinking",
        (
            PaletteSubstyle(0, "whole", "Whole strip"),
            PaletteSubstyle(1, "sections", "Sections"),
            PaletteSubstyle(2, "cycle", "Cycle"),
        ),
    ),
    PaletteFamily(
        3,
        "marquee",
        "Marquee",
        (
            PaletteSubstyle(3, "all", "Together"),
            PaletteSubstyle(4, "gathered", "Gather"),
            PaletteSubstyle(5, "dispersive", "Disperse"),
        ),
    ),
    PaletteFamily(
        4,
        "music",
        "Music",
        (
            PaletteSubstyle(8, "rhythm", "Rhythm"),
            PaletteSubstyle(6, "spectrum", "Spectrum"),
            PaletteSubstyle(7, "rolling", "Rolling"),
        ),
        supports_multi=False,
    ),
    PaletteFamily(
        8,
        "stream",
        "Stream",
        (
            PaletteSubstyle(9, "clockwise", "Clockwise"),
            PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
        ),
    ),
    PaletteFamily(
        9,
        "flow",
        "Flow",
        (
            PaletteSubstyle(9, "clockwise", "Clockwise"),
            PaletteSubstyle(10, "counter_clockwise", "Counterclockwise"),
        ),
    ),
    PaletteFamily(
        10,
        "chase",
        "Chase",
        (PaletteSubstyle(0, "default", "Default"),),
        palette_max=3,
        supports_multi=False,
    ),
)

_STANDARD_COLOURS = (
    (255, 0, 0),
    (255, 127, 0),
    (255, 255, 0),
    (0, 255, 0),
    (0, 0, 255),
    (0, 255, 255),
    (139, 0, 255),
)


@dataclass(frozen=True)
class PaletteSpec:
    families: tuple[PaletteFamily, ...] = STANDARD_PALETTE_FAMILIES
    basic_speed_min: int = 1
    combined_speed_min: int = 0
    default_colours: tuple[Rgb, ...] = _STANDARD_COLOURS


STANDARD_PALETTE = PaletteSpec()
WHOLE_LIGHT_PALETTE = PaletteSpec(
    families=(
        PaletteFamily(0, "fade", "Fade", (PaletteSubstyle(0, "whole", "Whole light"),)),
        PaletteFamily(1, "jumping", "Jumping", (PaletteSubstyle(0, "whole", "Whole light"),)),
        PaletteFamily(2, "blinking", "Blinking", (PaletteSubstyle(0, "whole", "Whole light"),)),
        PaletteFamily(5, "breathe", "Breathe", (PaletteSubstyle(0, "whole", "Whole light"),)),
    ),
    basic_speed_min=0,
    combined_speed_min=0,
)


def music_parameter_specs(slug: str, lights: int, preset: Mapping[str, Any]) -> dict[str, MusicParameterSpec]:
    if slug in {"bloom", "shiny"}:
        return {}
    if slug == "separation":
        return {
            "point": MusicParameterSpec("number", int(preset["point"]), 1, max(1, lights // 3)),
            "gradient": MusicParameterSpec("switch", bool(preset["gradient"])),
        }
    if slug == "hopping":
        background = None if preset["background"] == (1, 1, 1) else tuple(preset["background"])
        return {
            "background": MusicParameterSpec("colour", background, allow_none=True),
            "relative_brightness": MusicParameterSpec("number", int(preset["rel_brightness"]), 0, 50),
        }
    if slug == "piano_keys":
        return {
            "gradient": MusicParameterSpec("switch", bool(preset["gradient"])),
            "key_count": MusicParameterSpec("number", int(preset["key_count"]), 8, min(255, lights)),
        }
    if slug == "fountain":
        directions = ("clockwise", "counterclockwise", "two_way")
        selected = ("clockwise", "two_way", "counterclockwise")[int(preset["start_point"])]
        return {"direction": MusicParameterSpec("select", selected, options=directions)}
    if slug == "day_and_night":
        return {
            "segment_count": MusicParameterSpec("number", int(preset["piece_count"]), 1, max(1, lights // 2)),
            "speed": MusicParameterSpec("number", int(preset["speed"]), 1, 100),
            "gradient": MusicParameterSpec("switch", bool(preset["gradient"])),
        }
    return {}
