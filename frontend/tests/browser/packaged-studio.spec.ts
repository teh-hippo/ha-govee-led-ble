import { readFile } from "node:fs/promises";
import { basename, resolve } from "node:path";
import type { Page } from "@playwright/test";
import { parseAst } from "rolldown/parseAst";
import { Visitor } from "rolldown/utils";
import integrationManifest from "../../../custom_components/ha_govee_led_ble/manifest.json" with { type: "json" };
import type { GoveeLedEffectStudio } from "../../src/panel";
import type { HomeAssistant } from "../../src/types";
import { expect, test } from "./test";

const assets = resolve(import.meta.dirname, "../../../custom_components/ha_govee_led_ble/frontend");
const bootstrap = "effect-studio-bootstrap.js";

test.describe("bulb looks", () => {
  const url = "/tests/browser/fixtures/bulb-editor.html?packaged";
  test.beforeEach(async ({ page }) => {
    await page.route("**/packaged-studio/**", route => route.fulfill({ path: resolve(assets, bootstrap), contentType: "text/javascript" }));
    await page.goto(url);
    await page.getByRole("button", { name: /^Garden lights/ }).tap();
  });

  test("simulated editing cannot control a light", async ({ page }) => {
    await expect(page.getByText(/Simulated editor/)).toBeVisible();
    await expect(page.locator("govee-bulb-editor")).toBeVisible();
    await expect(page.getByRole("button", { name: /^(Live|Apply)$/, disabled: false })).toHaveCount(0);
  });

  const parts = (page: Page) => {
    const editor = page.locator("govee-bulb-editor");
    return {
      editor,
      bulb: (n: number) => editor.getByRole("button", { name: new RegExp(`^Edit bulb ${n},`) }),
      tick: (n: number) => editor.getByRole("checkbox", { name: `Select bulb ${n}`, exact: true }),
      look: (name: string) => editor.getByRole("group", { name: "Look", exact: true }).getByRole("button", { name, exact: true }),
      saved: editor.getByRole("group", { name: "Saved looks" }),
      selected: () => editor.locator(".pick[aria-pressed=true]").evaluateAll(bulbs => bulbs.map(bulb => Number((bulb as HTMLElement).dataset.segment) + 1)),
    };
  };

  test("one bulb changes alone, ticked bulbs change together, and Undo restores them", async ({ page }) => {
    const { bulb, tick, look, editor } = parts(page);
    await bulb(3).tap();
    await look("One colour").tap();
    await expect(bulb(3)).toHaveAccessibleName("Edit bulb 3, One colour");
    await expect(bulb(7)).toHaveAccessibleName("Edit bulb 7, Split");
    await tick(1).tap();
    await expect(editor.getByText("2 bulbs", { exact: true })).toBeVisible();
    await expect(look("One colour")).toHaveAttribute("aria-pressed", "true");
    await look("Three colours").tap();
    await expect(bulb(1)).toHaveAccessibleName("Edit bulb 1, Three colours");
    await expect(bulb(5)).toHaveAccessibleName("Edit bulb 5, Tide");
    await page.getByRole("button", { name: "Undo", exact: true }).tap();
    await expect(bulb(1)).toHaveAccessibleName("Edit bulb 1, Tide");
  });

  test("dragging selects a run, All selects every bulb and one stays selected", async ({ page }) => {
    const { bulb, tick, editor, selected } = parts(page);
    await bulb(4).scrollIntoViewIfNeeded();
    const start = (await bulb(4).boundingBox())!;
    const end = (await bulb(2).boundingBox())!;
    await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
    await page.mouse.down();
    await page.mouse.move(end.x + end.width / 2, end.y + end.height / 2, { steps: 12 });
    await page.mouse.up();
    expect(await selected()).toEqual([2, 3, 4]);
    await editor.getByRole("checkbox", { name: "All", exact: true }).tap();
    expect(await selected()).toHaveLength(10);
    await editor.getByRole("checkbox", { name: "All", exact: true }).tap();
    expect(await selected()).toEqual([4]);
    await tick(4).tap();
    await expect(tick(4)).toBeChecked();
    await bulb(9).press("Enter");
    expect(await selected()).toEqual([9]);
  });

  test("switching looks keeps the buttons in place and the work in each look", async ({ page }) => {
    const { bulb, look, editor } = parts(page);
    await bulb(3).tap();
    const top = () => look("Off").evaluate(button => button.getBoundingClientRect().top + scrollY);
    const before = await top();
    for (const name of ["Off", "One colour", "Three colours", "Effect", "Draw"]) {
      await look(name).tap();
      expect(await top()).toBeCloseTo(before, 0);
      await expect(editor.locator(".stage .globe")).toHaveCount(1);
    }
    await expect(bulb(3)).toHaveAccessibleName("Edit bulb 3, Split");
  });

  test("saved looks are listed by type; editing one stays local until it is saved", async ({ page }) => {
    const { bulb, look, saved, editor } = parts(page);
    await bulb(1).tap();
    await expect(saved.getByRole("button", { name: "Dusk" })).toHaveCount(0);
    await look("Draw").tap();
    await saved.getByRole("button", { name: "Dusk" }).tap();
    await expect(saved.getByRole("button", { name: "Save look", exact: true })).toBeDisabled();
    await editor.getByRole("button", { name: "Animation" }).tap();
    await expect(editor.getByText(/Also used in Porch/)).toBeVisible();
    await expect(page.getByRole("button", { name: "Save", exact: true })).toBeEnabled();
    await saved.getByRole("button", { name: "Save look", exact: true }).tap();
    await expect(editor.getByText("Saved Dusk.")).toBeVisible();
    await expect(page.getByRole("button", { name: "Undo", exact: true }).first()).toBeDisabled();
    await editor.getByRole("button", { name: "Picture" }).tap();
    await saved.getByRole("button", { name: "Save look", exact: true }).tap();
    await expect(editor.getByText("Saved Dusk.")).toBeVisible();
    await expect(look("Draw")).toHaveAttribute("aria-pressed", "true");
    await saved.getByRole("button", { name: "Rename look" }).tap();
    await editor.getByLabel("Name", { exact: true }).fill("Evening");
    await editor.getByRole("dialog").getByRole("button", { name: "Save" }).tap();
    await expect(bulb(6)).toHaveAccessibleName("Edit bulb 6, Evening");
  });

  test("a bulb can be saved as a new look and duplicate names are refused", async ({ page }) => {
    const { bulb, look, saved, editor } = parts(page);
    await bulb(3).tap();
    await look("One colour").tap();
    await saved.getByRole("button", { name: "Save as new look" }).tap();
    await editor.getByLabel("Name", { exact: true }).fill("dusk");
    await editor.getByLabel("Name", { exact: true }).press("Enter");
    await expect(editor.getByRole("alert")).toHaveText("That name is already used.");
    await editor.getByLabel("Name", { exact: true }).fill("Candle");
    await editor.getByLabel("Name", { exact: true }).press("Enter");
    await expect(saved.getByRole("button", { name: "Candle" })).toHaveAttribute("aria-pressed", "true");
  });

  test("dragging one of three colours leaves the others alone", async ({ page }) => {
    const { bulb, look, editor } = parts(page);
    await bulb(3).tap();
    await look("One colour").tap();
    await look("Draw").tap();
    await expect(editor.getByRole("combobox", { name: "Effect", exact: true })).toBeVisible();
    await look("Three colours").tap();
    await editor.getByRole("button", { name: "Middle", exact: true }).tap();
    const custom = editor.locator("govee-single-colour-field").getByLabel("Custom colour");
    const middle = await custom.inputValue();
    await editor.getByRole("button", { name: "Top", exact: true }).tap();
    await custom.evaluate((input: HTMLInputElement) => {
      for (let i = 0; i < 256; i += 1) {
        input.value = `#${i.toString(16).padStart(2, "0")}${(255 - i).toString(16).padStart(2, "0")}40`;
        input.dispatchEvent(new Event("input", { bubbles: true }));
      }
      input.dispatchEvent(new Event("change", { bubbles: true }));
    });
    await expect(custom).toHaveValue("#ff0040");
    await editor.getByRole("button", { name: "Middle", exact: true }).tap();
    await expect(custom).toHaveValue(middle);
    await bulb(1).tap();
    await bulb(3).tap();
    await expect(look("Three colours")).toHaveAttribute("aria-pressed", "true");
    await editor.getByRole("button", { name: "Middle", exact: true }).tap();
    await expect(custom).toHaveValue(middle);
  });

  test("a bulb painted one colour with a moving effect is still a drawing", async ({ page }) => {
    const { bulb, look, editor } = parts(page);
    await bulb(8).tap();
    await look("Three colours").tap();
    await look("One colour").tap();
    await bulb(1).tap();
    await bulb(8).tap();
    await expect(look("One colour")).toHaveAttribute("aria-pressed", "true");
    await look("Draw").tap();
    const canvas = editor.getByLabel("Drawing grid");
    await canvas.scrollIntoViewIfNeeded();
    const box = (await canvas.boundingBox())!;
    for (let y = 0; y < 6; y += 1) {
      const inset = y === 5 ? 0.3 : 0.05;
      const top = box.y + box.height * (y + 0.5) / 6;
      await page.mouse.move(box.x + box.width * inset, top);
      await page.mouse.down();
      await page.mouse.move(box.x + box.width * (1 - inset), top, { steps: 10 });
      await page.mouse.up();
    }
    await editor.getByRole("slider", { name: "Effect Speed" }).press("End");
    await bulb(3).tap();
    await bulb(8).tap();
    await expect(look("Draw")).toHaveAttribute("aria-pressed", "true");
    await expect(editor.getByRole("slider", { name: "Effect Speed" })).toHaveValue("100");
  });

  test("Undo shows the look the bulb really has", async ({ page }) => {
    const { bulb, look, editor } = parts(page);
    await bulb(1).tap();
    await look("Three colours").tap();
    await page.getByRole("button", { name: "Undo", exact: true }).tap();
    await expect(look("Effect")).toHaveAttribute("aria-pressed", "true");
    await expect(editor.getByRole("combobox", { name: "Effect", exact: true })).toBeVisible();
  });

  test("renaming a look leaves other selected bulbs alone", async ({ page }) => {
    const { bulb, tick, saved, editor } = parts(page);
    await bulb(2).tap();
    await tick(3).tap();
    await saved.getByRole("button", { name: "Rename look" }).tap();
    await editor.getByLabel("Name", { exact: true }).fill("Evening");
    await editor.getByLabel("Name", { exact: true }).press("Enter");
    await expect(bulb(2)).toHaveAccessibleName("Edit bulb 2, Evening");
    await expect(bulb(3)).toHaveAccessibleName("Edit bulb 3, Split");
  });

  test("an edited look never overwrites a newer version saved elsewhere", async ({ page }) => {
    const { bulb, saved, editor } = parts(page);
    await bulb(2).tap();
    await editor.getByRole("button", { name: "Animation" }).tap();
    await page.evaluate(() => (window as unknown as { saveElsewhere(id: string, brightness: number): void }).saveElsewhere("dusk", 37));
    await saved.getByRole("button", { name: "Save look", exact: true }).tap();
    await expect(editor.getByText(/Dusk changed elsewhere/)).toBeVisible();
    await saved.getByRole("button", { name: "Dusk" }).tap();
    await expect(editor.getByRole("slider", { name: "Brightness" })).toHaveValue("37");
  });

  test("a touch scroll that starts on a label does not swallow the next selection", async ({ page }) => {
    const { bulb, editor, selected } = parts(page);
    await bulb(2).tap();
    await editor.locator("label.tick").nth(6).dispatchEvent("pointercancel", { pointerId: 7, isPrimary: true, pointerType: "touch" });
    await bulb(4).press("Enter");
    expect(await selected()).toEqual([4]);
  });

  for (const edited of [false, true]) {
    test(`deleting a look keeps the open ${edited ? "edited" : "saved"} effect, in the library as well`, async ({ page }) => {
      const { bulb, look, saved, editor } = parts(page);
      if (edited) {
        await bulb(3).tap();
        await look("One colour").tap();
      }
      await bulb(2).tap();
      await saved.getByRole("button", { name: "Delete look" }).tap();
      await expect(editor.getByRole("dialog")).toContainText("Porch will use warm white instead.");
      await editor.getByRole("dialog").getByRole("button", { name: "Delete look" }).tap();
      await expect(editor.getByText(/^Deleted Dusk/)).toBeVisible();
      await expect(bulb(2)).toHaveAccessibleName("Edit bulb 2, Draw");
      await expect(page.getByRole("button", { name: "Undo", exact: true }).first()).toBeDisabled();
      const save = page.getByRole("button", { name: "Save", exact: true });
      if (edited) {
        await expect(bulb(3)).toHaveAccessibleName("Edit bulb 3, One colour");
        await save.tap();
      }
      await expect(save).toBeDisabled();
      await expect(page.getByText(/changed elsewhere/)).toHaveCount(0);
      await page.getByRole("button", { name: /^Porch/ }).tap();
      await expect(bulb(2)).toHaveAccessibleName("Edit bulb 2, Warm white");
      await page.getByRole("button", { name: /^Garden lights/ }).tap();
      await expect(bulb(2)).toHaveAccessibleName("Edit bulb 2, Draw");
    });
  }

  test("three matching colours can still be changed one at a time", async ({ page }) => {
    const { bulb, look, editor } = parts(page);
    await bulb(3).tap();
    await look("One colour").tap();
    const custom = editor.locator("govee-single-colour-field").getByLabel("Custom colour");
    const zone = (name: string) => editor.getByRole("button", { name, exact: true });
    const set = (colour: string) => custom.evaluate((input: HTMLInputElement, value) => {
      input.value = value;
      input.dispatchEvent(new Event("input", { bubbles: true }));
      input.dispatchEvent(new Event("change", { bubbles: true }));
    }, colour);
    await look("Three colours").tap();
    for (const name of ["Top", "Middle", "Bottom"]) {
      await zone(name).tap();
      await set("#ff0000");
    }
    await look("Effect").tap();
    await look("Three colours").tap();
    await expect(custom).toHaveValue("#ff0000");
    await set("#0000ff");
    await expect(custom).toHaveValue("#0000ff");
    for (const name of ["Top", "Middle"]) {
      await zone(name).tap();
      await expect(custom).toHaveValue("#ff0000");
    }
  });

  test("looks the effect uses load first and a failed one waits for Try again", async ({ page }) => {
    const { bulb, saved } = parts(page);
    const requests = () => page.evaluate(() => (window as unknown as { requests: string[] }).requests.filter(id => id !== "string"));
    await page.goto(`${url}&fail=sunrise`);
    await page.getByRole("button", { name: /^Garden lights/ }).tap();
    await expect.poll(requests).toEqual(["dusk"]);
    await bulb(4).tap();
    await expect(saved.getByRole("button", { name: "Dusk" })).toBeVisible();
    await expect(saved.getByRole("button", { name: "Try again" })).toBeVisible();
    await bulb(3).tap();
    await bulb(4).tap();
    expect(await requests()).toEqual(["dusk", "sunrise"]);
    await saved.getByRole("button", { name: "Try again" }).tap();
    await expect(saved.getByRole("button", { name: "Sunrise" })).toBeVisible();
    await expect(saved.getByRole("button", { name: "Try again" })).toHaveCount(0);
  });

  test("previews move only in the direction the effect defines, at a relative pace", async ({ page }) => {
    const { bulb } = parts(page);
    await bulb(1).tap();
    const stage = page.locator(".stage .motion");
    const motion = () => stage.evaluate(element => ({
      arrow: getComputedStyle(element, "::after").content,
      name: getComputedStyle(element.firstElementChild!).animationName,
    }));
    const seconds = () => stage.locator("span").evaluate(element => parseFloat(getComputedStyle(element).animationDuration));
    expect(await motion()).toEqual({ arrow: '"↓"', name: "fall" });
    const before = await seconds();
    await page.getByRole("slider", { name: "Speed" }).press("End");
    await expect.poll(seconds).toBeLessThan(before);
    await page.getByRole("combobox", { name: "Style" }).selectOption({ label: "Up" });
    await expect.poll(motion).toEqual({ arrow: '"↑"', name: "rise" });
    await page.getByRole("combobox", { name: "Effect", exact: true }).selectOption({ label: "Chase" });
    await expect(stage).toHaveClass(/still/);
  });

  test("an existing canvas of 20 separate bulbs still opens and edits", async ({ page }) => {
    await page.getByRole("button", { name: /^Patio/ }).tap();
    const bulbs = page.locator("govee-painted-segment-editor .bulb");
    await expect(bulbs).toHaveCount(20);
    await page.getByRole("button", { name: "Three colours" }).tap();
    await page.getByRole("button", { name: "Bottom", exact: true }).tap();
    await page.getByRole("group", { name: "Bottom colour" }).getByLabel("Custom colour").fill("#0000ff");
    await bulbs.nth(2).tap();
    await expect(bulbs.nth(2)).toHaveAccessibleName("Bulb 3, top #ff453a, middle #ff9f0a, bottom #0000ff");
    await page.getByRole("button", { name: "One colour" }).tap();
    await bulbs.nth(2).tap();
    await expect(bulbs.nth(2)).toHaveAccessibleName("Bulb 3, #ff453a");
  });

  test("a controller that cannot draw keeps still colours and per-bulb effects", async ({ page }) => {
    await page.goto(`${url}&no-drawing`);
    await page.getByRole("button", { name: "New", exact: true }).tap();
    await expect(page.locator("govee-painted-segment-editor .bulb")).toHaveCount(20);
    await page.getByRole("button", { name: "Effect per bulb" }).tap();
    const { bulb, look } = parts(page);
    await bulb(1).tap();
    await expect(look("Draw")).toHaveCount(0);
    await look("Effect").tap();
    await expect(bulb(1)).toHaveAccessibleName("Edit bulb 1, Effect");
  });
});

test("packaged bootstrap is a single Safari 15-compatible bundle", async () => {
  const source = await readFile(resolve(assets, bootstrap), "utf8");
  const blocks: number[] = [];
  const imports: number[] = [];
  const moduleReferences: number[] = [];
  new Visitor({
    StaticBlock(node) { blocks.push(node.start); },
    ImportExpression(node) { imports.push(node.start); },
    ImportDeclaration(node) { moduleReferences.push(node.start); },
    ExportAllDeclaration(node) { moduleReferences.push(node.start); },
    ExportNamedDeclaration(node) {
      if (node.source) moduleReferences.push(node.start);
    },
  }).visit(parseAst(source));
  expect(blocks, bootstrap).toEqual([]);
  expect(imports, bootstrap).toEqual([]);
  expect(moduleReferences, bootstrap).toEqual([]);
});

for (const legacyCss of [false, true]) {
  test(`packaged Studio loads and edits Canvas with ${legacyCss ? "fallback" : "modern"} CSS`, async ({ page }) => {
    const errors: string[] = [];
    const scriptRequests: string[] = [];
    page.on("pageerror", error => errors.push(error.message));
    page.on("request", request => {
      const url = new URL(request.url());
      if (
        url.pathname.startsWith("/packaged-studio/") &&
        url.pathname.endsWith(".js")
      ) {
        scriptRequests.push(url.pathname);
      }
    });
    await page.setViewportSize({ width: 375, height: 667 });
    await page.route("**/packaged-studio/**", async route => {
      const filename = basename(new URL(route.request().url()).pathname);
      if (filename === "index.html") {
        await route.fulfill({
          contentType: "text/html",
          body: `<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
            <style>
              body { margin: 0; --primary-text-color: #212121; --primary-background-color: #fff; }
            </style>`,
        });
        return;
      }
      let body = await readFile(resolve(assets, filename), "utf8");
      if (legacyCss) {
        body = body.replaceAll("color-mix(", "unsupported-color-mix(")
          .replaceAll("container-type:", "unsupported-container-type:");
      }
      await route.fulfill({
        contentType: filename.endsWith(".json") ? "application/json" : "text/javascript",
        body,
      });
    });
    await page.goto("/packaged-studio/index.html");
    await page.evaluate(async (integrationVersion) => {
      localStorage.setItem("ha_govee_led_ble/effect_studio/live_apply", "false");
      const modulePath = "/packaged-studio/effect-studio-bootstrap.js";
      await import(/* @vite-ignore */ modulePath);
      for (const name of [
        "govee-advanced-effect-editor",
        "govee-custom-effect-browser",
        "govee-custom-effect-editor",
        "govee-info-control",
        "govee-music-profile-editor",
        "govee-painted-segment-editor",
        "govee-scene-browser",
        "govee-single-colour-field",
        "govee-slider-control",
        "govee-video-profile-editor",
      ]) {
        if (!customElements.get(name)) {
          throw new Error(`Effect Studio control ${name} was not registered by the bootstrap`);
        }
      }
      const catalogue = {
        custom_kinds: ["static_rgb", "painted"],
        brush_colour: [255, 0, 0],
        painted: {
          count: 15, background: [0, 0, 0],
          effects: [{ id: "cycle", label: "Cycle" }],
          defaults: { effect: "cycle", speed: 50, brightness: 100 },
          speed_min: 0, speed_max: 100, brightness_min: 0, brightness_max: 100,
        },
        palette: null, layered: null, layer_limits: null, music: null, video: null,
      };
      const saved = {
        id: "saved-paint", name: "Red edge", kind: "painted", version: 1,
        schema_version: 1, updated_at: "2026-08-18T00:00:00Z", origin: { kind: "authored" },
        content_hash: "c92f932795f82a82e7b0f7045f5c153175dd5d37b8ad02d6e61d95ce1b852115",
      };
      const firstDevice = {
        config_entry_id: "entry-a", display_name: "Test Strip", model: "TEST", segment_count: 15,
        light_entity_id: "light.test_strip",
        effect_categories: ["scenes", "effects"], hw_version: null, fw_version: null,
        wifi_fw_version: null, wifi_hw_version: null, can_control: true,
        active_state: null,
        retained_music_edit: null, effect_compatibilities: {
          [saved.id]: { state: "compatible", version: 1, reasons: [] },
        },
        catalogue,
      };
      const secondDevice = {
        ...firstDevice,
        config_entry_id: `${firstDevice.config_entry_id}-second`,
        display_name: "Second test light",
        light_entity_id: `${firstDevice.light_entity_id}_second`,
      };
      const devices = [firstDevice, secondDevice];
      const userState = {
        owner_id: "test-owner", recent_colours: [], selected_config_entry_id: firstDevice.config_entry_id,
        navigation: { section: "custom", custom_category: "single-layer" },
      };
      const responses: Record<string, unknown> = {
        devices: { integration_version: integrationVersion, devices },
        "library/list": { generation: 1, items: [saved] },
        "library/get": { item: { ...saved, content: {
          kind: saved.kind, effect: "cycle", speed: 50, brightness: 100, segments: [[255, 0, 0], ...Array(14).fill(null)],
        } } },
        "user_state/get": { user_state: userState },
        "preview/release": { released: true },
        "preview/stop": { stopped: true },
      };
      const panel = document.createElement("ha-govee-led-ble-editor") as GoveeLedEffectStudio;
      const sceneRequests: string[] = [];
      panel.hass = {
        user: { is_admin: true },
        states: { "light.test_strip": { state: "on", attributes: {} } },
        async callWS<T>(message: Record<string, unknown>): Promise<T> {
          const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
          if (type === "apply") {
            panel.dataset.applied = JSON.stringify(message);
            return { deployment: { phase: "confirmed" } } as T;
          }
          if (type === "device") {
            const selected = devices.find(device => device.config_entry_id === message.config_entry_id);
            if (!selected) throw new Error(`Unknown test device ${String(message.config_entry_id)}`);
            return { device: selected } as T;
          }
          if (type === "validate") {
            return { compatibility: { state: "compatible", reasons: [], version: 1 } } as T;
          }
          if (type === "scene/catalogue/list") {
            const configEntryId = String(message.config_entry_id);
            sceneRequests.push(configEntryId);
            panel.dataset.sceneRequests = JSON.stringify(sceneRequests);
            return { catalogue: {
              enabled: true, categories: [{ id: 1, name: "Test" }],
              scenes: [{ scene_id: 1, effect_id: 2, category_id: 1, category: "Test",
                display_name: "Sunrise",
                selector_only: false, directions: [], parameter_kind: "none", speed: null }],
            } } as T;
          }
          if (type === "user_state/update") {
            return {
              user_state: {
                ...userState,
                selected_config_entry_id: String(message.config_entry_id ?? userState.selected_config_entry_id),
              },
            } as T;
          }
          if (!(type in responses)) throw new Error(`Unexpected WebSocket call: ${type}`);
          return structuredClone(responses[type]) as T;
        },
        async callService() { throw new Error("Smoke testing must not control a light"); },
        connection: { async subscribeMessage() { return () => undefined; } },
      } as HomeAssistant;
      document.body.append(panel);
    }, integrationManifest.version);
    const panel = page.locator("ha-govee-led-ble-editor");
    await expect(panel.getByRole("heading", { name: "Effect Studio", exact: true })).toBeAttached();
    expect(await panel.evaluate(element => {
      const style = getComputedStyle(element);
      return ["--studio-blue-soft", "--studio-switch-track-off", "--studio-switch-track-on", "--studio-switch-thumb-off"]
        .every(token => CSS.supports("color", style.getPropertyValue(token).trim()));
    })).toBe(true);
    await expect.poll(async () => panel.getAttribute("data-scene-requests")).toBeNull();
    await panel.getByRole("button", { name: "Effects", exact: true }).tap();
    await panel.getByRole("button", { name: /Red edge/ }).tap();
    await expect(panel.locator("govee-painted-segment-editor button")).toHaveCount(15);
    const apply = panel.getByRole("button", { name: "Apply", exact: true });
    await apply.tap();
    await expect(panel).toHaveAttribute("data-applied", /saved-paint/);
    const applied = JSON.parse((await panel.getAttribute("data-applied"))!);
    expect(applied).toMatchObject({
      item_id: "saved-paint", expected_version: 1, config_entry_id: "entry-a",
    });
    expect(applied).not.toHaveProperty("content");
    await panel.getByRole("button", { name: "Scenes", exact: true }).tap();
    await expect(panel.getByRole("button", { name: "Sunrise", exact: true })).toBeVisible();
    await expect.poll(async () =>
      JSON.parse((await panel.getAttribute("data-scene-requests")) ?? "[]").length
    ).toBe(1);
    await panel.getByRole("button", { name: "Canvas", exact: true }).tap();
    const sceneRequests = JSON.parse((await panel.getAttribute("data-scene-requests")) ?? "[]") as string[];
    const secondDevice = await panel.getByRole("combobox", { name: "Light" })
      .locator("option", { hasText: "Second test light" })
      .getAttribute("value");
    if (!secondDevice) throw new Error("Second packaged Studio device was not available");
    await panel.getByRole("combobox", { name: "Light" }).selectOption(secondDevice);
    await expect.poll(async () =>
      JSON.parse((await panel.getAttribute("data-scene-requests")) ?? "[]")
    ).toEqual(sceneRequests);
    await panel.getByRole("button", { name: "Scenes", exact: true }).tap();
    await expect(panel.getByRole("button", { name: "Sunrise", exact: true })).toBeVisible();
    await expect.poll(async () =>
      JSON.parse((await panel.getAttribute("data-scene-requests")) ?? "[]")
    ).toEqual([...sceneRequests, secondDevice]);
    await panel.getByRole("button", { name: "Canvas", exact: true }).tap();
    await panel.getByRole("button", { name: "New", exact: true }).tap();
    await expect(panel.locator("govee-painted-segment-editor button")).toHaveCount(15);
    await panel.locator("govee-painted-segment-editor button").first().tap();
    await expect(panel.getByRole("button", { name: "Save", exact: true })).toBeEnabled();
    await panel.getByRole("button", { name: "Off", exact: true }).tap();
    await panel.getByRole("button", { name: "Fill all", exact: true }).tap();
    await expect(panel.getByRole("button", { name: /^Segment \d+, #000000$/ })).toHaveCount(15);
    await expect(panel.locator("govee-painted-segment-editor button").first()).toHaveCSS("border-top-style", "solid");
    expect(await panel.locator(".editor-surface").evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
    expect(scriptRequests).toEqual(["/packaged-studio/effect-studio-bootstrap.js"]);
    expect(errors).toEqual([]);
  });
}

test("off light shows dark Live card, allows Disable Live, and confirms Apply", async ({ page }) => {
  await page.route("**/packaged-studio/**", async route => {
    const filename = basename(new URL(route.request().url()).pathname);
    if (filename === "index.html") {
      await route.fulfill({
        contentType: "text/html",
        body: `<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1">
          <style>
            body { margin: 0; --primary-text-color: #212121; --primary-background-color: #fff; }
          </style>`,
      });
      return;
    }
    const body = await readFile(resolve(assets, filename), "utf8");
    await route.fulfill({
      contentType: filename.endsWith(".json") ? "application/json" : "text/javascript",
      body,
    });
  });
  await page.goto("/packaged-studio/index.html");
  await page.evaluate(async (integrationVersion) => {
    localStorage.setItem("ha_govee_led_ble/effect_studio/live_apply", "true");
    const modulePath = "/packaged-studio/effect-studio-bootstrap.js";
    await import(/* @vite-ignore */ modulePath);
    const device = {
      config_entry_id: "entry-off",
      display_name: "Bedroom Strip",
      model: "TEST",
      segment_count: 15,
      light_entity_id: "light.bedroom_strip",
      effect_categories: ["scenes", "effects"],
      hw_version: null,
      fw_version: null,
      wifi_fw_version: null,
      wifi_hw_version: null,
      can_control: true,
      active_state: null,
      retained_music_edit: null,
      effect_compatibilities: {},
      catalogue: {
        custom_kinds: ["static_rgb", "painted"],
        brush_colour: [255, 0, 0],
        painted: {
          count: 15,
          background: [0, 0, 0],
          effects: [{ id: "cycle", label: "Cycle" }],
          defaults: { effect: "cycle", speed: 50, brightness: 100 },
          speed_min: 0,
          speed_max: 100,
          brightness_min: 0,
          brightness_max: 100,
        },
        palette: null,
        layered: null, layer_limits: null,
        music: null,
        video: null,
      },
    };
    const userState = {
      owner_id: "test-owner",
      recent_colours: [],
      selected_config_entry_id: device.config_entry_id,
      navigation: { section: "scenes" },
    };
    const calls: string[] = [];
    const panel = document.createElement("ha-govee-led-ble-editor") as GoveeLedEffectStudio;
    const states: HomeAssistant["states"] = {
      "light.bedroom_strip": { state: "off" },
    };
    panel.hass = {
      user: { is_admin: true },
      states,
      async callWS<T>(message: Record<string, unknown>): Promise<T> {
        const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
        if (type === "devices") return { integration_version: integrationVersion, devices: [device] } as T;
        if (type === "device") return { device } as T;
        if (type === "library/list") return { generation: 0, items: [] } as T;
        if (type === "user_state/get" || type === "user_state/update") return { user_state: userState } as T;
        if (type === "preview/release") return { released: true } as T;
        if (type === "preview/stop") return { stopped: true } as T;
        if (type === "validate") return { compatibility: { state: "compatible", reasons: [], version: 1 } } as T;
        if (type === "scene/catalogue/list") {
          return {
            catalogue: {
              enabled: true,
              categories: [{ id: 1, name: "Test" }],
              scenes: [{
                scene_id: 1,
                effect_id: 2,
                category_id: 1,
                category: "Test",
                display_name: "Sunrise",
                selector_only: false,
                directions: [],
                parameter_kind: "none",
                speed: null,
              }],
            },
          } as T;
        }
        if (type === "scene/catalogue/get") {
          return {
            scene: {
              scene_id: 1,
              effect_id: 2,
              category_id: 1,
              category: "Test",
              display_name: "Sunrise",
              selector_only: false,
              directions: [],
              parameter_kind: "none",
              speed: null,
            },
            content: { kind: "scene_builtin", template: { scene_id: 1, effect_id: 2 }, speed_index: null },
            catalogue_content: { kind: "scene_builtin", template: { scene_id: 1, effect_id: 2 }, speed_index: null },
            has_default: false,
          } as T;
        }
        if (type === "apply") {
          calls.push("apply");
          panel.dataset.calls = JSON.stringify(calls);
          return {
            deployment: {
              operation_id: "op-1",
              config_entry_id: device.config_entry_id,
              diy_code: null,
              content_kind: "scene_builtin",
              target_mode: "scene",
              target_effect: null,
              phase: "confirmed",
              updated_at: "2026-12-10T00:00:00Z",
              item_id: null,
              item_version: null,
              source_kind: "snapshot",
              selector_label: null,
              source_origin_kind: null,
              source_origin_id: null,
              source_content_hash: "abc",
              error_code: null,
              progress_current: 1,
              progress_total: 1,
              verification_confidence: "activation_match",
              evidence_codes: [],
            },
          } as T;
        }
        throw new Error(`Unexpected WebSocket call: ${type}`);
      },
      async callService(domain: string, service: string) {
        calls.push(`${domain}.${service}`);
        panel.dataset.calls = JSON.stringify(calls);
        panel.hass = {
          ...panel.hass!,
          states: { "light.bedroom_strip": { state: "on" } },
        };
      },
      connection: { async subscribeMessage() { return () => undefined; } },
    } as HomeAssistant;
    document.body.append(panel);
  }, integrationManifest.version);

  const panel = page.locator("ha-govee-led-ble-editor");
  const offCard = panel.locator(".off-workspace");
  await expect(offCard.getByRole("heading", { name: "Bedroom Strip is off" })).toBeVisible();
  await expect(offCard.getByText("Live preview requires the light to be turned on.")).toBeVisible();
  expect(
    await offCard.locator(".off-workspace-card").evaluate(el => getComputedStyle(el).backgroundColor),
  ).not.toBe("rgba(0, 0, 0, 0)");

  await offCard.getByRole("button", { name: "Disable Live", exact: true }).click();
  await expect(offCard).toBeHidden();
  await expect(panel.getByRole("button", { name: "Sunrise", exact: true })).toBeVisible();

  await panel.getByRole("button", { name: "Sunrise", exact: true }).click();
  await panel.getByRole("button", { name: "Apply", exact: true }).click();
  const dialog = panel.locator(".power-on-dialog");
  await expect(dialog.getByText("Turn the light on to apply this effect?")).toBeVisible();
  await expect(panel.locator('[aria-modal="true"]')).toHaveCount(1);

  await dialog.getByRole("button", { name: "Cancel", exact: true }).click();
  await expect(dialog).toBeHidden();
  expect(await panel.getAttribute("data-calls")).toBeNull();

  await panel.getByRole("button", { name: "Apply", exact: true }).click();
  await dialog.getByRole("button", { name: "Turn on", exact: true }).click();
  await expect(dialog).toBeHidden();
  await expect.poll(async () => JSON.parse((await panel.getAttribute("data-calls")) ?? "[]")).toEqual([
    "light.turn_on",
    "apply",
  ]);
});
