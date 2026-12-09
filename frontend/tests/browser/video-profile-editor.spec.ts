import type { GoveeVideoProfileEditor } from "../../src/video-profile-editor";
import { expect, test } from "./test";

test("white balance and zone sliders emit intermediate and committed edits", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?alternate");
  await page.evaluate(() => {
    const editor = document.querySelector<GoveeVideoProfileEditor>("govee-video-profile-editor")!;
    (window as unknown as { interactions: string[] }).interactions = [];
    editor.addEventListener("content-changed", (event) => {
      (window as unknown as { interactions: string[] }).interactions.push(
        (event as CustomEvent<{ interaction: string }>).detail.interaction,
      );
    });
  });
  for (const label of ["White balance", "Left", "Top", "Right", "Bottom"]) {
    await page.getByLabel(label, { exact: true }).dispatchEvent("input");
    await page.getByLabel(label, { exact: true }).dispatchEvent("change");
  }
  expect(await page.evaluate(() =>
    (window as unknown as { interactions: string[] }).interactions,
  )).toEqual(Array.from({ length: 5 }, () => ["changing", "committed"]).flat());
});

test("video editor shows only declared model settings", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html");

  await expect(page.getByLabel("Saturation", {exact: true})).toBeVisible();
  await expect(page.getByLabel("Saturation", {exact: true})).toHaveAttribute("min", "0");
  await expect(page.getByLabel("Capture area")).toBeHidden();
  await expect(page.getByLabel("Uniform brightness")).toBeHidden();
  await expect(page.getByText("Sound effects")).toHaveCount(0);
  await expect(page.getByText("Blank screen")).toHaveCount(0);
  await expect(page.getByText("White balance")).toHaveCount(0);
});

test("white balance position and four ordered brightness zones stay editable", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?alternate");
  const balance = page.getByLabel("White balance", {exact: true});
  await expect(balance).toHaveAttribute("min", "0");
  await expect(balance).toHaveAttribute("max", "2");
  await balance.fill("2");
  await expect(balance).toHaveValue("2");
  await page.getByLabel("Right", {exact: true}).fill("75");
  await page.getByLabel("Uniform brightness", {exact: true}).fill("80");
  for (const label of ["Left", "Top", "Right", "Bottom"]) {
    await expect(page.getByLabel(label, {exact: true})).toHaveValue("80");
  }
});

test("blank-screen policy editing is explicit", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?camera");
  await expect(page.getByLabel("Saturation", {exact: true})).toBeEnabled();
  await expect(page.getByLabel("Saturation", {exact: true})).toHaveAttribute("min", "0");
  await expect(page.getByLabel("Saturation", {exact: true})).toHaveAttribute("max", "100");
  await expect(page.getByLabel("Blank-screen detection", {exact: true})).toHaveCount(0);
  await page.getByLabel("Edit blank-screen policy", {exact: true}).check();
  await page.getByLabel("Blank-screen detection", {exact: true}).selectOption("1");
  await page.getByLabel("Low-brightness seconds", {exact: true}).fill("300");
  await page.getByLabel("Low-brightness seconds", {exact: true}).blur();
  await page.getByLabel("Same-tone seconds", {exact: true}).fill("600");
  await page.getByLabel("Same-tone seconds", {exact: true}).blur();
  await page.getByLabel("Blank screen", {exact: true}).check();
  await page.getByLabel("Blank screen", {exact: true}).uncheck();
  await expect(page.getByLabel("Blank-screen detection", {exact: true})).toHaveValue("1");
  await expect(page.getByLabel("Low-brightness seconds", {exact: true})).toHaveValue("300");
  await expect(page.getByLabel("Same-tone seconds", {exact: true})).toHaveValue("600");
  await page.getByLabel("Edit blank-screen policy", {exact: true}).uncheck();
  await expect(page.getByLabel("Blank-screen detection", {exact: true})).toHaveCount(0);
});

test("sound softness uses declared limits alongside screen-edge brightness", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?whole");
  await expect(page.getByLabel("Softness", {exact: true})).toHaveAttribute("min", "1");
  await expect(page.getByLabel("Softness", {exact: true})).toHaveAttribute("max", "99");
  await expect(page.getByLabel("Softness", {exact: true})).toHaveValue("1");
  await expect(page.getByLabel("Uniform brightness", {exact: true})).toHaveValue("47");
});

test("custom scalar settings and partial edge zones are descriptor-driven", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?custom");
  await expect(page.getByLabel("Contrast", { exact: true })).toHaveValue("12");
  await page.getByLabel("Colour shift", { exact: true }).selectOption("auto");
  expect(await page.locator("govee-video-profile-editor").evaluate(editor =>
    (editor as unknown as GoveeVideoProfileEditor).content?.colour_shift
  )).toBe("auto");
  await page.getByLabel("Include contrast", { exact: true }).uncheck();
  await expect(page.getByLabel("Contrast", { exact: true })).toHaveCount(0);

  await page.goto("/tests/browser/fixtures/video-profile-editor.html?three-edges");
  await expect(page.getByLabel("Left", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Top", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Right", { exact: true })).toBeVisible();
  await expect(page.getByLabel("Bottom", { exact: true })).toHaveCount(0);
  await expect(page.locator(".screen-edge-bottom")).toHaveCount(0);
});
