import type { AdvancedContent, BrightnessPattern, EffectLayer, LayerLimits, Movement } from "../src/types";

export function blankBrightnessPattern(): BrightnessPattern {
  return { scope_high: 255, scope_low: 0, order: 0, change_speed: 128, brightest_retention: 20, darkest_retention: 20 };
}

function blankMovement(): Movement {
  return { enabled: false, enter_exit: false, direction: 0, distance: 1, speed: 128, unknown_high: 0, unknown_middle: 0 };
}

export function blankLayer(): EffectLayer {
  return {
    area: { start_tenths: 0, width_tenths: 10 },
    selection: { type: 0, param_1: 0, param_2: 1 },
    brightness_algorithm: 0,
    brightness_gradient: false,
    unknown_type_high: 0,
    unknown_type_low: 0,
    brightness_patterns: [blankBrightnessPattern()],
    distribution: { method: 1, backwards: false, unknown_extensions: 0 },
    colour_speed: 128,
    colour_retention: 20,
    palette: [[255, 0, 0], [0, 0, 255]],
    selected_movement: blankMovement(),
    overall_movement: blankMovement(),
    priority: 0,
    excess: "",
  };
}

export function blankAdvancedContent(): AdvancedContent {
  return { kind: "layered", layers: [blankLayer()] };
}

export function layerLimits(limits: Partial<LayerLimits> = {}): LayerLimits {
  return {
    effects: { layers: 5, colours: 6, brightness_patterns: 3 }, scenes: { layers: 5, colours: 7, brightness_patterns: 3 },
    fewest_colours: 1, blank_layer: blankLayer(), fill_patterns: [], move_distance: { key: "distance", label: "ICs per Step", minimum: 0, share: 1, less: 2, at_most: 255, start: 0, not_above: null, not_below: null }, editor_lights: 15,
    brightness_orders: ["Brightest to Darkest", "Brightest, Darkest, Brightest", "Darkest to Brightest", "Darkest, Brightest, Darkest"],
    movement_directions: ["Forward", "Forward and Back", "Backward", "Back and Forward"],
    brightness_types: ["Unified", "Gradient"],
    distributions: [{ label: "Unified", directions: [] }, { label: "By IC", directions: ["Forward", "Backward"] },
      { label: "By Segment", directions: ["Forward", "Backward"] }, { label: "By Segment with Gradient", directions: ["Forward", "Backward"] }],
    ...limits,
  };
}
