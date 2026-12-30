import { expect, test, vi } from "vitest";
import type { EffectStudioApi } from "../../src/api";
import { PanelController } from "../../src/panel-controller";
import { PanelEditorController } from "../../src/panel-editor-controller";
import { PanelModel } from "../../src/panel-model";
import { decodeDeviceLiveState } from "../../src/validation";
import { PanelPreviewController } from "../../src/panel-preview-controller";
import { activeStudioContext, editorDevicePath, synchroniseDeviceSelect } from "../../src/studio-navigation";
import { blankPainted } from "../../src/effect-editor-model";
import { blankAdvancedContent } from "../advanced-content";
import type { CatalogueTemplateDefaultDetail, DeviceCapabilities, DeviceLiveState, EffectCompatibility, LibraryItem, PaletteContent } from "../../src/types";
import { device, painted, videoProfile, installTestCatalogue, item, panelModal, installFlowCatalogue, panelControllerHarness } from "./panel-test-support";

function templateDefaultDetail(
  templateId: string,
  model: string = "TEST-DEST",
): CatalogueTemplateDefaultDetail {
  const content =
    templateId.startsWith("template:video:")
      ? videoProfile(model, templateId.endsWith(":game") ? "game" : "movie")
      : templateId.startsWith("template:music:")
        ? {
            kind: "music" as const,
            mode: templateId.slice("template:music:".length),
            sensitivity: model === "TEST-DEST" ? 100 : 99,
            colour: null,
            calm: null,
            parameters: {},
          }
        : model === "TEST-DEST"
          ? {
              kind: "palette" as const,
              family: 1,
              style: 0,
              speed: 50,
              palette: [[255, 0, 0] as [number, number, number]],
            }
          : blankPainted();
  return {
    template_id: templateId,
    content,
    catalogue_content: content,
    has_default: false,
  };
}

function flowCatalogueModel(selected: DeviceCapabilities): PanelModel {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.section = "scenes";
  model.userState = {
    owner_id: "user-a",
    recent_colours: [],
    selected_config_entry_id: selected.config_entry_id,
    navigation: { section: "scenes" },
  };
  installFlowCatalogue(model);
  return model;
}

test("draft eligibility coalesces changes and never publishes an old recipient's result", async () => {
  let publish!: () => void;
  const published = new Promise<void>(resolve => {publish = resolve;});
  const model = new PanelModel(() => {
    if (model.contentCompatibility?.deviceId === "entry-b") publish();
  });
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.devices = ["entry-a", "entry-b"].map(id => ({
    ...device(id, "TEST-DEST"), effect_compatibilities: {},
  }));
  model.selectedDeviceId = "entry-a";
  installTestCatalogue(model);
  const {controller, editorController} = panelControllerHarness(model);
  editorController.newEffect("palette");
  let finishFirst!: (value: unknown) => void;
  let finishSecond!: (value: unknown) => void;
  let enteredSecond!: () => void;
  const entered = new Promise<void>(resolve => {enteredSecond = resolve;});
  const first = new Promise(resolve => {finishFirst = resolve;});
  const second = new Promise(resolve => {finishSecond = resolve;});
  const resolveContent = vi.fn()
    .mockReturnValueOnce(first)
    .mockImplementationOnce(() => {enteredSecond(); return second;});
  controller.api = {contentCompatibility: resolveContent} as unknown as EffectStudioApi;
  controller.refreshContentCompatibility();
  model.content = {...model.content, speed: 21} as PaletteContent;
  controller.refreshContentCompatibility();
  model.selectedDeviceId = "entry-b";
  controller.refreshContentCompatibility();
  expect(resolveContent).toHaveBeenCalledTimes(1);
  finishFirst({state: "compatible", reasons: []});
  await entered;
  expect(model.contentCompatibility).toBeUndefined();
  expect(resolveContent).toHaveBeenLastCalledWith("entry-b", model.content);
  finishSecond({state: "incompatible", reasons: ["Target palette limit"]});
  await published;
  expect(model.previewCapability).toBe("unsupported");
  expect(model.compatibilityNotice).toBe("Target palette limit");
});

test("opening an editor during device selection keeps the subscription and newer scene groups", async () => {
  const model = new PanelModel(() => undefined);
  const selected = device("entry-a");
  model.devices = [selected];
  model.liveApplyEnabled = false;
  const { controller, editorController } = panelControllerHarness(model);
  let finish!: (result: DeviceCapabilities) => void;
  const pending = new Promise<DeviceCapabilities>(resolve => { finish = resolve; });
  const refresh = vi.fn().mockReturnValue(pending);
  const subscribeDevice = vi.fn().mockResolvedValue(() => undefined);
  controller.api = { device: refresh, subscribeDevice, updateUserState: vi.fn() } as unknown as EffectStudioApi;
  try {
    const changing = controller.deviceChanged(selected.config_entry_id);
    await vi.waitFor(() => expect(refresh).toHaveBeenCalledOnce());
    editorController.newCustomEffect("static");
    const groups = {
      groups: [{ lights: 5, reversed: false }], scenes: [], directions: ["Forward", "Reversed"] as [string, string], layout: { max_groups: 2, min_group_lights: 5, min_lights_to_split: 10 },
    };
    controller.sceneGroupsChanged(selected.config_entry_id, groups);
    finish({ ...selected, light_count: 15 });
    await changing;
    expect(subscribeDevice).toHaveBeenCalledOnce();
    expect(model.selectedDevice?.light_count).toBe(15);
    expect(model.modelCatalogue?.scene_groups).toEqual(groups);
    expect(model.content.kind).toBe("static_rgb");
  } finally {
    controller.disconnect();
  }
});

test("count refreshes survive editor transitions, ignore superseded replies and retry unchanged reports", async () => {
  const model = new PanelModel(() => undefined);
  const selected = device("entry-a");
  model.devices = [selected];
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  const { controller, editorController } = panelControllerHarness(model);
  let publish!: (state: DeviceLiveState) => void;
  const report = vi.fn();
  model.setErrorHandler(report);
  let finish!: (device: DeviceCapabilities) => void;
  const first = new Promise<DeviceCapabilities>(resolve => { finish = resolve; });
  const latest = { ...selected, segment_count: 9, light_count: 27 };
  const refresh = vi.fn().mockResolvedValueOnce(selected).mockReturnValueOnce(first)
    .mockRejectedValueOnce(new Error("unavailable")).mockResolvedValueOnce(latest);
  controller.api = {
    device: refresh,
    subscribeDevice: vi.fn(async (_id: string, callback: typeof publish) => {
      publish = callback;
      return () => undefined;
    }),
    updateUserState: vi.fn(),
  } as unknown as EffectStudioApi;
  try {
    await controller.deviceChanged(selected.config_entry_id);
    editorController.newCustomEffect("static");
    expect(model.canSaveCurrentDraft).toBe(true);
    publish({ ...selected, segment_count: 9 });
    expect(model.canSaveCurrentDraft).toBe(false);
    expect(await controller.saveAs("old draft")).toBe(false);
    publish(latest);
    await vi.waitFor(() => expect(report).toHaveBeenCalledWith(expect.stringContaining("unavailable"), expect.anything()));
    publish(latest);
    editorController.beginTransition();
    await vi.waitFor(() => expect(model.canControlSelectedDevice).toBe(true));
    finish({ ...selected, segment_count: 9 });
    await first;
    expect(model.selectedDevice?.light_count).toBe(27);
    expect(model.canSaveCurrentDraft).toBe(false);
    editorController.newCustomEffect("static");
    expect(model.canSaveCurrentDraft).toBe(true);
    expect(refresh).toHaveBeenCalledTimes(4);
    const catalogue = { ...latest.catalogue, custom_kinds: [] };
    refresh.mockResolvedValueOnce({ ...latest, catalogue });
    publish(decodeDeviceLiveState({ ...latest, capabilities_changed: true }));
    expect(model.canControlSelectedDevice).toBe(false);
    await vi.waitFor(() => expect(model.selectedDevice?.catalogue).toBe(catalogue));
    expect(model.canControlSelectedDevice).toBe(true);
  } finally {
    controller.disconnect();
  }
});

test("Live sends complete scene groups without a destination and geometry updates invalidate pending validation", async () => {
  const model = new PanelModel(() => controller?.refreshContentCompatibility());
  const selected = device("entry-a");
  const scene = { scene_id: 1, effect_id: 2 };
  const spec = {
    groups: [{ lights: 4, reversed: false }, { lights: 5, reversed: true }],
    scenes: [{ ...scene, name: "Colour" }, { ...scene, effect_id: 3, name: "Rainbow" }],
    directions: ["Forward", "Reversed"] as [string, string],
    layout: { max_groups: 5, min_group_lights: 5, min_lights_to_split: 10 },
  };
  selected.catalogue.custom_kinds.push("scene_groups");
  selected.catalogue.scene_groups = spec;
  model.devices = [selected];
  const harness = panelControllerHarness(model);
  const controller = harness.controller;
  model.liveApplyEnabled = true;
  const previewSnapshot = vi.fn().mockResolvedValue(undefined);
  let publish!: (state: DeviceLiveState) => void;
  let complete!: (result: EffectCompatibility) => void;
  const validate = vi.fn()
    .mockResolvedValueOnce({ state: "compatible", reasons: [], version: 0 })
    .mockReturnValueOnce(new Promise<EffectCompatibility>(resolve => { complete = resolve; }))
    .mockResolvedValue({ state: "compatible", reasons: [], version: 0 });
  controller.api = {
    subscribeDevice: vi.fn(async (_id: string, callback: typeof publish) => {
      publish = callback;
      return () => undefined;
    }),
    updateUserState: vi.fn(),
    contentCompatibility: validate,
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    releasePreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  try {
    await controller.deviceChanged(selected.config_entry_id);
    model.section = "custom";
    model.customEffectCategory = "multi-layer";
    harness.editorController.newEffect("scene_groups");
    await harness.preview.waitForRelease();
    harness.editorController.customContentChanged({ kind: "scene_groups", assignments: [scene, null] });
    expect(validate).not.toHaveBeenCalled();
    const content = { kind: "scene_groups" as const, assignments: [scene, scene] };
    harness.editorController.customContentChanged(content);
    await vi.waitFor(() =>
      expect(previewSnapshot).toHaveBeenCalledWith(expect.any(String), expect.any(Number), selected.config_entry_id, expect.any(String), content, undefined),
    );
    harness.editorController.customContentChanged({ ...content, assignments: [scene, { ...scene, effect_id: 3 }] });
    expect(validate).toHaveBeenCalledTimes(2);
    publish({ ...selected, scene_groups: { ...spec, groups: spec.groups.slice(0, 1) } });
    complete({ state: "compatible", reasons: [], version: 0 });
    await Promise.resolve();
    expect(model.compatibilityNotice).toMatch(/different number of scene groups/);
    expect(model.canApplyCurrentContent).toBe(false);
    expect(model.contentCompatibility).toBeUndefined();
    expect(model.canSaveCurrentDraft).toBe(false);

    publish({ ...selected, scene_groups: spec });
    await vi.waitFor(() => expect(model.canApplyCurrentContent).toBe(true));
    expect(validate).toHaveBeenCalledTimes(3);
    expect(previewSnapshot).toHaveBeenCalledTimes(1);
    publish({ ...selected, scene_groups: null });
    expect(model.customEffectKindAvailable("scene_groups")).toBe(false);
    expect(model.canApplyCurrentContent).toBe(false);
  } finally {
    controller.disconnect();
  }
});

test.each(["cancel", "subscribe", "remember"])("a superseded device transition stops after %s", async (pause) => {
  const model = new PanelModel(() => undefined);
  model.devices = ["entry-a", "entry-b", "entry-c"].map(id => device(id, "TEST-DEST"));
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = false;
  const preview = new PanelPreviewController(model);
  const modal = panelModal(model);
  const editor = new PanelEditorController(model, preview, modal, {
    apiReady: () => true, selectItem: () => undefined,
  });
  const replacePath = vi.fn();
  const controller = new PanelController(model, editor, preview, modal, {
    connected: () => true, pathname: () => "/ha-govee-led-ble", replacePath,
  });
  let release!: () => void;
  const blocked = new Promise<void>(resolve => { release = resolve; });
  let entered!: () => void;
  const waiting = new Promise<void>(resolve => { entered = resolve; });
  const wait = async () => { entered(); await blocked; };
  const unsubscribeB = vi.fn();
  const unsubscribeC = vi.fn();
  vi.spyOn(preview, "waitForRelease").mockImplementationOnce(async () => {
    if (pause === "cancel") await wait();
  });
  const subscribeDevice = vi.fn(async id => {
    if (pause === "subscribe" && id === "entry-b") await wait();
    return id === "entry-b" ? unsubscribeB : unsubscribeC;
  });
  const updateUserState = vi.fn(async (id, navigation) => {
    if (pause === "remember" && id === "entry-b") await wait();
    return { owner_id: "user", recent_colours: [], selected_config_entry_id: id, navigation };
  });
  controller.api = { subscribeDevice, updateUserState } as unknown as EffectStudioApi;
  try {
    const toB = controller.deviceChanged("entry-b");
    await waiting;
    await controller.deviceChanged("entry-c");
    release();
    await toB;
    expect(model.selectedDeviceId).toBe("entry-c");
    expect(replacePath).toHaveBeenLastCalledWith(editorDevicePath("entry-c"));
    expect(model.userState?.selected_config_entry_id).toBe("entry-c");
    expect(subscribeDevice.mock.calls.filter(([id]) => id === "entry-c")).toHaveLength(1);
    expect(unsubscribeC).not.toHaveBeenCalled();
  } finally {
    release();
    controller.disconnect();
  }
});

test("subscription failure aborts armed transitions and overwrite confirmation", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.editorSource = {
    kind: "new",
    owner: { section: "custom", category: "advanced" },
  };
  model.name = "Draft";
  model.content = blankAdvancedContent();
  model.resetBaseline = blankAdvancedContent();
  model.resetNameBaseline = "New Advanced effect";
  const { controller, modal } = panelControllerHarness(model);
  const execute = vi.fn();
  await controller.requestTransition(execute);
  const overwrite = modal.requestOverwrite("Existing");

  controller.stateUpdatesFailed(new Error("Connection lost."));
  await expect(overwrite).resolves.toBe(false);
  modal.closeError();
  await controller.declinePendingTransition();

  expect(execute).not.toHaveBeenCalled();
  expect(model.pendingTransitionDialog).toBeUndefined();
});

test("remembered categories resolve against visible navigation in display order", () => {
  const model = new PanelModel(() => undefined);
  vi.spyOn(model, "customEffectCategoryAvailable").mockImplementation(category => category === "music" || category === "advanced");
  expect(model.resolveCustomCategory("all")).toBe("music");
  expect(model.resolveCustomCategory("my-effects")).toBe("music");
  expect(model.resolveCustomCategory("single-layer")).toBe("music");
  expect(model.resolveCustomCategory("advanced")).toBe("advanced");
});

test("opening the layered editor transfers scene-work ownership", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.sceneWorkDirty = true;
  const selected = device("entry-a", "TEST-PAINT");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  const { controller } = panelControllerHarness(model);
  const scene = {
    kind: "scene_layered" as const,
    template: {
      scene_id: 1,
      effect_id: 2,
    },
    layers: blankAdvancedContent().layers ,
    speed_index: null,
    padding_len: 0,
  };

  await controller.openSceneEditor({
    content: scene,
    config_entry_id: selected.config_entry_id,
    name: "Layered scene",
  });
  await controller.declinePendingTransition();

  expect(model.sceneEditorOpen).toBe(true);
  expect(model.sceneWorkDirty).toBe(false);
  expect(model.editorSource.kind).toBe("scene");
});

test("category transitions stay blank without a matching active item", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.section = "video";
  installTestCatalogue(model);
  selected.catalogue.custom_kinds = ["palette", "layered"];
  const { controller, editorController, preview } = panelControllerHarness(model);
  const templatePreview = vi.spyOn(preview, "scheduleTemplateSelection");

  const videoEpoch = editorController.beginSelectionTransition();
  editorController.openEditableTemplate(
    "Movie",
    videoProfile(selected.model, "movie"),
    "template:video:movie",
    { section: "video" },
    false,
    videoEpoch,
  );
  expect(model.editorOwnedByActiveView).toBe(true);
  expect(templatePreview).not.toHaveBeenCalled();

  await controller.selectSection("custom", "single-layer");
  expect(model.name).toBe("");
  expect(model.editorSource.kind).toBe("none");
  expect(templatePreview).not.toHaveBeenCalled();

  await controller.selectSection("custom", "music");
  expect(model.editorSource.kind).toBe("none");
  expect(model.name).toBe("");
  expect(model.content.kind).not.toBe("palette");

  editorController.openMusicTemplate("energetic", "Energetic");
  expect(model.editorAction("cancel")?.visible).toBe(false);
  editorController.openMusicTemplate("rhythm", "Rhythm");
  expect(model.editorAction("cancel")?.visible).toBe(false);

  await controller.selectSection("video");
  expect(model.name).toBe("");
  await controller.selectSection("custom", "music");
  expect(model.editorSource.kind).toBe("none");
  await controller.selectSection("custom", "single-layer");
  expect(model.name).toBe("");
  await controller.selectSection("video");
  expect(model.name).toBe("");
});

test("navigation does not request device refreshes", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const selected = device("entry-a", "TEST-DEST");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  const { controller } = panelControllerHarness(model);
  const deviceRefresh = vi.fn();
  controller.api = {
    device: deviceRefresh,
    updateUserState: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;

  await controller.selectSection("video");
  await controller.selectSection("custom", "music");

  expect(model.section).toBe("custom");
  expect(model.customEffectCategory).toBe("music");
  expect(model.editorSource.kind).toBe("none");
  expect(deviceRefresh).not.toHaveBeenCalled();
});

test("late device restoration cannot clear newer editor work", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const first = device("entry-a", "TEST-PAINT");
  const second = device("entry-b", "TEST-PAINT");
  model.devices = [first, second];
  model.selectedDeviceId = first.config_entry_id;
  installTestCatalogue(model);
  const { controller, editorController } = panelControllerHarness(model);
  let finishRemembering!: () => void;
  const remembering = new Promise<void>((resolve) => {
    finishRemembering = resolve;
  });
  controller.api = {
    subscribeDevice: vi.fn().mockResolvedValue(() => undefined),
    updateUserState: vi.fn().mockReturnValue(remembering),
  } as unknown as EffectStudioApi;

  const changingDevice = controller.deviceChanged(second.config_entry_id);
  await Promise.resolve();
  await controller.selectSection("custom", "advanced");
  editorController.newCustomEffect("advanced");
  expect(model.editorSource.kind).toBe("new");

  finishRemembering();
  await changingDevice;

  expect(model.selectedDeviceId).toBe(second.config_entry_id);
  expect(model.section).toBe("custom");
  expect(model.customEffectCategory).toBe("advanced");
  expect(model.editorSource.kind).toBe("new");
  expect(model.content.kind).toBe("layered");
});

test("Flow selection and edits survive Effects to Scenes to Effects navigation", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = true;
  const selected = device("entry-a", "TEST-PAINT");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  const { controller, editorController } = panelControllerHarness(model);
  editorController.openEditableDraft(
    "Flow",
    painted(),
    "template:single:1:0",
    { section: "custom", category: "single-layer" },
  );
  editorController.updatePaintedContent({ speed: 73 }, "committed");

  await controller.selectSection("scenes");

  expect(model.section).toBe("scenes");
  expect(model.sceneInitialSelection).toEqual({ kind: "none" });
  expect(model.editorOwnedByActiveView).toBe(false);

  await controller.selectSection("custom", "single-layer");

  expect(model.section).toBe("custom");
  expect(model.templateSelection).toBeUndefined();
  expect(model.catalogueSourceLabel).toBeUndefined();
  expect(model.editorSource.kind).toBe("new");
  expect(model.content).toMatchObject({ kind: "painted", speed: 73 });
  expect(model.editorOwnedByActiveView).toBe(true);
});

test("a stale device switch cannot restore another device's Live status", async () => {
  const first = device("entry-a", "TEST-DEST");
  const second = device("entry-b", "TEST-DEST");
  const third = device("entry-c", "TEST-DEST");
  const model = flowCatalogueModel(first);
  model.devices = [first, second, third];
  const { controller, preview } = panelControllerHarness(model);
  let releaseFirst!: () => void;
  const firstCancellation = new Promise<void>((resolve) => {
    releaseFirst = resolve;
  });
  const released = vi.spyOn(preview, "waitForRelease").mockImplementationOnce(() => firstCancellation);
  const deviceSelected = vi.spyOn(preview, "deviceSelected");
  controller.api = {
    subscribeDevice: vi.fn().mockResolvedValue(() => undefined),
    updateUserState: vi.fn().mockResolvedValue(model.userState),
  } as unknown as EffectStudioApi;

  const changingToSecond = controller.deviceChanged(second.config_entry_id);
  await vi.waitFor(() => expect(released).toHaveBeenCalledOnce());
  const changingToThird = controller.deviceChanged(third.config_entry_id);
  releaseFirst();
  await Promise.all([changingToSecond, changingToThird]);

  expect(model.selectedDeviceId).toBe(third.config_entry_id);
  expect(deviceSelected).not.toHaveBeenCalledWith(second.config_entry_id);
  expect(deviceSelected).toHaveBeenLastCalledWith(third.config_entry_id);
});

test("a library subscription reload cannot clobber a mid-flight local edit", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const { controller, editorController } = panelControllerHarness(model);
  const source = item(painted());
  editorController.applyLibraryItem(source);
  let resolveRemote!: (value: LibraryItem) => void;
  const remoteItem = new Promise<LibraryItem>((resolve) => {
    resolveRemote = resolve;
  });
  controller.api = {
    item: vi.fn().mockReturnValue(remoteItem),
  } as unknown as EffectStudioApi;
  const remote = {
    ...source,
    version: source.version + 1,
    updated_at: "2026-08-25T00:00:00Z",
    content: { ...source.content, speed: 55 },
  };

  const reload = controller.libraryChanged({
    items: [
      {
        id: remote.id,
        version: remote.version,
        updated_at: remote.updated_at,
        name: remote.name,
        kind: remote.content.kind,
        content_hash: remote.content_hash,
        origin: remote.origin,
      },
    ],
  });
  await Promise.resolve();
  editorController.updatePaintedContent({ speed: 73 }, "committed");
  resolveRemote(remote);
  await reload;

  expect(model.currentItem?.version).toBe(source.version);
  expect(model.content).toMatchObject({ kind: "painted", speed: 73 });
  expect(model.modalState).toMatchObject({
    kind: "error",
    message: "This effect changed elsewhere. Reload it before saving.",
  });
});

test("older library generations cannot replace newer subscription state", async () => {
  const model = new PanelModel(() => undefined);
  const { controller } = panelControllerHarness(model);
  model.library = {
    generation: 4,
    items: [
      {
        id: "newer",
        version: 1,
        updated_at: "2026-08-27T00:00:00Z",
        name: "Newer",
        kind: "layered",
        content_hash: "4".repeat(64),
        origin: { kind: "authored", source_id: null },
      },
    ],
  };

  await expect(
    controller.libraryChanged({
      generation: 3,
      items: [],
    }),
  ).resolves.toBe(false);

  expect(model.library.generation).toBe(4);
  expect(model.library.items.map((item) => item.id)).toEqual(["newer"]);
});

test("inactive retained editors clear silently when a scene overwrite changes their item", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const { controller, editorController } = panelControllerHarness(model);
  const source = item(painted());
  editorController.applyLibraryItem(source);
  model.section = "scenes";

  await controller.libraryChanged({
    generation: 1,
    items: [
      {
        id: source.id,
        version: source.version + 1,
        updated_at: "2026-08-27T00:00:00Z",
        name: source.name,
        kind: "scene_builtin",
        content_hash: "5".repeat(64),
        origin: source.origin,
      },
    ],
  });

  expect(model.currentItem).toBeUndefined();
  expect(model.editorSource.kind).toBe("none");
  expect(model.modalState).toBeUndefined();
});

test("saved restoration ignores a stale Auto Save preference and keeps edits manual", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = true;
  const selected = device("entry-a", "TEST-PAINT");
  const saved = item(painted());
  const summary = {
    id: saved.id,
    version: saved.version,
    updated_at: saved.updated_at,
    name: saved.name,
    kind: saved.content.kind,
    content_hash: saved.content_hash,
    origin: saved.origin,
  };
  selected.effect_compatibilities[saved.id] = {
    state: "compatible", reasons: [], version: saved.version,
  };
  selected.active_state = {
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
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  model.modelCatalogue!.painted!.effects = [
    { id: "cycle", label: "Cycle" },
  ];
  model.library = { items: [summary] };
  model.userState = {
    owner_id: "user-a",
    recent_colours: [],
    selected_config_entry_id: selected.config_entry_id,
    navigation: {
      section: "custom",
      custom_category: "single-layer",
      auto_save: true,
    },
  };
  const preview = new PanelPreviewController(model);
  const templatePreview = vi.spyOn(preview, "scheduleTemplateSelection");
  const modal = panelModal(model);
  let controller!: PanelController;
  const editorController = new PanelEditorController(model, preview, modal, {
    apiReady: () => true,
    selectItem: () => undefined,
  });
  controller = new PanelController(
    model,
    editorController,
    preview,
    modal,
    {
      connected: () => true,
      pathname: () => "/ha-govee-led-ble",
      replacePath: () => undefined,
    },
  );
  const applySavedEffect = vi.fn();
  const updateItem = vi.fn();
  const createItem = vi.fn();
  controller.api = {
    device: vi.fn().mockResolvedValue(selected),
    item: vi.fn().mockResolvedValue(saved),
    applySavedEffect,
    updateItem,
    createItem,
  } as unknown as EffectStudioApi;

  await controller.openInitialContext();

  expect(model.currentItem?.id).toBe(saved.id);
  expect(model.editorSource.kind).toBe("saved");
  expect(applySavedEffect).not.toHaveBeenCalled();
  expect(templatePreview).not.toHaveBeenCalled();
  expect(updateItem).not.toHaveBeenCalled();
  expect(createItem).not.toHaveBeenCalled();

  editorController.updatePaintedContent({ speed: 67 }, "committed");
  expect(model.editorAction("save")).toMatchObject({ visible: true, enabled: true });
  await controller.selectSection("scenes");
  expect(model.pendingTransitionDialog?.canSave).toBe(true);
  expect(updateItem).not.toHaveBeenCalled();
});

test("initial navigation preserves unavailable deep links without a feedback banner", async () => {
  const model = new PanelModel(() => undefined);
  model.devices = [device("entry-a", "TEST-PAINT")];
  model.userState = {
    owner_id: "user-a",
    recent_colours: [],
    selected_config_entry_id: "entry-a",
    navigation: {},
  };
  const preview = new PanelPreviewController(model);
  const modal = panelModal(model);
  let controller!: PanelController;
  const editorController = new PanelEditorController(model, preview, modal, {
    apiReady: () => true,
    selectItem: (itemId) => void controller.selectItem(itemId),
  });
  controller = new PanelController(
    model,
    editorController,
    preview,
    modal,
    {
      connected: () => true,
      pathname: () => "/ha-govee-led-ble/editor/unavailable",
      replacePath: () => undefined,
    },
  );

  expect(await controller.initialiseSelectedDevice()).toBeUndefined();
  expect(model.selectedDeviceId).toBe("unavailable");
  expect(model.notice).toBeUndefined();
});

test("dirty saved transitions prompt before mutation and Cancel is inert", async () => {
  const selected = device("entry-a", "TEST-PAINT");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.liveApplyEnabled = true;
  const { controller, editorController } = panelControllerHarness(model);
  const saved = item(painted());
  editorController.applyLibraryItem(saved);
  editorController.updatePaintedContent({ speed: 67 }, "committed");
  const before = {
    epoch: model.editorTransitionEpoch,
    section: model.section,
    device: model.selectedDeviceId,
    source: structuredClone(model.editorSource),
    content: structuredClone(model.content),
  };

  await controller.selectSection("scenes");

  expect(model.pendingTransitionDialog?.canSave).toBe(true);
  expect(model.editorTransitionEpoch).toBe(before.epoch);
  expect(model.section).toBe(before.section);
  expect(model.selectedDeviceId).toBe(before.device);
  expect(model.editorSource).toEqual(before.source);
  expect(model.content).toEqual(before.content);

  controller.cancelPendingTransition();

  expect(model.pendingTransitionDialog).toBeUndefined();
  expect(model.editorTransitionEpoch).toBe(before.epoch);
  expect(model.section).toBe(before.section);
  expect(model.editorSource).toEqual(before.source);
  expect(model.content).toEqual(before.content);
});

test("Paint drafts are protected when Live is off and save to the library", async () => {
  const selected = device("entry-a", "TEST-PAINT");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  const { controller, editorController } = panelControllerHarness(model);
  editorController.openEditableDraft(
    "Flow",
    painted(),
    "template:paint",
    { section: "custom", category: "single-layer" },
  );
  editorController.updatePaintedContent({ speed: 81 }, "committed");

  model.liveApplyEnabled = true;
  await controller.selectSection("scenes");
  expect(model.section).toBe("scenes");
  expect(model.pendingTransitionDialog).toBeUndefined();

  await controller.selectSection("custom", "single-layer");
  editorController.openEditableDraft(
    "Flow",
    painted(),
    "template:paint",
    { section: "custom", category: "single-layer" },
  );
  editorController.updatePaintedContent({ speed: 81 }, "committed");
  model.liveApplyEnabled = false;
  await controller.selectSection("scenes");
  expect(model.pendingTransitionDialog).toMatchObject({
    canSave: true,
    saveName: "Flow",
    requiresName: true,
  });
  const savedContent = { ...painted(), speed: 81 };
  const createItem = vi.fn().mockResolvedValue(item(savedContent));
  const setTemplateDefault = vi.fn().mockResolvedValue({
    template_id: "template:paint",
    content: savedContent,
    catalogue_content: painted(),
    has_default: true,
  });
  controller.api = {
    createItem,
    setTemplateDefault,
  } as unknown as EffectStudioApi;

  await controller.savePendingTransition();

  expect(createItem).toHaveBeenCalledOnce();
  expect(setTemplateDefault).not.toHaveBeenCalled();
  expect(model.section).toBe("scenes");
});

test("unload protection covers only unrecoverable work", () => {
  const model = new PanelModel(() => undefined);
  const { controller, editorController } = panelControllerHarness(model);
  model.isAdmin = true;
  editorController.openEditableDraft(
    "Flow",
    painted(),
    "template:paint",
    { section: "custom", category: "single-layer" },
  );
  editorController.updatePaintedContent({ speed: 75 }, "committed");

  model.liveApplyEnabled = true;
  expect(controller.unloadProtectionRequired).toBe(false);
  model.liveApplyEnabled = false;
  expect(controller.unloadProtectionRequired).toBe(true);

  editorController.applyLibraryItem(item(painted()));
  editorController.updatePaintedContent({ speed: 76 }, "committed");
  model.liveApplyEnabled = true;
  expect(controller.unloadProtectionRequired).toBe(true);
});

test("Live-off No discards local saved edits and reopens the clean active item", async () => {
  const selected = device("entry-a", "TEST-PAINT");
  const saved = item(painted());
  const summary = { ...saved, kind: saved.content.kind };
  selected.effect_compatibilities[saved.id] = {
    state: "compatible", reasons: [], version: saved.version,
  };
  selected.active_state = {
    mode: "custom",
    diy_code: 24,
    active_effect: {
      source_kind: "saved_effect",
      content_hash: saved.content_hash,
      observable_signature: "custom:24",
      confidence: "activation_match",
      item_id: saved.id,
      item_version: saved.version,
    },
  };
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.library = { items: [summary] };
  model.liveApplyEnabled = false;
  installTestCatalogue(model);
  model.modelCatalogue!.painted!.effects = [
    { id: "cycle", label: "Cycle" },
  ];
  const { controller, editorController } = panelControllerHarness(model);
  editorController.applyLibraryItem(saved);
  editorController.updatePaintedContent({ speed: 92 }, "committed");
  const loadItem = vi.fn().mockResolvedValue(saved);
  controller.api = {
    item: loadItem,
    updateUserState: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;

  await controller.selectSection("scenes");
  await controller.declinePendingTransition();
  expect(model.libraryItemAvailable(summary)).toBe(true);
  expect(
    activeStudioContext(
      selected,
      model.library.items,
      (candidate) => model.libraryItemAvailable(candidate),
    ).kind,
  ).toBe("saved");
  expect(model.section).toBe("scenes");
  expect(model.customEffectsAvailable).toBe(true);
  await controller.selectSection("custom", "single-layer");

  expect(model.section).toBe("custom");
  expect(loadItem).toHaveBeenCalledWith(saved.id);
  expect(model.editorSource).toMatchObject({
    kind: "saved",
    itemId: saved.id,
  });
  expect(model.content).toMatchObject({ speed: 50 });
  expect(model.dirty).toBe(false);
});

test("guarded Home Assistant navigation redispatches once after resolution", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  const { controller, editorController } = panelControllerHarness(model);
  editorController.applyLibraryItem(item(painted()));
  editorController.updatePaintedContent({ speed: 84 }, "committed");
  const redispatch = vi.fn();

  await controller.requestTransition(redispatch);
  expect(redispatch).not.toHaveBeenCalled();

  controller.cancelPendingTransition();
  expect(redispatch).not.toHaveBeenCalled();

  await controller.requestTransition(redispatch);
  await controller.declinePendingTransition();
  expect(redispatch).toHaveBeenCalledOnce();
});

test("device, item, scene, and New transitions share the pre-mutation guard", async () => {
  const first = device("entry-a", "TEST-PAINT");
  const second = device("entry-b", "TEST-PAINT");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.devices = [first, second];
  model.selectedDeviceId = first.config_entry_id;
  installTestCatalogue(model);
  model.modelCatalogue!.painted!.effects = [
    { id: "cycle", label: "Cycle" },
  ];
  const { controller, editorController } = panelControllerHarness(model);
  const saved = item(painted());
  editorController.applyLibraryItem(saved);
  editorController.updatePaintedContent({ speed: 86 }, "committed");
  const epoch = model.editorTransitionEpoch;
  const sceneSelection = vi.fn();
  const requests = [
    () => controller.deviceChanged(second.config_entry_id),
    () =>
      controller.selectCustomEffectEntry({
        kind: "paint",
        key: "template:paint",
        label: "Paint",
        category: "single-layer",
      }),
    () => controller.newCustomEffect("single-layer"),
    () => controller.selectScene(sceneSelection),
  ];

  for (const request of requests) {
    await request();
    expect(model.pendingTransitionDialog?.canSave).toBe(true);
    expect(model.editorTransitionEpoch).toBe(epoch);
    expect(model.selectedDeviceId).toBe(first.config_entry_id);
    expect(model.editorSource).toMatchObject({
      kind: "saved",
      itemId: saved.id,
    });
    expect(sceneSelection).not.toHaveBeenCalled();
    controller.cancelPendingTransition();
  }
});

test.each([
  { kind: "paint", key: "template:paint", label: "Paint", category: "single-layer" },
  {
    kind: "single",
    key: "template:single:1:0",
    label: "Flow",
    category: "single-layer",
    family: 1,
    style: 0,
  },
  { kind: "preset", key: "template:native-diy:501", label: "Native DIY 501", category: "advanced" },
] as const)("sidebar starter $label opens as a draft", async (entry) => {
  const selected = device("entry-a", "TEST-PAINT");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  model.modelCatalogue!.layered!.templates = [{
    id: entry.key,
    label: "Native DIY 501",
    category: "advanced",
    settings: [],
  }];
  const { controller } = panelControllerHarness(model);
  const templateDefault = vi.fn().mockImplementation(
    async (_deviceId: string, templateId: string) => templateDefaultDetail(templateId, "TEST-DEST"),
  );
  controller.api = { templateDefault } as unknown as EffectStudioApi;

  await controller.selectCustomEffectEntry(entry);

  expect(model.editorSource.kind).toBe("new");
  expect(model.editorAction("save")?.visible).toBe(true);
  expect(model.editorAction("reset")?.visible).toBe(true);
  if (entry.kind === "preset") expect(templateDefault).toHaveBeenCalledOnce();
  else expect(templateDefault).not.toHaveBeenCalled();
});

test("single-layer template identity must match an offered family and style exactly", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.selectedDeviceId = "entry-a";
  installTestCatalogue(model);
  const { controller } = panelControllerHarness(model);
  const templateDefault = vi.fn();
  controller.api = { templateDefault } as unknown as EffectStudioApi;
  const owner = { section: "custom", category: "single-layer" } as const;
  const before = model.content;
  for (const suffix of ["1:", "1:0:extra", "999:0", "1:999"]) {
    await controller.selectCatalogueTemplate(`template:single:${suffix}`, "Flow", owner);
    expect(model.content).toBe(before);
  }
  await controller.selectCatalogueTemplate("template:single:1:0", "Flow", owner);
  expect(model.content).toMatchObject({ kind: "palette", family: 1, style: 0 });
  expect(templateDefault).not.toHaveBeenCalled();
});

test("video template selection is guarded and restores focus on Cancel", async () => {
  const selected = device("entry-a", "TEST-DEST");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  model.section = "video";
  installTestCatalogue(model);
  const { controller, editorController } = panelControllerHarness(model);
  controller.api = {
    templateDefault: vi
      .fn()
      .mockImplementation(async (_deviceId: string, templateId: string) =>
        templateDefaultDetail(templateId, "TEST-DEST")),
  } as unknown as EffectStudioApi;
  const content = videoProfile("TEST-DEST", "movie");
  const saved: LibraryItem = {
    schema_version: 1,
    id: "saved-video",
    version: 2,
    updated_at: "2026-08-26T00:00:00Z",
    name: "Saved movie",
    content,
    content_hash: "video-hash",
    origin: { kind: "authored", source_id: null },
    extensions: {},
  };
  editorController.applyLibraryItem(saved);
  editorController.videoContentChanged(
    { ...content, saturation: 77 },
    "committed",
  );
  const focus = vi.fn();
  const returnFocus = {
    isConnected: true,
    focus,
  } as unknown as HTMLElement;
  const epoch = model.editorTransitionEpoch;

  await controller.selectVideoTemplate("template:video:game", "Game", returnFocus);

  expect(model.pendingTransitionDialog?.canSave).toBe(true);
  expect(model.editorTransitionEpoch).toBe(epoch);
  expect(model.content).toMatchObject({
    kind: "video",
    mode: "movie",
    saturation: 77,
  });

  controller.cancelPendingTransition();
  await Promise.resolve();
  expect(focus).toHaveBeenCalledOnce();

  await controller.selectVideoTemplate("template:video:game", "Game", returnFocus);
  await controller.declinePendingTransition();
  expect(model.editorSource.kind).toBe("catalogue");
  expect(model.templateSelection).toBe("template:video:game");
  expect(model.content).toMatchObject({
    kind: "video",
    mode: "game",
  });
});

test("cancelled device selection restores the visible value and remains operable", async () => {
  const first = device("entry-a", "TEST-PAINT");
  const second = device("entry-b", "TEST-PAINT");
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  model.devices = [first, second];
  model.selectedDeviceId = first.config_entry_id;
  const { controller, editorController } = panelControllerHarness(model);
  editorController.applyLibraryItem(item(painted()));
  editorController.updatePaintedContent({ speed: 87 }, "committed");
  const select = { value: second.config_entry_id };

  await controller.deviceChanged(second.config_entry_id);
  synchroniseDeviceSelect(select, model.selectedDeviceId);
  expect(select.value).toBe(first.config_entry_id);
  expect(model.pendingTransitionDialog).toBeDefined();

  controller.cancelPendingTransition();
  synchroniseDeviceSelect(select, model.selectedDeviceId);
  expect(select.value).toBe(first.config_entry_id);

  select.value = second.config_entry_id;
  await controller.deviceChanged(second.config_entry_id);
  synchroniseDeviceSelect(select, model.selectedDeviceId);
  expect(select.value).toBe(first.config_entry_id);
  await controller.declinePendingTransition();
  synchroniseDeviceSelect(select, model.selectedDeviceId);
  expect(select.value).toBe(second.config_entry_id);

  await controller.deviceChanged(first.config_entry_id);
  synchroniseDeviceSelect(select, model.selectedDeviceId);
  expect(select.value).toBe(first.config_entry_id);
});

test("external editor teardown clears controller-owned pending transitions", async () => {
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  model.liveApplyEnabled = false;
  const { controller, editorController } = panelControllerHarness(model);
  const saved = item(painted());
  editorController.applyLibraryItem(saved);
  editorController.updatePaintedContent({ speed: 88 }, "committed");

  await controller.requestTransition(() => undefined);
  expect(model.pendingTransitionDialog).toBeDefined();

  editorController.beginTransition();
  expect(model.pendingTransitionDialog).toBeUndefined();
  editorController.applyLibraryItem(saved);

  const navigate = vi.fn();
  await controller.requestTransition(navigate);
  expect(navigate).toHaveBeenCalledOnce();
});
