import { expect, test } from "./test";
import type { DrawingCatalogue, DrawingContent } from "../../src/drawing-model";
import { targeted } from "../drawing-catalogues";

const blank: DrawingContent = { kind: "drawing", mode: "overlay", background: [0, 0, 0], brightness: 1, layers: [] };

test("stacked settings and frame controls sit above the tools and drawing grid", async ({ page }) => {
  await page.setViewportSize({ width: 1200, height: 900 });
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  const mode = page.getByRole("group", { name: "Mode" });
  await mode.getByRole("button", { name: "Animation" }).tap();
  const background = page.getByRole("group", { name: "Background", exact: true });
  const frames = page.locator("govee-reorderable-strip");
  const tools = page.getByRole("group", { name: "Drawing tools" });
  const canvas = page.locator("canvas[aria-label='Drawing grid']");
  const left = (await tools.boundingBox())!;
  const right = (await canvas.boundingBox())!;
  expect(right.x).toBeGreaterThan(left.x + left.width);
  const settings = (await mode.boundingBox())!;
  expect((await frames.boundingBox())!.y).toBeGreaterThan((await background.boundingBox())!.y);
  expect((await background.boundingBox())!.y).toBeGreaterThan(settings.y + settings.height);
  expect(settings.width).toBeGreaterThan(left.width + right.width);
  expect((await frames.boundingBox())!.width).toBeGreaterThan(left.width + right.width);
  await page.locator("govee-drawing-editor").evaluate(editor => editor.style.width = "360px");
  const effect = (await page.getByRole("combobox", { name: "Effect" }).boundingBox())!;
  expect((await background.boundingBox())!.y).toBeGreaterThan((await mode.boundingBox())!.y);
  const brush = (await page.getByRole("group", { name: "Brush colour" }).boundingBox())!;
  expect(effect.y).toBeGreaterThan(brush.y + brush.height);
  expect((await canvas.boundingBox())!.y).toBeGreaterThan((await tools.boundingBox())!.y);
});

test("frame preview follows each frame's drawing target", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  const editor = page.locator("govee-drawing-editor");
  await editor.evaluate((element: HTMLElement & { content: DrawingContent; catalogue: DrawingCatalogue }, rules) => {
    const content = structuredClone(element.content);
    content.mode = "animation";
    content.layers = (["lamp", "base"] as const).map(target => {
      const pixels = Array(231).fill(null);
      pixels[target === "lamp" ? 0 : 210] = [255, 0, 0];
      return { ...content.layers[0], target, pixels, role: "frame" };
    });
    element.catalogue = { ...rules, content };
    element.content = content;
  }, targeted(blank));
  await page.getByRole("button", { name: "Play", exact: true }).tap();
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
  await page.getByRole("button", { name: "Play", exact: true }).tap();
  const colour = () => grid.evaluate((canvas: HTMLCanvasElement) =>
    Array.from(canvas.getContext("2d")!.getImageData(90, 90, 1, 1).data));
  await expect.poll(colour, { intervals: [100] }).toEqual([255, 0, 0, 255]);
  await expect.poll(colour, { intervals: [100] }).toEqual([255, 255, 255, 255]);
  await page.getByRole("button", { name: "Stop", exact: true }).tap();
  expect(await painted()).toEqual(strokes);
  await page.getByRole("button", { name: "Clear frame" }).tap();
  expect(await painted()).toEqual([strokes[0], []]);
});

test("frame time is independent of movement and can be copied without changing other settings", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  await page.getByRole("button", { name: "Animation" }).tap();
  const time = page.getByRole("slider", { name: "Frame duration (secs)", exact: true });
  const defaultTime = page.getByRole("slider", { name: "Default frame duration (secs)" });
  const movement = page.getByRole("combobox", { name: "Effect" });
  await expect(time).toHaveAttribute("aria-valuetext", "0.5 s");
  await time.press("ArrowRight");
  await expect(time).toHaveAttribute("aria-valuetext", "0.51 s");
  await expect(movement).toHaveValue("still");
  await movement.selectOption("1");
  const speed = page.getByRole("slider", { name: "Effect Speed", exact: true });
  await expect(speed).toHaveValue("50");
  await speed.focus();
  await speed.press("Home");
  await expect(movement).toHaveValue("1");
  await expect(speed).toHaveValue("1");
  await time.fill("52");
  await defaultTime.fill("50");
  await expect(time).toHaveAttribute("aria-valuetext", "5.5 s");
  await expect(page.getByText("5.5 s", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Add frame" }).tap();
  await expect(time).toHaveAttribute("aria-valuetext", "5 s");
  await expect(movement).toHaveValue("still");
  await defaultTime.fill("0");
  await page.getByRole("button", { name: "Apply to all frames" }).tap();
  await page.getByRole("tab", { name: "frame 1" }).tap();
  await expect(time).toHaveAttribute("aria-valuetext", "0.1 s");
  await expect(movement).toHaveValue("1");
  await page.getByRole("button", { name: "Undo" }).tap();
  await page.getByRole("tab", { name: "frame 1" }).tap();
  await expect(time).toHaveAttribute("aria-valuetext", "5.5 s");
});

test("the light's own moving speed and lowest brightness are used", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html?unusual");
  await page.getByRole("combobox", { name: "Effect" }).selectOption("1");
  await expect(page.getByRole("slider", { name: "Effect Speed", exact: true })).toHaveValue("30");
  await expect(page.getByRole("slider", { name: "Brightness", exact: true })).toHaveAttribute("min", "5");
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

test("a text layer takes words and settings in place of painting", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html?text");
  const layers = () => page.locator("govee-drawing-editor").evaluate((element: HTMLElement & { content: DrawingContent }) =>
    element.content.layers.map(({ action, speed, pixels, text }) => ({ action, speed, painted: pixels.filter(Boolean).length, text })));
  await page.getByRole("button", { name: "Add text layer" }).tap();
  const field = page.getByRole("textbox", { name: "Text" });
  await field.fill("Hi 5%!");
  await field.blur();
  await expect(field).toHaveValue("Hi !");
  await page.getByRole("group", { name: "Size" }).getByRole("button", { name: "Large" }).tap();
  await page.getByRole("group", { name: "Position" }).getByRole("button", { name: "Bottom" }).tap();
  await page.getByRole("combobox", { name: "Effect" }).selectOption("still");
  await expect(page.getByRole("button", { name: "Paint", exact: true })).toHaveCount(0);
  await page.locator("canvas[aria-label='Drawing grid']").tap();
  expect((await layers())[1]).toEqual({ action: 3, speed: 0, painted: 0, text: { value: "Hi !", colour: [255, 0, 0], size: "large", position: "bottom" } });
  await page.getByRole("tab", { name: "layer 1" }).tap();
  await expect(page.getByRole("button", { name: "Paint", exact: true })).toBeVisible();
});

test("a light without text layers does not offer them", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  await expect(page.getByRole("button", { name: "Add layer" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Add text layer" })).toHaveCount(0);
});

test("a still picture fills the layer, can be cropped and is undone like painting", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html?pictures");
  const painted = () => page.locator("govee-drawing-editor").evaluate((element: HTMLElement & { content: DrawingContent }) =>
    element.content.layers[0].pixels.filter(Boolean).map(pixel => pixel!.join()));
  // Red above, blue below.
  const picture = await page.evaluate(() => {
    const canvas = Object.assign(document.createElement("canvas"), { width: 20, height: 52 });
    const context = canvas.getContext("2d")!;
    context.fillStyle = "#ff0000";
    context.fillRect(0, 0, 20, 26);
    context.fillStyle = "#0000ff";
    context.fillRect(0, 26, 20, 26);
    return canvas.toDataURL("image/png").split(",")[1];
  });
  await page.getByLabel("Picture file").setInputFiles({ name: "p.png", mimeType: "image/png", buffer: Buffer.from(picture, "base64") });
  await expect.poll(async () => (await painted()).length).toBe(520);
  // The default crop is the middle of the picture, half red and half blue.
  expect([(await painted())[0], (await painted())[519]]).toEqual(["255,0,0", "0,0,255"]);
  await page.getByRole("slider", { name: "Picture vertical position" }).fill("0");
  await expect.poll(async () => (await painted())[519]).toBe("255,0,0");
  await page.getByRole("button", { name: "Undo" }).tap();
  await expect.poll(async () => (await painted())[519]).toBe("0,0,255");
  await page.getByRole("button", { name: "Undo" }).tap();
  await expect.poll(async () => (await painted()).length).toBe(0);
  await page.getByLabel("Picture file").setInputFiles({ name: "p.png", mimeType: "image/png", buffer: Buffer.from("no") });
  await expect(page.getByRole("alert")).toHaveText("This file is not a picture Studio can read.");
});

test("a light without picture import does not offer it", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  await expect(page.getByRole("button", { name: "Paint", exact: true })).toBeVisible();
  await expect(page.getByLabel("Picture file")).toHaveCount(0);
});

test("the effect is copied to every layer only where the light offers it", async ({ page }) => {
  const copy = page.getByRole("checkbox", { name: "Apply speed, effect and duration changes to all layers" });
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  await expect(page.getByRole("button", { name: "Add layer" })).toBeVisible();
  await expect(copy).toHaveCount(0);
  await page.goto("/tests/browser/fixtures/drawing-editor.html?apply-all");
  await page.getByRole("button", { name: "Add layer" }).tap();
  await copy.check();
  await page.getByRole("combobox", { name: "Effect" }).selectOption("1");
  expect(await page.locator("govee-drawing-editor").evaluate((element: HTMLElement & { content: DrawingContent }) =>
    element.content.layers.map(layer => layer.action))).toEqual([1, 1]);
});
