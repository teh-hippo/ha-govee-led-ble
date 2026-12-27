import { expect, test } from "vitest";
import { buildCustomEffectEntries, customEffectCategoryAvailable, type CustomEffectListContext } from "../../src/custom-effect-list";
import type { ModelEffectCatalogue } from "../../src/types";

function context(): CustomEffectListContext {
  const catalogue = {
    custom_kinds: ["layered"],
    layered: {
      templates: [
        { id: "template:layered:20", label: "Brilliant 1", category: "effects" },
        { id: "template:layered:5011", label: "Brilliant (gradual)", category: "advanced" },
      ],
    },
  } as unknown as ModelEffectCatalogue;
  return { catalogue, libraryItems: [] };
}

test("layered templates appear under the tab their category names", () => {
  const labels = (category: "single-layer" | "advanced") =>
    buildCustomEffectEntries(context(), category).filter(entry => entry.kind === "preset").map(entry => entry.label);

  expect(customEffectCategoryAvailable(context(), "single-layer")).toBe(true);
  expect(labels("single-layer")).toEqual(["Brilliant 1"]);
  expect(labels("advanced")).toEqual(["Brilliant (gradual)"]);
});

test("a drawing with numbered cells stays a drawing when the light has no per-bulb effects", () => {
  const catalogue = { custom_kinds: ["drawing"], drawing: { cells: 133 } } as unknown as ModelEffectCatalogue;
  const item = { id: "graffiti", name: "Graffiti", version: 1, kind: "drawing", category: "advanced" };
  const context = { catalogue, libraryItems: [item], compatibilities: { graffiti: { version: 1, state: "compatible" } } };
  const keys = (category: "static" | "advanced" | "my-effects") =>
    buildCustomEffectEntries(context as unknown as CustomEffectListContext, category).map(entry => entry.key);

  expect(keys("static")).toContain("draft:drawing:static");
  expect(keys("advanced")).toContain("draft:drawing:advanced");
  expect(keys("my-effects")).toEqual(["saved:graffiti"]);
});

test("GIF import is offered under Advanced only where the light can show one", () => {
  const offered = (catalogue: object) => {
    const context = { catalogue: catalogue as ModelEffectCatalogue, libraryItems: [] };
    return customEffectCategoryAvailable(context, "advanced") && buildCustomEffectEntries(context, "advanced").some(entry => entry.key === "draft:gif");
  };

  expect(offered({ custom_kinds: ["gif"], gif: { width: 20, height: 26 } })).toBe(true);
  expect(offered({ custom_kinds: [] })).toBe(false);
});
