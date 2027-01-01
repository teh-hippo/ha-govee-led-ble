import type { GoveeVideoProfileEditor } from "../../src/video-profile-editor";
import { expect, test } from "./test";

test("a direct white-balance position stays blank until chosen", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html");
  await page.evaluate(() => {
    const editor = document.querySelector<GoveeVideoProfileEditor>("govee-video-profile-editor")!;
    editor.content = { kind: "video", mode: "movie", white_balance_position: null };
    editor.settings = [{
      id: "white_balance", label: "White balance", kind: "scalar", blank_screen_policy: null,
      fields: [{ key: "white_balance_position", label: "White balance", section: "image",
        control: { kind: "number", default: null, min: 1, max: 100 } }],
    }];
  });
  await page.getByLabel("Include white balance", { exact: true }).check();
  const position = page.getByLabel("White balance", { exact: true });
  await expect(position).toHaveValue("");
  await expect(position).toHaveAttribute("min", "1");
  await expect(position).toHaveAttribute("max", "100");
  for (const value of ["1", "50", "100"]) {
    await position.fill(value);
    await position.dispatchEvent("change");
    expect(await page.locator("govee-video-profile-editor").evaluate(editor =>
      (editor as unknown as GoveeVideoProfileEditor).content?.white_balance_position
    )).toBe(Number(value));
  }
  await position.fill("");
  await position.dispatchEvent("change");
  expect(await page.locator("govee-video-profile-editor").evaluate(editor =>
    (editor as unknown as GoveeVideoProfileEditor).content?.white_balance_position
  )).toBeNull();
  await page.getByLabel("Include white balance", { exact: true }).uncheck();
  await expect(position).toHaveCount(0);
});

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
  await page.getByLabel("Low Brightness: Duration", {exact: true}).selectOption("300");
  await page.getByLabel("Same Hue: Duration", {exact: true}).selectOption("600");
  await page.getByLabel("Blank screen", {exact: true}).check();
  await page.getByLabel("Blank screen", {exact: true}).uncheck();
  await expect(page.getByLabel("Blank-screen detection", {exact: true})).toHaveValue("1");
  await expect(page.getByLabel("Low Brightness: Duration", {exact: true})).toHaveValue("300");
  await expect(page.getByLabel("Same Hue: Duration", {exact: true})).toHaveValue("600");
  await page.getByLabel("Edit blank-screen policy", {exact: true}).uncheck();
  await expect(page.getByLabel("Blank-screen detection", {exact: true})).toHaveCount(0);
});

test("blank-screen timer pickers save only selected durations in seconds", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?camera");
  await page.evaluate(() => {
    const editor = document.querySelector<GoveeVideoProfileEditor>("govee-video-profile-editor")!;
    editor.settings = editor.settings.map(setting => setting.kind !== "scalar" || !setting.blank_screen_policy ? setting : {
      ...setting, blank_screen_policy: { ...setting.blank_screen_policy,
        detections: setting.blank_screen_policy.detections.map(detection => detection.value !== 2 ? detection
          : { ...detection, delay: { ...detection.delay, choices: [120, 1800] } }) },
    });
  });
  await page.getByLabel("Edit blank-screen policy").check();
  const low = page.getByLabel("Low Brightness: Duration");
  const same = page.getByLabel("Same Hue: Duration");
  await expect(low.locator("option")).toHaveCount(4);
  await expect(same.locator("option")).toHaveCount(2);
  await low.selectOption({ label: "5 min" });
  await same.selectOption({ label: "30 min" });
  expect(await page.locator("govee-video-profile-editor").evaluate(element =>
    (element as GoveeVideoProfileEditor).content)).toMatchObject({
    blank_screen_low_brightness_duration_seconds: 300, blank_screen_same_tone_duration_seconds: 1800,
  });
});

test("sound softness uses declared limits alongside screen-edge brightness", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?whole");
  await expect(page.getByLabel("Softness", {exact: true})).toHaveAttribute("min", "1");
  await expect(page.getByLabel("Softness", {exact: true})).toHaveAttribute("max", "99");
  await expect(page.getByLabel("Softness", {exact: true})).toHaveValue("1");
  await expect(page.getByLabel("Uniform brightness", {exact: true})).toHaveValue("47");
});

test("custom scalar settings and edge zones are descriptor-driven", async ({ page }) => {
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

test("brightness edits leave unedited zones unset", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html?unset-edges");
  await page.getByLabel("Include relative brightness", { exact: true }).check();
  await page.getByLabel("Top", { exact: true }).fill("55");
  expect(await page.locator("govee-video-profile-editor").evaluate(editor =>
    (editor as unknown as GoveeVideoProfileEditor).content?.relative_brightness
  )).toEqual({ top: 55 });
  await page.getByLabel("Uniform brightness", { exact: true }).fill("70");
  expect(await page.locator("govee-video-profile-editor").evaluate(editor =>
    (editor as unknown as GoveeVideoProfileEditor).content?.relative_brightness
  )).toEqual({ left: 70, top: 70, right: 70, bottom: 70 });
});

test("a held setting is greyed out with its reason until the switch that holds it is off", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/video-profile-editor.html");
  await page.evaluate(() => {
    const editor = document.querySelector<GoveeVideoProfileEditor>("govee-video-profile-editor")!;
    editor.content = { kind: "video", mode: "movie", sound_effects: true, video_sensitivity: 50 };
    editor.settings = [
      { id: "sound_effects", label: "Sound effects", kind: "scalar", blank_screen_policy: null,
        fields: [{ key: "sound_effects", label: "Sound effects", section: "general",
          control: { kind: "switch", default: false } }] },
      { id: "video_sensitivity", label: "Sensitivity", kind: "scalar", blank_screen_policy: null,
        off_while: "sound_effects", off_reason: "Turn off Sound Effects to change Sensitivity.",
        fields: [{ key: "video_sensitivity", label: "Sensitivity", section: "image",
          control: { kind: "number", default: 50, min: 0, max: 100 } }] },
    ];
  });
  const slider = page.getByRole("slider", { name: "Sensitivity" });
  const reason = page.getByText("Turn off Sound Effects to change Sensitivity.");
  await expect(slider).toBeDisabled();
  await expect(reason).toBeVisible();
  await page.getByLabel("Sound effects", { exact: true }).uncheck();
  await expect(slider).toBeEnabled();
  await expect(reason).toHaveCount(0);
});
