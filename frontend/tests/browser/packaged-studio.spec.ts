import { readFile } from "node:fs/promises";
import { basename, resolve } from "node:path";
import { parseAst } from "rolldown/parseAst";
import { Visitor } from "rolldown/utils";
import integrationManifest from "../../../custom_components/ha_govee_led_ble/manifest.json" with { type: "json" };
import type { GoveeLedEffectStudio } from "../../src/panel";
import type { HomeAssistant } from "../../src/types";
import { expect, test } from "./test";

const assets = resolve(import.meta.dirname, "../../../custom_components/ha_govee_led_ble/frontend");
const bootstrap = "effect-studio-bootstrap.js";

test.describe("bulb designs", () => {
  test.beforeEach(async ({ page }) => {
    await page.route("**/packaged-studio/**", route => route.fulfill({ path: resolve(assets, bootstrap), contentType: "text/javascript" }));
    await page.goto("/tests/browser/fixtures/bulb-editor.html?packaged");
    await page.getByRole("button", { name: /Garden lights/ }).tap();
  });

  test("drag paints a stroke and panel Undo restores all assignments", async ({ page }) => {
    const strip = page.locator(".string");
    await strip.scrollIntoViewIfNeeded();
    const start = (await strip.locator("button").nth(1).boundingBox())!;
    const end = (await strip.locator("button").nth(3).boundingBox())!;
    await page.mouse.move(start.x + start.width / 2, start.y + start.height / 2);
    await page.mouse.down();
    await page.mouse.move(end.x + end.width / 2, end.y + end.height / 2, { steps: 12 });
    await page.mouse.up();
    await expect(strip.getByRole("button", { name: /Bulb [234], Tide/ })).toHaveCount(3);
    await page.getByRole("button", { name: "Undo", exact: true }).tap();
    await expect(strip.getByRole("button", { name: /Bulb [234], Tide/ })).toHaveCount(0);
  });

  test("keyboard inspection never paints, duplicates edit independently", async ({ page }) => {
    const editor = page.locator("govee-bulb-editor");
    await editor.getByText("Pick design").press("Enter");
    await editor.getByRole("button", { name: "Bulb 7, Split" }).press("Space");
    await expect(editor.getByLabel("Design name")).toHaveValue("Split");
    await editor.getByText("Duplicate").press("Enter");
    await editor.getByRole("button", { name: "Bulb 7, Split" }).press("Enter");
    await editor.getByLabel("Design name").fill("New stripes");
    await editor.getByLabel("Design name").blur();
    await expect(editor.getByRole("button", { name: "Bulb 7, New stripes" })).toBeAttached();
    await expect(editor.getByRole("button", { name: "Bulb 3, Split" })).toBeAttached();
    await page.getByRole("button", { name: "Undo", exact: true }).first().tap();
    await expect(editor.getByLabel("Design name")).toHaveValue("Split copy");
  });

  test("linked edits remain drafts until saved or unlinked", async ({ page }) => {
    const editor = page.locator("govee-bulb-editor");
    await editor.getByRole("button", { name: "Dusk", exact: true }).tap();
    await expect(editor.getByText(/Used by 1 more: Porch/)).toBeVisible();
    await editor.getByLabel("Design name").fill("Twilight");
    await editor.getByLabel("Design name").blur();
    await expect(editor.getByRole("button", { name: /Bulb \d+, Twilight/ })).toHaveCount(3);
    const save = page.getByRole("button", { name: "Save", exact: true });
    await expect(save).toBeDisabled();
    await editor.getByText("Unlink", { exact: true }).tap();
    await expect(save).toBeEnabled();
    await editor.getByLabel("Add from saved").selectOption("dusk");
    await expect(editor.getByLabel("Design name")).toHaveValue("Dusk");
  });

  test("saving a shared design updates the library without saving assignments", async ({ page }) => {
    const editor = page.locator("govee-bulb-editor");
    await editor.getByRole("button", { name: "Dusk", exact: true }).tap();
    await editor.getByLabel("Design name").fill("Evening");
    await editor.getByLabel("Design name").blur();
    await editor.getByRole("button", { name: "Update shared design", exact: true }).tap();
    await expect(editor.getByRole("status")).toContainText("Design saved");
    await expect(editor.getByText(/Linked to Evening/)).toBeAttached();
    await page.getByRole("button", { name: "Reset", exact: true }).tap();
    await expect(editor.getByRole("button", { name: /Bulb \d+, Evening/ })).toHaveCount(3);
  });

  test("previews move only in the direction the effect defines", async ({ page }) => {
    const first = page.locator(".string .bulb").first();
    const motion = () => first.locator(".motion").evaluate(element => ({
      arrow: getComputedStyle(element, "::after").content,
      name: getComputedStyle(element.firstElementChild!).animationName,
    }));
    expect(await motion()).toEqual({ arrow: '"↓"', name: "fall" });
    await page.getByRole("combobox", { name: "Variation" }).selectOption({ label: "Up" });
    await expect.poll(motion).toEqual({ arrow: '"↑"', name: "rise" });
    await page.getByRole("combobox", { name: "Effect", exact: true }).selectOption({ label: "Chase" });
    await expect.poll(async () => (await motion()).arrow).toBe('""');
    await expect(first.locator(".motion")).toHaveClass(/still/);
  });

  test("a new bulb is designed, then placed, and never asks for a number", async ({ page }) => {
    const editor = page.locator("govee-bulb-editor");
    await expect(page.getByText(/destination|overwrite/i)).toHaveCount(0);
    await editor.getByRole("button", { name: "New bulb" }).tap();
    await expect(editor.getByRole("heading", { name: "Place Design 5 on the string" })).toBeAttached();
    await editor.getByLabel("Design name").fill("Ember");
    await editor.getByLabel("Design name").blur();
    await editor.getByRole("button", { name: "Drawing", exact: true }).tap();
    await expect(editor.locator("govee-drawing-editor")).toBeVisible();
    await editor.getByRole("button", { name: "Moving colours" }).tap();
    await expect(editor.getByRole("combobox", { name: "Effect", exact: true })).toHaveValue("1");
    await expect(editor.getByRole("heading", { name: "Place Ember on the string" })).toBeAttached();
    await editor.getByRole("button", { name: "Bulb 10, Dusk" }).tap();
    await expect(editor.getByRole("button", { name: "Bulb 10, Ember" })).toBeAttached();
  });

  test("a faster speed shortens the preview, relative only", async ({ page }) => {
    const seconds = () => page.locator(".stage .motion span").evaluate(element => parseFloat(getComputedStyle(element).animationDuration));
    const before = await seconds();
    await page.getByRole("slider", { name: "Speed" }).press("End");
    await expect.poll(seconds).toBeLessThan(before);
  });

  test("layers sit above the bulb drawing", async ({ page }) => {
    await page.getByRole("button", { name: "Canvas", exact: true }).tap();
    await page.getByRole("button", { name: "Draw a bulb" }).tap();
    const layers = (await page.getByRole("tablist", { name: "Layers" }).boundingBox())!;
    const drawing = (await page.locator("canvas[aria-label='Drawing grid']").boundingBox())!;
    expect(layers.y + layers.height).toBeLessThan(drawing.y);
  });

  test("Canvas paints top, middle and bottom colours on each bulb", async ({ page }) => {
    await page.getByRole("button", { name: "Canvas", exact: true }).tap();
    await page.getByRole("button", { name: /^Patio User-created effect/ }).tap();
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
    await page.getByRole("button", { name: "Undo", exact: true }).tap();
    await expect(bulbs.nth(2)).toHaveAccessibleName(/^Bulb 3, top /);
  });

  test("deleting a linked drawing names every effect that switches to warm white", async ({ page }) => {
    await page.getByRole("button", { name: "Canvas", exact: true }).tap();
    await page.getByRole("button", { name: /^Dusk User-created effect/ }).tap();
    await page.getByRole("button", { name: "Delete", exact: true }).tap();
    await expect(page.getByRole("dialog")).toContainText("Garden lights, Porch will use warm white instead.");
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
        painted: {
          count: 15, addressing: "segments", background: [0, 0, 0],
          effects: [{ id: "cycle", label: "Cycle" }],
          defaults: { effect: "cycle", speed: 50, brightness: 100 },
          speed_min: 0, speed_max: 100, brightness_min: 0, brightness_max: 100,
        },
        palette: null, layered: null, music: null, video: null,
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
        live_restore: true, active_state: null,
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
                selector_only: false, parameter_kind: "none", speed: null }],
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
      live_restore: true,
      active_state: null,
      retained_music_edit: null,
      effect_compatibilities: {},
      catalogue: {
        custom_kinds: ["static_rgb", "painted"],
        painted: {
          count: 15,
          addressing: "segments",
          background: [0, 0, 0],
          effects: [{ id: "cycle", label: "Cycle" }],
          defaults: { effect: "cycle", speed: 50, brightness: 100 },
          speed_min: 0,
          speed_max: 100,
          brightness_min: 0,
          brightness_max: 100,
        },
        palette: null,
        layered: null,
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
