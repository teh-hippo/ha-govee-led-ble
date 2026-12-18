import { expect, it } from "vitest";
import { composition, decodeDrawing, decodeDrawingCatalogue, durationAt, durationPosition, paintLine, reorder, retarget, type DrawingContent } from "../../src/drawing-model";

it("gives short frames more slider travel and snaps long frames to whole seconds", () => {
  expect(Math.abs(durationPosition(1000, 30000) - 25)).toBeLessThan(2);
  expect(Math.abs(durationPosition(5000, 30000) - 50)).toBeLessThan(2);
  for (const maximum of [25000, 30000]) {
    expect(durationAt(durationPosition(16810, maximum), maximum)).toBe(17000);
    expect(durationAt(durationPosition(9810, maximum), maximum)).toBe(10000);
    expect(durationAt(durationPosition(1720, maximum), maximum)).toBe(1500);
    for (const duration of [100, 110, 500, 990, 1000, 1500, 5000, 10000, maximum]) {
      expect(durationAt(durationPosition(duration, maximum), maximum)).toBe(duration);
    }
  }
});

function drawing(width: number, height = 11): DrawingContent {
  return {
    kind: "drawing", mode: "overlay", background: [255, 255, 255], brightness: 1,
    layers: [{
      role: "overlay", target: "all", action: 0, speed: 1, duration: 3000, priority: 1,
      pixels: [[255, 0, 0], ...Array(width * height - 1).fill(null)],
    }],
  };
}

it("keeps a stroke aligned with the five centred cells at the bottom of a bulb", () => {
  const layer = drawing(10, 6).layers[0];
  const pixels = paintLine(layer, 10, 43, 50, [0, 0, 255], [255, 0, 0]);
  expect(pixels.slice(40).filter(Boolean)).toEqual([[0, 0, 255], [255, 0, 0]]);
  expect(pixels[50]).toEqual([255, 0, 0]);
});

it("edits the full curtain grid without offering mixed banks or a sixth layer", () => {
  const content = drawing(20, 26);
  content.layers[0].speed = 0;
  const catalogue = decodeDrawingCatalogue({ format: "curtain", width: 20, height: 26, max_layers: 5, duration_max: 30000, content });
  const layer = content.layers[0];
  layer.pixels = paintLine(layer, 20, 500, 519, [1, 2, 3]);
  const frames = composition(content, "animation", catalogue);
  expect(decodeDrawing(frames).layers[0].pixels.slice(500)).toEqual(Array(20).fill([1, 2, 3]));
  expect(() => decodeDrawing({ ...frames, mode: "mixed" })).toThrow();
  expect(() => decodeDrawing({ ...content, layers: Array(6).fill(layer) })).toThrow();
  layer.action = 9;
  expect(() => decodeDrawing(content)).toThrow();
});

it("fills skipped cells in a drag and interpolates both endpoints without mutating history", () => {
  const layer = drawing(12).layers[0];
  const pixels = paintLine(layer, 12, 0, 26, [0, 0, 255], [255, 0, 0]);
  expect(pixels.filter(Boolean)).toEqual([[0, 0, 255], [128, 0, 128], [255, 0, 0]]);
  expect(layer.pixels.filter(Boolean)).toEqual([[255, 0, 0]]);
  expect(paintLine({ ...layer, pixels }, 12, 26, 0, null).filter(Boolean)).toEqual([]);
});

it("clips strokes to the base and rejects lamp pixels and vertical base actions", () => {
  const content = drawing(21);
  const layer = content.layers[0];
  layer.target = "base";
  expect(() => decodeDrawing(content)).toThrow();
  layer.pixels.fill(null);
  layer.pixels = paintLine(layer, 21, 0, 210, [1, 2, 3]);
  expect(layer.pixels.filter(Boolean)).toHaveLength(1);
  layer.speed = 0;
  expect(decodeDrawing(content)).toEqual(content);
  layer.action = 1;
  expect(() => decodeDrawing(content)).toThrow();
});

it("blocks narrowing a target until all painted cells fit, including black cells", () => {
  const layer = drawing(21).layers[0];
  layer.pixels[210] = [0, 0, 0];
  layer.action = 2;
  expect(retarget(layer, "lamp")).toBeUndefined();
  expect(retarget(layer, "base")).toBeUndefined();
  expect(layer.pixels.filter(Boolean)).toEqual([[255, 0, 0], [0, 0, 0]]);
  layer.pixels[0] = null;
  expect(retarget(layer, "base")).toEqual({ ...layer, target: "base", action: 11 });
});

it("allows priority only for mixed coordinate overlays and enforces the coordinate speed floor", () => {
  const content = drawing(12);
  content.layers[0].priority = 3;
  expect(() => decodeDrawing(content)).toThrow();
  content.mode = "mixed";
  expect(decodeDrawing(content)).toEqual(content);
  content.layers[0].speed = 0;
  expect(() => decodeDrawing(content)).toThrow();
});

it("rejects mismatched default geometry and invalid drafts", () => {
  const content = drawing(12);
  const catalogue = { format: "coordinates", width: 12, height: 11, max_layers: 3, duration_max: 30000, content };
  expect(decodeDrawingCatalogue(catalogue)).toEqual(catalogue);
  expect(() => decodeDrawingCatalogue({ ...catalogue, content: drawing(21) })).toThrow();
  expect(() => decodeDrawing({ ...content, brightness: 0 })).toThrow();
  content.layers[0].pixels.fill(null);
  expect(() => decodeDrawing(content)).toThrow();
});

it("reorders within a mixed bank without moving other banks or exceeding their limits", () => {
  const content = drawing(21);
  const original = content.layers[0];
  const frame = { ...original, role: "frame" } as const;
  const background = { ...original, role: "background" } as const;
  const later = { ...frame, duration: 200 };
  const layers = [frame, background, later];
  expect(reorder(layers, 2, 0)).toEqual([later, background, frame]);
  expect(layers[0]).toBe(frame);
  const mixed = { ...content, mode: "mixed", layers: [...Array(10).fill(frame), ...Array(5).fill(background)] };
  expect(decodeDrawing(mixed)).toEqual(mixed);
  expect(() => decodeDrawing({ ...mixed, layers: [...mixed.layers, background] })).toThrow();
});

it("normalises priorities when mixed overlays become animation frames", () => {
  const content = drawing(12);
  const catalogue = decodeDrawingCatalogue({ format: "coordinates", width: 12, height: 11, max_layers: 3, duration_max: 30000, content });
  content.mode = "mixed";
  content.layers[0].priority = 3;
  const result = composition(content, "animation", catalogue);
  expect(decodeDrawing(result).layers[0]).toMatchObject({ role: "frame", priority: 1 });
  expect(content.layers[0].priority).toBe(3);
});
