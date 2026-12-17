"""Layer content shared by authored presets and decoded scenes."""

from typing import Any

from ..models.layered_presets import LayeredLayerSpec
from ..protocol.frame import serialize
from ..protocol.writers.effect_bodies import selection_node

_AREA_FIELDS = ("start_tenths", "width_tenths")
_BRIGHTNESS_FIELDS = ("scope_high", "scope_low", "order", "change_speed", "brightest_retention", "darkest_retention")
_DISTRIBUTION_FIELDS = ("method", "backwards", "unknown_extensions")
_MOVEMENT_FIELDS = ("enabled", "enter_exit", "direction", "distance", "speed", "unknown_high", "unknown_middle")


def _editor_selection(node: Any) -> dict[str, int]:
    """Studio stores the three selection octets separately, including unknown catalogue types."""
    kind, first, second = serialize(node, 3)
    return {"type": kind, "param_1": first, "param_2": second}


def preset_layer_content(layer: LayeredLayerSpec) -> dict[str, Any]:
    return _content(
        _ordered_fields(layer.area, _AREA_FIELDS),
        _editor_selection(selection_node(layer.selection)),
        layer.brightness_algorithm,
        layer.brightness_gradient,
        layer.unknown_type_high,
        layer.unknown_type_low,
        [_ordered_fields(block, _BRIGHTNESS_FIELDS) for block in layer.brightness_blocks],
        _ordered_fields(layer.distribution, _DISTRIBUTION_FIELDS),
        layer.colour_speed,
        layer.colour_retention,
        [list(colour) for colour in layer.palette],
        _ordered_fields(layer.selected_movement, _MOVEMENT_FIELDS),
        _ordered_fields(layer.overall_movement, _MOVEMENT_FIELDS),
        layer.priority,
        layer.excess.hex(),
    )


def _ordered_fields(content: object, fields: tuple[str, ...]) -> dict[str, Any]:
    return {name: getattr(content, name) for name in fields}


def scene_layer_content(body: Any) -> dict[str, Any]:
    area, flags, distribution = body.applied_area, body.layer_flags, body.distribution
    return _content(
        {"start_tenths": int(area.start_tenths), "width_tenths": int(area.width_tenths)},
        _editor_selection(body.selection),
        int(flags.brightness_algorithm),
        bool(flags.brightness_gradient),
        int(flags.unknown_type_high),
        int(flags.unknown_type_low),
        [
            {
                "scope_high": block.scope_start,
                "scope_low": block.scope_end,
                "order": int(block.order),
                "change_speed": block.speed,
                "brightest_retention": block.brightest_retention,
                "darkest_retention": block.darkest_retention,
            }
            for block in body.brightness_blocks
        ],
        {
            "method": int(distribution.method),
            "backwards": bool(distribution.backwards),
            "unknown_extensions": int(distribution.unknown_extensions),
        },
        body.colour_speed,
        body.colour_retention,
        [_rgb(colour) for colour in body.palette],
        _scene_movement(body.selected_area_movement),
        _scene_movement(body.overall_movement),
        body.priority,
        bytes(body.excess).hex(),
    )


def _content(
    area: dict[str, Any],
    selection: dict[str, Any],
    brightness_algorithm: int,
    brightness_gradient: bool,
    unknown_type_high: int,
    unknown_type_low: int,
    brightness_patterns: list[dict[str, Any]],
    distribution: dict[str, Any],
    colour_speed: int,
    colour_retention: int,
    palette: list[list[int]],
    selected_movement: dict[str, Any],
    overall_movement: dict[str, Any],
    priority: int,
    excess: str,
) -> dict[str, Any]:
    return {
        "area": area,
        "selection": selection,
        "brightness_algorithm": brightness_algorithm,
        "brightness_gradient": brightness_gradient,
        "unknown_type_high": unknown_type_high,
        "unknown_type_low": unknown_type_low,
        "brightness_patterns": brightness_patterns,
        "distribution": distribution,
        "colour_speed": colour_speed,
        "colour_retention": colour_retention,
        "palette": palette,
        "selected_movement": selected_movement,
        "overall_movement": overall_movement,
        "priority": priority,
        "excess": excess,
    }


def _scene_movement(movement: Any) -> dict[str, Any]:
    return {
        "enabled": bool(movement.flags.enabled),
        "enter_exit": bool(movement.flags.enter_exit_effect),
        "direction": int(movement.flags.direction),
        "distance": movement.interval,
        "speed": movement.speed,
        "unknown_high": int(movement.flags.unknown_high),
        "unknown_middle": int(movement.flags.unknown_middle),
    }


def _rgb(value: Any) -> list[int]:
    return [value.red, value.green, value.blue]
