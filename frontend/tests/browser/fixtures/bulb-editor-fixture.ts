import { bulb } from "../../drawing-catalogues";
import type { GoveeLedEffectStudio } from "../../../src/panel";
import type { DeviceCatalogue, EffectContent, GroupedContent, HomeAssistant, LibraryItem } from "../../../src/types";
import manifest from "../../../../custom_components/ha_govee_led_ble/manifest.json" with { type: "json" };

const packaged = "/packaged-studio/effect-studio-bootstrap.js";
if (location.search.includes("packaged")) await import(/* @vite-ignore */ packaged);
else await import("../../../src/panel");

const drawing = (pattern: number): Extract<EffectContent, { kind: "drawing" }> => ({
  kind: "drawing", mode: "overlay", background: [0, 0, 0], brightness: 100,
  layers: [{
    role: "overlay", target: "all", action: 0, speed: 0, duration: 500, priority: 1,
    pixels: Array.from({ length: 60 }, (_, i) => i >= 55 ? null :
      (pattern === 0 ? i < 30 : pattern === 1 ? i % 10 < 5 : (i + Math.floor(i / 10)) % 2) ? [255, 184, 45] : [124, 64, 206]),
  }],
});
const catalogue: DeviceCatalogue = {
  grouped_positions: 10, brush_colour: [255, 69, 58],
  bulbs: {
    brush: [[255, 69, 58], [255, 159, 10], [255, 214, 10]], zones: ["Top", "Middle", "Bottom"],
    looks: { off: "Off", one: "One colour", three: "Three colours", moving: "Effect", drawing: "Draw" },
  },
  ...location.search.includes("no-drawing") ? {} : {
    grouped_canvas: true, grouped_starts: { colours: [[255, 159, 10], [255, 69, 58], [94, 92, 230]], background: [0, 0, 0], still: { speed: 0, action: 0 } },
  },
  custom_kinds: ["grouped", "palette", "static_rgb", ...location.search.includes("no-drawing") ? [] : ["drawing" as const]], painted: null, music: null, video: null, layered: null, layer_limits: null,
  drawing: location.search.includes("no-drawing") ? undefined : bulb(drawing(0)),
  palette: {
    effects: ["Flow", "Chase"].map((label, i) => ({
      id: label.toLowerCase(), label, family: i + 1, styles: i ? [{ id: "cycle", label: "Cycle", style: 0 }]
        : [{ id: "down", label: "Down", style: 0, motion: "down" }, { id: "up", label: "Up", style: 3, motion: "up" }],
      supports_multi: false, rate: "speed", rate_min: 0, multi_rate_min: 0, rate_default: 50, rate_max: 100, start_style: 0, style_label: "Style", category: "single_layer",
    })),
    default_palette: [[38, 215, 197], [51, 103, 238]], start_effect: 1, palette_min: 1, palette_max: 8, multi_max: 5, speed_min: 0, speed_max: 100,
  },
};
const grouped: GroupedContent = { kind: "grouped", groups: [
  { bulbs: [1, 5, 9], name: "Tide", child: { kind: "palette", family: 1, style: 0, speed: 50, palette: [[38, 215, 197], [51, 103, 238]] } },
  { bulbs: [2, 6, 10], name: "Dusk", child: drawing(0), design_id: "dusk", design_version: 1 },
  { bulbs: [3, 7], name: "Split", child: drawing(1) },
  { bulbs: [4, 8], name: "Checks", child: drawing(2) },
] };
function item(id: string, name: string, content: EffectContent, version = 1): LibraryItem {
  return { id, name, content, version, schema_version: 1, updated_at: new Date().toISOString(), content_hash: "a".repeat(64),
    origin: { kind: "authored", source_id: null }, extensions: {} };
}
const items = [item("string", "Garden lights", grouped), item("dusk", "Dusk", drawing(0)), item("sunrise", "Sunrise", drawing(1)),
  item("other", "Porch", grouped), item("canvas", "Patio", { kind: "static_rgb", rgb_scale: 100, segments: Array.from({ length: 20 }, () => [0, 0, 0]) })];
let removed = 0;
let notify: ((message: unknown) => void) | undefined;
let deviceChanged: ((message: unknown) => void) | undefined;
const requests: string[] = [];
const failing = new Set(new URLSearchParams(location.search).getAll("fail"));
Object.assign(window, { requests, saveElsewhere(id: string, brightness: number) {
  const found = items.find(entry => entry.id === id)!;
  items[items.indexOf(found)] = item(id, found.name, { ...found.content, brightness } as EffectContent, found.version + 1);
  notify?.(snapshot());
} });
const snapshot = () => ({ generation: items.reduce((sum, entry) => sum + entry.version, 0) + removed,
  items: items.map(({ content, ...entry }) => ({ ...entry, kind: content.kind,
    design_ids: content.kind === "grouped" ? content.groups.flatMap(group => group.design_id ?? []) : [] })) });
const device = () => ({
  config_entry_id: "entry-a", display_name: "Garden string", model: "TEST", segment_count: 20, light_count: null, light_entity_id: "light.garden",
  effect_categories: ["effects", "multi_layered", "canvas"], hw_version: null, fw_version: null, wifi_fw_version: null,
  wifi_hw_version: null, can_control: true, active_state: null, retained_music_edit: null, catalogue,
  effect_compatibilities: Object.fromEntries(items.map(entry => [entry.id, { state: "compatible", version: entry.version, reasons: [] }])),
});
const pushDevice = () => deviceChanged?.({ device_state: { scene_groups: null, ...device() } });
const user = { owner_id: "test", recent_colours: [], selected_config_entry_id: "entry-a", navigation: { section: "custom", custom_category: "static" } };
localStorage.setItem("ha_govee_led_ble/effect_studio/live_apply", "false");
const panel = document.createElement("ha-govee-led-ble-editor") as GoveeLedEffectStudio;
panel.hass = {
  user: { is_admin: true }, states: { "light.garden": { state: "on", attributes: {} } },
  async callWS<T>(message: Record<string, unknown>): Promise<T> {
    const type = String(message.type).replace("ha_govee_led_ble/editor/", "");
    const found = items.find(entry => entry.id === message.item_id);
    if (type === "library/update" || type === "library/create") {
      if (type === "library/update" && (!found || found.version !== message.expected_version || found.updated_at !== message.expected_updated_at)) throw Error("Stale design");
      const saved = item(found?.id ?? `new-${items.length}`, String(message.name), message.content as EffectContent, (found?.version ?? 0) + 1);
      if (found) items[items.indexOf(found)] = saved;
      else items.push(saved);
      pushDevice();
      return structuredClone({ item: saved, library: snapshot() }) as T;
    }
    if (type === "library/get") {
      requests.push(found!.id);
      if (failing.delete(found!.id)) throw Error("Connection lost");
    }
    if (type === "library/delete" && found) {
      items.splice(items.indexOf(found), 1);
      removed += found.version + 1;
      const keep = message.keep as { item_id: string; expected_version: number } | undefined;
      let kept: LibraryItem | null = null;
      for (const entry of items) {
        if (entry.content.kind !== "grouped" || !entry.content.groups.some(group => group.design_id === found.id)) continue;
        const keeping = entry.id === keep?.item_id;
        if (keeping && entry.version !== keep?.expected_version) throw Error("Stale effect");
        entry.version += 1;
        entry.content = { kind: "grouped", groups: entry.content.groups.map(group => group.design_id === found.id
          ? keeping ? { bulbs: group.bulbs, child: found.content as typeof group.child } : { bulbs: group.bulbs, name: "Warm white", child: { ...drawing(0), background: [255, 180, 107] } } : group) };
        if (keeping) kept = entry;
      }
      pushDevice();
      return structuredClone({ library: snapshot(), kept }) as T;
    }
    const responses: Record<string, unknown> = {
      devices: { integration_version: manifest.version, devices: [device()] }, device: { device: device() },
      "library/list": snapshot(), "library/get": { item: found }, "user_state/get": { user_state: user }, "user_state/update": { user_state: user },
      validate: { compatibility: { state: "compatible", reasons: [], version: 1 } }, "preview/release": { released: true },
      "preview/stop": { stopped: true },
    };
    if (!(type in responses)) throw Error(`Unexpected fixture request: ${type}`);
    return structuredClone(responses[type]) as T;
  },
  async callService() { throw Error("No lamp connected"); },
  connection: { async subscribeMessage(callback: (message: unknown) => void, message: { type: string }) {
    if (message.type.endsWith("library/subscribe")) notify = callback;
    if (message.type.endsWith("device/subscribe")) deviceChanged = callback;
    return () => undefined;
  } },
} as HomeAssistant;
document.body.append(panel);
// Read-only permission also disables authoring.  Disable only the physical controls in this fixture.
const root = panel.shadowRoot!;
new MutationObserver(() => {
  for (const button of root.querySelectorAll<HTMLButtonElement>("button:not(:disabled)")) {
    if (["Live", "Apply"].includes(button.textContent.trim()) || button.closest(".native-light-control")) {
      button.disabled = true;
    }
  }
}).observe(root, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"] });
