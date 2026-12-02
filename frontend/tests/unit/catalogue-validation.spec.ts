import { expect, test } from "vitest";

import backendContracts from "../fixtures/backend-contracts.json";
import { decodeCustomCataloguePayload } from "../../src/catalogue-validation";
import { decodeEffectContent } from "../../src/validation";
import { effectContentEligible } from "../../src/effect-editor-model";
import type { WorkshopTemplate } from "../../src/types";

function decodeCatalogue(value: unknown) {
  return decodeCustomCataloguePayload(value, decodeEffectContent);
}

test("canonical backend catalogue decodes through the production catalogue validator", () => {
  const decoded = decodeCatalogue(
    backendContracts.responses.custom_catalogue,
  );
  expect(decoded.sku).toBe("H617A");
  expect(decoded.models.H6099.video_controls?.saturation_min).toBe(1);
  expect(decoded.models.H6199.video_controls?.saturation_min).toBe(0);
  expect(Object.keys(decoded.models)).toEqual([
    "H1771",
    "H1A42",
    "H1A43",
    "H1AB2",
    "H600A",
    "H601C",
    "H6022",
    "H6046",
    "H6053",
    "H605C",
    "H6072",
    "H6076",
    "H607C",
    "H6093",
    "H6097",
    "H6099",
    "H60A1",
    "H60A6",
    "H60B0",
    "H60B2",
    "H6102",
    "H6117",
    "H6125",
    "H6127",
    "H612A",
    "H6138",
    "H6139",
    "H6159",
    "H6179",
    "H617A",
    "H617C",
    "H617E",
    "H617F",
    "H6181",
    "H6182",
    "H618A",
    "H6199",
    "H619A",
    "H61E5",
    "H61F5",
    "H66A0",
    "H7020",
    "H7025",
    "H7029",
    "H705A",
    "H70C2",
    "H8604",
  ]);
  expect(decoded.models.H6199.video_settings).toEqual([
    "capture_region",
    "saturation",
    "sound_effects",
    "white_balance",
    "relative_brightness",
    "blank_screen",
  ]);
  expect(decoded.models.H6199.diy_destination_policy).toBe("explicit_destination");
  expect(decoded.models.H6199.diy_destination_min).toBe(1);
  expect(decoded.models.H6199.diy_destination_max).toBe(240);
});

test("target catalogue limits reject inverted ranges and wire overflows", () => {
  for (const limits of [
    { palette_min: 3, palette_max: 2 },
    { palette_max: 86 },
    { multi_max: 5 },
    { speed_min: 61, speed_max: 60 },
    { brightness_min: 61, brightness_max: 60 },
  ]) {
    const payload = structuredClone(backendContracts.responses.custom_catalogue);
    Object.assign(payload.models.H6199.limits, limits);
    expect(() => decodeCatalogue(payload)).toThrow();
  }
  const payload = structuredClone(backendContracts.responses.custom_catalogue);
  payload.models.H6199.effects[0].rate_min = 61;
  payload.models.H6199.effects[0].rate_max = 60;
  expect(() => decodeCatalogue(payload)).toThrow("rate limits are inverted");
  const slots = structuredClone(backendContracts.responses.custom_catalogue);
  Object.assign(slots.models.H6199, {
    diy_destination_min: 241,
    diy_destination_max: 240,
  });
  expect(() => decodeCatalogue(slots)).toThrow();
});

test("structural nine-colour imports and future catalogues do not widen shipped permission", () => {
  const payload = backendContracts.responses.custom_catalogue;
  const { H6179, H617A, H617E, H6199 } = payload.models;
  const future = { ...H6199, sku: "H9909", templates: [],
    limits: { ...H6199.limits, palette_max: 9 } };
  const decoded = decodeCatalogue({ ...payload, models: { H6179, H617A, H617E, H6199, H9909: future } });
  const raw = { kind: "palette_diy", model: "H6199", family: 0, variant: 0, speed: 50,
    palette: Array.from({ length: 9 }, () => [1, 2, 3]) };
  const imported = decodeEffectContent(raw);
  expect(imported).toEqual(raw);
  expect(effectContentEligible(imported, decoded.models.H6199, "H6199", 15)).toBe(false);
  expect(effectContentEligible(decodeEffectContent({ ...raw, model: "H9909" }), decoded.models.H9909, "H9909", 15)).toBe(true);
  for (const sku of ["H6179", "H617A", "H617E", "H6199"]) expect(decoded.models[sku].limits.palette_max).toBe(8);
  for (const kind of ["h617a_single", "h617a_multi", "palette_diy"]) {
    expect(() => decodeEffectContent({ ...raw, kind, effects: [{ family: 0, variant: 0 }],
      palette: Array.from({ length: 85 }, () => [1, 2, 3]) })).not.toThrow();
    expect(() => decodeEffectContent({ ...raw, kind, effects: [{ family: 0, variant: 0 }],
      palette: Array.from({ length: 86 }, () => [1, 2, 3]) })).toThrow();
  }
});

test("catalogue families require variations and the single-layer category", () => {
  const noVariations = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  noVariations.effects[0].variations = [];
  noVariations.models.H617A.effects[0].variations = [];
  expect(() => decodeCatalogue(noVariations)).toThrow(
    "custom-effect template has no variations",
  );

  const wrongCategory = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  wrongCategory.effects[0].category = "music";
  wrongCategory.models.H617A.effects[0].category = "music";
  expect(() => decodeCatalogue(wrongCategory)).toThrow(
    "category is invalid",
  );
});

test("H6102 uses physical paint, exact native templates and separate Single/Mixed rate bounds", () => {
  const catalogue = decodeCatalogue(backendContracts.responses.custom_catalogue).models.H6102;
  expect(catalogue.painted_addressing).toBe("physical_ic");
  const single = decodeEffectContent({kind: "h617a_single", family: 0, variant: 0, speed: 0, palette: [[1, 2, 3]]});
  const mixed = decodeEffectContent({kind: "h617a_multi", effects: [{family: 0, variant: 0}], speed: 0, palette: [[1, 2, 3]]});
  expect(effectContentEligible(single, catalogue, "H6102", 15)).toBe(false);
  expect(effectContentEligible(mixed, catalogue, "H6102", 15)).toBe(true);
  const native = catalogue.templates!.find(template => template.id === "template:native-diy:504")!;
  expect(effectContentEligible(native.content, catalogue, "H6102", 15)).toBe(true);
  expect(effectContentEligible(native.content, catalogue, "H617A", 15)).toBe(false);
});

test("release workflows remain bounded and unique without model-specific lists", () => {
  const payload = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  payload.models.H6199.workflows.push(
    structuredClone(payload.models.H6199.workflows[0]),
  );
  expect(() => decodeCatalogue(payload)).toThrow(
    "release workflows IDs must be unique",
  );
});

test("video setting capabilities are bounded and unique", () => {
  const duplicate = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  duplicate.models.H6199.video_settings[5] = "capture_region";
  expect(() => decodeCatalogue(duplicate)).toThrow(
    "video settings must be unique",
  );
});

test("catalogue model keys are dynamic and embedded models must agree", () => {
  const futureModel = structuredClone(
    backendContracts.responses.custom_catalogue.models.H6199,
  ) as unknown as {
    sku: string;
    templates: Array<{ content: Record<string, unknown> }>;
    workshop_templates: Array<{ content: { model: string } }>;
  };
  futureModel.sku = "H7000";
  for (const template of futureModel.templates) {
    if ("model" in template.content) {
      template.content.model = "H7000";
    }
  }
  for (const template of futureModel.workshop_templates) {
    template.content.model = "H7000";
  }
  const futurePayload = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  delete (futurePayload.models as Record<string, unknown>).H6199;
  (futurePayload.models as Record<string, unknown>).H7000 = futureModel;
  expect(decodeCatalogue(futurePayload).models.H7000.sku).toBe("H7000");

  const wrongSku = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  wrongSku.models.H6199.sku = "H617A";
  expect(() => decodeCatalogue(wrongSku)).toThrow(
    "catalogue model H6199 is keyed as H6199 but declares H617A",
  );

  const wrongTemplateModel = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  const workshopTemplates: WorkshopTemplate[] = [
    {
      id: "protocol-fixture",
      label: "Protocol fixture",
      content: structuredClone(
        backendContracts.content_samples.workshop,
      ) as WorkshopTemplate["content"],
    },
  ];
  workshopTemplates[0].content.model = "H6199";
  (
    wrongTemplateModel.models.H617A as {
      workshop_templates: WorkshopTemplate[];
    }
  ).workshop_templates = workshopTemplates;
  expect(() => decodeCatalogue(wrongTemplateModel)).toThrow(
    "content does not target H617A",
  );

  const invalidKey = structuredClone(
    backendContracts.responses.custom_catalogue,
  );
  (invalidKey.models as Record<string, unknown>)["x".repeat(256)] = structuredClone(
    invalidKey.models.H6199,
  );
  delete (invalidKey.models as Record<string, unknown>).H6199;
  expect(() => decodeCatalogue(invalidKey)).toThrow(
    "catalogue model key must contain 1 to 255 characters",
  );
});
