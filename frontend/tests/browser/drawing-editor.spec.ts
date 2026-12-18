import { expect, test } from "./test";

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
