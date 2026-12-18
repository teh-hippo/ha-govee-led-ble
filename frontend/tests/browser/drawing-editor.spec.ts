import { expect, test } from "./test";
import type { DrawingCatalogue, DrawingContent } from "../../src/drawing-model";

test("frame preview follows each frame's drawing target", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  const editor = page.locator("govee-drawing-editor");
  await editor.evaluate((element: HTMLElement & { content: DrawingContent; catalogue: DrawingCatalogue }) => {
    const content = structuredClone(element.content);
    content.mode = "animation";
    content.layers = (["lamp", "base"] as const).map(target => {
      const pixels = Array(231).fill(null);
      pixels[target === "lamp" ? 0 : 210] = [255, 0, 0];
      return { ...content.layers[0], target, pixels, role: "frame" };
    });
    element.catalogue = { format: "raster", width: 21, height: 11, max_layers: 10, duration_max: 25000, content };
    element.content = content;
  });
  await page.getByRole("button", { name: "Preview frames" }).tap();
  await expect.poll(() => editor.locator("canvas").evaluate((canvas: HTMLCanvasElement) =>
    Array.from(canvas.getContext("2d")!.getImageData(18, 378, 1, 1).data)), { intervals: [100] }).toEqual([255, 0, 0, 255]);
});

test("new layers start empty, keep strokes separate and preview frames without editing", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  const grid = page.locator("canvas[aria-label='Drawing grid']");
  const editor = page.locator("govee-drawing-editor");
  const painted = () => editor.evaluate((element: HTMLElement & { content: DrawingContent }) =>
    element.content.layers.map(layer => layer.pixels.flatMap((pixel, index) => pixel ? [index] : [])));
  const line = async (row: number) => {
    await grid.scrollIntoViewIfNeeded();
    const box = (await grid.boundingBox())!;
    const y = box.y + box.height * (row + 0.5) / 26;
    await page.mouse.move(box.x + box.width * 0.125, y);
    await page.mouse.down();
    await page.mouse.move(box.x + box.width * 0.275, y, { steps: 4 });
    await page.mouse.up();
  };
  expect(await painted()).toEqual([[]]);
  await line(2);
  await page.getByRole("button", { name: "Add layer" }).tap();
  expect(await painted()).toEqual([[42, 43, 44, 45], []]);
  await line(4);
  const strokes = [[42, 43, 44, 45], [82, 83, 84, 85]];
  expect(await painted()).toEqual(strokes);
  await page.getByRole("button", { name: "Animation" }).tap();
  await page.getByRole("button", { name: "Preview frames" }).tap();
  const colour = () => grid.evaluate((canvas: HTMLCanvasElement) =>
    Array.from(canvas.getContext("2d")!.getImageData(90, 90, 1, 1).data));
  await expect.poll(colour, { intervals: [100] }).toEqual([255, 0, 0, 255]);
  await expect.poll(colour, { intervals: [100] }).toEqual([255, 255, 255, 255]);
  await page.getByRole("button", { name: "Stop preview" }).tap();
  expect(await painted()).toEqual(strokes);
  await page.getByRole("button", { name: "Clear frame" }).tap();
  expect(await painted()).toEqual([strokes[0], []]);
});

test("paint and undo on the last row of a curtain", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  const grid = page.locator("canvas[aria-label='Drawing grid']");
  const image = () => grid.evaluate((canvas: HTMLCanvasElement) => canvas.toDataURL());
  const initial = await image();
  const size = await grid.evaluate(canvas => [canvas.clientWidth, canvas.clientHeight]);
  await grid.tap({ position: { x: size[0] - 5, y: size[1] - 5 } });
  await expect.poll(image).not.toBe(initial);
  await page.getByRole("button", { name: "Undo" }).tap();
  await expect.poll(image).toBe(initial);
});
