import type { RGB } from "./types";

export interface GradientDirection { label: string; shape: string; groups: number[][] }
export interface GradientArea {
  left: number;
  top: number;
  columns: number;
  rows: number;
  /** The fewest columns and rows a selection has; null where a gradient fills the area. */
  smallest: [number, number] | null;
  directions: GradientDirection[];
}
export interface DrawingGradient { colours: RGB[]; fewest: number; most: number; areas: GradientArea[] }

interface Box { left: number; top: number; columns: number; rows: number }

const gamma = 2.2;

/** Colour `at` of `span` cells. The lamp's editor works in single precision and cuts fractions off. */
function stepped(colours: RGB[], span: number, at: number): RGB | undefined {
  const count = colours.length;
  if (count === span) return colours[at];
  const parts = count - 1;
  const spare = span - count;
  const over = spare % parts;
  const each = Math.trunc(spare / parts);
  let part: number, into: number, length: number;
  if (!over) {
    length = each + 1;
    if (!length) return undefined;
    part = Math.trunc(at / length);
    into = at - part * length;
  } else {
    part = at <= each ? 0 : 1;
    into = part ? at - (each + 1) : at;
    length = part ? each + 1 + over : each + 1;
  }
  const from = colours[part], to = colours[Math.min(part + 1, parts)];
  if (from.every((channel, i) => channel === to[i])) return from;
  const f = Math.fround(into / length);
  return from.map((channel, i) => Math.fround(channel + Math.fround((to[i] - channel) * f)) | 0) as RGB;
}

/** `count` colours through all the given ones, mixed in linear light. */
function gammaRamp(colours: RGB[], count: number): RGB[] {
  const single = Math.fround;
  const parts = colours.length - 1;
  const step = single(1 / (count - 1));
  const share = single(1 / parts);
  const linear = (channel: number) => single(single(channel / 255) ** gamma);
  let part = 1;
  return Array.from({ length: count }, (_, i) => {
    if (i === 0) return colours[0];
    if (i === count - 1) return colours[parts];
    const position = single(i * step);
    let end = single(part / parts);
    if (position >= end && part < parts) end = single(++part / parts);
    const f = single(1 - single(single(end - position) / share));
    return colours[part - 1].map((channel, k) => {
      const from = linear(channel);
      const mixed = single(from + single(f * single(linear(colours[part][k]) - from)));
      return Math.round(single(single(mixed ** (1 / gamma)) * 255)) || 0;
    }) as RGB;
  });
}

// Each shape's length in cells across a selection, and how far along it a cell lies.
const shapes: Record<string, [span: (w: number, h: number) => number, at: (x: number, y: number, w: number, h: number) => number]> = {
  up: [(_, h) => h, (_x, y, _w, h) => h - 1 - y],
  down: [(_, h) => h, (_x, y) => y],
  left: [w => w, (x, _y, w) => w - 1 - x],
  right: [w => w, x => x],
  up_left: [diagonal, (x, y, w, h) => w - 1 - x + h - 1 - y],
  up_right: [diagonal, (x, y, _w, h) => x + h - 1 - y],
  down_left: [diagonal, (x, y, w) => w - 1 - x + y],
  down_right: [diagonal, (x, y) => x + y],
  outward: [rings, (x, y, w, h) => rings(w, h) - 1 - ring(x, y, w, h)],
  inward: [rings, ring],
};

export const gradientShapes = [...Object.keys(shapes), "gamma_groups", "along_line"];

function diagonal(w: number, h: number) { return 2 * Math.max(w, h) - 1; }
function rings(w: number, h: number) { return Math.trunc((Math.min(w, h) - 1) / 2) + 1; }
function ring(x: number, y: number, w: number, h: number) { return Math.min(x, y, w - 1 - x, h - 1 - y); }

/** The cells between two, grown to the smallest the area allows. */
export function selection(area: GradientArea, width: number, start: number, end: number): Box {
  if (!area.smallest) return area;
  const side = (from: number, to: number, first: number, size: number, least: number): [number, number] => {
    const low = Math.max(first, Math.min(from, to));
    const length = Math.max(least, Math.min(first + size - 1, Math.max(from, to)) - low + 1);
    return [Math.min(low, first + size - length), length];
  };
  const [left, columns] = side(start % width, end % width, area.left, area.columns, area.smallest[0]);
  const [top, rows] = side(Math.floor(start / width), Math.floor(end / width), area.top, area.rows, area.smallest[1]);
  return { left, top, columns, rows };
}

export function areaAt(gradient: DrawingGradient, width: number, index: number) {
  const x = index % width, y = Math.floor(index / width);
  return gradient.areas.find(area => x >= area.left && x < area.left + area.columns && y >= area.top && y < area.top + area.rows);
}

/** The cells a direction colours, by grid index. Empty where the selection is too short for the colours. */
export function gradientCells(direction: GradientDirection, colours: RGB[], box: Box, width: number): [number, RGB][] {
  if (direction.shape === "gamma_groups") {
    const ramp = gammaRamp(colours, direction.groups.length);
    return direction.groups.flatMap((cells, i) => cells.map((index): [number, RGB] => [index, ramp[i]]));
  }
  const [span, at] = shapes[direction.shape];
  const { columns: w, rows: h } = box;
  const painted: [number, RGB][] = [];
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const colour = stepped(colours, span(w, h), at(x, y, w, h));
      if (colour) painted.push([(box.top + y) * width + box.left + x, colour]);
    }
  }
  return painted;
}
