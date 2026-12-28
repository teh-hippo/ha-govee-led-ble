import { expect, test } from "./test";

// 40 × 26: red left half and blue right; then a green corner patch; then all blue.
const halves = "R0lGODlhKAAaAIEAAP8AAAAA/wAAAAAAACH/C05FVFNDQVBFMi4wAwEAAAAh+QQAHgAAACwAAAAAKAAaAAAIaAABCBxIsGDBAAgTKly40KBDhwwjRnxIcaDEiwkrVsSIUSNFjhc9PgQp" +
  "USREkgxNGkSZUiVBlg1dWoSZUaZAmjVt4kRo8+bOngB2BgAqlOjPnkWRHtW5VGZSpjiNRlU6FSpNqVep0gwIACH5BAEBAAMALAAAAAAEAAQAgQD/AP8AAAAA/wAAAAgJAAEIHEiwIICA" +
  "ACH5BAEFAAEALAAAAAAUABoAgQAA/wAAAAAAAAAAAAgnAAEIHEiwoMGDCBMqXMiwocOHECNKnEixosWLGDNq3Mixo8ePGAMCADs=";

test("an imported GIF previews its frames and enables cropping", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/gif-editor.html");
  const zoom = page.getByRole("slider", { name: "Zoom" });
  await expect(zoom).toBeDisabled();
  await page.getByLabel("GIF file").setInputFiles({ name: "halves.gif", mimeType: "image/gif", buffer: Buffer.from(halves, "base64") });
  await expect(page.getByText("3 frames, 0.5 s.")).toBeVisible();
  await expect(page.getByRole("img", { name: "GIF preview" })).toBeVisible();
  await expect(zoom).toBeEnabled();
  await page.getByLabel("GIF file").setInputFiles({ name: "note.txt", mimeType: "text/plain", buffer: Buffer.from("hello") });
  await expect(page.getByRole("alert")).toHaveText("This file is not a GIF Studio can read.");
});
