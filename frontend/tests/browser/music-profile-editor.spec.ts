import { expect, test } from "./test";
import type { GoveeMusicProfileEditor } from "../../src/music-profile-editor";

test("music target selects one light and resets for automatic colour", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?targets");
  const editor = page.locator("govee-music-profile-editor");
  const target = page.getByLabel("Apply colour to");
  await expect(target.locator("option")).toHaveText(["Whole light", "Left", "Right"]);
  await target.selectOption("right");
  expect(await editor.evaluate(element => (element as GoveeMusicProfileEditor).content!.colour_target)).toBe("right");
  await page.getByLabel("Colour mode").selectOption("automatic");
  await expect(target).toBeHidden();
  expect(await editor.evaluate(element => (element as GoveeMusicProfileEditor).content!.colour_target)).toBeNull();
  await page.getByLabel("Colour mode").selectOption("fixed");
  await expect(target).toHaveValue("");
});

test("music without an automatic colour offers only the fixed one", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?fixed-only");
  await expect(page.locator('govee-single-colour-field[label="Fixed colour"]')).toBeVisible();
  await expect(page.getByLabel("Colour mode")).toHaveCount(0);
});

test("music that starts in a fixed colour can switch to automatic and back", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?fixed-start");
  const mode = page.getByLabel("Colour mode");
  const colour = () => page.locator("govee-music-profile-editor").evaluate(element =>
    (element as GoveeMusicProfileEditor).content!.colour);
  await expect(mode).toHaveValue("fixed");
  await mode.selectOption("automatic");
  await expect(page.locator("govee-single-colour-field")).toBeHidden();
  expect(await colour()).toBeNull();
  await mode.selectOption("fixed");
  expect(await colour()).toEqual([255, 0, 0]);
});

test("optional music palette edits, bounds and reset at 390px", async ({ page }) => {
  await page.setViewportSize({width: 390, height: 900});
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?palette");
  const editor = page.locator("govee-music-profile-editor");
  const palette = page.locator("govee-palette-editor");
  await expect(palette).toBeVisible();
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content!.palette)).toBeUndefined();
  await palette.getByRole("button", {name: "Add colour", exact: true}).click();
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content!.palette?.length)).toBe(3);
  await page.mouse.click(1, 1);
  for (let i = 3; i < 8; i++) {
    await palette.getByRole("button", {name: "Add colour", exact: true}).click();
    await page.mouse.click(1, 1);
  }
  await expect(palette.getByRole("button", {name: "Add colour", exact: true})).toBeHidden();
  await page.getByRole("button", {name: "Use default colours"}).click();
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content!.palette)).toBeUndefined();
  await expect(palette.getByRole("button", {name: "Add colour", exact: true})).toBeVisible();
  await editor.evaluate(el => { (el as GoveeMusicProfileEditor).disabled = true; });
  await expect(palette.getByRole("button", {name: "Add colour", exact: true})).toBeDisabled();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});

test("paired editing preserves a shared palette and fits only the changed target", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?paired");
  const editor = page.locator("govee-music-profile-editor");
  const palettes = page.locator("govee-palette-editor");
  await expect(palettes).toHaveCount(2);
  await page.getByLabel("Base", {exact: true}).selectOption("piano_keys");
  const content = () => editor.evaluate(el => (el as GoveeMusicProfileEditor).content!);
  const original = await content();
  expect(original.part_palettes?.base).toHaveLength(4);
  expect(original.part_palettes?.pole).toBeUndefined();
  await palettes.first().getByRole("button", {name: "Add colour", exact: true}).click();
  const edited = await content();
  expect(edited.part_palettes?.pole).toHaveLength(2);
  expect(edited.part_palettes?.base).toEqual(original.part_palettes?.base);
  expect(edited.palette).toEqual([[20, 30, 40]]);
});

test("each part offers its own effects and starting colours", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?paired=default");
  const palettes = page.locator("govee-palette-editor");
  const pole = page.getByLabel("Pole", {exact: true});
  await expect(pole.locator("option")).toHaveText(["Fountain", "Ripple", "None"]);
  await expect(page.getByLabel("Base", {exact: true}).locator("option")).toHaveText(["Fountain", "Piano keys"]);
  await pole.selectOption("ripple");
  expect(await palettes.first().evaluate(el => (el as unknown as { palette: number[][] }).palette)).toEqual([[90, 91, 92]]);
  await pole.selectOption("none");
  await expect(palettes).toHaveCount(1);
});

test("unqualified music palette is not editable", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html");
  await expect(page.locator("govee-palette-editor")).toBeHidden();
});

test("music controls use the style's defaults and bounds", async ({ page }) => {
  await page.setViewportSize({width: 1280, height: 900});
  await page.goto("/tests/browser/fixtures/music-profile-editor.html");
  const point = page.getByRole("slider", { name: "Point", exact: true });
  await expect(point).toHaveAttribute("min", "6");
  await expect(point).toHaveAttribute("max", "12");
  await expect(point).toHaveValue("8");
  await expect(page.getByRole("checkbox", { name: "Gradient" })).not.toBeChecked();
  await expect(page.getByLabel("Colour mode")).toBeHidden();
  await expect(page.getByLabel("Style", {exact: true})).toBeHidden();
});

test("unknown dependent parameters do not hide the selector", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?unknown");
  await expect(page.getByRole("slider", { name: "Point", exact: true })).toBeHidden();
  await expect(page.getByLabel("Reactive effect")).toBeVisible();
});

test("new declared Fountain speed renders and survives editing", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?fountain");
  await expect(page.getByLabel("Direction", {exact: true})).toBeVisible();
  const speed = page.getByRole("slider", {name: "Speed", exact: true});
  await expect(speed).toHaveAttribute("min", "16");
  await expect(speed).toHaveAttribute("max", "80");
  await expect(speed).toHaveValue("80");
  await speed.evaluate((element) => {
    (element as HTMLInputElement).value = "16";
    element.dispatchEvent(new Event("input", {bubbles: true}));
    element.dispatchEvent(new Event("change", {bubbles: true}));
  });
  await page.getByLabel("Direction", {exact: true}).selectOption("two_way");
  await expect(speed).toHaveValue("16");
  expect(await page.locator("govee-music-profile-editor").evaluate((element) =>
    (element as HTMLElement & {content: {parameters: unknown}}).content.parameters,
  )).toEqual({speed: 16, direction: "two_way"});
});

test("selector parameters reuse shared controls without exposing legacy style", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?selector-parameter");
  const response = page.getByLabel("Response", {exact: true});
  await expect(response).toHaveValue("soft");
  await expect(response.locator("option")).toHaveText(["Dynamic", "Soft"]);
  await expect(page.getByLabel("Style", {exact: true})).toBeHidden();
  await response.selectOption("dynamic");
  expect(await page.locator("govee-music-profile-editor").evaluate(el =>
    (el as GoveeMusicProfileEditor).content!.parameters,
  )).toEqual({response: "dynamic"});
});

test("music colour parameters preserve omitted and unequal RGB siblings", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html?bar-colours");
  const editor = page.locator("govee-music-profile-editor");
  await expect(page.getByRole("group", {name: "Left colour", exact: true})).toBeVisible();
  await expect(page.getByRole("group", {name: "Right colour", exact: true})).toBeVisible();
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content!.parameters)).toEqual({});
  const fields = page.locator("govee-single-colour-field");
  await fields.first().evaluate(el => el.dispatchEvent(new CustomEvent("colour-changed", {
    detail: {colour: [17, 34, 51]}, bubbles: true, composed: true,
  })));
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content!.parameters)).toEqual({
    left_colour: [17, 34, 51],
  });
  await fields.last().evaluate(el => el.dispatchEvent(new CustomEvent("colour-changed", {
    detail: {colour: [68, 85, 102]}, bubbles: true, composed: true,
  })));
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content!.parameters)).toEqual({
    left_colour: [17, 34, 51], right_colour: [68, 85, 102],
  });
});

test("the mode selector offers only the current device roster", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html");
  await expect(page.getByLabel("Reactive effect").locator("option")).toHaveCount(3);
});

test("a background colour uses RGB values and null without dropping siblings", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html");
  const editor = page.locator("govee-music-profile-editor");
  await editor.evaluate(el => {
    const editor = el as GoveeMusicProfileEditor;
    editor.content = {...editor.content!, palette: [[12, 34, 56]], parameters: {background: [0, 0, 0], relative_brightness: 17}};
  });
  await expect(page.getByRole("slider", {name: "Background", exact: true})).toBeHidden();
  await expect(page.getByRole("group", {name: "Background colour", exact: true})).toBeVisible();
  await page.getByRole("button", {name: "No colour", exact: true}).click();
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content)).toMatchObject({
    palette: [[12, 34, 56]], parameters: {background: null, relative_brightness: 17},
  });
  await page.locator("govee-single-colour-field").evaluate(el => el.dispatchEvent(new CustomEvent("colour-changed", {
    detail: {colour: [32, 96, 160]}, bubbles: true, composed: true,
  })));
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content)).toMatchObject({
    palette: [[12, 34, 56]], parameters: {background: [32, 96, 160], relative_brightness: 17},
  });
});

test("retained-body edit emits only explicit intent and leaves fresh content intact", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/music-profile-editor.html");
  const editor = page.locator("govee-music-profile-editor");
  await editor.evaluate(el => {
    const editor = el as GoveeMusicProfileEditor;
    editor.catalogue!.music!.settings.piano_keys.parameters.gradient = {
      kind: "switch", label: "Gradient", default: false, options: [],
    };
    editor.configEntryId = "device-a";
    editor.retainedEdit = {
      mode: editor.content!.mode, revision: 7, parameters: { gradient: false }, calm: null,
    };
    el.addEventListener("retained-music-edit", event => {
      el.setAttribute("data-edit", JSON.stringify((event as CustomEvent).detail));
    });
  });
  const before = await editor.evaluate(el => (el as GoveeMusicProfileEditor).content);
  const retained = editor.locator("section").filter({hasText: "Edit retained device music"});
  await expect(retained.getByRole("button", {name: "Apply retained-body edits"})).toBeDisabled();
  await retained.getByRole("checkbox", {name: "Gradient"}).check();
  await editor.evaluate(async el => {
    const editor = el as GoveeMusicProfileEditor;
    editor.retainedEdit = structuredClone(editor.retainedEdit);
    editor.content = structuredClone(editor.content);
    await editor.updateComplete;
  });
  await expect(retained.getByRole("checkbox", {name: "Gradient"})).toBeChecked();
  await expect(retained.getByRole("button", {name: "Apply retained-body edits"})).toBeEnabled();
  await retained.getByRole("button", {name: "Apply retained-body edits"}).click();
  expect(JSON.parse((await editor.getAttribute("data-edit"))!)).toMatchObject({
    edit: {revision: 7}, parameters: {gradient: true},
  });
  expect(await editor.evaluate(el => (el as GoveeMusicProfileEditor).content)).toEqual(before);
  // Successful API completion clears intent even if the returned revision is unchanged.
  await editor.evaluate(el => (el as GoveeMusicProfileEditor).clearRetainedEdits());
  await expect(retained.getByRole("button", {name: "Apply retained-body edits"})).toBeDisabled();

  for (const change of ["revision", "mode", "device", "content-mode"]) {
    await retained.getByRole("checkbox", {name: "Gradient"}).check();
    await editor.evaluate(async (el, change) => {
      const editor = el as GoveeMusicProfileEditor;
      if (change === "revision") editor.retainedEdit = {...editor.retainedEdit!, revision: 8};
      if (change === "mode") {
        editor.retainedEdit = {...editor.retainedEdit!, mode: "piano_keys"};
        editor.content = {...editor.content!, mode: "piano_keys"};
      }
      if (change === "device") editor.configEntryId = "device-b";
      if (change === "content-mode") {
        const previous = editor.content!;
        editor.content = {...previous, mode: "hopping"};
        await editor.updateComplete;
        editor.content = previous;
      }
      await editor.updateComplete;
    }, change);
    await expect(retained.getByRole("checkbox", {name: "Gradient"})).not.toBeChecked();
    await expect(retained.getByRole("button", {name: "Apply retained-body edits"})).toBeDisabled();
  }
});

for (const choose of ["pointer", "keyboard"]) {
  test(`a start above its slider is shown and the top step takes one ${choose} action`, async ({ page }) => {
    await page.goto("/tests/browser/fixtures/music-profile-editor.html?outside-start");
    const slider = page.getByRole("slider", { name: "Point" });
    const point = () => page.locator("govee-music-profile-editor").evaluate(element =>
      (element as GoveeMusicProfileEditor).content!.parameters.point);
    await expect(slider).toHaveAttribute("aria-valuetext", "7");
    expect(await point()).toBe(7);
    if (choose === "keyboard") {
      await slider.press("End");
    } else {
      const box = (await slider.boundingBox())!;
      await slider.click({ position: { x: box.width - 2, y: box.height / 2 } });
    }
    expect(await point()).toBe(6);
    await expect(slider).toHaveAttribute("aria-valuetext", "6");
  });
}
