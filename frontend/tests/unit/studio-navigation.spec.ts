import { expect, test } from "vitest";

import {
  activeStudioContext,
  deviceIdFromEditorPath,
  editorDevicePath,
  initialDeviceId,
  rememberedStudioSection,
  studioNavigationItems,
} from "../../src/studio-navigation";
import type {
  DeviceCapabilities,
  LibrarySummary,
} from "../../src/types";
import { device as testDevice } from "./panel-test-support";

const device = (
  id: string,
  painted: "supported" | "unsupported",
): DeviceCapabilities => {
  const result = {
    ...testDevice(id, "TEST"),
    effect_categories: [
      "scenes",
      "effects",
      "multi_layered",
      "reactive",
      "advanced",
    ],
    active_state: null,
  };
  result.catalogue.custom_kinds = result.catalogue.custom_kinds.filter(
    (kind) => kind !== "painted" || painted === "supported",
  );
  return result;
};

test("remembered navigation restores only an available top-level section", () => {
  expect(
    rememberedStudioSection(
      { section: "video" },
      { scenes: true, custom: true, video: true },
    ),
  ).toBe("video");
  expect(
    rememberedStudioSection(
      { section: "video" },
      { scenes: true, custom: true, video: false },
    ),
  ).toBe("custom");
  expect(
    rememberedStudioSection(
      { section: "future" },
      { scenes: true, custom: false, video: false },
    ),
  ).toBe("scenes");
});

test("primary navigation flattens custom categories", () => {
  const categories = [
    { category: "single-layer" as const, label: "Effects" },
    { category: "multi-layer" as const, label: "Multi-Layered" },
  ];
  expect(studioNavigationItems(true, true, categories)).toEqual([
    { section: "video", label: "Video" },
    { section: "scenes", label: "Scenes" },
    { section: "custom", category: "single-layer", label: "Effects" },
    {
      section: "custom",
      category: "multi-layer",
      label: "Multi-Layered",
    },
  ]);
  expect(studioNavigationItems(true, false, categories).map((item) => item.label)).toEqual([
    "Scenes",
    "Effects",
    "Multi-Layered",
  ]);
});

test("active context requires exact available saved identity", () => {
  const saved: LibrarySummary = {
    id: "effect-a",
    version: 1,
    updated_at: "2026-08-17T00:00:00Z",
    name: "Saved",
    kind: "palette",
    content_hash: "a".repeat(64),
    origin: { kind: "authored", source_id: null },
  };
  const active = device("entry-a", "supported");
  active.active_state = {
    mode: "custom",
    diy_code: 800,
    active_effect: {
      source_kind: "saved_effect",
      content_hash: saved.content_hash,
      observable_signature: "custom:800",
      confidence: "activation_match",
      item_id: saved.id,
      item_version: saved.version,
    },
  };

  expect(activeStudioContext(active, [saved], () => true)).toEqual({
    kind: "saved",
    item: saved,
  });

  active.active_state!.active_effect!.item_version = saved.version + 1;
  expect(activeStudioContext(active, [saved], () => true)).toEqual({
    kind: "root",
  });
  active.active_state!.active_effect!.item_version = saved.version;
  active.active_state!.active_effect!.content_hash = "b".repeat(64);
  expect(activeStudioContext(active, [saved], () => true)).toEqual({
    kind: "root",
  });
  active.active_state!.active_effect!.content_hash = saved.content_hash;
  active.active_state!.active_effect!.confidence = "unknown";
  expect(activeStudioContext(active, [saved], () => true)).toEqual({
    kind: "saved",
    item: saved,
  });
  active.active_state!.diy_code = 801;
  expect(activeStudioContext(active, [saved], () => true)).toEqual({
    kind: "root",
  });
  active.active_state!.diy_code = 800;
  active.active_state!.active_effect!.confidence = "activation_match";
  expect(activeStudioContext(active, [saved], () => false)).toEqual({
    kind: "root",
  });
  active.active_state!.active_effect = {
    ...active.active_state!.active_effect!,
    source_kind: "snapshot",
    item_id: null,
    item_version: null,
  };
  active.active_state!.mode = "scene";
  expect(activeStudioContext(active, [saved], () => true)).toEqual({
    kind: "root",
  });
});

test("device selection gives exact deep links precedence over remembered state", () => {
  const devices = [device("first", "unsupported"), device("painted", "supported")];

  expect(
    deviceIdFromEditorPath("/ha-govee-led-ble/editor/device%20a"),
  ).toBe("device a");
  expect(
    deviceIdFromEditorPath("/prefix/ha-govee-led-ble/editor/device"),
  ).toBeUndefined();
  expect(
    deviceIdFromEditorPath("/ha-govee-led-ble/editor/%E0%A4%A"),
  ).toBeUndefined();
  expect(editorDevicePath("device a")).toBe(
    "/ha-govee-led-ble/editor/device%20a",
  );
  expect(
    initialDeviceId(
      "/ha-govee-led-ble/editor/linked",
      devices,
      "painted",
    ),
  ).toBe("linked");
  expect(
    initialDeviceId("/ha-govee-led-ble", devices, "painted"),
  ).toBe("painted");
  expect(
    initialDeviceId("/ha-govee-led-ble", devices, "missing"),
  ).toBe("first");
});
