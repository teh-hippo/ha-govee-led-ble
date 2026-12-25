import { expect, test, type Locator, type Page } from "./test";
import type { HomeAssistant } from "../../src/types";
import type { GoveeLedEffectStudio } from "../../src/panel";
import type { GoveePaintedSegmentEditor } from "../../src/painted-segment-editor";
import { blankLayer } from "../../src/advanced-effect-model";
import integrationManifest from "../../../custom_components/ha_govee_led_ble/manifest.json" with { type: "json" };

const testCatalogue = {
  custom_kinds: ["static_rgb", "painted", "palette", "palette_combined", "layered"],
  painted: {
    count: 15, addressing: "segments", background: [0, 0, 0],
    effects: [{ id: "cycle", label: "Cycle" }],
    defaults: { effect: "cycle", speed: 50, brightness: 100 },
    speed_min: 0, speed_max: 100, brightness_min: 0, brightness_max: 100,
  },
  palette: {
    effects: [{
      id: "flow", label: "Flow", family: 1, category: "single_layer", rate: "speed",
      rate_min: 0, rate_max: 100, multi_rate_min: 0, supports_multi: true,
      variations: [{ id: "base", label: "Base", variant: 0 }],
    }],
    default_palette: [[255, 0, 0], [0, 255, 0], [0, 0, 255]],
    palette_min: 1, palette_max: 8, multi_max: 4, speed_min: 0, speed_max: 100,
  },
  layered: { default_layer: blankLayer(), templates: [] },
  music: null,
  video: { modes: [{ id: "movie", label: "Movie" }], settings: [] },
};
const makeDevice = (model: string) => ({
  config_entry_id: `entry-${model.toLowerCase()}`, display_name: `${model} Strip`, model,
  segment_count: 15,
  light_entity_id: `light.${model.toLowerCase()}`,
  effect_categories: ["scenes", "video", "effects", "multi_layered", "reactive", "advanced"],
  hw_version: "1.00.00", fw_version: "1.00.00",
  wifi_fw_version: null, wifi_hw_version: null, can_control: true,
  active_state: null, retained_music_edit: null,
  effect_compatibilities: {}, catalogue: testCatalogue,
});
const sceneCatalogue = {
  enabled: true, categories: [{ id: 1, name: "Test" }],
  scenes: [{ scene_id: 1, effect_id: 2, category_id: 1, category: "Test",
    display_name: "Sunrise", selector_only: false,
    parameter_kind: "none", speed: null }],
};
const testContracts = {
  integration_version: integrationManifest.version,
  responses: {
    devices: [
      "TEST",
      "TEST-SCENE",
      "TEST-PAINT",
    ].map(makeDevice),
    custom_catalogue: { catalogue: testCatalogue },
    library_item: {
      schema_version: 2, id: "item-a", version: 1, updated_at: "2026-01-01T00:00:00Z",
      name: "Test Effect", content: { kind: "static_rgb", segments: Array(15).fill([0, 0, 0]), rgb_scale: 100 },
      content_hash: "hash", origin: { kind: "authored", source_id: null }, extensions: {},
    },
    library_snapshot: { generation: 0, items: [] as unknown[] },
    scene_catalogues: { "TEST-SCENE": sceneCatalogue },
  },
};

test.beforeEach(async ({ page }) => {
  await page.goto("/tests/browser/fixtures/palette-editor.html");
  await page.context().addInitScript(contracts => {
    (window as Window & { studioContracts?: unknown }).studioContracts = contracts;
  }, testContracts);
  await page.evaluate(contracts => {
    (window as Window & { studioContracts?: unknown }).studioContracts = contracts;
  }, testContracts);
});

test("accumulation-only catalogue offers a new single-layer effect", async ({ page }) => {
  await page.evaluate(async () => {
    const modulePath = "/src/custom-effect-browser.ts";
    await import(modulePath);
    const browser = document.createElement("govee-custom-effect-browser");
    const catalogue = (window as unknown as { studioContracts: any }).studioContracts.responses.custom_catalogue.catalogue;
    browser.context = {
      catalogue: {
        ...catalogue,
        custom_kinds: ["accumulation"],
        painted: null,
        palette: null,
        layered: null,
        music: null,
        accumulation: [{ id: "template:native:accumulation:0", label: "Accumulation" }],
      },
      libraryItems: [],
    };
    browser.canControl = true;
    browser.addEventListener("custom-new-requested", event => {
      browser.dataset.requestedCategory = (event as CustomEvent<{ category: string }>).detail.category;
    });
    document.body.replaceChildren(browser);
  });
  const browser = page.locator("govee-custom-effect-browser");
  await browser.getByRole("button", { name: "New", exact: true }).click();
  await expect(browser).toHaveAttribute("data-requested-category", "single-layer");
});

test("scene compositions assign built-in scenes in group order", async ({ page }) => {
  await page.evaluate(async () => {
    const modulePath = "/src/scene-groups-editor.ts";
    const fixturePath = "/tests/browser/fixtures/palette-editor-fixture.ts";
    const { renderSceneGroups } = await import(modulePath);
    const { render } = await import(fixturePath);
    const spec = {
      groups: [{ lights: 6, reversed: false }, { lights: 4, reversed: true }],
      scenes: [
        { scene_id: 1, effect_id: 2, name: "Sunrise" },
        { scene_id: 1, effect_id: 3, name: "Sunset" },
      ],
    };
    const host = document.createElement("main");
    document.body.replaceChildren(host);
    const install = (content: import("../../src/types").SceneGroupsContent) => {
      host.dataset.content = JSON.stringify(content);
      render(renderSceneGroups(content, spec, false, install), host);
    };
    install({ kind: "scene_groups", assignments: [null, null] });
  });
  const first = page.getByRole("combobox", { name: "Group 1 (6 lights)" });
  const second = page.getByRole("combobox", { name: "Group 2 (4 lights, reversed)" });
  await expect(first).toHaveValue("-1");
  await second.selectOption({ label: "Sunrise" });
  await first.selectOption({ label: "Sunset" });
  await expect(page.locator("main")).toHaveAttribute("data-content", JSON.stringify({
    kind: "scene_groups", assignments: [{ scene_id: 1, effect_id: 3 }, { scene_id: 1, effect_id: 2 }],
  }));
  await expect(second).toHaveValue("0");
});

test("scene-group layout edits split, resize and reverse groups before an explicit save", async ({ page }) => {
  await page.evaluate(async () => {
    const modulePath = "/src/scene-groups-editor.ts";
    const fixturePath = "/tests/browser/fixtures/palette-editor-fixture.ts";
    const { renderSceneGroupLayout } = await import(modulePath);
    const { render } = await import(fixturePath);
    const spec = {
      groups: [{ lights: 20, reversed: false }, { lights: 10, reversed: true }],
      scenes: [{ scene_id: 1, effect_id: 2, name: "Sunrise" }],
      layout: { max_groups: 3, min_group_lights: 1 },
    };
    const host = document.createElement("main");
    document.body.replaceChildren(host);
    const install = (draft: import("../../src/types").SceneGroup[] | undefined) => render(renderSceneGroupLayout(spec, {
      base: draft && spec.groups, draft, disabled: false, change: install,
      save: (expected: unknown, groups: unknown) => { host.dataset.saved = JSON.stringify({ expected, groups }); },
    }), host);
    install(undefined);
  });
  await page.getByRole("button", { name: "Edit scene-group layout" }).click();
  const save = page.getByRole("button", { name: "Save layout to light" });
  await expect(save).toBeDisabled();
  await page.getByRole("button", { name: "Split" }).first().click();
  await expect(page.getByRole("button", { name: "Split" }).first()).toBeDisabled();
  const first = page.getByRole("spinbutton", { name: "Group 1 lights" });
  await first.fill("12");
  await first.dispatchEvent("change");
  await expect(page.getByRole("spinbutton", { name: "Group 2 lights" })).toHaveValue("8");
  await first.fill("20");
  await first.dispatchEvent("change");
  await expect(first).toHaveValue("12");
  await page.getByRole("group", { name: "Group 1 direction" }).getByRole("button", { name: "Reversed" }).click();
  await save.click();
  await expect(page.locator("main")).toHaveAttribute("data-saved", JSON.stringify({
    expected: [{ lights: 20, reversed: false }, { lights: 10, reversed: true }],
    groups: [{ lights: 12, reversed: true }, { lights: 8, reversed: false }, { lights: 10, reversed: true }],
  }));
});

for (const variant of [0, 1]) {
  test(`accumulation variant ${variant + 1} edits, saves and reopens in Studio`, async ({ page }) => {
    await page.evaluate(async () => {
      const modulePath = "/src/panel.ts";
      const { GoveeLedEffectStudio } = await import(modulePath);
      const contracts = (window as unknown as { studioContracts: any }).studioContracts;
      const device = contracts.responses.devices.find((item: { model: string }) => item.model === "TEST-PAINT");
      device.effect_categories = ["effects"];
      device.catalogue = {
        ...device.catalogue, custom_kinds: ["accumulation"], painted: null, palette: null, layered: null, music: null, video: null,
        accumulation: [0, 1].map(index => ({ id: `template:native:accumulation:${index}`, label: `Accumulation ${index + 1}` })),
      };
      device.effect_compatibilities[contracts.responses.library_item.id] = {
        state: "compatible", reasons: [], version: contracts.responses.library_item.version,
      };
      const userState = {
        owner_id: "test-owner", recent_colours: [], selected_config_entry_id: device.config_entry_id,
        navigation: { section: "custom", custom_category: "single-layer" },
      };
      let saved: typeof contracts.responses.library_item | undefined;
      const library = () => ({
        generation: saved ? 1 : 0,
        items: saved ? [{
          id: saved.id, updated_at: saved.updated_at, kind: saved.content.kind, name: saved.name, version: saved.version,
          content_hash: saved.content_hash, origin: saved.origin,
        }] : [],
      });
      const panel = new GoveeLedEffectStudio();
      panel.hass = {
        user: { is_admin: true },
        async callWS<T>(message: Record<string, unknown>): Promise<T> {
          const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
          if (type === "template/default/get") {
            const index = Number(String(message.template_id).split(":").at(-1));
            const content = {
              kind: "accumulation", family: 3, preset_id: index, speed: 50, direction: 1, return_flag: Boolean(index), palette: [[1, 2, 3]],
            };
            return { template_id: message.template_id, content, catalogue_content: content, has_default: false } as T;
          }
          if (type === "library/create") {
            saved = {
              ...contracts.responses.library_item, name: message.name, content: structuredClone(message.content),
              content_hash: "a".repeat(64), origin: { kind: "authored", source_id: null },
            };
            device.effect_compatibilities[saved.id] = { state: "compatible", reasons: [], version: saved.version };
            panel.dataset.saved = JSON.stringify(saved.content);
            panel.dataset.savedName = saved.name;
            return { item: saved, library: library() } as T;
          }
          if (type === "library/update" && saved) {
            saved = { ...saved, name: message.name, content: structuredClone(message.content), version: saved.version + 1 };
            device.effect_compatibilities[saved.id] = { state: "compatible", reasons: [], version: saved.version };
            panel.dataset.updated = JSON.stringify(saved.content);
            return { item: saved, library: library() } as T;
          }
          if (type === "validate") return { compatibility: { state: "compatible", reasons: [], version: 1 } } as T;
          const responses: Record<string, unknown> = {
            devices: { integration_version: contracts.integration_version, devices: [device] }, device: { device },
            "library/list": library(), "library/get": { item: saved },
            "user_state/get": { user_state: userState }, "user_state/update": { user_state: userState },
            "preview/release": { released: true },
            "preview/stop": { stopped: true },
          };
          if (!(type in responses)) throw new Error(`Unexpected WebSocket call: ${type}`);
          return structuredClone(responses[type]) as T;
        },
        async callService() { throw new Error("Saving must not control a light"); },
        connection: { async subscribeMessage() { return () => undefined; } },
      } as HomeAssistant;
      document.body.replaceChildren(panel);
    });
    const panel = page.locator("ha-govee-led-ble-editor");
    const live = page.getByRole("button", { name: "Live", exact: true });
    await expect(live).toBeVisible();
    if (await live.getAttribute("aria-pressed") === "true") await live.click();
    await page.getByRole("button", { name: variant ? "Accumulation 2" : "New", exact: true }).click();
    const speed = page.getByRole("slider", { name: "Speed", exact: true });
    await expect(speed).toHaveValue("50");
    await speed.focus();
    await speed.press("ArrowRight");
    await panel.getByRole("combobox", { name: "Direction", exact: true }).selectOption("2");
    await page.getByRole("button", { name: "Add colour", exact: true }).click();
    await panel.getByRole("textbox", { name: "Effect name" }).fill(`My accumulation ${variant + 1}`);
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(panel).toHaveAttribute("data-saved", /"speed":51/);
    await expect(panel).toHaveAttribute("data-saved-name", `My accumulation ${variant + 1}`);
    const saved = JSON.parse((await panel.getAttribute("data-saved"))!);
    expect(saved).toMatchObject({ kind: "accumulation", preset_id: variant, speed: 51, direction: 2, return_flag: Boolean(variant) });
    expect(saved.palette).toHaveLength(2);
    await page.getByRole("button", { name: `Accumulation ${variant ? 1 : 2}`, exact: true }).click();
    await page.getByRole("button", { name: `My accumulation ${variant + 1} User-created effect`, exact: true }).click();
    await expect(speed).toHaveValue("51");
    await expect(panel.getByRole("combobox", { name: "Direction", exact: true })).toHaveValue("2");
    await expect(panel.getByRole("button", { name: /^Edit colour [12],/ })).toHaveCount(2);
    await speed.press("ArrowRight");
    await page.getByRole("button", { name: "Save", exact: true }).click();
    await expect(panel).toHaveAttribute("data-updated", /"speed":52/);
    expect(JSON.parse((await panel.getAttribute("data-updated"))!)).toMatchObject({
      kind: "accumulation", preset_id: variant, speed: 52, direction: 2, return_flag: Boolean(variant), palette: saved.palette,
    });
  });
}

test("Studio can create either palette format when a device advertises both", async ({ page }) => {
  await page.evaluate(async () => {
    localStorage.setItem("ha_govee_led_ble/effect_studio/live_apply", "false");
    const modulePath = "/src/panel.ts";
    const { GoveeLedEffectStudio } = await import(modulePath);
    const contracts = (window as unknown as { studioContracts: typeof testContracts }).studioContracts;
    const source = contracts.responses.devices[0];
    const mixed = {
      ...source, display_name: "Mixed lamp", effect_categories: ["effects"], catalogue: {
        ...source.catalogue, painted: null, layered: null, video: null, custom_kinds: ["palette", "sized_palette"],
        sized_palette: {
          variants: [
            { family: 7, variant: 0, label: "Blend", palette_min: 1, directions: [] },
            { family: 7, variant: 4, label: "Sweep", palette_min: 2, directions: ["up", "down"] },
          ],
          palette_max: 8, speed_min: 1, speed_max: 100, default_speed: 50,
        },
      },
    };
    const regular = {
      ...mixed, config_entry_id: "entry-regular", display_name: "Regular lamp", light_entity_id: "light.regular",
      catalogue: { ...mixed.catalogue, custom_kinds: ["palette"], sized_palette: undefined },
    };
    const layer = { effect: 4, speed: 50, palette: [[255, 0, 0]], kelvin: 0, parameter: 0, flag: 0, background: null };
    const basic = { kind: "dual_section", family: 957, basic: true, first: null, second: { ...layer, effect: 6 } };
    const sections = {
      ...regular, config_entry_id: "entry-sections", display_name: "Two sections", light_entity_id: "light.sections",
      catalogue: {
        ...regular.catalogue, custom_kinds: ["dual_section"], palette: null, dual_sections: [
          { id: "first", label: "First fade", speed_min: 1, kelvin: [1000, 10000], content: { ...basic, basic: false, first: layer, second: null } },
          { id: "second", label: "Second swing", speed_min: 1, kelvin: [1000, 10000], content: basic },
        ],
      },
    };
    const flow = { kind: "spatial", motion: "flow", speed: 0, palette: [[255, 0, 0]] };
    const spatial = {
      ...regular, config_entry_id: "entry-spatial", display_name: "Spatial lamp", light_entity_id: "light.spatial",
      catalogue: {
        ...regular.catalogue, custom_kinds: ["spatial"], palette: null, spatial: [
          ...["left", "up", "down", "right"].map(direction => ({ ...flow, direction })),
          { ...flow, direction: "line_4", count: 4, colourful: true, rebound: false },
        ],
        spatial_controls: { flow: {
          speed_min: 0, palette_min: 1, advanced: false, options: { direction: ["left", "up", "down", "right", "line_4"] },
          ranges: { count: { min: 1, max: 5 } }, labels: { count: "Points", line_4: "Flow 4" },
        } },
      },
    };
    const devices = [mixed, regular, sections, spatial];
    const userState = {
      owner_id: "test-owner", recent_colours: [], selected_config_entry_id: mixed.config_entry_id,
      navigation: { section: "custom", custom_category: "single-layer" },
    };
    const panel = new GoveeLedEffectStudio();
    panel.hass = {
      user: { is_admin: true },
      async callWS<T>(message: Record<string, unknown>): Promise<T> {
        const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
        if (type === "library/create") {
          const item = {
            ...contracts.responses.library_item, name: message.name, content: structuredClone(message.content),
          };
          panel.dataset.saved = JSON.stringify(item.content);
          return { item, library: { generation: 1, items: [] } } as T;
        }
        const responses: Record<string, unknown> = {
          devices: { integration_version: contracts.integration_version, devices },
          device: { device: devices.find(device => device.config_entry_id === message.config_entry_id) },
          "template/default/get": { template_id: "second", content: basic, catalogue_content: basic, has_default: false },
          "library/list": { generation: 0, items: [] },
          "user_state/get": { user_state: userState }, "user_state/update": { user_state: userState },
          "preview/release": { released: true },
          "preview/stop": { stopped: true },
          validate: { compatibility: { state: "compatible", reasons: [], version: 1 } },
        };
        if (!(type in responses)) throw new Error(`Unexpected WebSocket call: ${type}`);
        return structuredClone(responses[type]) as T;
      },
      async callService() { throw new Error("Saving must not control a light"); },
      connection: { async subscribeMessage() { return () => undefined; } },
    } as HomeAssistant;
    document.body.replaceChildren(panel);
  });
  const panel = page.locator("ha-govee-led-ble-editor");
  await panel.getByRole("button", { name: "New", exact: true }).click();
  await panel.getByRole("textbox", { name: "Effect name" }).fill("My regular palette");
  await panel.getByRole("button", { name: "Save", exact: true }).click();
  await expect(panel).toHaveAttribute("data-saved", /"kind":"palette"/);

  await panel.getByRole("button", { name: "Blend", exact: true }).click();
  await expect(panel.getByRole("combobox", { name: "Direction", exact: true })).toHaveCount(0);
  await panel.getByRole("button", { name: "Sweep", exact: true }).click();
  const direction = panel.getByRole("combobox", { name: "Direction", exact: true });
  await expect(direction).toHaveValue("up");
  await direction.selectOption("down");
  await panel.getByRole("textbox", { name: "Effect name" }).fill("My sized palette");
  await panel.getByRole("button", { name: "Save", exact: true }).click();
  await expect(panel).toHaveAttribute("data-saved", /"kind":"sized_palette"/);
  expect(JSON.parse((await panel.getAttribute("data-saved"))!)).toMatchObject({ family: 7, variant: 4, direction: "down" });

  await panel.getByRole("combobox", { name: "Light", exact: true }).selectOption("entry-regular");
  await expect(panel.getByRole("combobox", { name: "Light", exact: true })).toHaveValue("entry-regular");
  await expect(panel.getByRole("button", { name: "New", exact: true })).toBeVisible();
  await expect(panel.getByRole("button", { name: "Sweep", exact: true })).toHaveCount(0);
  await expect(panel.getByRole("button", { name: "Blend", exact: true })).toHaveCount(0);

  await panel.getByRole("combobox", { name: "Light", exact: true }).selectOption("entry-sections");
  await panel.getByRole("button", { name: "Second swing", exact: true }).click();
  const layout = panel.getByRole("combobox", { name: "Layout", exact: true });
  await expect(layout).toHaveValue("basic");
  await layout.selectOption("advanced");
  await panel.getByRole("combobox", { name: "Section 1", exact: true }).selectOption("first");
  await panel.getByRole("combobox", { name: "Section 2", exact: true }).selectOption("");
  await panel.getByRole("textbox", { name: "Effect name" }).fill("Independent colours");
  await panel.getByRole("button", { name: "Save", exact: true }).click();
  await expect(panel).toHaveAttribute("data-saved", /"kind":"dual_section"/);
  expect(JSON.parse((await panel.getAttribute("data-saved"))!)).toMatchObject({ basic: false, first: { effect: 4 }, second: null });

  await panel.getByRole("combobox", { name: "Light", exact: true }).selectOption("entry-spatial");
  await panel.getByRole("button", { name: "Flow", exact: true }).click();
  await expect(direction).toHaveValue("left");
  await expect(direction.getByRole("option")).toHaveText(["Left", "Up", "Down", "Right", "Flow 4"]);
  await expect(panel.getByRole("checkbox", { name: "Colourful" })).toHaveCount(0);
  await direction.selectOption({ label: "Flow 4" });
  await expect(panel.getByRole("slider", { name: "Points" })).toHaveValue("4");
  await expect(panel.getByRole("checkbox", { name: "Colourful" })).toBeChecked();
  await panel.getByRole("checkbox", { name: "Rebound" }).check();
  await panel.getByRole("textbox", { name: "Effect name" }).fill("My flow");
  await panel.getByRole("button", { name: "Save", exact: true }).click();
  await expect(panel).toHaveAttribute("data-saved", /"kind":"spatial"/);
  expect(JSON.parse((await panel.getAttribute("data-saved"))!)).toMatchObject({
    motion: "flow", speed: 0, direction: "line_4", count: 4, colourful: true, rebound: true,
  });
});

test("video-only startup never mounts a hidden scene browser", async ({ page }) => {
  const errors: string[] = [];
  page.on("pageerror", error => errors.push(error.message));
  await page.evaluate(async () => {
    const modulePath = "/src/panel.ts";
    const { GoveeLedEffectStudio } = await import(modulePath);
    const contracts = (window as unknown as { studioContracts: any }).studioContracts;
    const source = contracts.responses.devices.find((item: { model: string }) => item.model === "TEST-SCENE")!;
    const device = {
      ...source,
      effect_categories: ["video"],
    };
    const sceneRequests: string[] = [];
    const panel = new GoveeLedEffectStudio() as GoveeLedEffectStudio;
    const userState = {
      owner_id: "video-owner",
      recent_colours: [],
      selected_config_entry_id: device.config_entry_id,
      navigation: { section: "video" },
    };
    const responses: Record<string, unknown> = {
      devices: { integration_version: contracts.integration_version, devices: [device] },
      device: { device },
      "library/list": { generation: 0, items: [] },
      "user_state/get": { user_state: userState },
      "user_state/update": { user_state: userState },
      "preview/release": { released: true },
      "preview/stop": { stopped: true },
    };
    panel.dataset.sceneRequests = JSON.stringify(sceneRequests);
    panel.hass = {
      user: { is_admin: true },
      async callWS<T>(message: Record<string, unknown>): Promise<T> {
        const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
        if (type === "scene/catalogue/list") {
          sceneRequests.push(String(message.config_entry_id));
          panel.dataset.sceneRequests = JSON.stringify(sceneRequests);
          return { catalogue: contracts.responses.scene_catalogues["TEST-SCENE"] } as T;
        }
        if (!(type in responses)) throw new Error(`Unexpected WebSocket call: ${type}`);
        return structuredClone(responses[type]) as T;
      },
      async callService() { throw new Error("Startup smoke testing must not control a light"); },
      connection: { async subscribeMessage() { return () => undefined; } },
    } as HomeAssistant;
    document.body.replaceChildren(panel);
  });
  const panel = page.locator("ha-govee-led-ble-editor");
  await expect(panel.getByRole("button", { name: "Video", exact: true })).toHaveAttribute("aria-current", "page");
  await expect(panel.locator("govee-scene-browser")).toHaveCount(0);
  expect(await panel.getAttribute("data-scene-requests")).toBe("[]");
  expect(errors).toEqual([]);
});

test("Live off stops preview without offering Cancel", async ({ page }) => {
  await page.evaluate(async () => {
    localStorage.setItem("ha_govee_led_ble/effect_studio/live_apply", "false");
    const modulePath = "/src/panel.ts";
    const { GoveeLedEffectStudio } = await import(modulePath);
    const contracts = (window as unknown as { studioContracts: any }).studioContracts;
    const source = contracts.responses.devices.find((item: { model: string }) => item.model === "TEST-SCENE")!;
    const device = { ...source, effect_categories: ["video"] };
    const userState = {
      owner_id: "video-owner", recent_colours: [], selected_config_entry_id: device.config_entry_id,
      navigation: { section: "video" },
    };
    const content = { kind: "video", mode: "movie", saturation: null };
    const calls: string[] = [];
    let previewListener: ((status: unknown) => void) | undefined;
    const panel = new GoveeLedEffectStudio() as GoveeLedEffectStudio;
    panel.hass = {
      user: { is_admin: true },
      states: { [device.light_entity_id]: { state: "on" } },
      async callWS<T>(message: Record<string, unknown>): Promise<T> {
        const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
        calls.push(type);
        panel.dataset.calls = JSON.stringify(calls);
        if (type === "preview/apply") {
          queueMicrotask(() => previewListener?.({
            session_id: message.session_id, config_entry_id: device.config_entry_id, revision: 1,
            sequence: message.sequence, phase: "confirmed", content_kind: "video",
            confidence: "activation_match", error_code: null, error_message: null,
            write_disposition: "completed", scene_id: null, effect_id: null,
          }));
          return {} as T;
        }
        const responses: Record<string, unknown> = {
          devices: { integration_version: contracts.integration_version, devices: [device] },
          device: { device }, "library/list": { generation: 0, items: [] },
          "user_state/get": { user_state: userState }, "user_state/update": { user_state: userState },
          validate: { compatibility: { state: "compatible", reasons: [], version: 1 } },
          "template/default/get": {
            template_id: "template:video:movie", content, catalogue_content: content, has_default: false,
          },
          "preview/stop": { stopped: true },
          "preview/release": { released: true },
        };
        if (!(type in responses)) throw new Error(`Unexpected WebSocket call: ${type}`);
        return structuredClone(responses[type]) as T;
      },
      async callService() { throw new Error("Live must not call a service"); },
      connection: {
        async subscribeMessage(callback, message) {
          if (String(message.type).endsWith("/preview/subscribe")) {
            previewListener = callback as (status: unknown) => void;
            queueMicrotask(() => previewListener?.({ snapshot_complete: true }));
          }
          return () => undefined;
        },
      },
    } as HomeAssistant;
    document.body.replaceChildren(panel);
  });
  const panel = page.locator("ha-govee-led-ble-editor");
  await panel.getByRole("button", { name: "Movie", exact: true }).click();
  await expect(panel.locator("govee-video-profile-editor")).toBeVisible();
  const live = panel.getByRole("button", { name: "Live", exact: true });
  await expect(live).toHaveAttribute("aria-pressed", "false");
  await live.click();
  await expect.poll(async () => JSON.parse((await panel.getAttribute("data-calls")) ?? "[]")).toContain("preview/apply");
  await live.click();
  const calls = async () => JSON.parse((await panel.getAttribute("data-calls")) ?? "[]");
  await expect.poll(calls).toContain("preview/stop");
  const cancel = panel.getByRole("button", { name: "Cancel", exact: true });
  await expect(cancel).toHaveCount(0);
  expect(await calls()).not.toContain("preview/cancel");
  await expect(panel.locator(".error-dialog")).toHaveCount(0);
});

async function openDesignWorkspace(page: Page) {
  await page.evaluate(async () => {
    const modulePath = "/src/panel.ts";
    const { GoveeLedEffectStudio } = await import(modulePath);
    const contracts = (window as unknown as { studioContracts: any }).studioContracts;
    const device = contracts.responses.devices.find((item: { model: string }) => item.model === "TEST-PAINT");
    device.catalogue.painted.addressing = "lights";
    const userState = {
      owner_id: "test-owner", recent_colours: [], selected_config_entry_id: device.config_entry_id,
      navigation: { section: "custom", custom_category: "single-layer" },
    };
    device.effect_compatibilities[contracts.responses.library_item.id] = {
      state: "compatible",
      reasons: [],
      version: contracts.responses.library_item.version,
    };
    let saved: typeof contracts.responses.library_item | undefined;
    const library = () => ({
      generation: saved ? 1 : 0,
      items: saved ? [{
        id: saved.id,
        updated_at: saved.updated_at,
        kind: saved.content.kind,
        name: saved.name,
        version: saved.version,
        content_hash: saved.content_hash,
        origin: saved.origin,
      }] : [],
    });
    const panel = new GoveeLedEffectStudio();
    panel.hass = {
      user: { is_admin: true },
      async callWS<T>(message: Record<string, unknown>): Promise<T> {
        const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
        if (type === "apply") {
          panel.dataset.applied = JSON.stringify(message);
          return { deployment: { phase: "confirmed" } } as T;
        }
        if (type === "library/create") {
          saved = {
            ...contracts.responses.library_item, name: message.name, content: message.content,
            content_hash: "a".repeat(64), origin: { kind: "authored", source_id: null },
          };
          device.effect_compatibilities[saved.id] = {
            state: "compatible", reasons: [], version: saved.version,
          };
          panel.dataset.saved = JSON.stringify(saved.content);
          return { item: saved, library: library() } as T;
        }
        if (type === "validate") {
          return {
            compatibility: { state: "compatible", reasons: [], version: 1 },
          } as T;
        }
        const responses: Record<string, unknown> = {
          devices: { integration_version: contracts.integration_version, devices: [device] }, device: { device },
          "library/list": library(), "library/get": { item: saved },
          "user_state/get": { user_state: userState }, "user_state/update": { user_state: userState },
          "preview/release": { released: true },
          "preview/stop": { stopped: true },
        };
        if (!(type in responses)) throw new Error(`Unexpected WebSocket call: ${type}`);
        return structuredClone(responses[type]) as T;
      },
      async callService() { throw new Error("Saving must not control a light"); },
      connection: { async subscribeMessage() { return () => undefined; } },
    } as HomeAssistant;
    document.body.replaceChildren(panel);
  });
  const live = page.getByRole("button", { name: "Live", exact: true });
  await expect(live).toBeVisible();
  if (await live.getAttribute("aria-pressed") === "true") await live.click();
  return page.locator("ha-govee-led-ble-editor");
}

test("Paint preserves the last physical light and applies the saved version", async ({ page }) => {
  const panel = await openDesignWorkspace(page);
  const button = (name: string | RegExp) => panel.getByRole("button", { name, exact: true });
  await button("Paint").click();
  const last = button(/^IC 15, /);
  await last.click();
  await expect(last).toHaveAttribute("aria-label", /^IC 15, #/);
  const colour = await last.getAttribute("aria-label");
  await button("Save").click();
  await expect(panel).toHaveAttribute("data-saved", /"kind":"painted"/);
  expect(JSON.parse((await panel.getAttribute("data-saved"))!)).toMatchObject({ addressing: "lights" });
  await button("Flow").click();
  await button(/Paint User-created effect/).click();
  await expect(last).toHaveAttribute("aria-label", colour!);
  await expect(panel).not.toHaveAttribute("data-applied");
  await button("Apply").click();
  await expect(panel).toHaveAttribute("data-applied");
  expect(JSON.parse((await panel.getAttribute("data-applied"))!)).toMatchObject({
    config_entry_id: "entry-test-paint", item_id: "item-a", expected_version: 1,
  });
});

for (const width of [320, 1280]) {
  test(`Canvas saves and recalls in the normal workspace at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    const panel = await openDesignWorkspace(page);
    await page.getByRole("button", { name: "Canvas", exact: true }).click();
    await page.getByRole("button", { name: "New", exact: true }).click();
    const save = page.getByRole("button", { name: "Save", exact: true });
    await expect(save).toBeEnabled();
    await expect(page.getByRole("slider", { name: "Speed", exact: true })).toHaveCount(0);
    await expect(page.getByRole("slider", { name: "RGB scale", exact: true })).toHaveCount(0);
    await expect(panel.locator("govee-painted-segment-editor button")).toHaveText(
      Array.from({ length: 15 }, (_, index) => String(index + 1)),
    );
    await expect(panel.locator("govee-painted-segment-editor .flow-wrap")).toHaveText(
      width < 600 ? ["5 ↵ 6", "10 ↵ 11"] : [],
    );
    await expect(panel.locator("header details")).toHaveCount(0);
    for (let index = 0; index < 7; index++) {
      await panel.locator("govee-painted-segment-editor button").nth(index).click();
    }
    await expect(save).toBeEnabled();
    const underlineOffset = await panel.locator(".editable-title").evaluate(row => {
      const underline = [row, ...row.children].find(element => Number.parseFloat(getComputedStyle(element).borderBottomWidth) > 0)!;
      return underline.getBoundingClientRect().right - row.getBoundingClientRect().right;
    });
    expect(Math.abs(underlineOffset)).toBeLessThan(1);
    await save.click();
    await expect(panel).toHaveAttribute("data-saved", /"kind":"static_rgb".*"rgb_scale":100/);
    await expect(panel).not.toHaveAttribute("data-applied");
    const savedSegments = JSON.parse((await panel.getAttribute("data-saved"))!).segments;
    expect(savedSegments[0]).not.toEqual([0, 0, 0]);
    expect(savedSegments.slice(7)).toEqual(Array(8).fill([0, 0, 0]));
    await page.getByRole("button", { name: "New", exact: true }).click();
    await page.getByRole("button", { name: "New Canvas User-created effect", exact: true }).click();
    await expect(panel.locator("govee-painted-segment-editor button").nth(7)).toHaveAttribute("aria-label", "Segment 8, #000000");
    await page.getByRole("button", { name: "Off", exact: true }).click();
    await page.getByRole("button", { name: "Fill all", exact: true }).click();
    await expect(panel.getByRole("button", { name: /^Segment \d+, #000000$/ })).toHaveCount(15);
    await expect(save).toBeEnabled();
    await page.getByRole("button", { name: "Clear all", exact: true }).click();
    await expect(panel.getByRole("button", { name: /^Segment \d+, #000000$/ })).toHaveCount(15);
    await expect(save).toBeEnabled();
    await expect(page.getByRole("button", { name: "Save As", exact: true })).toBeEnabled();
    expect(await panel.locator(".editor-surface").evaluate(element => element.scrollWidth <= element.clientWidth)).toBe(true);
  });
}

test("painted segment taps finish with a committed interaction", async ({
  page,
}) => {
  const context = page.getByTestId("painted-context");

  await context.getByRole("button", { name: "Segment 1, off" }).tap();

  await expect(context.getByTestId("painted-events")).toHaveText(
    JSON.stringify([
      { index: 0, interaction: "changing" },
      { index: 0, interaction: "committed" },
    ]),
  );
});

test("painted segment flow follows rendered columns through resize and geometry changes", async ({ page }) => {
  const editor = page.getByTestId("painted-context").locator("govee-painted-segment-editor");
  await page.setViewportSize({ width: 390, height: 900 });
  await editor.evaluate(element => {
    const painted = element as GoveePaintedSegmentEditor;
    painted.physical = true;
    painted.segments = Array.from({ length: 22 }, () => null);
  });
  await expect(editor.getByRole("button")).toHaveText(Array.from({ length: 22 }, (_, index) => String(index + 1)));
  await expect(editor.getByRole("button", { name: "IC 22, background", exact: true })).toBeVisible();
  await expect(editor.locator(".flow-wrap")).toHaveText(["5 ↵ 6", "10 ↵ 11", "15 ↵ 16", "20 ↵ 21"]);
  await page.setViewportSize({ width: 1280, height: 900 });
  await expect(editor.locator(".flow-wrap")).toHaveText(["15 ↵ 16"]);
  await editor.locator(".segments").evaluate(element => {
    (element as HTMLElement).style.gridTemplateColumns = "repeat(7, minmax(0, 1fr))";
  });
  await page.setViewportSize({ width: 1000, height: 900 });
  await expect(editor.locator(".flow-wrap")).toHaveText(["7 ↵ 8", "14 ↵ 15", "21 ↵ 22"]);
  await editor.evaluate(element => {
    (element as GoveePaintedSegmentEditor).segments = Array.from({ length: 4 }, () => null);
  });
  await expect(editor.getByRole("button")).toHaveText(["1", "2", "3", "4"]);
  await expect(editor.locator(".flow-wrap")).toHaveCount(0);
});

test("painted segment drags across a row wrap commit once and release for the next gesture", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 900 });
  const context = page.getByTestId("painted-context");
  const lastInRow = context.locator('[data-segment="4"] .segment-number');
  const firstInNextRow = context.getByRole("button", { name: "Segment 6, off" });

  await mouseDrag(page, lastInRow, firstInNextRow);

  const firstEvents = await jsonOutput<
    Array<{ index: number; interaction: string }>
  >(context.getByTestId("painted-events"));
  expect(firstEvents[0]).toEqual({ index: 4, interaction: "changing" });
  expect(firstEvents.at(-1)).toEqual({
    index: 5,
    interaction: "committed",
  });
  expect(
    firstEvents.filter((event) => event.interaction === "committed"),
  ).toHaveLength(1);

  await context.getByRole("button", { name: /^Segment 1,/ }).tap();
  const nextEvents = await jsonOutput<
    Array<{ index: number; interaction: string }>
  >(context.getByTestId("painted-events"));
  expect(nextEvents.at(-1)).toEqual({
    index: 0,
    interaction: "committed",
  });
});

test("cancelled painted strokes commit applied changes and release capture", async ({
  page,
}) => {
  const context = page.getByTestId("painted-context");
  const first = context.locator('[data-segment="0"]');
  await first.scrollIntoViewIfNeeded();
  const box = await first.boundingBox();
  expect(box).not.toBeNull();
  await page.evaluate(() => {
    const state = window as Window & { paintPointerId?: number };
    state.paintPointerId = undefined;
    window.addEventListener(
      "pointerdown",
      (event) => {
        state.paintPointerId = event.pointerId;
      },
      { capture: true, once: true },
    );
  });

  await page.mouse.move(
    box!.x + box!.width / 2,
    box!.y + box!.height / 2,
  );
  await page.mouse.down();
  const pointerId = await page.evaluate(
    () => (window as Window & { paintPointerId?: number }).paintPointerId,
  );
  expect(pointerId).toBeDefined();
  await first.dispatchEvent("pointercancel", {
    bubbles: true,
    buttons: 0,
    composed: true,
    isPrimary: true,
    pointerId,
    pointerType: "mouse",
  });
  await page.mouse.up();

  await expect(context.getByTestId("painted-events")).toHaveText(
    JSON.stringify([
      { index: 0, interaction: "changing" },
      { index: 0, interaction: "committed" },
    ]),
  );
  await context.getByRole("button", { name: "Segment 2, off" }).tap();
  const events = await jsonOutput<
    Array<{ index: number; interaction: string }>
  >(context.getByTestId("painted-events"));
  expect(events.at(-1)).toEqual({
    index: 1,
    interaction: "committed",
  });
});

test("cancelled multi-effect touch drags do not poison the next reorder", async ({
  page,
}) => {
  const context = page.getByTestId("multi-context");
  const first = context.getByRole("button", {
    name: /Reorder Layer 1/,
  });
  const second = context.getByRole("button", {
    name: /Reorder Layer 2/,
  });

  await touchDrag(first, second, true);
  await expect(context.getByTestId("multi-order")).toHaveText("[2,3,4]");

  await touchDrag(first, second, false);
  await expect(context.getByTestId("multi-order")).toHaveText("[3,2,4]");
});

test("multi-effect row menus dismiss outside and restore focus on Escape", async ({
  page,
}) => {
  const context = page.getByTestId("multi-context");
  const firstMenu = context.getByLabel("Layer actions for Layer 1");

  await firstMenu.tap();
  await expect(context.getByRole("button", { name: "Remove" })).toBeVisible();
  await page.getByTestId("outside").tap();
  await expect(context.getByRole("button", { name: "Remove" })).toHaveCount(0);

  await firstMenu.tap();
  await firstMenu.press("Escape");
  await expect(context.getByRole("button", { name: "Remove" })).toHaveCount(0);
  await expect(firstMenu).toBeFocused();
});

test("applied-area pointer drags emit live updates and one commit", async ({
  page,
}) => {
  const context = page.getByTestId("area-context");
  const right = context.getByRole("slider", {
    name: "Applied area right edge",
  });
  await right.scrollIntoViewIfNeeded();
  const box = await right.boundingBox();
  expect(box).not.toBeNull();

  await page.mouse.move(
    box!.x + box!.width / 2,
    box!.y + box!.height / 2,
  );
  await page.mouse.down();
  await page.mouse.move(
    box!.x + box!.width / 2 + 36,
    box!.y + box!.height / 2,
    { steps: 3 },
  );
  await page.mouse.up();

  const interactions = await jsonOutput<string[]>(
    context.getByTestId("area-events"),
  );
  expect(interactions).toContain("changing");
  expect(interactions.at(-1)).toBe("committed");
  expect(
    interactions.filter((interaction) => interaction === "committed"),
  ).toHaveLength(1);
});

test("native colour input separates live input from committed change", async ({
  page,
}) => {
  const context = page.getByTestId("colour-context");
  const input = context.getByRole("textbox", { name: "Custom colour" });

  await input.fill("#123456");
  await expect(context.getByTestId("colour-events")).toHaveText(
    JSON.stringify([
      {
        colour: [18, 52, 86],
        type: "colour-changing",
      },
      {
        colour: [18, 52, 86],
        type: "colour-changed",
      },
    ]),
  );
  await input.blur();
  await expect(context.getByTestId("colour-events")).toHaveText(
    JSON.stringify([
      {
        colour: [18, 52, 86],
        type: "colour-changing",
      },
      {
        colour: [18, 52, 86],
        type: "colour-changed",
      },
    ]),
  );
});

test("information popovers stay within the mobile viewport and dismiss", async ({
  page,
}) => {
  const context = page.getByTestId("info-context");
  const trigger = context.getByRole("button", {
    name: "WebKit information",
  });
  const note = context.getByRole("note", {
    name: "WebKit information",
  });

  await trigger.scrollIntoViewIfNeeded();
  await trigger.tap();
  await expect(note).toBeVisible();
  await expect(trigger).toHaveAttribute("aria-expanded", "true");
  await assertWithinViewport(page, note);

  await page.setViewportSize({ width: 320, height: 480 });
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  await expect(note).not.toBeVisible();

  await page.setViewportSize({ width: 393, height: 659 });
  await trigger.scrollIntoViewIfNeeded();
  await trigger.tap();
  await expect(note).toBeVisible();
  await page.getByTestId("outside").tap();
  await expect(trigger).toHaveAttribute("aria-expanded", "false");
  await expect(note).not.toBeVisible();
});

async function mouseDrag(
  page: Page,
  source: Locator,
  target: Locator,
): Promise<void> {
  await source.scrollIntoViewIfNeeded();
  const sourceBox = await source.boundingBox();
  const targetBox = await target.boundingBox();
  expect(sourceBox).not.toBeNull();
  expect(targetBox).not.toBeNull();
  await page.mouse.move(
    sourceBox!.x + sourceBox!.width / 2,
    sourceBox!.y + sourceBox!.height / 2,
  );
  await page.mouse.down();
  await page.mouse.move(
    targetBox!.x + targetBox!.width / 2,
    targetBox!.y + targetBox!.height / 2,
    { steps: 4 },
  );
  await page.mouse.up();
}

async function touchDrag(
  source: Locator,
  target: Locator,
  cancelled: boolean,
): Promise<void> {
  await source.scrollIntoViewIfNeeded();
  const sourceBox = await source.boundingBox();
  const targetBox = await target.boundingBox();
  expect(sourceBox).not.toBeNull();
  expect(targetBox).not.toBeNull();
  await source.evaluate(
    (
      element,
      { cancelled, sourceBox, targetBox },
    ) => {
      const start = {
        bubbles: true,
        composed: true,
        isPrimary: true,
        pointerId: 17,
        pointerType: "touch",
        clientX: sourceBox.x + sourceBox.width / 2,
        clientY: sourceBox.y + sourceBox.height / 2,
      };
      const end = {
        ...start,
        clientX: targetBox.x + targetBox.width / 2,
        clientY: targetBox.y + targetBox.height / 2,
      };
      element.dispatchEvent(
        new PointerEvent("pointerdown", {
          ...start,
          buttons: 1,
        }),
      );
      element.dispatchEvent(
        new PointerEvent("pointermove", {
          ...end,
          buttons: 1,
        }),
      );
      element.dispatchEvent(
        new PointerEvent(cancelled ? "pointercancel" : "pointerup", {
          ...end,
          buttons: 0,
        }),
      );
    },
    {
      cancelled,
      sourceBox: sourceBox!,
      targetBox: targetBox!,
    },
  );
  await settle(source.page());
}

async function jsonOutput<T>(output: Locator): Promise<T> {
  return JSON.parse((await output.textContent()) ?? "null") as T;
}

async function assertWithinViewport(
  page: Page,
  element: Locator,
): Promise<void> {
  await expect
    .poll(async () => {
      const box = await element.boundingBox();
      const viewport = page.viewportSize();
      return (
        box !== null &&
        viewport !== null &&
        box.x >= 0 &&
        box.y >= 0 &&
        box.x + box.width <= viewport.width &&
        box.y + box.height <= viewport.height
      );
    })
    .toBe(true);
}

async function settle(page: Page): Promise<void> {
  await page.evaluate(
    () =>
      new Promise<void>((resolve) => {
        requestAnimationFrame(() => requestAnimationFrame(() => resolve()));
      }),
  );
}
