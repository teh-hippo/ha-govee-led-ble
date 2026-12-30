import { cropBox, type GifCrop } from "./gif-model";
import { gradientCells, gradientShapes, selection, type DrawingGradient, type GradientArea } from "./drawing-gradient";
import type { RGB } from "./types";
import { clamp } from "./ui-utils";

export type Role = "overlay" | "frame" | "background" | "foreground";
export interface DrawingLayer {
  role: Role;
  target: string;
  action: number;
  speed: number;
  duration: number;
  priority: number;
  pixels: (RGB | null)[];
  brightness?: number;
  /** Words the light draws itself, on a layer with no painted cells. */
  text?: DrawingText;
}

export interface DrawingText { value: string; colour: RGB; size: string; position: string }

export interface TextRules {
  characters: string;
  hint: string;
  max_length: number;
  sizes: string[];
  size: string;
  positions: string[];
  position: string;
  size_names: Record<string, string>;
  position_names: Record<string, string>;
  actions: number[];
  action: number;
  colour: RGB;
}

export interface DrawingContent {
  kind: "drawing";
  mode: "overlay" | "animation" | "mixed";
  background: RGB;
  brightness: number;
  layers: DrawingLayer[];
}

type Mode = DrawingContent["mode"];
type Target = DrawingLayer["target"];

export interface DrawingCatalogue {
  width: number;
  height: number;
  max_layers: number;
  duration_min: number;
  duration_max: number;
  duration_step: number;
  durations: number[] | null;
  speed_min: number;
  speed_max: number;
  /** The speed a still layer takes when it starts moving; null where there are no still layers. */
  moving_speed: number | null;
  brightness_min: number;
  brightness_max: number;
  /** The lowest and highest brightness of a layer; null where layers have none of their own. */
  layer_brightness: [low: number, high: number] | null;
  /** The colour the brush starts with. */
  ink: RGB;
  gradient: DrawingGradient;
  cells: number | null;
  rows: number[] | null;
  modes: Mode[];
  mode_names: Record<string, string>;
  role_names: Record<string, string>;
  target_names: Record<string, string>;
  roles: Partial<Record<Role, number>>;
  mixed_roles: Role[];
  actions: Record<Target, number[]>;
  action_names: Record<string, string>;
  targets: Record<Target, [first: number, end: number]>;
  /** A layer moved to another part keeps its action and paint. */
  kept_on_move: boolean;
  single_actions: number[];
  ordered: [Mode, Role][];
  text: TextRules | null;
  pictures: boolean;
  /** One layer's speed, action and duration can be copied to all of them. */
  apply_to_all: boolean;
  content: DrawingContent;
}

export type Grid = Pick<DrawingCatalogue, "width" | "height" | "cells" | "rows" | "targets">;

export function ordered(catalogue: DrawingCatalogue, mode: Mode, role: Role) {
  return catalogue.ordered.some(pair => pair[0] === mode && pair[1] === role);
}

export function blankDrawing(catalogue: DrawingCatalogue): DrawingContent {
  const content = structuredClone(catalogue.content);
  for (const layer of content.layers) layer.pixels.fill(null);
  return content;
}

// Keep roughly half the travel for durations below five seconds.
const durationCurve = 2.6;

function durationStep(milliseconds: number, smallest: number) {
  return milliseconds >= 10000 ? 1000 : milliseconds >= 1000 ? 500 : smallest;
}

function adjacentDuration(duration: number, increase: boolean, minimum: number, maximum: number, smallest: number) {
  const step = durationStep(increase ? duration : duration - 1, smallest);
  const next = increase ? Math.floor(duration / step) + 1 : Math.ceil(duration / step) - 1;
  return Math.min(maximum, Math.max(minimum, next * step));
}

export function durationAt(percent: number, minimum: number, maximum: number, smallest: number) {
  const milliseconds = minimum + (maximum - minimum) * (percent / 100) ** durationCurve;
  const step = durationStep(milliseconds, smallest);
  return step * Math.round(milliseconds / step);
}

export function durationPosition(duration: number, minimum: number, maximum: number) {
  return 100 * ((duration - minimum) / (maximum - minimum)) ** (1 / durationCurve);
}

export function durationScale({ duration_min: minimum, duration_max: maximum, duration_step: smallest, durations }:
  Pick<DrawingCatalogue, "duration_min" | "duration_max" | "duration_step" | "durations">) {
  if (!durations) {
    return {
      maximum: 100, step: 0.01,
      position: (duration: number) => durationPosition(duration, minimum, maximum),
      at: (position: number) => durationAt(position, minimum, maximum, smallest),
      adjacent: (duration: number, increase: boolean) => adjacentDuration(duration, increase, minimum, maximum, smallest),
    };
  }
  const nearest = (duration: number) => durations.reduce((best, listed, index) =>
    Math.abs(listed - duration) < Math.abs(durations[best] - duration) ? index : best, 0);
  const at = (position: number) => durations[Math.min(durations.length - 1, Math.max(0, Math.round(position)))];
  return {
    maximum: durations.length - 1, step: 1, position: nearest, at,
    adjacent: (duration: number, increase: boolean) => at(nearest(duration) + (increase ? 1 : -1)),
  };
}

export function banks(mode: Mode, catalogue: Pick<DrawingCatalogue, "mixed_roles">): Role[] {
  if (mode === "overlay") return ["overlay"];
  if (mode === "animation") return ["frame"];
  return catalogue.mixed_roles;
}

export function capacity(role: Role, layers: DrawingLayer[], catalogue: Pick<DrawingCatalogue, "roles" | "max_layers">) {
  const limit = catalogue.roles[role];
  return limit === undefined
    ? catalogue.max_layers - layers.length
    : limit - layers.filter(layer => layer.role === role).length;
}

export function composition(content: DrawingContent, mode: DrawingContent["mode"], catalogue: DrawingCatalogue): DrawingContent {
  if (mode === content.mode || (mode !== "mixed" && content.layers.length > catalogue.max_layers)) return content;
  const role = mode === "overlay" || (mode === "mixed" && content.mode === "overlay" && catalogue.mixed_roles.includes("overlay"))
    ? "overlay" : "frame";
  const keepOrder = content.mode === "overlay" && mode === "animation" && ordered(catalogue, mode, role);
  return { ...content, mode, layers: content.layers.map((layer, index) => ({ ...layer, role, priority: keepOrder ? index + 1 : 1 })) };
}

export function reorder(layers: DrawingLayer[], from: number, to: number) {
  const bank = layers.filter(layer => layer.role === layers[from].role);
  bank.splice(to, 0, ...bank.splice(bank.indexOf(layers[from]), 1));
  let index = 0;
  return layers.map(layer => layer.role === layers[from].role ? bank[index++] : layer);
}

export function actions(target: Target, catalogue: DrawingCatalogue, singleOverlay = false) {
  const choices = catalogue.actions[target] ?? [];
  return singleOverlay ? choices : choices.filter(action => !catalogue.single_actions.includes(action));
}

/** The cells on this row, centred; otherwise a canvas with fewer cells than its grid shortens its last row. */
export function rowWidth({ width, height, cells, rows }: Grid, row: number) {
  if (rows) return rows[row];
  return cells !== null && row === height - 1 ? cells - width * row : width;
}

export function rowOffset(grid: Grid, row: number) {
  return (grid.width - rowWidth(grid, row)) / 2;
}

export function editable(target: Target, index: number, grid: Grid) {
  const { width, height, targets } = grid;
  if (index < 0 || index >= width * height || index % width >= rowWidth(grid, Math.floor(index / width))) return false;
  const covers = targets[target];
  return !covers || (index >= covers[0] && index < covers[1]);
}

/** A new text layer, moving and lasting as the selected layer does. */
export function textLayer(from: DrawingLayer, rules: TextRules): DrawingLayer {
  return {
    ...from, priority: 1, pixels: [], action: rules.actions.includes(from.action) ? from.action : rules.action,
    text: { value: "", colour: [...rules.colour], size: rules.size, position: rules.position },
  };
}

export function allowedText(value: string, { characters, max_length }: TextRules) {
  return [...value].filter(character => characters.includes(character)).slice(0, max_length).join("");
}

export function retarget(layer: DrawingLayer, target: Target, catalogue: DrawingCatalogue) {
  const fits = actions(target, catalogue).includes(layer.action)
    && layer.pixels.every((pixel, i) => pixel === null || editable(target, i, catalogue));
  return catalogue.kept_on_move || fits ? { ...layer, target } : undefined;
}

/** The layer moving and lasting as another does, where it offers that action. */
export function movingAs(layer: DrawingLayer, from: DrawingLayer, catalogue: DrawingCatalogue): DrawingLayer {
  const offered = layer.text ? catalogue.text!.actions : actions(layer.target, catalogue);
  const { speed, duration, action } = from;
  return { ...layer, speed, duration, action: offered.includes(action) ? action : layer.action };
}

function mix(colours: RGB[], t: number) {
  const part = Math.min(Math.floor(t * (colours.length - 1)), colours.length - 2);
  const into = t * (colours.length - 1) - part;
  return colours[part].map((channel, k) => Math.round(channel + into * (colours[part + 1][k] - channel))) as RGB;
}

export function paintLine(layer: DrawingLayer, grid: Grid, start: number, end: number, colour: RGB | null, ...stops: RGB[]) {
  const { width } = grid;
  const pixels = layer.pixels.slice();
  const y = Math.floor(start / width);
  const x = start % width + rowOffset(grid, y);
  const dx = end % width + rowOffset(grid, Math.floor(end / width)) - x;
  const dy = Math.floor(end / width) - y;
  const steps = Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)));
  for (let i = 0; i <= steps; i++) {
    const t = steps ? i / steps : 0;
    const row = Math.round(y + dy * t);
    const column = Math.round(x + dx * t - rowOffset(grid, row));
    if (column < 0 || column >= width) continue;
    const index = row * width + column;
    if (!editable(layer.target, index, grid)) continue;
    pixels[index] = colour && stops.length ? mix([colour, ...stops], t) : colour;
  }
  return pixels;
}

/** The layer with a gradient over the cells between two, as the direction lays it. */
export function fillGradient(layer: DrawingLayer, grid: Grid, area: GradientArea, label: string, colours: RGB[], start: number, end: number) {
  const direction = area.directions.find(offered => offered.label === label);
  if (!direction) return layer.pixels;
  if (direction.shape === "along_line") return paintLine(layer, grid, start, end, colours[0], ...colours.slice(1));
  const pixels = layer.pixels.slice();
  for (const [index, colour] of gradientCells(direction, colours, selection(area, grid.width, start, end), grid.width)) {
    if (editable(layer.target, index, grid)) pixels[index] = colour;
  }
  return pixels;
}

/** A decoded still picture, as full RGBA. */
export interface Picture { width: number; height: number; rgba: Uint8ClampedArray }

/** Each cell is the picture's colour at the middle of the part it covers, between the four nearest pixels; clear is black. */
export function picturePixels(picture: Picture, grid: Grid, target: Target, crop: GifCrop): DrawingLayer["pixels"] {
  const { width, height } = grid;
  const box = cropBox(picture, grid, crop);
  return Array.from({ length: width * height }, (_, index) => {
    if (!editable(target, index, grid)) return null;
    const x = clamp(box.left + (index % width + 0.5) * box.width / width - 0.5, 0, picture.width - 1);
    const y = clamp(box.top + (Math.floor(index / width) + 0.5) * box.height / height - 0.5, 0, picture.height - 1);
    const colour: RGB = [0, 0, 0];
    for (const [row, down] of [[Math.floor(y), 1 - y % 1], [Math.ceil(y), y % 1]]) {
      for (const [column, across] of [[Math.floor(x), 1 - x % 1], [Math.ceil(x), x % 1]]) {
        const offset = (row * picture.width + column) * 4;
        const share = down * across * picture.rgba[offset + 3] / 255;
        for (let channel = 0; channel < 3; channel++) colour[channel] += picture.rgba[offset + channel] * share;
      }
    }
    return colour.map(Math.round) as RGB;
  });
}

function check(valid: boolean): asserts valid {
  if (!valid) throw new Error("Malformed Effect Studio server payload: drawing is invalid.");
}

function fields(value: unknown, keys: string[]): asserts value is Record<string, unknown> {
  check(typeof value === "object" && value !== null && !Array.isArray(value));
  check(Object.keys(value).length === keys.length && keys.every(key => Object.hasOwn(value, key)));
}

function integer(value: unknown, min: number, max: number) {
  check(typeof value === "number" && Number.isInteger(value) && min <= value && value <= max);
}

function rgb(value: unknown) {
  check(Array.isArray(value) && value.length === 3);
  for (const channel of value) integer(channel, 0, 255);
}

const modes: readonly unknown[] = ["overlay", "animation", "mixed"];
const roles: readonly unknown[] = ["overlay", "frame", "background", "foreground"];
const byteMax = 255;

/** Check the shape of a drawing.  What a particular light accepts is for the integration to decide. */
export function decodeDrawing(value: unknown): DrawingContent {
  fields(value, ["kind", "mode", "background", "brightness", "layers"]);
  check(value.kind === "drawing" && modes.includes(value.mode));
  rgb(value.background);
  integer(value.brightness, 0, 100);
  check(Array.isArray(value.layers) && value.layers.length > 0);
  let count: number | undefined;
  for (const layer of value.layers as unknown[]) {
    const keys = ["role", "target", "action", "speed", "duration", "priority", "pixels"];
    fields(layer, [...keys, ...["brightness", "text"].filter(key => Object.hasOwn(layer as object, key))]);
    if (Object.hasOwn(layer, "brightness")) integer(layer.brightness, 0, 100);
    check(roles.includes(layer.role) && typeof layer.target === "string");
    const written = Object.hasOwn(layer, "text");
    integer(layer.action, 0, byteMax);
    integer(layer.speed, 0, 100);
    integer(layer.duration, 1, Number.MAX_SAFE_INTEGER);
    integer(layer.priority, 1, 255);
    check(Array.isArray(layer.pixels));
    if (written) {
      check(layer.pixels.length === 0);
      const text = layer.text;
      fields(text, ["value", "colour", "size", "position"]);
      check(typeof text.value === "string" && typeof text.size === "string" && typeof text.position === "string");
      rgb(text.colour);
      continue;
    }
    check(layer.pixels.some(Boolean));
    check(layer.pixels.length === (count ??= layer.pixels.length));
    for (const pixel of layer.pixels) if (pixel !== null) rgb(pixel);
  }
  return structuredClone(value as unknown as DrawingContent);
}

function decodeGradient(value: unknown, size: number) {
  fields(value, ["colours", "fewest", "most", "areas"]);
  integer(value.fewest, 2, byteMax);
  integer(value.most, Number(value.fewest), byteMax);
  check(Array.isArray(value.colours) && value.colours.length >= Number(value.fewest) && value.colours.length <= Number(value.most));
  value.colours.forEach(rgb);
  check(Array.isArray(value.areas) && value.areas.length > 0);
  for (const area of value.areas) {
    fields(area, ["left", "top", "columns", "rows", "smallest", "directions"]);
    for (const key of ["left", "top"]) integer(area[key], 0, size);
    for (const key of ["columns", "rows"]) integer(area[key], 1, size);
    if (area.smallest !== null) {
      check(Array.isArray(area.smallest) && area.smallest.length === 2);
      integer(area.smallest[0], 1, Number(area.columns));
      integer(area.smallest[1], 1, Number(area.rows));
    }
    check(Array.isArray(area.directions) && area.directions.length > 0);
    for (const direction of area.directions) {
      fields(direction, ["label", "shape", "groups"]);
      check(typeof direction.label === "string" && gradientShapes.includes(String(direction.shape)) && Array.isArray(direction.groups));
      for (const group of direction.groups) {
        check(Array.isArray(group));
        for (const index of group) integer(index, 0, size - 1);
      }
    }
  }
}

function decodeNames(value: unknown) {
  check(typeof value === "object" && value !== null && Object.values(value).every(name => typeof name === "string"));
}

export function decodeDrawingCatalogue(value: unknown): DrawingCatalogue {
  fields(value, ["width", "height", "max_layers", "duration_min", "duration_max", "duration_step", "durations", "speed_min", "speed_max", "moving_speed",
    "brightness_min", "brightness_max", "layer_brightness", "ink", "gradient", "cells", "rows",
    "modes", "mode_names", "role_names", "target_names", "roles", "mixed_roles", "actions", "action_names", "targets", "kept_on_move", "single_actions", "ordered", "text", "pictures", "apply_to_all", "content"]);
  for (const key of ["width", "height", "max_layers"]) integer(value[key], 1, 255);
  integer(value.duration_min, 1, Number.MAX_SAFE_INTEGER);
  integer(value.duration_max, Number(value.duration_min), Number.MAX_SAFE_INTEGER);
  integer(value.duration_step, 1, Number(value.duration_max));
  const durations = value.durations;
  if (durations !== null) {
    check(Array.isArray(durations) && durations.length > 1);
    durations.forEach((duration: unknown, index: number) =>
      integer(duration, index ? Number(durations[index - 1]) + 1 : Number(value.duration_min), Number(value.duration_max)));
  }
  integer(value.speed_min, 0, 100);
  integer(value.speed_max, Number(value.speed_min), 100);
  if (value.moving_speed !== null) integer(value.moving_speed, 0, 100);
  integer(value.brightness_min, 0, 100);
  integer(value.brightness_max, Number(value.brightness_min), 100);
  const levels = value.layer_brightness;
  if (levels !== null) {
    check(Array.isArray(levels) && levels.length === 2);
    integer(levels[0], 0, 100);
    integer(levels[1], Number(levels[0]), 100);
  }
  rgb(value.ink);
  check(["pictures", "kept_on_move", "apply_to_all"].every(key => typeof value[key] === "boolean"));
  const size = Number(value.width) * Number(value.height);
  decodeGradient(value.gradient, size);
  if (value.cells !== null) integer(value.cells, 1, size);
  if (value.rows !== null) {
    check(Array.isArray(value.rows) && value.rows.length === value.height);
    for (const row of value.rows) integer(row, 1, Number(value.width));
    check(value.cells === null || value.rows.reduce((sum: number, row: number) => sum + row, 0) === value.cells);
  }
  check(Array.isArray(value.modes) && value.modes.length > 0 && value.modes.every(mode => modes.includes(mode)));
  for (const names of [value.mode_names, value.role_names, value.target_names]) decodeNames(names);
  check(typeof value.roles === "object" && value.roles !== null && typeof value.actions === "object" && value.actions !== null);
  for (const [role, limit] of Object.entries(value.roles)) {
    check(roles.includes(role));
    integer(limit, 1, 255);
  }
  check(Array.isArray(value.mixed_roles) && value.mixed_roles.every(role => roles.includes(role))
    && value.modes.includes("mixed") === value.mixed_roles.length > 0);
  check(Object.hasOwn(value.actions, "all") && typeof value.targets === "object" && value.targets !== null);
  for (const covers of Object.values(value.targets) as unknown[]) {
    check(Array.isArray(covers) && covers.length === 2);
    integer(covers[0], 0, size - 1);
    integer(covers[1], Number(covers[0]) + 1, size);
  }
  for (const [target, choices] of [...Object.entries(value.actions), ["all", value.single_actions]] as [string, unknown][]) {
    check(Array.isArray(choices) && (target === "all" || Object.hasOwn(value.targets as object, target)));
    for (const action of choices) integer(action, 0, byteMax);
  }
  check(typeof value.action_names === "object" && value.action_names !== null
    && Object.entries(value.action_names).every(([action, name]) => /^\d+$/.test(action) && typeof name === "string"));
  check(Array.isArray(value.ordered) && value.ordered.every(pair =>
    Array.isArray(pair) && pair.length === 2 && modes.includes(pair[0]) && roles.includes(pair[1])));
  if (value.text !== null) {
    const text = value.text;
    fields(text, ["characters", "hint", "max_length", "sizes", "size", "positions", "size_names", "position_names", "position", "actions", "action", "colour"]);
    check(typeof text.characters === "string" && typeof text.hint === "string");
    integer(text.max_length, 1, 255);
    decodeNames(text.size_names);
    decodeNames(text.position_names);
    for (const [names, start] of [[text.sizes, text.size], [text.positions, text.position]]) {
      check(Array.isArray(names) && names.every(name => typeof name === "string") && names.includes(start as string));
    }
    check(Array.isArray(text.actions) && text.actions.includes(text.action));
    for (const action of text.actions) integer(action, 0, byteMax);
    rgb(text.colour);
  }
  const content = decodeDrawing(value.content);
  check(content.layers[0].pixels.length === size);
  check(content.layers.every(layer => Object.hasOwn(layer, "brightness") === (levels !== null)));
  return { ...structuredClone(value), content } as unknown as DrawingCatalogue;
}
