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
