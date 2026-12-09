import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { resolve } from "node:path";
import { beforeAll, expect, test, vi } from "vitest";

import { EffectStudioApi } from "../../src/api";
import {
  decodeDevices,
  decodeDevicesResponse,
  decodeCatalogueTemplateDefaultDetail,
  decodeEffectContent,
  decodeEffectUserState,
  decodeLibraryItem,
  decodeLibrarySnapshot,
  decodePreviewStatus,
  decodeSceneCatalogue,
  decodeSceneDetail,
  effectContentToWire,
  isCompatibleIntegrationVersion,
} from "../../src/validation";
import type { EffectContent, HomeAssistant } from "../../src/types";
import { device } from "./panel-test-support";

interface LiveBackendContracts {
  integration_version: unknown;
  devices: unknown[];
  scene_catalogues: unknown[];
  scene_details: unknown[];
  template_defaults: unknown[];
  library_snapshot: unknown;
  library_items: unknown[];
}

const repositoryRoot = resolve(import.meta.dirname, "../../..");
let liveContracts: LiveBackendContracts;

beforeAll(() => {
  const python = existsSync(resolve(repositoryRoot, ".venv/bin/python"))
    ? resolve(repositoryRoot, ".venv/bin/python")
    : "python3";
  liveContracts = JSON.parse(execFileSync(python, ["-c", `
from types import SimpleNamespace
import json
from pathlib import Path
from custom_components.ha_govee_led_ble.const import CONF_SHOW_EXPERIMENTAL_FEEDBACK, DOMAIN
from custom_components.ha_govee_led_ble.defaults import DATA_KEY as DEFAULTS_KEY
from custom_components.ha_govee_led_ble.effect_names import supported_categories
from custom_components.ha_govee_led_ble.effects.content import Item
from custom_components.ha_govee_led_ble.models import authoring
from custom_components.ha_govee_led_ble.models.registry import MODELS
from custom_components.ha_govee_led_ble.models.vocab import outcomes
from custom_components.ha_govee_led_ble.studio import DEVICE_CACHE, LIBRARY, Studio
from custom_components.ha_govee_led_ble.studio.store import Library
from custom_components.ha_govee_led_ble.studio.websocket import _scene_detail, scene_catalogue

manifest = json.loads(Path("custom_components/ha_govee_led_ble/manifest.json").read_text())
items = [
    Item.new("Painted contract", {
        "kind": "painted", "effect": "cycle", "speed": 50, "brightness": 100,
        "segments": [[255, 0, 0]], "background": [0, 0, 0], "addressing": "segments",
    }),
    Item.new("Palette contract", {
        "kind": "palette", "family": 1, "variant": 0, "speed": 50,
        "palette": [[255, 0, 0]],
    }),
]
library_doc = SimpleNamespace(data={"generation": len(items), "items": {item.id: item.to_dict() for item in items}})
studio = object.__new__(Studio)
studio.docs = {DEVICE_CACHE: SimpleNamespace(data={"devices": {}}), LIBRARY: library_doc}
studio.library = Library(library_doc)
studio.retained_music = {}
studio._compatible = {}
hass = SimpleNamespace(data={DEFAULTS_KEY: SimpleNamespace(scene=lambda *_args: None)})

devices = []
scene_catalogues = []
scene_details = []
template_defaults = []
for model in MODELS.values():
    for resolved_index, resolved in enumerate(outcomes(model)):
        identity = SimpleNamespace(
            hardware="1.00.00", firmware="1.00.00", wifi_firmware=None, wifi_hardware=None,
        )
        device_state = SimpleNamespace(value=lambda _key: None)
        coordinator = SimpleNamespace(
            resolved=resolved,
            experimental=model.experimental,
            effect_categories=supported_categories(resolved),
            device=SimpleNamespace(
                identity=identity,
                state=device_state,
                check=lambda _intent: None,
            ),
        )
        entry = SimpleNamespace(
            entry_id=f"live-{model.sku}-{resolved_index}",
            title=model.sku,
            options={CONF_SHOW_EXPERIMENTAL_FEEDBACK: False},
            runtime_data=coordinator,
        )
        devices.append(studio.device_payload(entry, f"light.{model.sku.lower()}", True))
        cat = scene_catalogue(entry)
        scene_catalogues.append(cat)
        if cat["scenes"]:
            summary = cat["scenes"][0]
            scene_details.append(_scene_detail(hass, entry, summary["scene_id"], summary["effect_id"]))

for model in MODELS.values():
    for resolved in outcomes(model):
        if resolved.music is not None and resolved.music.modes:
            content = authoring.music_template(resolved, resolved.music.modes[0].slug)
            template_defaults.append({
                "template_id": f"template:music:{resolved.music.modes[0].slug}",
                "content": content, "catalogue_content": content, "has_default": False,
            })
            break
    else:
        continue
    break
for model in MODELS.values():
    for resolved in outcomes(model):
        if resolved.video is not None and resolved.video.modes:
            content = authoring.video_template(resolved, resolved.video.modes[0].slug)
            template_defaults.append({
                "template_id": f"template:video:{resolved.video.modes[0].slug}",
                "content": content, "catalogue_content": content, "has_default": False,
            })
            break
    else:
        continue
    break

library_snapshot = studio.library_payload()
print(json.dumps({
    "integration_version": manifest["version"],
    "devices": devices,
    "scene_catalogues": scene_catalogues,
    "scene_details": scene_details,
    "template_defaults": template_defaults,
    "library_snapshot": library_snapshot,
    "library_items": [item.to_dict() for item in items],
}))
`], {
    cwd: repositoryRoot,
    encoding: "utf8",
    maxBuffer: 32 * 1024 * 1024,
  }));
});

const content: EffectContent[] = [
  { kind: "static_rgb", segments: [[255, 0, 0], null], rgb_scale: 100 },
  { kind: "painted", effect: "cycle", speed: 50, brightness: 80, segments: [[255, 0, 0]], addressing: "segments" },
  { kind: "palette", family: 1, variant: 0, speed: 50, palette: [[255, 0, 0]] },
  { kind: "palette_combined", effects: [{ family: 1, variant: 0 }], speed: 50, palette: [[255, 0, 0]] },
  { kind: "layered", preset_id: 501, layers: [] },
  { kind: "music", mode: "rhythm", sensitivity: 80, colour: null, calm: false, parameters: {
    background: null,
  } },
  { kind: "video", mode: "game", full_screen: true, saturation: 50, sound_effects: false,
    sound_effects_softness: 50, white_balance_position: 17,
    relative_brightness: { left: 100, top: 100, right: 100, bottom: 100 }, blank_screen: false },
  { kind: "scene_builtin", template: { scene_id: 1, effect_id: 2 }, speed_index: null },
  { kind: "scene_palette", template: { scene_id: 1, effect_id: 2 }, layout: 0, colour_stride: 3,
    brightness_flag: true, unknown_flag: false, steps: [{
      colour: [255, 0, 0], value: 100, inline_colour: null, unknown_extra: null,
    }], palette: [[255, 0, 0]], speed_index: null, padding_len: 0 },
  { kind: "scene_layered", template: { scene_id: 1, effect_id: 2 }, layers: [], speed_index: 0, padding_len: 0 },
];

test("editor versions use the Gate A handshake", () => {
  const response = decodeDevicesResponse({
    integration_version: liveContracts.integration_version,
    devices: liveContracts.devices,
  });
  expect(isCompatibleIntegrationVersion(response.integration_version)).toBe(true);
  expect(isCompatibleIntegrationVersion("incompatible")).toBe(false);
});

test("live Python backend payloads satisfy every TypeScript decoder", () => {
  expect(() => decodeDevices(liveContracts.devices)).not.toThrow();
  for (const catalogue of liveContracts.scene_catalogues) expect(() => decodeSceneCatalogue(catalogue)).not.toThrow();
  for (const detail of liveContracts.scene_details) expect(() => decodeSceneDetail(detail)).not.toThrow();
  for (const detail of liveContracts.template_defaults) {
    expect(() => decodeCatalogueTemplateDefaultDetail(detail)).not.toThrow();
  }
  expect(() => decodeLibrarySnapshot(liveContracts.library_snapshot)).not.toThrow();
  for (const item of liveContracts.library_items) expect(() => decodeLibraryItem(item)).not.toThrow();
});

test.each(content)("neutral $kind content round-trips without protocol re-validation", sample => {
  expect(effectContentToWire(decodeEffectContent(sample))).toEqual(sample);
});

test("unknown content remains opaque without changing its wire form", () => {
  const raw = { kind: "future_wave", nested: { value: 4 } };
  const decoded = decodeEffectContent(raw);
  expect(decoded).toEqual({ kind: "opaque", source_kind: "future_wave", body: { nested: { value: 4 } } });
  expect(effectContentToWire(decoded)).toEqual(raw);
});

test("per-device, library, preview and scene contracts round-trip", () => {
  const selected = device("entry-a", "Test Strip");
  selected.retained_music_edit = {
    mode: "rhythm",
    revision: 1,
    parameters: {},
    calm: null,
  };
  expect(decodeDevices([selected])).toEqual([selected]);
  expect(decodeEffectUserState({
    owner_id: "user-a",
    recent_colours: [[1, 2, 3]],
    selected_config_entry_id: "entry-a",
    navigation: { section: "scenes" },
  }).navigation).toEqual({ section: "scenes" });
  const item = {
    schema_version: 2,
    id: "item-a",
    version: 1,
    updated_at: "2026-01-01T00:00:00Z",
    name: "Test effect",
    content: content[1],
    content_hash: "hash",
    origin: { kind: "authored", source_id: null },
    extensions: {},
  };
  expect(decodeLibraryItem(item)).toEqual(item);
  expect(decodeLibrarySnapshot({ items: [{
    id: item.id, version: item.version, updated_at: item.updated_at, name: item.name,
    kind: item.content.kind, content_hash: item.content_hash, origin: item.origin,
  }] }).items[0].kind).toBe("painted");
  expect(decodePreviewStatus({
    session_id: "session-a", revision: 1, sequence: 1, config_entry_id: "entry-a",
    phase: "confirmed", content_kind: "painted", confidence: "write_completed",
    error_code: null, error_message: null, write_disposition: "completed",
    persist_default: false, scene_id: null, effect_id: null, default_action: null,
  }).phase).toBe("confirmed");
  const scene = {
    scene_id: 1, effect_id: 2, category_id: 1, category: "Test",
    display_name: "Flow", selector_only: false,
    parameter_kind: "layers", speed: { option_count: 3, default_index: 1 },
  };
  const catalogue = decodeSceneCatalogue({ enabled: true,
    categories: [{ id: 1, name: "Test" }], scenes: [scene] });
  expect(catalogue.scenes[0]).toEqual(scene);
  expect(decodeSceneDetail({ scene, content: content[9], catalogue_content: content[9], has_default: false }).has_default)
    .toBe(false);
});

test("preview cancellation returns restoration outcomes and still rejects failures", async () => {
  const callWS = vi.fn()
    .mockResolvedValueOnce({ cancelled: true, devices: [
      { outcome: "restored_static" },
      { outcome: "live_only" },
    ] })
    .mockResolvedValueOnce({ cancelled: true, devices: [
      { outcome: "failed", error_message: "Restore failed" },
    ] });
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);

  await expect(api.cancelPreview("session-a")).resolves.toEqual([
    "restored_static",
    "live_only",
  ]);
  await expect(api.cancelPreview("session-a")).rejects.toThrow("Restore failed");
});

test("API forwards neutral content and destination consent unchanged", async () => {
  const callWS = vi.fn().mockResolvedValue({ compatibility: {
    state: "compatible", reasons: [], version: 1,
  } });
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);
  const consent = {
    config_entry_id: "entry-a",
    destination: 24,
    minimum: 1,
    maximum: 240,
    overwrite_confirmed: true as const,
  };
  await api.applySnapshot("entry-a", "Test", content[2], undefined, 24, consent);
  expect(callWS).toHaveBeenCalledWith(expect.objectContaining({
    content: content[2],
    diy_code: 24,
    diy_destination_consent: consent,
  }));
});

test("API rejects apply responses that the light did not confirm", async () => {
  const callWS = vi.fn()
    .mockResolvedValueOnce({
      deployment: {
        phase: "unconfirmed",
        error_code: "device_state_unconfirmed",
      },
    })
    .mockResolvedValueOnce({
      deployment: {
        phase: "failed",
        error_code: "write_failed",
      },
    })
    .mockResolvedValueOnce({ deployment: { phase: "confirmed" } });
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);

  await expect(api.applySavedEffect("entry-a", { id: "item-a", version: 1 }))
    .rejects.toMatchObject({
      code: "device_state_unconfirmed",
      message: "The light did not confirm the applied effect.",
    });
  await expect(api.applySnapshot("entry-a", "Test", content[2]))
    .rejects.toMatchObject({ code: "write_failed" });
  await expect(api.applySnapshot("entry-a", "Test", content[2]))
    .resolves.toBeUndefined();
});
