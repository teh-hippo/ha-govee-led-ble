import { expect, it } from "vitest";
import { decodeDrawing, decodeDrawingCatalogue, type DrawingContent } from "../../src/drawing-editor";
import { composition, paintLine, reorder, retarget } from "../../src/drawing-model";

function drawing(width: number): DrawingContent {
  return {
    kind: "drawing", mode: "overlay", background: [255, 255, 255], brightness: 1,
    layers: [{
      role: "overlay", target: "all", action: 0, speed: 1, duration: 3000, priority: 1,
      pixels: [[255, 0, 0], ...Array(width * 11 - 1).fill(null)],
    }],
  };
}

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
