import type { DrawingCatalogue, DrawingContent } from "../src/drawing-model";

const directions = [0, 1, 2, 3, 4, 5, 6, 7, 8];
const names = Object.fromEntries(["Twinkle", "Up", "Down", "Left", "Right", "Upper left", "Upper right", "Bottom left", "Bottom right",
  "Clockwise", "Counterclockwise", "None"].map((name, action) => [action, name]));
const plain = {
  speed_min: 1, speed_max: 100, moving_speed: null, brightness_min: 1, brightness_max: 100, cells: null, rows: null, modes: ["overlay", "animation", "mixed"], roles: {}, mixed_roles: ["overlay", "frame"], actions: { all: directions }, action_names: names,
  mode_names: { overlay: "Picture", animation: "Animation", mixed: "Mixed" }, role_names: { overlay: "Layer", frame: "Frame", background: "Background", foreground: "Foreground" },
  target_names: { all: "All", lamp: "Lamp", base: "Base" },
  layer_brightness: null, targets: {}, kept_on_move: false, single_actions: [], ordered: [], duration_min: 100, duration_max: 30000, duration_step: 10, durations: null, text: null, pictures: false, apply_to_all: false,
  ink: [255, 0, 0], gradient: { colours: [[255, 0, 0], [0, 0, 255]], fewest: 2, most: 3, areas: [
    { left: 0, top: 0, columns: 1, rows: 1, smallest: null, directions: [{ label: "Up", shape: "up", groups: [] }] },
  ] },
} satisfies Partial<DrawingCatalogue>;

export const picture = (content: DrawingContent): DrawingCatalogue =>
  ({ ...plain, width: 20, height: 26, max_layers: 5, moving_speed: 50, modes: ["overlay", "animation"], mixed_roles: [], content });
export const cells = (content: DrawingContent): DrawingCatalogue => ({
  ...plain, width: 12, height: 11, max_layers: 3, actions: { all: [...directions, 9, 10] }, single_actions: [9, 10],
  ordered: [["mixed", "overlay"]], content,
});
export const targeted = (content: DrawingContent): DrawingCatalogue => ({
  ...plain, width: 21, height: 11, max_layers: 10, duration_min: 100, duration_max: 25000, speed_min: 0,
  roles: { background: 5, frame: 10, foreground: 5 }, mixed_roles: ["background", "frame", "foreground"],
  actions: { all: [11, ...directions], lamp: [11, ...directions], base: [11, 0, 3, 4] }, targets: { lamp: [0, 210], base: [210, 231] }, content,
});
export const bulb = (content: DrawingContent): DrawingCatalogue => ({
  ...plain, width: 10, height: 6, max_layers: 3, cells: 55, modes: ["overlay", "animation"], mixed_roles: [],
  actions: { all: [0, 1, 2, 3, 4, 5, 6] }, ordered: [["animation", "frame"]], content,
});
export const words = {
  characters: "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ !", hint: "English letters and spaces", max_length: 50,
  sizes: ["small", "large"], size: "small", positions: ["top", "middle", "bottom"], position: "top",
  size_names: { small: "Small", large: "Large" }, position_names: { top: "Top", middle: "Middle", bottom: "Bottom" }, actions: [3, 4], action: 3, colour: [255, 0, 0],
} satisfies DrawingCatalogue["text"];
