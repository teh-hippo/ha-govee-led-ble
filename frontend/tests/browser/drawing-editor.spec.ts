import { expect, test } from "./test";

test("paint and undo on the last row of a curtain", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  const grid = page.getByRole("application", { name: "Drawing grid, 20 columns by 26 rows" });
  const size = await grid.evaluate(canvas => [canvas.clientWidth, canvas.clientHeight]);
  await grid.tap({ position: { x: size[0] - 5, y: size[1] - 5 } });
  const position = page.locator("#position");
  await expect(position).toContainText("Column 20, row 26 · #");
  await page.getByRole("button", { name: "Undo" }).tap();
  await expect(position).toContainText("Empty");
});
