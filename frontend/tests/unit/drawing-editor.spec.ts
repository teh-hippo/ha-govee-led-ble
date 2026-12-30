import { expect, it } from "vitest";
import { actions, capacity, composition, decodeDrawing, decodeDrawingCatalogue, durationAt, durationPosition, durationScale, ordered, paintLine, reorder, retarget, allowedText, textLayer, picturePixels, type DrawingContent, type DrawingLayer } from "../../src/drawing-model";
import { DEFAULT_CROP } from "../../src/gif-model";
import { bulb, cells, picture, targeted, words } from "../drawing-catalogues";

it("gives short frames more slider travel and snaps long frames to whole seconds", () => {
  expect(Math.abs(durationPosition(1000, 100, 30000) - 25)).toBeLessThan(2);
  expect(Math.abs(durationPosition(5000, 100, 30000) - 50)).toBeLessThan(2);
  for (const maximum of [25000, 30000]) {
    expect(durationAt(durationPosition(16810, 100, maximum), 100, maximum, 10)).toBe(17000);
    expect(durationAt(durationPosition(9810, 100, maximum), 100, maximum, 10)).toBe(10000);
    expect(durationAt(durationPosition(1720, 100, maximum), 100, maximum, 10)).toBe(1500);
    for (const duration of [100, 110, 500, 990, 1000, 1500, 5000, 10000, maximum]) {
      expect(durationAt(durationPosition(duration, 100, maximum), 100, maximum, 10)).toBe(duration);
    }
  }
});

it("moves short durations by the step the lamp states", () => {
  const scale = durationScale({ duration_min: 100, duration_max: 30000, duration_step: 100, durations: null });
  expect([scale.adjacent(300, true), scale.adjacent(300, false)]).toEqual([400, 200]);
  expect(scale.at(scale.position(340))).toBe(300);
});

it("steps through only the durations a lamp lists", () => {
  const scale = durationScale({ duration_min: 100, duration_max: 3000, duration_step: 10, durations: [100, 200, 900, 1000, 2000, 3000] });
  expect([scale.maximum, scale.step, scale.position(1000), scale.at(2)]).toEqual([5, 1, 3, 900]);
  expect([scale.adjacent(900, true), scale.adjacent(1000, false), scale.adjacent(3000, true)]).toEqual([1000, 900, 3000]);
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
  const pixels = paintLine(layer, bulb(drawing(10, 6)), 43, 50, [0, 0, 255], [255, 0, 0]);
  expect(pixels.slice(40).filter(Boolean)).toEqual([[0, 0, 255], [255, 0, 0]]);
  expect(pixels[50]).toEqual([255, 0, 0]);
});

it("edits the full curtain grid without offering mixed banks or a sixth layer", () => {
  const content = drawing(20, 26);
  content.layers[0].speed = 0;
  const catalogue = decodeDrawingCatalogue(picture(content));
  const layer = content.layers[0];
  layer.pixels = paintLine(layer, catalogue, 500, 519, [1, 2, 3]);
  const frames = composition(content, "animation", catalogue);
  expect(decodeDrawing(frames).layers[0].pixels.slice(500)).toEqual(Array(20).fill([1, 2, 3]));
  expect(catalogue.modes).not.toContain("mixed");
  expect(capacity("overlay", Array(5).fill(layer), catalogue)).toBe(0);
  expect(actions("all", catalogue, true)).not.toContain(9);
});

it("fills skipped cells in a drag and interpolates both endpoints without mutating history", () => {
  const layer = drawing(12).layers[0];
  const grid = cells(drawing(12));
  const pixels = paintLine(layer, grid, 0, 26, [0, 0, 255], [255, 0, 0]);
  expect(pixels.filter(Boolean)).toEqual([[0, 0, 255], [128, 0, 128], [255, 0, 0]]);
  expect(layer.pixels.filter(Boolean)).toEqual([[255, 0, 0]]);
  expect(paintLine({ ...layer, pixels }, grid, 26, 0, null).filter(Boolean)).toEqual([]);
});

it("clips strokes to the base and offers it no vertical actions", () => {
  const content = drawing(21);
  const layer = content.layers[0];
  layer.target = "base";
  layer.pixels.fill(null);
  layer.pixels = paintLine(layer, targeted(content), 0, 210, [1, 2, 3]);
  expect(layer.pixels.filter(Boolean)).toHaveLength(1);
  layer.speed = 0;
  expect(decodeDrawing(content)).toEqual(content);
  expect(actions("base", targeted(content))).toEqual([11, 0, 3, 4]);
});

it("blocks narrowing a target until all painted cells fit, including black cells", () => {
  const catalogue = targeted(drawing(21));
  const layer = drawing(21).layers[0];
  layer.pixels[210] = [0, 0, 0];
  layer.action = 2;
  expect(retarget(layer, "lamp", catalogue)).toBeUndefined();
  expect(retarget(layer, "base", catalogue)).toBeUndefined();
  expect(layer.pixels.filter(Boolean)).toEqual([[255, 0, 0], [0, 0, 0]]);
  layer.pixels[0] = null;
  expect(retarget(layer, "base", catalogue)).toBeUndefined();
  layer.action = 0;
  expect(retarget(layer, "base", catalogue)).toEqual({ ...layer, target: "base" });
});

it("keeps a moved layer's action and paint where the light moves layers whole", () => {
  const catalogue = { ...targeted(drawing(21)), kept_on_move: true };
  const layer = { ...drawing(21).layers[0], action: 2 };
  expect(retarget(layer, "base", catalogue)).toEqual({ ...layer, target: "base" });
});

it("offers priority and rotation only where the light declares them", () => {
  const catalogue = cells(drawing(12));
  expect(ordered(catalogue, "mixed", "overlay")).toBe(true);
  expect(ordered(catalogue, "overlay", "overlay")).toBe(false);
  expect(actions("all", catalogue, true)).toContain(9);
  expect(actions("all", catalogue)).not.toContain(9);
});

it("rejects mismatched default geometry and invalid drafts", () => {
  const content = drawing(12);
  const catalogue = cells(content);
  expect(decodeDrawingCatalogue(catalogue)).toEqual(catalogue);
  expect(() => decodeDrawingCatalogue({ ...catalogue, content: drawing(21) })).toThrow();
  expect(() => decodeDrawing({ ...content, brightness: 101 })).toThrow();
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
  expect(capacity("background", mixed.layers as DrawingLayer[], targeted(content))).toBe(0);
});

it("normalises priorities when mixed overlays become animation frames", () => {
  const content = drawing(12);
  const catalogue = decodeDrawingCatalogue(cells(content));
  content.mode = "mixed";
  content.layers[0].priority = 3;
  const result = composition(content, "animation", catalogue);
  expect(decodeDrawing(result).layers[0]).toMatchObject({ role: "frame", priority: 1 });
  expect(content.layers[0].priority).toBe(3);
});

it("keeps the lamp's own action names and refuses malformed ones", () => {
  const catalogue = { ...bulb(drawing(10, 6)), action_names: { 1: "Breathe" } };
  expect(decodeDrawingCatalogue(catalogue).action_names).toEqual({ 1: "Breathe" });
  expect(() => decodeDrawingCatalogue({ ...catalogue, action_names: { up: "Breathe" } })).toThrow();
  expect(() => decodeDrawingCatalogue({ ...catalogue, action_names: { 1: 2 } })).toThrow();
});

it("requires each layer's brightness exactly where the lamp offers it", () => {
  const plain = bulb(drawing(10, 6));
  const content = { ...plain.content, layers: plain.content.layers.map(layer => ({ ...layer, brightness: 0 })) };
  expect(decodeDrawingCatalogue({ ...plain, layer_brightness: [0, 100], content }).content.layers[0].brightness).toBe(0);
  expect(() => decodeDrawingCatalogue({ ...plain, layer_brightness: [0, 100] })).toThrow();
  expect(() => decodeDrawingCatalogue({ ...plain, content })).toThrow();
  expect(() => decodeDrawing({ ...content, layers: [{ ...content.layers[0], brightness: 101 }] })).toThrow();
});

it("lays rows of different lengths out centred and paints only their cells", () => {
  const catalogue = { ...bulb(drawing(4, 3)), width: 4, height: 3, cells: 7, rows: [1, 4, 2] };
  expect(decodeDrawingCatalogue(catalogue).rows).toEqual([1, 4, 2]);
  expect(() => decodeDrawingCatalogue({ ...catalogue, rows: [1, 4, 3] })).toThrow();
  const pixels = paintLine(drawing(4, 3).layers[0], catalogue, 0, 9, [0, 0, 255]);
  expect(pixels.flatMap((pixel, index) => pixel ? [index] : [])).toEqual([0, 6, 9]);
});

it("starts a text layer with the motion and time of the selected layer, where text has that motion", () => {
  const painted = { ...drawing(20, 26).layers[0], action: 1, speed: 7 };
  const layer = textLayer(painted, words);
  expect([layer.action, layer.speed, layer.duration, layer.pixels]).toEqual([3, 7, painted.duration, []]);
  expect(layer.text).toEqual({ value: "", colour: [255, 0, 0], size: "small", position: "top" });
  expect(textLayer({ ...painted, action: 4 }, words).action).toBe(4);
  const content = { ...drawing(20, 26), layers: [painted, { ...layer, speed: 0 }] };
  expect(decodeDrawing(content)).toEqual(content);
  expect(decodeDrawingCatalogue({ ...picture(drawing(20, 26)), text: words }).text).toEqual(words);
});

it("keeps only characters the light can show, up to its length", () => {
  expect(allowedText("Hi% né!", words)).toBe("Hi n!");
  expect(allowedText("a".repeat(60), words)).toHaveLength(50);
});

it("fills each cell from the middle of the part of the picture it covers", () => {
  const source = { width: 4, height: 2, rgba: new Uint8ClampedArray([
    0, 0, 0, 255, 100, 0, 0, 255, 200, 0, 0, 255, 40, 0, 0, 255,
    0, 0, 0, 255, 100, 0, 0, 255, 200, 0, 0, 255, 40, 0, 0, 0,
  ]) };
  const grid = { width: 2, height: 1, cells: null, rows: null, targets: {} };
  // The whole width of two cells: between two columns and two rows, the clear pixel counting as black.
  expect(picturePixels(source, grid, "all", DEFAULT_CROP)).toEqual([[50, 0, 0], [110, 0, 0]]);
  // Zoomed to a quarter and moved to the right edge: between the last two columns, then on the edge.
  expect(picturePixels(source, grid, "all", { zoom: 25, x: 100, y: 0 })).toEqual([[80, 0, 0], [40, 0, 0]]);
});

it("leaves the cells outside a picture's target unpainted", () => {
  const source = { width: 1, height: 1, rgba: new Uint8ClampedArray([1, 2, 3, 255]) };
  const pixels = picturePixels(source, targeted(drawing(21)), "base", DEFAULT_CROP);
  expect(pixels.filter(Boolean)).toHaveLength(21);
  expect(pixels[210]).toEqual([1, 2, 3]);
});
