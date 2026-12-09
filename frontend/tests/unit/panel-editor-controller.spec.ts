import { expect, test, vi } from "vitest";
import { PanelEditorController } from "../../src/panel-editor-controller";
import { PanelModel } from "../../src/panel-model";
import { PanelPreviewController } from "../../src/panel-preview-controller";
import type { LivePreviewInteraction } from "../../src/live-preview-controller";
import { blankAdvancedContent } from "../../src/advanced-effect-model";
import { buildCustomEffectEntries } from "../../src/custom-effect-list";
import { blankCustomEffect } from "../../src/effect-editor-model";
import type { LibraryItem, MusicProfileContent } from "../../src/types";
import { device, painted, testCatalogue, installTestCatalogue, item, panelModal, panelControllerHarness } from "./panel-test-support";

function installFutureCatalogue(
  model: PanelModel,
  _model: string,
  musicSensitivityMaximum: number,
): void {
  const catalogue = structuredClone(testCatalogue());
  catalogue.music!.sensitivity_max = musicSensitivityMaximum;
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
  contentCommitted: (interaction: LivePreviewInteraction) => void = () => undefined,
): PanelEditorController {
  const modal = panelModal(model);
  return new PanelEditorController(model, preview, modal, {
    apiReady: () => true,
    selectItem: () => undefined,
    editorTransitionStarted: () => undefined,
    contentCommitted,
  });
}

test("painted light addressing uses the catalogue's painted count", () => {
  const catalogue = structuredClone(testCatalogue());
  catalogue.painted!.addressing = "lights";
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
    addressing: "lights",
  });
  controller.newEffect("painted");
  expect(model.content).toMatchObject({
    segments: Array.from({ length: 30 }, () => null),
    background: [255, 255, 255],
  });
  const fallback = blankCustomEffect("painted", catalogue);
  if (fallback.kind !== "painted") throw new Error("painted content changed kind");
  expect(fallback.segments).toHaveLength(15);
});

test("native static RGB uses the normal workspace without a DIY catalogue and saves only complete geometry", () => {
  const model = new PanelModel(() => undefined);
  const target = { ...device("static", "TEST"), segment_count: 7 };
  model.devices = [target];
  model.selectedDeviceId = target.config_entry_id;
  model.isAdmin = true;
  model.liveApplyEnabled = true;
  const contentCommitted = vi.fn();
  const controller = editor(model, undefined, contentCommitted);
  expect(model.customEffectCategoryAvailable("static")).toBe(true);
  expect(model.customEffectCategoryAvailable("single-layer")).toBe(true);
  controller.newCustomEffect("static");
  expect(model.content).toEqual({ kind: "static_rgb", rgb_scale: 100, segments: Array(7).fill([0, 0, 0]) });
  expect(model.editorAction("save")?.enabled).toBe(true);
  expect(contentCommitted).not.toHaveBeenCalled();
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
    { ...catalogue.palette!.effects[0], id: "fast", family: 1, rate_min: 80, rate_max: 90 },
  ];
  expect(blankCustomEffect("palette_combined", catalogue, 0, 0)).toMatchObject({
    kind: "palette_combined",
    speed: 12,
  });
  const controller = editor(model);
  const paintEntry = { kind: "paint", key: "template:paint", label: "Paint", category: "single-layer" } as const;
  const singleEntry = { kind: "single", key: "template:single:1:0", label: "Fast", category: "single-layer", family: 1, variant: 0 } as const;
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
  controller.openDefaultAvailableTemplate("single-layer", model.editorTransitionEpoch);
  expect(model.content).toMatchObject({ kind: "painted", brightness: 60, segments: Array(23).fill(null) });
  catalogue.custom_kinds = catalogue.custom_kinds.filter(kind => kind !== "painted");
  controller.openDefaultAvailableTemplate("single-layer", model.editorTransitionEpoch);
  expect(model.content).toMatchObject({ kind: "palette", family: 0, speed: 10 });
  controller.newEffect("painted");
  expect(model.content).toMatchObject({ segments: Array(23).fill(null) });
  expect(model.previewCapability).toBeUndefined();
  controller.updatePaintedContent({ brightness: 59 });
  controller.resetContent();
  expect(model.content).toMatchObject({ brightness: 60 });
  controller.selectSingleEffect("fast");
  expect(model.content).toMatchObject({ kind: "palette", family: 1, speed: 80 });
  expect(model.previewCapability).toBeUndefined();
  controller.selectSingleEffect("slow");
  expect(model.content).toMatchObject({ family: 0, speed: 10 });
  expect(model.previewCapability).toBeUndefined();
  controller.selectSingleEffect("paint");
  expect(model.content).toMatchObject({ kind: "painted", brightness: 60, speed: 30, segments: Array(23).fill(null) });
  expect(model.previewCapability).toBeUndefined();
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
  const preview = new PanelPreviewController(model);
  const scheduleEdited = vi.spyOn(preview, "scheduleEdited");
  const committed = vi.fn();
  const controller = editor(model, preview, committed);

  controller.paintColourChanged([12, 34, 56]);
  expect(controller.setSegmentColour(2, "changing")).toBe(true);
  expect(controller.setSegmentColour(2, "committed")).toBe(false);

  expect(scheduleEdited).toHaveBeenLastCalledWith(
    "committed",
    undefined,
  );
  expect(committed).toHaveBeenLastCalledWith("committed");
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
  const committed = vi.fn();
  const controller = editor(model, preview, committed);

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
  committed.mockClear();
  controller.resetContent();
  expect(scheduleEdited).toHaveBeenCalledWith("committed", undefined);
  expect(committed).toHaveBeenCalledWith("committed");
});

test.each([false, true])("actual music controller uses Bloom variant style %s through open/create/reset/mode change", (style) => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.customEffectCategory = "music";
  installTestCatalogue(model);
  const catalogue = model.modelCatalogue!;
  catalogue.music!.modes.unshift({id: "bloom", label: "Bloom"});
  catalogue.music!.settings.bloom = {
    available: true, style, calm_default: true, colour: true, evidence: "synthetic", palette_size: 7, parameters: {},
  };
  const preview = new PanelPreviewController(model);
  vi.spyOn(preview, "scheduleEdited");
  const controller = editor(model, preview);
  controller.openMusicTemplate("bloom", "Bloom");
  expect(model.content).toMatchObject({mode: "bloom", calm: style ? true : null});
  expect(model.previewCapability).toBeUndefined();
  controller.newCustomEffect("music");
  expect(model.content).toMatchObject({mode: "bloom", calm: style ? true : null});
  controller.musicModeChanged("rhythm");
  expect(model.content).toMatchObject({mode: "rhythm", calm: false});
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
  const committed = vi.fn();
  const controller = editor(model, preview, committed);

  controller.newCustomEffect("music");
  controller.musicModeChanged("rhythm");
  expect(model.resetDirty).toBe(true);
  scheduleEdited.mockClear();
  committed.mockClear();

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
  expect(committed).toHaveBeenCalledTimes(1);

  controller.resetContent();
  expect(scheduleEdited).toHaveBeenCalledTimes(1);
  expect(committed).toHaveBeenCalledTimes(1);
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
  const committed = vi.fn();
  const controller = editor(model, preview, committed);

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
  committed.mockClear();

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
  expect(committed).toHaveBeenCalledWith("committed");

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

test("Advanced waits for New or a saved effect instead of opening a redundant starter", () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [device("entry-a", "TEST-PAINT")];
  model.selectedDeviceId = "entry-a";
  installTestCatalogue(model);
  const controller = editor(model);
  const transitionEpoch = controller.beginTransition();

  controller.openDefaultAvailableTemplate("advanced", transitionEpoch);

  expect(model.name).toBe("");
  expect(model.editorSource.kind).toBe("none");
  expect(model.editorAction("cancel")?.visible).toBe(false);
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
