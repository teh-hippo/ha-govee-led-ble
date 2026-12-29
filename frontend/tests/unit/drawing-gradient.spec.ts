import { expect, it } from "vitest";
import { gradientCells, selection, type GradientArea } from "../../src/drawing-gradient";
import { decodeDrawingCatalogue } from "../../src/drawing-model";
import type { RGB } from "../../src/types";
import { picture } from "../drawing-catalogues";

const red: RGB = [255, 0, 0], green: RGB = [0, 255, 0], blue: RGB = [0, 0, 255];
const area: GradientArea = { left: 0, top: 0, columns: 4, rows: 4, smallest: [3, 3], directions: [] };
const width = 4;

it.each([
  ["up", [12, 8, 4, 0]], ["down", [0, 4, 8, 12]], ["left", [3, 2, 1, 0]], ["right", [0, 1, 2, 3]],
])("runs 2 and 3 colours from the start of a %s gradient", (shape, line) => {
  for (const colours of [[red, blue], [red, green, blue]]) {
    const cells = new Map(gradientCells({ label: "", shape, groups: [] }, colours, area, width));
    expect(cells.size).toBe(area.columns * area.rows);
    expect(cells.get(line[0])).toEqual(colours[0]);
    expect(cells.get(line.at(-1)!)).toEqual(colours.at(-1));
  }
});

it("grows a selection to the area's smallest without leaving the area", () => {
  expect(selection(area, width, 0, 0)).toEqual({ left: 0, top: 0, columns: 3, rows: 3 });
  expect(selection(area, width, 15, 15)).toEqual({ left: 1, top: 1, columns: 3, rows: 3 });
  const filled = { ...area, smallest: null };
  expect(selection(filled, width, 0, 0)).toBe(filled);
});

it("refuses a gradient or brush colour it cannot use", () => {
  const catalogue = picture({ kind: "drawing", mode: "overlay", background: red, brightness: 1, layers: [] });
  const { gradient } = catalogue;
  const direction = { label: "Spiral", shape: "spiral", groups: [] };
  for (const broken of [
    { ink: [256, 0, 0] },
    { gradient: { ...gradient, areas: [{ ...gradient.areas[0], directions: [direction] }] } },
  ]) expect(() => decodeDrawingCatalogue({ ...catalogue, ...broken })).toThrow();
});
