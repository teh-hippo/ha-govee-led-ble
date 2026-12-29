import { expect, test } from "./test";

test("a scene shows colour swatches only when recolouring is sent", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  await page.evaluate(async () => {
    await import("/src/scene-browser.ts" as string);
    const colours = { start: 0, options: [{ offset: 0, colours: [[255, 0, 0]] }, { offset: 1, colours: [[0, 0, 255]] }] };
    const scenes = [colours, undefined].map((recolouring, index) => ({
      scene_id: index, effect_id: index, category_id: 1, category: "Test", display_name: recolouring ? "Shifted" : "Plain",
      selector_only: false, directions: [], parameter_kind: "none", speed: null, ...(recolouring ? { recolouring } : {}),
    }));
    const browser = Object.assign(document.createElement("govee-scene-browser"), {
      device: { config_entry_id: "device" },
      api: {
        sceneCatalogue: async () => ({ enabled: true, categories: [{ id: 1, name: "Test" }], scenes }),
        sceneDetail: async (_entry: string, id: number) => {
          const content = { kind: "scene_builtin", template: { scene_id: id, effect_id: id }, speed_index: null };
          return { scene: scenes[id], content, catalogue_content: content, has_default: false };
        },
      },
      canControl: true,
    });
    document.body.replaceChildren(browser);
  });
  const swatches = page.getByRole("group", { name: "Colour", exact: true }).getByRole("button");
  await page.getByRole("button", { name: "Shifted" }).tap();
  await expect(swatches).toHaveCount(2);
  await swatches.nth(1).tap();
  await expect(swatches.nth(1)).toHaveAttribute("aria-pressed", "true");
  await page.getByRole("button", { name: "Plain" }).tap();
  await expect(swatches).toHaveCount(0);
});

test("edited scene colours offer Save As, and a closed scene says why", async ({ page }) => {
  await page.goto("/tests/browser/fixtures/drawing-editor.html");
  await page.evaluate(async () => {
    await import("/src/scene-browser.ts" as string);
    const scenes = ["Dusk", "Stored"].map((display_name, index) => ({
      scene_id: index, effect_id: index, category_id: 1, category: "Test", display_name, selector_only: index === 1,
      directions: [], parameter_kind: "palette", speed: null, ...(index ? {} : { palette: { fewest: 1, most: 3 } }),
    }));
    const browser = Object.assign(document.createElement("govee-scene-browser"), {
      device: { config_entry_id: "device" },
      api: {
        sceneCatalogue: async () => ({ enabled: true, categories: [{ id: 1, name: "Test" }], scenes }),
        sceneDetail: async (_entry: string, id: number) => {
          const template = { scene_id: id, effect_id: id };
          const content = id ? { kind: "scene_builtin", template, speed_index: null } : {
            kind: "scene_palette", template, layout: 0, colour_stride: 3, brightness_flag: true, unknown_flag: false,
            steps: [], palette: [[255, 0, 0], [0, 0, 255]], speed_index: null, padding_len: 0,
          };
          return { scene: scenes[id], content, catalogue_content: content, has_default: false };
        },
      },
      canControl: true,
      isAdmin: true,
    });
    document.body.replaceChildren(browser);
  });
  const add = page.getByRole("button", { name: "Add colour" });
  await page.getByRole("button", { name: "Dusk" }).tap();
  await add.dispatchEvent("click"); // the bare page gives swatches no size
  await expect(add).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Reset" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Save", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Save As" }).tap();
  await expect(page.getByLabel("Scene name")).toHaveValue("Dusk copy");
  await page.getByRole("button", { name: "Stored" }).tap();
  await expect(page.getByText("stored in the light")).toBeVisible();
});
