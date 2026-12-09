import { PanelController } from "../../src/panel-controller";
import { PanelEditorController } from "../../src/panel-editor-controller";
import { PanelModalController } from "../../src/panel-modal-controller";
import { PanelModel } from "../../src/panel-model";
import { PanelPreviewController } from "../../src/panel-preview-controller";
import type {
  DeviceCapabilities,
  LibraryItem,
  ModelEffectCatalogue,
  PaintedContent,
  VideoProfileContent,
} from "../../src/types";
import { blankLayer } from "../../src/advanced-effect-model";

export function testCatalogue(): ModelEffectCatalogue {
  return {
    custom_kinds: ["static_rgb", "painted", "palette", "palette_combined", "layered"],
    destinations: {},
    painted: {
      count: 15,
      addressing: "segments",
      background: [0, 0, 0],
      effects: [{ id: "cycle", label: "Cycle" }],
      defaults: { effect: "cycle", speed: 50, brightness: 100 },
      speed_min: 0, speed_max: 100, brightness_min: 0, brightness_max: 100,
    },
    palette: {
      effects: [{
        id: "fade",
        label: "Fade",
        family: 1,
        variations: [{ id: "base", label: "Base", variant: 0 }],
        supports_multi: true,
        rate: "speed",
        rate_min: 0,
        rate_max: 100,
        multi_rate_min: 0,
        category: "single_layer",
      }],
      default_palette: [[255, 0, 0], [0, 255, 0], [0, 0, 255]],
      palette_min: 1, palette_max: 8, multi_max: 4, speed_min: 0, speed_max: 100,
    },
    layered: { default_layer: blankLayer(), templates: [] },
    music: {
      modes: [{ id: "energetic", label: "Energetic" }, { id: "rhythm", label: "Rhythm" }],
      settings: {
        energetic: { available: true, style: false, calm_default: false, colour: true,
          evidence: "fixture", palette_size: 0, parameters: {} },
        rhythm: { available: true, style: true, calm_default: false, colour: true,
          evidence: "fixture", palette_size: 0, parameters: {} },
      },
      sensitivity_min: 0,
      sensitivity_max: 100,
    },
    video: {
      modes: [{ id: "movie", label: "Movie" }, { id: "game", label: "Game" }],
      settings: [
        { id: "capture_region", label: "Capture region", kind: "scalar", fields: [
          { key: "full_screen", label: "Capture area", section: "general", control: {
            kind: "select", default: true,
            options: [{ value: true, label: "Full screen" }, { value: false, label: "Part screen" }],
          } },
        ], blank_screen_policy: null },
        { id: "saturation", label: "Saturation", kind: "scalar", fields: [
          { key: "saturation", label: "Saturation", section: "image",
            control: { kind: "number", default: 50, min: 0, max: 100 } },
        ], blank_screen_policy: null },
      ],
    },
  };
}

export function device(id: string, model = "TEST"): DeviceCapabilities {
  return {
    config_entry_id: id,
    light_entity_id: `light.${id}`,
    can_control: true,
    model,
    support_quality: "supported",
    confirmation_issue: null,
    display_name: id,
    segment_count: 15,
    show_experimental_feedback: false,
    hw_version: null,
    fw_version: null,
    wifi_fw_version: null,
    wifi_hw_version: null,
    live_restore: true,
    effect_categories: ["scenes", "video", "effects", "multi_layered", "reactive", "advanced"],
    effect_compatibilities: {},
    active_state: null,
    retained_music_edit: null,
    catalogue: structuredClone(testCatalogue()),
  };
}

export function painted(): PaintedContent {
  return {
    kind: "painted",
    effect: "cycle",
    speed: 50,
    brightness: 100,
    segments: [[1, 2, 3], ...Array.from({ length: 14 }, () => null)],
  };
}

export function videoProfile(_model: string, mode: string): VideoProfileContent {
  return {
    kind: "video",
    mode,
    full_screen: true,
    saturation: 50,
    sound_effects: false,
    sound_effects_softness: 50,
    white_balance_position: 17,
    relative_brightness: { left: 100, top: 100, right: 100, bottom: 100 },
    blank_screen: false,
  };
}

export function installTestCatalogue(model: PanelModel): void {
  model.devices = model.devices.length ? model.devices : [device("entry-a")];
  for (const selected of model.devices) selected.catalogue = structuredClone(testCatalogue());
}

export function item(content: LibraryItem["content"]): LibraryItem {
  return {
    schema_version: 1,
    id: "item-1",
    version: 2,
    updated_at: "2026-08-18T00:00:00Z",
    name: "Saved paint",
    content,
    content_hash: "hash",
    origin: { kind: "authored", source_id: null },
    extensions: {},
  };
}

export function panelModal(model: PanelModel): PanelModalController {
  return new PanelModalController(model, {
    updateComplete: async () => undefined,
    root: () => null,
    canMutate: () => true,
  });
}

export function installFlowCatalogue(model: PanelModel): void {
  installTestCatalogue(model);
  if (model.modelCatalogue) {
    model.modelCatalogue.destinations.palette = { min: 1, max: 240 };
    model.modelCatalogue.destinations.palette_combined = { min: 1, max: 240 };
  }
  if (model.modelCatalogue?.palette?.effects[0]) {
    model.modelCatalogue.palette.effects[0] = { ...model.modelCatalogue.palette.effects[0], id: "flow", label: "Flow" };
  }
}

export function panelControllerHarness(model: PanelModel, saveSceneWork?: () => Promise<boolean>) {
  const preview = new PanelPreviewController(model);
  const modal = panelModal(model);
  let controller!: PanelController;
  const editorController = new PanelEditorController(model, preview, modal, {
    apiReady: () => true,
    selectItem: () => undefined,
    editorTransitionStarted: () => controller.cancelPendingAutoSave(),
    contentCommitted: () => undefined,
  });
  controller = new PanelController(model, editorController, preview, modal, {
    connected: () => true,
    pathname: () => "/ha-govee-led-ble",
    replacePath: () => undefined,
    saveSceneWork,
  });
  return { controller, editorController, preview, modal };
}
