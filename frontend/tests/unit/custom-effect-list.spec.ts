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
