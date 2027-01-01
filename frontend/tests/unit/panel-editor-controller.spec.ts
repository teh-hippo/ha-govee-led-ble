import { layerLimits } from "../advanced-content";
import type { LayerLimits } from "../../src/types";
import { chooseSpatial } from "../../src/spatial-editor";
import { expect, test, vi } from "vitest";
import type { EffectStudioApi } from "../../src/api";
import { PanelEditorController } from "../../src/panel-editor-controller";
import { PanelModel } from "../../src/panel-model";
import { PanelPreviewController } from "../../src/panel-preview-controller";
import { blankAdvancedContent } from "../advanced-content";
import { buildCustomEffectEntries, newEffectKindForCategory } from "../../src/custom-effect-list";
import {
  blankCustomEffect, cloneEditableEffect, isEditableEffectContent, normalisePaletteContent, paintedBackgroundBrightness, paletteBounds,
} from "../../src/effect-editor-model";
import { decodeEffectContent, decodeModelEffectCatalogue, effectContentToWire } from "../../src/validation";
import type { EffectContent, LibraryItem, MusicProfileContent, SceneGroupsContent } from "../../src/types";
import { device, painted, testCatalogue, installTestCatalogue, item, panelModal, panelControllerHarness } from "./panel-test-support";

test("scene compositions are authored, saved and reopened in group order", async () => {
  const model = new PanelModel(() => undefined);
  const selected = device("entry-a");
  const first = { scene_id: 10, effect_id: 2 };
  const second = { scene_id: 10, effect_id: 3 };
  const catalogue = {
    ...selected.catalogue,
    custom_kinds: ["scene_groups", "palette_combined"],
    scene_groups: {
      groups: [{ lights: 8, reversed: false }, { lights: 5, reversed: true }],
      scenes: [{ ...first, name: "Sunrise" }, { ...second, name: "Sunset" }],
      directions: ["Forward", "Reversed"],
      layout: { max_groups: 5, min_group_lights: 5, min_lights_to_split: 10 },
    },
  };
  selected.catalogue = decodeModelEffectCatalogue(catalogue);
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.customEffectCategory = "multi-layer";
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  const { controller, editorController } = panelControllerHarness(model);
  const content: SceneGroupsContent = { kind: "scene_groups", assignments: [second, first] };
  const saved = item(decodeEffectContent(effectContentToWire(content)));
  const createItem = vi.fn().mockResolvedValue(saved);
  controller.api = { createItem } as unknown as EffectStudioApi;

  expect(newEffectKindForCategory(model.customEffectListContext, "multi-layer")).toBe("palette_combined");
  const entry = buildCustomEffectEntries(model.customEffectListContext, "multi-layer").find(entry => entry.kind === "scene_groups");
  expect(entry).toBeDefined();
  await controller.selectCustomEffectEntry(entry!);
  expect(model.editorOwnedByActiveView).toBe(true);
  expect(model.templateSelection).toBe(entry?.key);
  expect(model.content).toEqual({ kind: "scene_groups", assignments: [null, null] });
  editorController.customContentChanged({ kind: "scene_groups", assignments: [second, null] });
  expect(await controller.save()).toBe(false);
  expect(await controller.saveAs("Incomplete")).toBe(false);
  expect(createItem).not.toHaveBeenCalled();

  editorController.customContentChanged(content);
  editorController.undo();
  expect(model.canSaveCurrentDraft).toBe(false);
  editorController.customContentChanged(content);
  expect(await controller.save()).toBe(true);
  expect(createItem).toHaveBeenCalledWith(expect.any(String), content, expect.any(Function), "entry-a");
  expect(model.content).toEqual(content);
  expect(model.content).not.toBe(saved.content);

  selected.effect_compatibilities[saved.id] = { state: "compatible", version: saved.version, reasons: [] };
  expect(buildCustomEffectEntries(model.customEffectListContext, "multi-layer").map(entry => entry.kind)).toEqual(["scene_groups", "saved"]);
  selected.catalogue = decodeModelEffectCatalogue({ ...catalogue, scene_groups: undefined, custom_kinds: [] });
  expect(buildCustomEffectEntries(model.customEffectListContext, "multi-layer")).toEqual([]);
  expect(model.canSaveCurrentDraft).toBe(false);
});

test("paired palette controls start with independent colours and accept a fixed-speed secondary palette", () => {
  const source = testCatalogue();
  const palette = source.palette!;
  palette.sections = { names: ["First", "Second"], effects: [palette.effects[0]], start_effect: 1 };
  palette.multi_max = 2;
  palette.effects = [{
    ...palette.effects[0], family: 113, secondary: [2, 8], secondary_default: "palette", secondary_label: "Secondary colours",
    rate_min: 50, rate_max: 50,
  }];
  palette.start_effect = 113;
  const catalogue = decodeModelEffectCatalogue(source);
  const paired = blankCustomEffect("palette_combined", catalogue);
  if (paired.kind !== "palette_combined") throw new Error("missing paired mode");
  expect(paired.effects).toHaveLength(2);
  expect([paired.speed, ...paired.effects.map(effect => effect.speed)]).toEqual(Array(3).fill(palette.effects[0].rate_default));
  paired.effects[0].palette![0][0] = 17;
  expect(paired.effects[1].palette![0][0]).not.toBe(17);
  const single = blankCustomEffect("palette", catalogue, 113);
  if (single.kind !== "palette") throw new Error("missing single mode");
  expect(single.speed).toBe(50);
  expect(single.secondary).toEqual(single.palette);
  expect(single.secondary).not.toBe(single.palette);
});

test.each([14, 17])("family %i fits a second colour only for style 1", family => {
  const source = testCatalogue();
  const palette = source.palette!;
  palette.default_palette = [[1, 2, 3]];
  palette.effects = [{
    ...palette.effects[0], family, palette_min: 1, palette_max: 8,
    styles: [{ id: "first", label: "First", style: 0 }, { id: "second", label: "Second", style: 1, palette_min: 2 }],
  }];
  const catalogue = decodeModelEffectCatalogue(source);
  for (const style of [0, 1]) {
    expect(paletteBounds(catalogue.palette!, [{ family, style }])).toEqual({ min: style + 1, max: 8 });
    expect(blankCustomEffect("palette", catalogue, family, style)).toMatchObject({
      palette: style ? [[1, 2, 3], [1, 2, 3]] : [[1, 2, 3]],
    });
  }
});

test("Star Flash starts with an independent blue secondary colour", () => {
  const source = testCatalogue();
  const palette = source.palette!;
  palette.effects = [{
    ...palette.effects[0], family: 16, secondary: [1, 1], secondary_default: [0, 0, 255], secondary_label: "Background",
  }];
  palette.start_effect = 16;
  const catalogue = decodeModelEffectCatalogue(source);
  const draft = blankCustomEffect("palette", catalogue, 16);
  expect(draft).toMatchObject({ secondary: [[0, 0, 255]] });
});

test("conditional settings and secondary colours follow the style and the setting they depend on", () => {
  const source = testCatalogue();
  const palette = source.palette!;
  palette.effects = [{
    ...palette.effects[0], family: 30, secondary: [1, 8], secondary_default: "palette", secondary_label: "Group 2 colors", secondary_styles: [1],
    secondary_when: { setting: "grouping", value: 2 },
    settings: [
      { name: "grouping", label: "Group Effect", min: 1, max: 2, default: 1, styles: [1] },
      { name: "second_start", label: "Group 2 Start", min: 0, max: 20, default: 0, styles: [1], when: { setting: "grouping", value: 2 } },
    ],
    styles: [{ id: "first", label: "First", style: 0 }, { id: "second", label: "Second", style: 1 }],
  }];
  const catalogue = decodeModelEffectCatalogue(source);
  const family = catalogue.palette!.effects[0];
  const draft = blankCustomEffect("palette", catalogue, 30, 1);
  if (draft.kind !== "palette") throw new Error("missing single mode");
  expect(draft.secondary).toBeUndefined();
  const grouped = normalisePaletteContent(family, { ...draft, grouping: 2, second_start: 4 } as typeof draft);
  expect(grouped).toMatchObject({ grouping: 2, second_start: 4, secondary: draft.palette });
  expect(normalisePaletteContent(family, { ...grouped, grouping: 1 } as typeof draft)).not.toHaveProperty("second_start");
  const other = normalisePaletteContent(family, { ...grouped, style: 0 });
  expect(other).not.toHaveProperty("grouping");
  expect(other).not.toHaveProperty("secondary");
});

test("a setting with a colour minimum leaves fewer colours at its default", () => {
  const source = testCatalogue();
  const palette = source.palette!;
  palette.effects = [{
    ...palette.effects[0], family: 2,
    settings: [{ name: "portions", label: "Quantity of equal parts", min: 2, max: 10, default: 3, palette_min: 2 }],
  }];
  const catalogue = decodeModelEffectCatalogue(source);
  const family = catalogue.palette!.effects[0];
  const draft = blankCustomEffect("palette", catalogue, 2);
  if (draft.kind !== "palette") throw new Error("missing single mode");
  const two = { ...draft, palette: [[1, 2, 3], [4, 5, 6]], portions: 5 } as typeof draft;
  expect(normalisePaletteContent(family, two)).toMatchObject({ portions: 5 });
  expect(normalisePaletteContent(family, { ...two, palette: [[1, 2, 3]] })).not.toHaveProperty("portions");
});

test("an effect with its own starting colours uses them instead of the lamp palette", () => {
  const source = testCatalogue();
  const palette = source.palette!;
  palette.effects = [{ ...palette.effects[0], family: 10, palette_max: 3, palette_default: [[255, 0, 0], [0, 255, 0], [0, 0, 255]] }];
  const catalogue = decodeModelEffectCatalogue(source);
  expect(blankCustomEffect("palette", catalogue, 10)).toMatchObject({ palette: [[255, 0, 0], [0, 255, 0], [0, 0, 255]] });
});

test("family bounds survive decoding and intersect across selected effects", () => {
  const catalogue = structuredClone(testCatalogue());
  const palette = catalogue.palette!;
  const first = { ...palette.effects[0], family: 0, palette_max: 3 };
  const second = { ...first, family: 1, palette_min: 2, palette_max: 6 };
  palette.effects = [first, second];
  palette.default_palette = [[1, 2, 3]];
  const decoded = decodeModelEffectCatalogue(catalogue);
  expect(paletteBounds(decoded.palette!, [{ family: 0, style: 0 }, { family: 1, style: 0 }])).toEqual({ min: 2, max: 3 });
  expect(blankCustomEffect("palette", catalogue, 1)).toMatchObject({ palette: [[1, 2, 3], [1, 2, 3]] });
});

test("a setting keeps the styles that have it through decoding", () => {
  const source = testCatalogue();
  const palette = source.palette!;
  const direction = { name: "direction", label: "Direction", min: 1, max: 2, default: 2, options: ["Up", "Down"], styles: [2] };
  palette.effects = [{ ...palette.effects[0], family: 7, settings: [direction] }];
  expect(decodeModelEffectCatalogue(source).palette!.effects[0].settings).toEqual([direction]);
});

function installFutureCatalogue(
  model: PanelModel,
  _model: string,
  musicSensitivityMaximum: number,
): void {
  const catalogue = structuredClone(testCatalogue());
  catalogue.music!.sensitivity_max = musicSensitivityMaximum;
  catalogue.music!.sensitivity_start = musicSensitivityMaximum;
  model.devices = model.devices.length ? model.devices : [device("entry-a", _model)];
  for (const selected of model.devices) selected.catalogue = catalogue;
  model.selectedDeviceId = model.devices[0].config_entry_id;
}

function musicItem(content: MusicProfileContent): LibraryItem {
  return {
    schema_version: 1,
    id: "music-1",
    version: 2,
    updated_at: "2026-08-18T00:00:00Z",
    name: "Saved Reactive",
    content,
    content_hash: "music-hash",
    origin: { kind: "authored", source_id: null },
    extensions: {},
  };
}

function editor(
  model: PanelModel,
  preview = new PanelPreviewController(model),
): PanelEditorController {
  const modal = panelModal(model);
  return new PanelEditorController(model, preview, modal, {
    apiReady: () => true,
    selectItem: () => undefined,
  });
}

test("Undo restores the latest committed gesture locally and consumes the only step", () => {
  const model = new PanelModel(() => undefined);
  const preview = new PanelPreviewController(model);
  const schedule = vi.spyOn(preview, "scheduleEdited");
  const discard = vi.spyOn(preview, "discardDraftPreview");
  const finish = vi.spyOn(preview, "finish");
  const controller = editor(model, preview);
  model.patch({
    content: { ...painted(), speed: 10 },
    editorSource: { kind: "new", owner: { section: "custom", category: "static" } },
    liveApplyEnabled: true,
  });
  controller.updatePaintedContent({ speed: 20 }, "committed");
  controller.updatePaintedContent({ speed: 30 }, "changing");
  controller.updatePaintedContent({ speed: 40 }, "changing");
  controller.updatePaintedContent({ speed: 40 }, "committed");
  controller.updatePaintedContent({ speed: 40 }, "committed");

  schedule.mockClear();
  controller.undo();
  expect(model.content).toMatchObject({ speed: 20 });
  expect(model.liveApplyEnabled).toBe(true);
  expect(controller.canUndo).toBe(false);
  expect(discard).toHaveBeenCalledOnce();
  expect(finish).not.toHaveBeenCalled();
  expect(schedule).not.toHaveBeenCalled();
});

test("Undo history does not carry across editor replacements", () => {
  const model = new PanelModel(() => undefined);
  const controller = editor(model);
  const source = { kind: "new", owner: { section: "custom", category: "static" } } as const;
  model.patch({ content: painted(), name: "Initial", editorSource: source });
  controller.renameDraft("Edited", "changing");
  expect(controller.canUndo).toBe(false);
  controller.renameDraft("Edited", "committed");
  expect(controller.canUndo).toBe(true);

  model.patch({ name: "Replacement", editorSource: { ...source } });
  controller.undo();
  expect(model.name).toBe("Replacement");
  expect(controller.canUndo).toBe(false);
});

test("Drawing changes do not create a second Undo history", () => {
  const model = new PanelModel(() => undefined);
  const controller = editor(model);
  const content = {
    kind: "drawing", mode: "overlay", background: [0, 0, 0], brightness: 1, layers: [],
  } as const;
  model.patch({
    editorSource: { kind: "new", owner: { section: "custom", category: "static" } },
    content: { ...content, background: [0, 0, 0], layers: [] },
  });
  controller.customContentChanged({ ...content, background: [255, 0, 0], layers: [] });
  expect(controller.canUndo).toBe(false);
  controller.undo();
  expect(model.content).toMatchObject({ background: [255, 0, 0] });
});

test("direct accumulation presets are listed, decoded and remain editable in both presets", () => {
  const catalogue = structuredClone(testCatalogue());
  catalogue.painted = null;
  catalogue.palette = null;
  catalogue.layered = null;
  catalogue.custom_kinds = ["accumulation"];
  catalogue.accumulations = [
    { id: "template:native:0", label: "Accumulation 1", palette: [1, 8] as [number, number], speed: [1, 100] as [number, number], directions: [{ value: 1, label: "Clockwise" }, { value: 2, label: "Counterclockwise" }], content: { family: 948, return_flag: false } },
    { id: "template:native:1", label: "Accumulation 2", palette: [1, 8], speed: [1, 100], directions: [{ value: 1, label: "Clockwise" }, { value: 2, label: "Counterclockwise" }], content: { family: 948, return_flag: true } },
  ];
  catalogue.accumulation_start = "template:native:0";
  const decoded = decodeModelEffectCatalogue(catalogue);
  expect(buildCustomEffectEntries({ catalogue: decoded, libraryItems: [] }, "single-layer").map(item => item.key))
    .toEqual(["template:native:0", "template:native:1"]);
  for (const returning of [false, true]) {
    const raw = { kind: "accumulation", family: 3, speed: 50, direction: 1, return_flag: returning, palette: [[1, 2, 3]] };
    const content = decodeEffectContent(raw);
    expect(isEditableEffectContent(content)).toBe(true);
    if (!isEditableEffectContent(content)) throw new Error("not editable");
    const copy = cloneEditableEffect(content);
    expect(copy).toEqual(raw);
    expect(copy).not.toBe(content);
    if (copy.kind !== "accumulation") throw new Error("not accumulation");
    const model = new PanelModel(() => undefined);
    const target = device("direct", "TEST");
    target.catalogue = decoded;
    model.devices = [target];
    model.selectedDeviceId = target.config_entry_id;
    const controller = editor(model);
    controller.openEditableDraft("Accumulation", copy, "template:native:0", { section: "custom", category: "single-layer" }, false);
    controller.customContentChanged({ ...copy, speed: 100, direction: 2, palette: [[4, 5, 6]] }, "committed");
    expect(model.content).toMatchObject({ speed: 100, direction: 2, return_flag: returning, palette: [[4, 5, 6]] });
  }
});

test.each([["source_fade", "whole"], ["section_fade", "top"]])("%s opens a draft with a fixed target", async (kind, target) => {
  const lamp = device("fade", "TEST");
  const preset = { id: "template:test:fade", label: `${target} fade`, target, palette: [2, 8], speed: [1, 100], speed_start: 50, flow_rate: [0, 100], flow_rate_label: "Flow rate" };
  lamp.catalogue = decodeModelEffectCatalogue({
    ...testCatalogue(), painted: null, palette: null, layered: null, layer_limits: null, custom_kinds: [kind], fades: [preset], fade_start: preset.id,
  });
  const model = new PanelModel(() => undefined);
  model.devices = [lamp];
  model.selectedDeviceId = lamp.config_entry_id;
  const { controller, editorController } = panelControllerHarness(model);
  const content = decodeEffectContent({ kind, target, speed: 50, palette: [[255, 0, 0], [0, 0, 255]] });
  controller.api = { templateDefault: async () => ({ content, catalogue_content: content }) } as unknown as EffectStudioApi;
  const [entry] = buildCustomEffectEntries(model.customEffectListContext, "single-layer");
  expect(entry.key).toBe(preset.id);
  await controller.selectCustomEffectEntry(entry);
  const draft = model.content;
  if (draft.kind !== "source_fade" && draft.kind !== "section_fade") throw new Error("missing fade draft");
  editorController.customContentChanged({ ...draft, speed: 99, palette: [[1, 2, 3], [4, 5, 6]] });
  expect(model.content).toEqual({ kind, target, speed: 99, palette: [[1, 2, 3], [4, 5, 6]] });
  expect(lamp.catalogue.fades).toEqual([preset]);
});

test("fade drafts keep the direction, flow rate and gleam background", () => {
  const content = { kind: "section_fade", target: "cover", speed: 50, direction: "anticlockwise", background: [1, 1, 1], palette: [[1, 2, 3]] };
  expect(decodeEffectContent(content)).toEqual(content);
  expect(() => decodeEffectContent({ ...content, direction: 2 })).toThrow("fade direction");
  const top = { kind: "section_fade", target: "top_jump", speed: 50, direction: "turn_back", flow_rate: 10, palette: [[1, 2, 3]] };
  expect(decodeEffectContent(top)).toEqual(top);
  const combined = { ...top, side: { target: "meteor", speed: 25, colourful: true, palette: [[1, 2, 3], [4, 5, 6]] } };
  expect(decodeEffectContent(combined)).toEqual(combined);
  expect(() => decodeEffectContent({ ...combined, side: { ...combined.side, colourful: 1 } })).toThrow("fade colourful");
});

test("two-section templates keep independent palettes and save a disabled section", () => {
  const target = device("sections", "TEST");
  const layer = { effect: 4, speed: 50, palette: [[255, 0, 0]], parameter: 0, flag: 0, kelvin: 0, background: null };
  const content = { kind: "dual_section", family: 957, basic: false, first: layer, second: null };
  target.catalogue = decodeModelEffectCatalogue({
    ...testCatalogue(), custom_kinds: ["dual_section"], painted: null, palette: null, layered: null, layer_limits: null,
    dual_sections: [{ id: "template:test:0:1", label: "First Fade", speed: [1, 100], speed_label: "Speed", kelvin: [1000, 10000], palette: [1, 8], brightness: [1, 100], brightness_label: "Glow", content }],
    dual_section_start: "template:test:0:1", dual_section_first: "template:test:0:1", dual_section_second: "template:test:0:1",
    dual_section_names: { first: "Upper", second: "Lower", basic: "Linked", advanced: "Separate", none: "Unused" },
  });
  const model = new PanelModel(() => undefined);
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  const controller = editor(model);
  expect(buildCustomEffectEntries(model.customEffectListContext, "single-layer")).toMatchObject([{ label: "First Fade" }]);
  controller.newCustomEffect("single-layer");
  const draft = model.content;
  if (draft.kind !== "dual_section" || !draft.first) throw new Error("missing first section");
  draft.first.palette[0][0] = 42;
  expect(target.catalogue.dual_sections?.[0].content.first?.palette[0][0]).toBe(255);
  controller.customContentChanged({ ...draft, first: null, second: { ...draft.first, effect: 6 } });
  expect(decodeEffectContent(model.content)).toMatchObject({ first: null, second: { effect: 6, palette: [[42, 0, 0]] } });
});

test("matrix drafts separate advanced controls and reopen without losing false or numeric values", () => {
  const breathe = { kind: "spatial", motion: "breathe", speed: 0, palette: [[1, 2, 3]] };
  const ball = { ...breathe, motion: "bouncing_ball", speed: 1, background: [0, 0, 0], count: 3, trail: true };
  const basic = { label: "Breathe", speed: [0, 100], palette: [1, 8], advanced: false, options: {}, ranges: {}, labels: {} };
  const advanced = { ...basic, label: "Bouncing ball", speed: [1, 100], advanced: true, options: { count: [1, 2, 3] } };
  const source = { ...testCatalogue(), custom_kinds: ["spatial"], spatial: [breathe, ball],
    spatial_controls: { breathe: basic, bouncing_ball: advanced }, spatial_start: "breathe" };
  const catalogue = decodeModelEffectCatalogue(source);
  const context = { catalogue, libraryItems: [] };
  expect(buildCustomEffectEntries(context, "single-layer").map(entry => entry.label)).toEqual(["Breathe"]);
  expect(buildCustomEffectEntries(context, "advanced").map(entry => entry.label)).toEqual(["Bouncing ball"]);
  const saved = { ...ball, count: 1, trail: false };
  const reopened = decodeEffectContent(saved);
  if (reopened.kind !== "spatial") throw new Error("Expected spatial draft");
  expect(cloneEditableEffect(reopened)).toEqual(saved);
  for (const invalid of [{ count: null }, { speed: "1" }, { background: [0, 0] }, { palette: [[1, 2]] }]) {
    expect(() => decodeEffectContent({ ...saved, ...invalid })).toThrow();
  }
  expect(() => decodeModelEffectCatalogue({ ...source, spatial_controls: { breathe: basic,
    bouncing_ball: { ...advanced, options: { count: [1, 2, "3"] } } } })).toThrow();
});

test("choosing a direction brings the fields only that direction has", () => {
  const flow = { kind: "spatial" as const, motion: "flow", speed: 20, palette: [[1, 2, 3]] as [number, number, number][] };
  const defaults = [{ ...flow, speed: 50, direction: "up" }, { ...flow, speed: 50, direction: "line_2", count: 2, rebound: false }];
  const line = chooseSpatial({ ...flow, direction: "up" }, defaults, "direction", "line_2");
  expect(line).toEqual({ ...flow, direction: "line_2", count: 2, rebound: false });
  expect(chooseSpatial({ ...line, count: 4 }, defaults, "direction", "up")).toEqual({ ...flow, direction: "up" });
});

test("spatial drafts apply without asking for a number", async () => {
  const target = device("entry-a", "TEST");
  const base = { kind: "spatial", speed: 0, palette: [[1, 2, 3]] };
  const spatial = [
    { ...base, motion: "fade" },
    { ...base, motion: "scanning", direction: "anticlockwise", angle: 90, rebound: true },
    { ...base, motion: "scanning", direction: "clockwise", angle: 30, rebound: false },
    { ...base, motion: "breathe", count: 30, synchronised: true },
    { ...base, motion: "gradient_block", block_min: 2, count: 12 },
    { ...base, motion: "diffuse", count: 3, rebound: false },
    { ...base, motion: "gather", count: 1, rebound: true },
  ];
  target.catalogue = decodeModelEffectCatalogue({
    ...testCatalogue(), custom_kinds: ["spatial"], painted: null, palette: null, layered: null, layer_limits: null,
    spatial_start: "fade", spatial, spatial_controls: Object.fromEntries(spatial.map(item => [item.motion,
      { label: item.motion === "scanning" ? "Scanning" : item.motion, speed: [0, 100], palette: [1, 8], advanced: false, options: {}, ranges: {}, labels: {} }])),
  });
  expect(target.catalogue.spatial).toEqual(spatial);
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = true;
  model.section = "custom";
  model.customEffectCategory = "single-layer";
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  const { controller, editorController } = panelControllerHarness(model);
  const applySnapshot = vi.fn();
  controller.api = { applySnapshot, device: vi.fn().mockResolvedValue(target) } as unknown as EffectStudioApi;
  const entries = buildCustomEffectEntries(model.customEffectListContext, "single-layer");
  expect(entries.filter(entry => entry.label === "Scanning")).toHaveLength(1);
  await controller.selectCustomEffectEntry(entries.find(entry => entry.label === "Scanning")!);
  const draft = model.content;
  if (draft.kind !== "spatial" || draft.motion !== "scanning") throw new Error("Expected scanning draft");
  editorController.customContentChanged({ ...draft, angle: 360 });
  model.contentCompatibility = {
    deviceId: target.config_entry_id, content: model.content, result: { state: "compatible", reasons: [], version: 1 },
  };
  model.liveApplyEnabled = false;
  expect(await controller.applyCurrentDraft()).toBe(true);
  expect(applySnapshot).toHaveBeenCalledWith(target.config_entry_id, "Scanning", { ...spatial[1], angle: 360 }, undefined);
});

test("a lamp without editors offers no single-layer effects", async () => {
  const target = device("palette", "TEST");
  const model = new PanelModel(() => undefined);
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  target.catalogue = decodeModelEffectCatalogue({
    ...testCatalogue(), custom_kinds: [], painted: null, palette: null, layered: null, layer_limits: null, music: null,
  });
  expect(model.customEffectCategoryAvailable("single-layer")).toBe(false);
  expect(buildCustomEffectEntries(model.customEffectListContext, "single-layer")).toEqual([]);
});

test("paint uses the catalogue's light count", () => {
  const catalogue = structuredClone(testCatalogue());
  catalogue.painted!.count = 30;
  catalogue.painted!.background = [255, 255, 255];
  const model = new PanelModel(() => undefined);
  const target = device("lights", "TEST-LIGHTS");
  target.catalogue = catalogue;
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  const controller = editor(model);

  expect(blankCustomEffect("painted", catalogue, target.catalogue.painted!.count)).toMatchObject({
    kind: "painted",
    segments: Array.from({ length: 30 }, () => null),
    background: [255, 255, 255],
  });
  controller.newEffect("painted");
  expect(model.content).toMatchObject({
    segments: Array.from({ length: 30 }, () => null),
    background: [255, 255, 255],
  });
  const fallback = blankCustomEffect("painted", catalogue);
  if (fallback.kind !== "painted") throw new Error("painted content changed kind");
  expect(fallback.segments).toHaveLength(30);
});

test("native static RGB uses the normal workspace without a DIY catalogue and saves only complete geometry", () => {
  const model = new PanelModel(() => undefined);
  const target = { ...device("static", "TEST"), segment_count: 7 };
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  model.isAdmin = true;
  model.liveApplyEnabled = true;
  const controller = editor(model);
  expect(model.customEffectCategoryAvailable("static")).toBe(true);
  expect(model.customEffectCategoryAvailable("single-layer")).toBe(true);
  controller.newCustomEffect("static");
  expect(model.content).toEqual({ kind: "static_rgb", rgb_scale: 100, segments: Array(7).fill([0, 0, 0]) });
  expect(model.editorAction("save")?.enabled).toBe(true);
  model.liveApplyEnabled = false;
  model.paintColour = [200, 10, 0];
  controller.setSegmentColour(0, "committed");
  expect(model.previewCapability).toBeUndefined();
  expect(model.canSaveCurrentDraft).toBe(true);
  expect(model.content).toMatchObject({ segments: [[200, 10, 0], ...Array(6).fill([0, 0, 0])] });
  controller.fillStaticSegments(model.paintColour);
  expect(model.content).toEqual({ kind: "static_rgb", rgb_scale: 100, segments: Array(7).fill([200, 10, 0]) });
  expect(model.editorAction("save")?.enabled).toBe(true);
  controller.selectPaintOff();
  controller.setSegmentColour(0, "committed");
  expect(model.content).toMatchObject({ segments: [[0, 0, 0], ...Array(6).fill([200, 10, 0])] });
  expect(model.canSaveCurrentDraft).toBe(true);
  controller.fillStaticSegments(model.activePaintBrush);
  expect(model.content).toMatchObject({ segments: Array(7).fill([0, 0, 0]) });
  expect(model.canSaveCurrentDraft).toBe(true);
  controller.fillStaticSegments(null);
  expect(model.previewCapability).toBeUndefined();
  expect(model.canSaveCurrentDraft).toBe(false);
});

test("actual paint and single controller paths use target defaults on open, reset and mode changes", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  const target = device("restricted", "TEST");
  target.segment_count = 23;
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  installFutureCatalogue(model, target.model, 100);
  const catalogue = model.modelCatalogue!;
  catalogue.painted!.count = 23;
  catalogue.painted!.effects = [{ id: "clockwise", label: "Clockwise" }];
  catalogue.painted!.defaults = { effect: "clockwise", speed: 30, brightness: 60 };
  Object.assign(catalogue.painted!, { brightness_max: 60, speed_min: 30, speed_max: 60 });
  Object.assign(catalogue.palette!, { palette_min: 2, palette_max: 2 });
  catalogue.palette!.effects = [
    { ...catalogue.palette!.effects[0], id: "slow", family: 0, rate_min: 0, multi_rate_min: 12, rate_max: 10 },
    {
      ...catalogue.palette!.effects[0], id: "fast", family: 1, rate_min: 80, rate_max: 90,
      settings: [{ name: "quantity", label: "Quantity", min: 1, max: 10, default: 5 }],
    },
  ];
  expect(blankCustomEffect("palette_combined", catalogue, 0, 0)).toMatchObject({
    kind: "palette_combined",
    speed: 12,
  });
  const controller = editor(model);
  const paintEntry = { kind: "paint", key: "template:paint", label: "Paint", category: "single-layer" } as const;
  const singleEntry = { kind: "single", key: "template:single:1:0", label: "Fast", category: "single-layer", family: 1, style: 0 } as const;
  for (const entry of [paintEntry, singleEntry]) {
    controller.selectCustomEffectEntry(entry);
    expect(model.previewCapability).toBeUndefined();
    expect(model.content).toMatchObject(entry.kind === "paint" ? { brightness: 60 } : { family: 1, speed: 80 });
    if (entry.kind === "paint") {
      expect(model.content).toMatchObject({ segments: Array(23).fill(null) });
    }
    const initial = structuredClone(model.content);
    controller.resetContent();
    expect(model.content).toEqual(initial);
    expect(model.previewCapability).toBeUndefined();
  }
  controller.newEffect("painted");
  expect(model.content).toMatchObject({ segments: Array(23).fill(null) });
  expect(model.previewCapability).toBeUndefined();
  controller.updatePaintedContent({ brightness: 59 });
  controller.resetContent();
  expect(model.content).toMatchObject({ brightness: 60 });
  controller.selectSingleEffect("fast");
  expect(model.content).toMatchObject({ kind: "palette", family: 1, speed: 80 });
  expect(model.previewCapability).toBeUndefined();
  model.patch({ content: { ...model.content, quantity: 7 } as EffectContent });
  controller.selectSingleEffect("slow");
  expect(model.content).toMatchObject({ family: 0, speed: 10 });
  expect(model.content).not.toHaveProperty("quantity");
  expect(model.previewCapability).toBeUndefined();
  controller.selectSingleEffect("paint");
  expect(model.content).toMatchObject({ kind: "painted", brightness: 60, speed: 30, segments: Array(23).fill(null) });
  expect(model.previewCapability).toBeUndefined();
});

test("a newly picked effect starts at its own speed until the speed is changed", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  const target = device("strip", "TEST");
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  installFutureCatalogue(model, target.model, 100);
  const base = { ...model.modelCatalogue!.palette!.effects[0], rate_min: 1, rate_max: 100 };
  model.modelCatalogue!.palette!.effects = [
    { ...base, id: "fade", family: 0, rate_default: 50 },
    { ...base, id: "crossing", family: 1, rate_default: 100 },
  ];
  const controller = editor(model);
  controller.newEffect("palette");
  controller.selectSingleEffect("crossing");
  expect(model.content).toMatchObject({ family: 1, speed: 100 });
  controller.selectSingleEffect("fade");
  expect(model.content).toMatchObject({ family: 0, speed: 50 });
  model.patch({ content: { ...model.content, speed: 30 } as EffectContent });
  controller.selectSingleEffect("crossing");
  expect(model.content).toMatchObject({ family: 1, speed: 30 });
});

test("lazy presets are offered from the selected device catalogue", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  installTestCatalogue(model);
  const selected = device("ceiling", "TEST-NATIVE");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.section = "custom";
  const { editorController } = panelControllerHarness(model);
  model.modelCatalogue!.layered!.templates = [{
    id: "template:native-diy:501",
    label: "Native DIY 501",
    category: "advanced",
    settings: [],
  }];
  const entries = buildCustomEffectEntries(model.customEffectListContext, "all");
  expect(entries.map(entry => entry.key).sort()).toEqual([
    "template:music:energetic",
    "template:music:rhythm",
    "template:native-diy:501",
    "template:paint",
    "template:single:1:0",
  ]);
  expect(model.customEffectCategoryAvailable("single-layer")).toBe(true);
  expect(entries.find(entry => entry.kind === "preset")).toMatchObject({ key: "template:native-diy:501" });
  expect(editorController).toBeDefined();
});

test("installs saved content as an isolated editable baseline", () => {
  const model = new PanelModel(() => undefined);
  const controller = editor(model);
  const source = painted();
  model.sceneEditorOpen = true;

  expect(controller.applyLibraryItem(item(source))).toBe(true);
  expect(model.dirty).toBe(false);
  expect(model.sceneEditorOpen).toBe(false);

  if (model.content.kind !== "painted") {
    throw new Error("saved painted content changed kind");
  }
  model.content.segments[0] = [255, 0, 0];

  expect(source.segments[0]).toEqual([1, 2, 3]);
  expect(model.dirty).toBe(true);
});

test("paint editing applies colour and off as distinct draft states", () => {
  const model = new PanelModel(() => undefined);
  model.content = { kind: "painted", effect: "clockwise", speed: 50, brightness: 100, segments: Array<null>(15).fill(null) };
  const controller = editor(model);

  controller.paintColourChanged([12, 34, 56]);
  expect(controller.setSegmentColour(2, "committed")).toBe(true);
  expect(model.content).toMatchObject({
    kind: "painted",
    segments: expect.arrayContaining([[12, 34, 56]]),
  });
  expect(controller.setSegmentColour(2, "committed")).toBe(false);

  controller.selectPaintOff();
  controller.setSegmentColour(2, "committed");
  if (model.content.kind !== "painted") {
    throw new Error("paint content changed kind");
  }
  expect(model.content.segments[2]).toBeNull();

  controller.paintColourChanged([90, 80, 70]);
  controller.setSegmentColour(4, "committed");
  model.resetBaseline = {
    ...painted(),
    segments: Array.from({ length: 15 }, () => null),
  };
  controller.resetContent();
  if (model.content.kind !== "painted") {
    throw new Error("paint content changed kind");
  }
  expect(model.content.segments.every((segment) => segment === null)).toBe(true);
  expect(model.content).toMatchObject({
    kind: "painted",
    effect: "cycle",
    speed: 50,
    brightness: 100,
    segments: Array.from({ length: 15 }, () => null),
  });
});

test("paint gestures commit after their live segment update", () => {
  const model = new PanelModel(() => undefined);
  model.content = { kind: "painted", effect: "clockwise", speed: 50, brightness: 100, segments: Array<null>(15).fill(null) };
  const preview = new PanelPreviewController(model);
  const scheduleEdited = vi.spyOn(preview, "scheduleEdited");
  const controller = editor(model, preview);

  controller.paintColourChanged([12, 34, 56]);
  expect(controller.setSegmentColour(2, "changing")).toBe(true);
  expect(controller.setSegmentColour(2, "committed")).toBe(false);

  expect(scheduleEdited).toHaveBeenLastCalledWith(
    "committed",
    undefined,
  );
});

test("paint and single starters are editable drafts", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const controller = editor(model);

  controller.openEditableDraft(
    "Paint",
    painted(),
    "template:paint",
    { section: "custom", category: "single-layer" },
  );
  const templateEpoch = model.editorTransitionEpoch;
  expect(model.editorSource.kind).toBe("new");
  expect(model.dirty).toBe(false);
  expect(model.editorAction("cancel")?.visible).toBe(false);
  expect(model.editorAction("save")).toMatchObject({
    visible: true,
    enabled: true,
  });
  expect(model.editorAction("saveAs")?.visible).toBe(false);

  controller.updatePaintedContent({ speed: 75 }, "committed");
  expect(model.editorTransitionEpoch).toBe(templateEpoch);
  expect(model.name).toBe("Paint");
  expect(model.resetDirty).toBe(true);
  expect(model.editorAction("cancel")?.visible).toBe(false);

  controller.resetContent();
  expect(model.content).toEqual(painted());
  expect(model.name).toBe("Paint");
  expect(model.resetDirty).toBe(false);
});

test("explicit template selection previews once while automatic opening only populates the editor", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const preview = new PanelPreviewController(model);
  const schedule = vi.spyOn(preview, "scheduleTemplateSelection");
  const scheduleEdited = vi.spyOn(preview, "scheduleEdited");
  const controller = editor(model, preview);

  controller.openEditableDraft(
    "Paint",
    painted(),
    "template:paint",
    { section: "custom", category: "single-layer" },
    true,
  );
  expect(schedule).toHaveBeenCalledOnce();

  schedule.mockClear();
  const transitionEpoch = controller.beginSelectionTransition();
  controller.openEditableDraft(
    "Paint",
    painted(),
    "template:paint",
    { section: "custom", category: "single-layer" },
    false,
    transitionEpoch,
  );
  expect(schedule).not.toHaveBeenCalled();

  controller.updatePaintedContent({ speed: 80 }, "committed");
  scheduleEdited.mockClear();
  controller.resetContent();
  expect(scheduleEdited).toHaveBeenCalledWith("committed", undefined);
});

test.each([false, true])("actual music controller uses Bloom style %s through open/create/reset/mode change", (style) => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.customEffectCategory = "music";
  installTestCatalogue(model);
  const catalogue = model.modelCatalogue!;
  catalogue.music!.modes.unshift({id: "bloom", label: "Bloom"});
  catalogue.music!.start_mode = "bloom";
  catalogue.music!.settings.bloom = {
    available: true, ...(style ? { style_labels: ["Dynamic", "Soft"] as [string, string] } : {}), calm_default: true, starts_fixed: false, colour: true, colour_default: [255, 0, 0], palette_size: 7, parameters: {},
  };
  const preview = new PanelPreviewController(model);
  vi.spyOn(preview, "scheduleEdited");
  const controller = editor(model, preview);
  controller.openMusicTemplate("bloom", "Bloom");
  expect(model.content).toMatchObject({mode: "bloom", calm: style ? true : null});
  expect(model.previewCapability).toBeUndefined();
  controller.newCustomEffect("music");
  expect(model.content).toMatchObject({mode: "bloom", calm: style ? true : null});
  if (model.content.kind === "music") model.content.colour_target = "left";
  controller.musicModeChanged("rhythm");
  expect(model.content).toMatchObject({mode: "rhythm", calm: false});
  expect(model.content).not.toHaveProperty("colour_target");
  controller.resetContent();
  expect(model.content).toMatchObject({mode: "bloom", calm: style ? true : null});
  controller.musicModeChanged("rhythm");
  controller.musicModeChanged("bloom");
  expect(model.content).toMatchObject({mode: "bloom", calm: style ? true : null});
  expect(model.previewCapability).toBeUndefined();
});

test("Reactive Reset restores its baseline immediately and previews only once", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.customEffectCategory = "music";
  installTestCatalogue(model);
  const preview = new PanelPreviewController(model);
  const scheduleEdited = vi.spyOn(preview, "scheduleEdited");
  const controller = editor(model, preview);

  controller.newCustomEffect("music");
  controller.musicModeChanged("rhythm");
  expect(model.resetDirty).toBe(true);
  scheduleEdited.mockClear();

  controller.resetContent();
  expect(model.content).toMatchObject({
    kind: "music",
    mode: "energetic",
  });
  expect(model.resetDirty).toBe(false);
  expect(model.editorAction("reset")).toMatchObject({
    visible: false,
    enabled: false,
  });
  expect(scheduleEdited).toHaveBeenCalledTimes(1);
  expect(scheduleEdited).toHaveBeenCalledWith("committed", undefined);

  controller.resetContent();
  expect(scheduleEdited).toHaveBeenCalledTimes(1);
});

test("Reactive mode changes preserve common fields, identity, and generated names", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.customEffectCategory = "music";
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  const preview = new PanelPreviewController(model);
  const scheduleEdited = vi.spyOn(preview, "scheduleEdited");
  const controller = editor(model, preview);

  controller.newCustomEffect("music");
  controller.musicContentChanged({
    kind: "music",
    mode: "energetic",
    sensitivity: 61,
    colour: [1, 2, 3],
    calm: null,
    parameters: { point: 4, speed: 8 },
  });
  scheduleEdited.mockClear();

  controller.musicModeChanged("rhythm");
  expect(model.editorSource).toEqual({
    kind: "catalogue",
    owner: { section: "custom", category: "music" },
    selectionIdentity: "template:music:energetic",
    label: "Energetic",
  });
  expect(model.newCustomEffectSelected).toBe(false);
  expect(model.name).toBe("Energetic");
  expect(model.content).toEqual({
    kind: "music",
    mode: "rhythm",
    sensitivity: 61,
    colour: [1, 2, 3],
    calm: false,
    parameters: {},
  });
  expect(scheduleEdited).toHaveBeenCalledWith("committed", undefined);

  model.name = "My Reactive effect";
  controller.musicModeChanged("energetic");
  expect(model.name).toBe("My Reactive effect");

  const saved = musicItem({
    kind: "music",
    mode: "energetic",
    sensitivity: 72,
    colour: null,
    calm: null,
    parameters: { point: 5 },
  });
  controller.applyLibraryItem(saved);
  controller.musicModeChanged("rhythm");
  expect(model.editorSource).toMatchObject({
    kind: "saved",
    itemId: saved.id,
  });
  expect(model.dirty).toBe(true);
  expect(model.content).toMatchObject({
    mode: "rhythm",
    sensitivity: 72,
    colour: null,
    parameters: {},
  });
});

test.each([
  { passing: [] as string[], colour: null, calm: false },
  { passing: ["energetic", "rhythm"], colour: [1, 2, 3], calm: true },
])("Reactive mode changes keep what passes between $passing", ({ passing, colour, calm }) => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.customEffectCategory = "music";
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  const music = model.modelCatalogue!.music!;
  music.carry = { style: passing, colour_mode: passing, colour: passing };
  music.settings.energetic.style_labels = ["Dynamic", "Soft"];
  music.settings.rhythm.style_labels = ["Dynamic", "Soft"];
  const controller = editor(model);

  controller.newCustomEffect("music");
  controller.musicContentChanged({
    kind: "music", mode: "energetic", sensitivity: 42, colour: [1, 2, 3], calm: true, parameters: {},
  });
  controller.musicModeChanged("rhythm");
  expect(model.content).toMatchObject({ mode: "rhythm", sensitivity: 42, colour, calm });
});

test("A draft keeps its style and colour through an effect without them, and no other draft does", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.customEffectCategory = "music";
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  const music = model.modelCatalogue!.music!;
  music.settings.energetic.colour = false;
  music.settings.rhythm.calm_default = true;
  const controller = editor(model);

  controller.newCustomEffect("music");
  controller.musicContentChanged({
    kind: "music", mode: "rhythm", sensitivity: 42, colour: [1, 2, 3], calm: false, parameters: {},
  });
  controller.musicModeChanged("energetic");
  controller.musicModeChanged("rhythm");
  expect(model.content).toMatchObject({ sensitivity: 42, calm: false, colour: [1, 2, 3] });

  controller.newCustomEffect("music");
  controller.musicModeChanged("rhythm");
  expect(model.content).toMatchObject({ calm: true, colour: null });
});

test("Reset restores a new effect name and blank content", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [device("entry-a", "TEST-PAINT")];
  model.selectedDeviceId = "entry-a";
  installTestCatalogue(model);
  const controller = editor(model);

  controller.newEffect("layered");
  expect(model.editorSource.kind).toBe("new");
  expect(model.editorAction("cancel")?.visible).toBe(false);
  expect(model.editorAction("reset")).toMatchObject({
    visible: true,
    enabled: false,
  });
  expect(model.name).toBe("New Advanced effect");

  model.name = "My effect";
  const edited = blankAdvancedContent();
  edited.layers[0].priority = 4;
  controller.advancedContentChanged(edited, "committed");
  expect(model.editorAction("reset")?.enabled).toBe(true);

  controller.resetContent();
  expect(model.name).toBe("New Advanced effect");
  expect(model.content).toEqual(blankAdvancedContent());
  expect(model.editorAction("reset")?.enabled).toBe(false);
});

test("layered scene Reset retains its name", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [device("entry-a", "TEST-PAINT")];
  model.selectedDeviceId = "entry-a";
  installTestCatalogue(model);
  const controller = editor(model);

  const scene = {
    kind: "scene_layered" as const,
    template: {
      scene_id: 1,
      effect_id: 2,
    },
    layers: blankAdvancedContent().layers,
    speed_index: null,
    padding_len: 0,
  };
  controller.openSceneEditor({
    content: scene,
    config_entry_id: "entry-a",
    name: "Scene heading",
  });
  const editedScene = blankAdvancedContent();
  editedScene.layers[0].priority = 5;
  controller.advancedContentChanged(editedScene, "committed");
  controller.resetContent();

  expect(model.name).toBe("Scene heading");
  expect(model.content).toEqual(scene);
});

test("music profile defaults come from the device catalogue", () => {
  const selected = device("entry-a", "TEST");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.customEffectCategory = "music";
  installFutureCatalogue(model, selected.model, 87);
  const controller = editor(model);

  controller.newCustomEffect("music");
  expect(model.content).toMatchObject({
    kind: "music",
    sensitivity: 87,
  });
});

test("paint offers background brightness from the lamp's catalogue, even for designs saved without it", () => {
  const catalogue = testCatalogue();
  const saved = { ...painted() };
  delete saved.background_brightness;
  expect(paintedBackgroundBrightness(saved, catalogue)).toBeUndefined();
  Object.assign(catalogue.painted!, { background_brightness_min: 1, background_brightness_max: 100 });
  catalogue.painted!.defaults.background_brightness = 100;
  expect(paintedBackgroundBrightness(saved, catalogue)).toBe(100);
  expect(paintedBackgroundBrightness({ ...saved, background_brightness: 40 }, catalogue)).toBe(40);
});

test("nothing selected never counts as a draft of the wrong size", () => {
  const model = new PanelModel(() => undefined);
  const selected = device("entry-a");
  selected.catalogue.painted = { ...selected.catalogue.painted!, count: selected.segment_count + 1 };
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  expect(model.compatibilityNotice).toBeUndefined();
});

test("a catalogue that leaves out a lamp's starting value or menu is refused", () => {
  for (const [part, key] of [
    ["music", "start_mode"], ["palette", "start_effect"], ["layer_limits", "brightness_orders"], ["layer_limits", "movement_directions"],
  ] as const) {
    const source = testCatalogue();
    delete (source[part] as unknown as Record<string, unknown>)[key];
    expect(() => decodeModelEffectCatalogue(source), key).toThrow(key);
  }
  const source = testCatalogue();
  delete (source.palette!.effects[0] as { start_style?: number }).start_style;
  expect(() => decodeModelEffectCatalogue(source)).toThrow("start_style");
  for (const key of ["brightness_types", "distributions"] as const) {
    const limited = { ...testCatalogue(), layer_limits: layerLimits() };
    delete (limited.layer_limits as Partial<LayerLimits>)[key];
    expect(() => decodeModelEffectCatalogue(limited), key).toThrow(key);
  }
  expect(() => decodeModelEffectCatalogue({ ...testCatalogue(), brush_colour: undefined })).toThrow("brush_colour");
  expect(() => decodeModelEffectCatalogue({ ...testCatalogue(), grouped_positions: 10 })).toThrow("bulbs");
  const music = testCatalogue();
  delete music.music!.settings.energetic.colour_default;
  expect(() => decodeModelEffectCatalogue(music)).toThrow("colour_default");
});

test("new designs start on the lamp's effect, style and dual section rather than the first listed", () => {
  const catalogue = testCatalogue();
  const first = catalogue.palette!.effects[0];
  catalogue.palette!.effects = [first, {
    ...first, id: "second", family: 9, start_style: 4,
    styles: [{ id: "a", label: "A", style: 3 }, { id: "b", label: "B", style: 4 }],
  }];
  catalogue.palette!.start_effect = 9;
  expect(blankCustomEffect("palette", catalogue)).toMatchObject({ family: 9, style: 4 });
});
