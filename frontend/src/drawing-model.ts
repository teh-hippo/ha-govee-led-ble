import type { RGB } from "./types";

export type Role = "overlay" | "frame" | "background" | "foreground";
export interface DrawingLayer {
  role: Role;
  target: "all" | "lamp" | "base";
  action: number;
  speed: number;
  duration: number;
  priority: number;
  pixels: (RGB | null)[];
}

export interface DrawingContent {
  kind: "drawing";
  mode: "overlay" | "animation" | "mixed";
  background: RGB;
  brightness: number;
  layers: DrawingLayer[];
}

const formats = {
  bulb: { width: 10, height: 6, max_layers: 3, duration_max: 30000 },
  curtain: { width: 20, height: 26, max_layers: 5, duration_max: 30000 },
  raster: { width: 21, height: 11, max_layers: 10, duration_max: 25000 },
  coordinates: { width: 12, height: 11, max_layers: 3, duration_max: 30000 },
};

export interface DrawingCatalogue {
  format: keyof typeof formats;
  width: number;
  height: number;
  max_layers: number;
  duration_max: number;
  content: DrawingContent;
}

export function blankDrawing(catalogue: DrawingCatalogue): DrawingContent {
  const content = structuredClone(catalogue.content);
  for (const layer of content.layers) layer.pixels.fill(null);
  return content;
}

// Keep roughly half the travel for durations below five seconds.
const durationCurve = 2.6;

function durationStep(milliseconds: number) {
  return milliseconds >= 10000 ? 1000 : milliseconds >= 1000 ? 500 : 10;
}

export function adjacentDuration(duration: number, increase: boolean, maximum: number) {
  const step = durationStep(increase ? duration : duration - 1);
  const next = increase ? Math.floor(duration / step) + 1 : Math.ceil(duration / step) - 1;
  return Math.min(maximum, Math.max(100, next * step));
}

export function durationAt(percent: number, maximum: number) {
  const milliseconds = 100 + (maximum - 100) * (percent / 100) ** durationCurve;
  const step = durationStep(milliseconds);
  return step * Math.round(milliseconds / step);
}

export function durationPosition(duration: number, maximum: number) {
  return 100 * ((duration - 100) / (maximum - 100)) ** (1 / durationCurve);
}

export function banks(mode: DrawingContent["mode"], raster: boolean): Role[] {
  if (mode === "overlay") return ["overlay"];
  if (mode === "animation") return ["frame"];
  return raster ? ["background", "frame", "foreground"] : ["overlay", "frame"];
}

export function capacity(role: Role, layers: DrawingLayer[], catalogue: Pick<DrawingCatalogue, "format" | "max_layers">) {
  if (catalogue.format === "coordinates") return catalogue.max_layers - layers.length;
  const max = role === "background" || role === "foreground" ? 5 : catalogue.max_layers;
  return max - layers.filter(layer => layer.role === role).length;
}

export function composition(content: DrawingContent, mode: DrawingContent["mode"], catalogue: DrawingCatalogue): DrawingContent {
  if (mode === content.mode || (mode !== "mixed" && content.layers.length > catalogue.max_layers)) return content;
  const role = mode === "overlay" || (mode === "mixed" && catalogue.format === "coordinates" && content.mode === "overlay")
    ? "overlay" : "frame";
  const keepOrder = catalogue.format === "bulb" && content.mode === "overlay" && mode === "animation";
  return { ...content, mode, layers: content.layers.map((layer, index) => ({ ...layer, role, priority: keepOrder ? index + 1 : 1 })) };
}

export function reorder(layers: DrawingLayer[], from: number, to: number) {
  const bank = layers.filter(layer => layer.role === layers[from].role);
  bank.splice(to, 0, ...bank.splice(bank.indexOf(layers[from]), 1));
  let index = 0;
  return layers.map(layer => layer.role === layers[from].role ? bank[index++] : layer);
}

export function actions(target: DrawingLayer["target"], raster: boolean, singleOverlay = false) {
  if (target === "base") return [11, 0, 3, 4];
  const directions = [0, 1, 2, 3, 4, 5, 6, 7, 8];
  return raster ? [11, ...directions] : singleOverlay ? [...directions, 9, 10] : directions;
}

export function rowOffset(width: number, row: number) {
  return width === formats.bulb.width && row === formats.bulb.height - 1 ? 2.5 : 0;
}

export function editable(target: DrawingLayer["target"], index: number, width: number) {
  if (width === formats.bulb.width) return index >= 0 && index < 55;
  return target === "all" || (target === "base") === (index >= width * (formats.raster.height - 1));
}

export function retarget(layer: DrawingLayer, target: DrawingLayer["target"]) {
  if (layer.pixels.some((pixel, i) => pixel !== null && !editable(target, i, formats.raster.width))) return undefined;
  return { ...layer, target, action: actions(target, true).includes(layer.action) ? layer.action : 11 };
}

export function paintLine(layer: DrawingLayer, width: number, start: number, end: number, colour: RGB | null, stop?: RGB) {
  const pixels = layer.pixels.slice();
  const y = Math.floor(start / width);
  const x = start % width + rowOffset(width, y);
  const dx = end % width + rowOffset(width, Math.floor(end / width)) - x;
  const dy = Math.floor(end / width) - y;
  const steps = Math.ceil(Math.max(Math.abs(dx), Math.abs(dy)));
  for (let i = 0; i <= steps; i++) {
    const t = steps ? i / steps : 0;
    const row = Math.round(y + dy * t);
    const column = Math.round(x + dx * t - rowOffset(width, row));
    if (column < 0 || column >= width) continue;
    const index = row * width + column;
    if (!editable(layer.target, index, width)) continue;
    pixels[index] = colour && stop
      ? colour.map((channel, k) => Math.round(channel + t * (stop[k] - channel))) as RGB
      : colour;
  }
  return pixels;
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

export function decodeDrawing(value: unknown): DrawingContent {
  fields(value, ["kind", "mode", "background", "brightness", "layers"]);
  check(value.kind === "drawing" && (value.mode === "overlay" || value.mode === "animation" || value.mode === "mixed"));
  rgb(value.background);
  integer(value.brightness, 1, 100);
  check(Array.isArray(value.layers) && value.layers.length > 0);
  const layers: unknown[] = value.layers;
  const first = layers[0];
  check(typeof first === "object" && first !== null && "pixels" in first && Array.isArray(first.pixels));
  const count = first.pixels.length;
  const format = (Object.keys(formats) as DrawingCatalogue["format"][]).find(key => formats[key].width * formats[key].height === count);
  check(format !== undefined);
  check((format !== "curtain" && format !== "bulb") || value.mode !== "mixed");
  const raster = format === "raster";
  const limits = formats[format];
  const roles = banks(value.mode, raster);
  for (const layer of layers) {
    fields(layer, ["role", "target", "action", "speed", "duration", "priority", "pixels"]);
    check(roles.some(role => role === layer.role));
    check(layer.target === "all" || (raster && (layer.target === "lamp" || layer.target === "base")));
    check(actions(layer.target, raster, format === "coordinates" && value.mode === "overlay" && value.layers.length === 1).some(action => action === layer.action));
    if (format === "bulb") integer(layer.action, 0, 6);
    integer(layer.speed, format === "coordinates" ? 1 : 0, 100);
    integer(layer.duration, 100, limits.duration_max);
    check(Number(layer.duration) % 10 === 0);
    const ordered = (format === "bulb" && value.mode === "animation") || (!raster && value.mode === "mixed" && layer.role === "overlay");
    integer(layer.priority, 1, ordered ? limits.max_layers : 1);
    check(Array.isArray(layer.pixels) && layer.pixels.length === limits.width * limits.height && layer.pixels.some(Boolean));
    for (const [index, pixel] of layer.pixels.entries()) {
      if (pixel === null) continue;
      check(editable(layer.target, index, limits.width));
      rgb(pixel);
    }
  }
  const content = value as unknown as DrawingContent;
  for (const role of roles) check(capacity(role, content.layers, { format, ...limits }) >= 0);
  return structuredClone(content);
}

export function decodeDrawingCatalogue(value: unknown): DrawingCatalogue {
  fields(value, ["format", "width", "height", "max_layers", "duration_max", "content"]);
  check(value.format === "raster" || value.format === "coordinates" || value.format === "curtain" || value.format === "bulb");
  const limits = formats[value.format];
  for (const [key, expected] of Object.entries(limits)) check(value[key] === expected);
  const content = decodeDrawing(value.content);
  check(content.layers[0].pixels.length === limits.width * limits.height);
  return { format: value.format, ...limits, content };
}
