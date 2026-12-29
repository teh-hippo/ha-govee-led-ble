import { expect, test } from "vitest";

import {
  buildScenePreviewRequest,
  cloneSceneContent,
  initialSceneBrowserState,
  nativeSceneActions,
  sceneBrowserCategories,
  sceneBrowserEntries,
  sceneColours,
  sceneContentsEdited,
  sceneContentsNote,
  sceneContentWithColours,
  sceneHasParameterSurface,
  sceneKey,
  sceneSpeedOptions,
  visibleCategoryForBuiltin,
  visibleCategoryForCustom,
  type SceneContent,
} from "../../src/scene-browser-model";
import type {
  LibrarySummary,
  PaletteSceneContent,
  RGB,
  SceneCatalogue,
  SceneSummary,
} from "../../src/types";

const scene: SceneSummary = {
  scene_id: 1,
  effect_id: 2,
  category_id: 3,
  category: "Natural",
  display_name: "Glacier",
  selector_only: false,
  directions: [],
  parameter_kind: "layers",
  speed: { option_count: 3, option_labels: ["Slow", "Medium", "Fast"], default_index: 2 },
};

test("scene identity is stable", () => {
  expect(sceneKey(scene)).toBe("builtin:1:2");
});

test("a saved builtin previews its own unchanged speed, not the lamp default", () => {
  const content = { kind: "scene_builtin" as const, template: { scene_id: 1, effect_id: 2 }, speed_index: null };
  const state = {
    ...initialSceneBrowserState(),
    catalogue: { schema_version: 1, enabled: true, scenes: [scene], categories: [] },
    selectedScene: { ...scene, speed: { minimum: 1, maximum: 100, default_index: 70 } },
    selectedItem: {
      schema_version: 1, id: "copy", version: 1, updated_at: "", name: "Copy", content,
      content_hash: "", origin: { kind: "authored", source_id: null }, extensions: {},
    },
    content, name: "Copy", speedIndex: null,
  };
  expect(buildScenePreviewRequest(state, "custom:copy", true, true)).toEqual({ kind: "snapshot", name: "Copy", content });
});

test("speed glyphs retain clear accessible labels", () => {
  expect(sceneSpeedOptions(["Slow", "Medium", "Fast"], 2)).toEqual([
    { value: 0, label: "▸", ariaLabel: "Slow" },
    { value: 1, label: "▸▸", ariaLabel: "Medium" },
    {
      value: 2,
      label: "▸▸▸",
      ariaLabel: "Fast, catalogue default",
    },
  ]);
  expect(sceneSpeedOptions(["Slowest", "Slow", "Fast", "Fastest"], 0)[0].ariaLabel).toBe(
    "Slowest, catalogue default",
  );
});

test("native default actions use the shared Save, Reset, and Save As model", () => {
  expect(nativeSceneActions(true, true)).toEqual([
    { id: "save-as", label: "Save As", style: "secondary" },
    { id: "reset-default", label: "Reset", style: "secondary" },
    { id: "edit", label: "Edit", style: "secondary" },
    { id: "save-default", label: "Save", style: "primary" },
  ]);
  expect(nativeSceneActions(true, true, true)).toEqual([
    { id: "save-as", label: "Save As", style: "secondary" },
    {
      id: "reset-default",
      label: "Reset",
      style: "secondary",
      disabled: true,
    },
    { id: "edit", label: "Edit", style: "secondary" },
  ]);
  expect(nativeSceneActions(true, true).some((action) => action.label.includes("Saving"))).toBe(false);
  expect(nativeSceneActions(false, false, false, true)).toEqual([]);
  expect(nativeSceneActions(true, true, false, false, false)
    .map(action => action.id)).toEqual(["save-as", "reset-default", "save-default"]);
});

const paletteScene: SceneSummary = { ...scene, parameter_kind: "palette", speed: null };

test("palette inspection data does not create a parameter surface", () => {
  expect(sceneHasParameterSurface(paletteScene)).toBe(false);
  expect(sceneHasParameterSurface({ ...paletteScene, speed: scene.speed })).toBe(true);
});

test("scene content clones do not share editable colour arrays", () => {
  const content: PaletteSceneContent = {
    kind: "scene_palette",
    template: {
      scene_id: 1,
      effect_id: 2,
    },
    layout: 0,
    colour_stride: 3,
    unknown_flag: false,
    brightness_flag: true,
    steps: [{ value: 1, colour: [1, 2, 3], inline_colour: null, unknown_stride_tail: null }],
    palette: [[4, 5, 6]],
    speed_index: null,
    padding_len: 0,
  };
  const clone = cloneSceneContent(content);
  if (clone.kind !== "scene_palette") {
    throw new Error("palette scene clone changed kind");
  }

  clone.steps[0].colour[0] = 255;
  clone.palette[0][0] = 255;

  expect(content.steps[0].colour).toEqual([1, 2, 3]);
  expect(content.palette[0]).toEqual([4, 5, 6]);
});

test("scene categories and entries are derived without DOM state", () => {
  const catalogue: SceneCatalogue = {
    enabled: true,
    categories: [{ id: 3, name: "Natural" }],
    scenes: [scene],
  };
  const custom: LibrarySummary = {
    id: "custom-a",
    version: 1,
    updated_at: "2026-08-18T00:00:00Z",
    name: "Aurora custom",
    kind: "scene_palette",
    content_hash: "a".repeat(64),
    origin: { kind: "authored", source_id: null },
    template: {
      scene_id: 1,
      effect_id: 2,
    },
  };
  const state = { ...initialSceneBrowserState(), catalogue };

  expect(sceneBrowserCategories(catalogue, [custom]).map((category) => category.label)).toEqual([
    "All",
    "My Effects",
    "Natural",
  ]);
  expect(sceneBrowserEntries(state, [custom]).map((entry) => entry.label)).toEqual([
    "Aurora custom",
    "Glacier",
  ]);
});

test("restored selections move only to categories that contain them", () => {
  expect(visibleCategoryForBuiltin("all", scene)).toBe("all");
  expect(visibleCategoryForBuiltin(scene.category_id, scene)).toBe(scene.category_id);
  expect(visibleCategoryForBuiltin(9, scene)).toBe(scene.category_id);
  expect(visibleCategoryForCustom("all")).toBe("all");
  expect(visibleCategoryForCustom("custom")).toBe("custom");
  expect(visibleCategoryForCustom(scene.category_id)).toBe("custom");
});

test("preview requests use the current selection identity and editable speed", () => {
  const content: PaletteSceneContent = {
    kind: "scene_palette",
    template: {
      scene_id: 1,
      effect_id: 2,
    },
    layout: 0,
    colour_stride: 3,
    unknown_flag: false,
    brightness_flag: false,
    steps: [],
    palette: [],
    speed_index: null,
    padding_len: 0,
  };
  const state = {
    ...initialSceneBrowserState(),
    catalogue: {
      schema_version: 1,
      enabled: true,
      categories: [],
      scenes: [scene],
    },
    selectedScene: scene,
    content,
    name: "Editable",
    speedIndex: 1,
    editingCopy: true,
  };

  expect(buildScenePreviewRequest(state, sceneKey(scene), true, true)).toEqual({
    kind: "snapshot",
    name: "Editable",
    content: { ...content, speed_index: 1 },
  });
  expect(buildScenePreviewRequest(state, "builtin:other", true, true)).toBeUndefined();
  expect(
    buildScenePreviewRequest(
      {
        ...state,
        catalogue: { ...state.catalogue, enabled: false },
        editingCopy: false,
      },
      sceneKey(scene),
      true,
      true,
    ),
  ).toEqual({
    kind: "snapshot",
    name: "Editable",
    content: { ...content, speed_index: 1 },
  });
});

test("a scene's colours come from its palette or its steps, and other scenes say why they are closed", () => {
  const step = { colour: [9, 9, 9] as RGB, value: 1, inline_colour: null, unknown_stride_tail: null };
  const open = { ...paletteScene, palette: { fewest: 1, most: 7 } };
  const base: PaletteSceneContent = {
    kind: "scene_palette", template: { scene_id: 1, effect_id: 2 }, layout: 0, colour_stride: 3, brightness_flag: true,
    unknown_flag: false, steps: [step], palette: [[1, 2, 3]], speed_index: null, padding_len: 0,
  };
  const inline: PaletteSceneContent = {
    ...base, layout: 1, colour_stride: 5, palette: [], steps: [{ ...step, inline_colour: [4, 5, 6], unknown_stride_tail: 7 }],
  };
  expect(sceneHasParameterSurface(open)).toBe(true);
  expect(sceneColours(paletteScene, base)).toBeUndefined();
  expect(sceneColours(open, base)).toEqual([[1, 2, 3]]);
  expect(sceneColours(open, inline)).toEqual([[4, 5, 6]]);
  expect(sceneContentWithColours(base, [[7, 8, 9], [1, 1, 1]])).toEqual({ ...base, palette: [[7, 8, 9], [1, 1, 1]] });
  const recoloured = sceneContentWithColours(inline, [[7, 8, 9]]);
  expect(recoloured).toEqual({ ...inline, steps: [{ ...inline.steps[0], inline_colour: [7, 8, 9] }] });
  expect(sceneContentsEdited(recoloured, inline)).toBe(true);
  expect(sceneContentsEdited({ ...inline, speed_index: 2, colour_offset: 30 }, inline)).toBe(false);

  const closed: SceneContent = { kind: "scene_builtin", template: base.template, speed_index: null };
  expect(sceneContentsNote(open, base)).toBeUndefined();
  expect(sceneContentsNote({ ...paletteScene, selector_only: true }, closed)).toContain("stored in the light");
  expect(sceneContentsNote({ ...paletteScene, selector_only: false }, closed)).toContain("can't be edited yet");
});
