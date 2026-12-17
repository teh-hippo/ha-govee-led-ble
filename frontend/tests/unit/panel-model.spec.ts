import { expect, test } from "vitest";

import { PanelModel } from "../../src/panel-model";
import { device, painted } from "./panel-test-support";

function modelWithDevice(id = "entry-a") {
  const model = new PanelModel(() => undefined);
  model.devices = [device(id, "Test Strip")];
  model.selectedDeviceId = id;
  return model;
}

test("uses the selected device catalogue without a global catalogue", () => {
  const model = modelWithDevice();
  const other = device("other", "Other Strip");
  other.catalogue.painted!.addressing = "lights";
  model.devices.push(other);
  expect(model.modelCatalogue).toBe(model.devices[0].catalogue);
  model.selectedDeviceId = "other";
  expect(model.modelCatalogue?.painted?.addressing).toBe("lights");
  expect(model.paintedSegmentCount).toBe(other.catalogue.painted!.count);
});

test("sizing follows the catalogue painted count", () => {
  const model = modelWithDevice();
  expect(model.paintedSegmentCount).toBe(15);
  model.devices[0].catalogue.painted!.count = 23;
  expect(model.paintedSegmentCount).toBe(23);
});

test("DIY consent is exact and requires destination overwrite approval", () => {
  const model = modelWithDevice();
  model.content = { kind: "palette", family: 1, variant: 0, speed: 50, palette: [[1, 2, 3]] };
  model.modelCatalogue!.destinations.palette = { min: 1, max: 240 };
  model.modelCatalogue!.destinations.palette_combined = { min: 1, max: 240 };
  model.diyDestination = 24;
  expect(model.diyDestinationRequired).toBe(true);
  model.diyDestinationApproval = {
    config_entry_id: "entry-a",
    destination: 24,
    minimum: 1,
    maximum: 240,
    overwrite_confirmed: true,
  };
  expect(model.diyDestinationConsent).toEqual(model.diyDestinationApproval);
  model.diyDestinationApproval = { ...model.diyDestinationApproval, maximum: 239 };
  expect(model.diyDestinationConsent).toBeUndefined();

  for (const kind of ["layered", "painted", "music", "video", "static_rgb"]) {
    model.content = { kind } as PanelModel["content"];
    expect(model.diyDestinationRequired).toBe(false);
  }
  model.content = { kind: "palette_combined" } as PanelModel["content"];
  expect(model.diyDestinationRequired).toBe(true);
});

test("Music is enabled by the reactive backend category", () => {
  const model = modelWithDevice();
  model.devices[0].catalogue.music!.modes = [{ id: "rhythm", label: "Rhythm" }];
  model.devices[0].effect_categories = ["reactive"];
  expect(model.customEffectCategoryAvailable("music")).toBe(true);
  model.devices[0].effect_categories = ["music"];
  expect(model.customEffectCategoryAvailable("music")).toBe(false);
});

test("draft apply availability comes from the backend compatibility result", () => {
  const model = modelWithDevice();
  model.content = painted();
  expect(model.previewCapability).toBeUndefined();
  model.contentCompatibility = {
    deviceId: "entry-a",
    content: model.content,
    result: { state: "compatible", reasons: [], version: 1 },
  };
  expect(model.previewCapability).toBe("supported");
  expect(model.canApplyCurrentContent).toBe(true);
  model.contentCompatibility.result = { state: "incompatible", reasons: ["wrong geometry"], version: 2 };
  expect(model.canApplyCurrentContent).toBe(false);
});

test("library compatibility is device-scoped and versioned", () => {
  const model = modelWithDevice();
  model.devices[0].effect_compatibilities.item = {
    state: "compatible", reasons: [], version: 2,
  };
  expect(model.libraryItemAvailable({
    id: "item", version: 2, updated_at: "", name: "Test", kind: "painted",
    content_hash: "", origin: { kind: "authored", source_id: null },
  })).toBe(true);
  expect(model.libraryItemAvailable({
    id: "item", version: 1, updated_at: "", name: "Test", kind: "painted",
    content_hash: "", origin: { kind: "authored", source_id: null },
  })).toBe(false);
});
