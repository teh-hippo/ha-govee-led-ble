import { describe, expect, test, vi } from "vitest";

import type { EffectStudioApi } from "../../src/api";
import { blankLayer } from "../../src/advanced-effect-model";
import { SceneBrowserWorkflow } from "../../src/scene-browser-workflow";
import {device as deviceFixture} from "./panel-test-support";
import type {
  BuiltinSceneContent,
  DeviceCapabilities,
  LibraryItem,
  LibrarySummary,
  LayeredSceneContent,
  PaletteSceneContent,
  SceneCatalogue,
  SceneDetail,
  SceneSummary,
} from "../../src/types";

const firstScene: SceneSummary = {
  scene_id: 1,
  effect_id: 11,
  category_id: 1,
  category: "Natural",
  display_name: "Glacier",
  selector_only: false,
  parameter_kind: "none",
  speed: { option_count: 3, default_index: 1 },
};
const secondScene: SceneSummary = {
  ...firstScene,
  scene_id: 2,
  effect_id: 22,
  display_name: "Sunrise",
};
const catalogue: SceneCatalogue = {
  enabled: true,
  categories: [{ id: 1, name: "Natural" }],
  scenes: [firstScene, secondScene],
};
const device = {
  config_entry_id: "device-a",
} as DeviceCapabilities;

function content(scene: SceneSummary, speedIndex: number | null = null): BuiltinSceneContent {
  return {
    kind: "scene_builtin",
    template: {
      scene_id: scene.scene_id,
      effect_id: scene.effect_id,
    },
    speed_index: speedIndex,
  };
}

function detail(
  scene: SceneSummary,
  speedIndex: number | null = null,
  hasDefault = false,
): SceneDetail {
  return {
    scene,
    content: content(scene, speedIndex),
    catalogue_content: content(
      scene,
      scene.speed?.default_index ?? null,
    ),
    has_default: hasDefault,
  };
}

function libraryItem(id: string, scene: SceneSummary, name = "Saved Glacier"): LibraryItem {
  return {
    schema_version: 1,
    id,
    version: 1,
    updated_at: "2026-08-18T00:00:00Z",
    name,
    content: content(scene),
    content_hash: "a".repeat(64),
    origin: { kind: "authored", source_id: null },
    extensions: {},
  };
}

function summary(item: LibraryItem): LibrarySummary {
  return {
    id: item.id,
    version: item.version,
    updated_at: item.updated_at,
    name: item.name,
    kind: item.content.kind,
    content_hash: item.content_hash,
    origin: item.origin,
    template: item.content.kind === "scene_builtin" ? item.content.template : undefined,
  };
}

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason?: unknown) => void;
  const promise = new Promise<T>((complete, fail) => {
    resolve = complete;
    reject = fail;
  });
  return { promise, reject, resolve };
}

function harness(api: EffectStudioApi) {
  const initialSelectionFinished = vi.fn();
  const libraryItemSaved = vi.fn();
  const error = vi.fn();
  const workStateChanged = vi.fn();
  const workflow = new SceneBrowserWorkflow({
    changed: vi.fn(),
    initialSelectionFinished,
    libraryItemSaved,
    error,
    workStateChanged,
  });
  workflow.configure(api, device);
  return {
    workflow,
    initialSelectionFinished,
    libraryItemSaved,
    error,
    workStateChanged,
  };
}

describe("SceneBrowserWorkflow", () => {
  test.each(["native_diy", "native_paint"] as const)(
    "Save As preserves %s scene content",
    async (kind) => {
      const template = {
        scene_id: firstScene.scene_id,
        effect_id: firstScene.effect_id,
      };
      const nativeContent = {
        kind,
        template,
        family: 1,
        layers: [],
        background_brightness: 100,
        opaque: "",
        speed_index: 1,
        ...(kind === "native_diy"
          ? { backgrounds: [[255, 0, 0] as const] }
          : { background: [255, 0, 0] as const, show_type: 1 }),
      } as SceneDetail["content"];
      const saved: LibraryItem = {
        ...libraryItem("native-copy", firstScene, "Glacier copy"),
        content: nativeContent,
      };
      const createItem = vi.fn().mockResolvedValue(saved);
      const api = {
        sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
        sceneDetail: vi.fn().mockResolvedValue({
          ...detail(firstScene),
          content: nativeContent,
          catalogue_content: nativeContent,
        }),
        createItem,
      } as unknown as EffectStudioApi;
      const { workflow } = harness(api);
      await workflow.loadCatalogue();
      await workflow.selectBuiltin(firstScene);

      expect(workflow.startCopy(true)).toBe(true);
      await expect(workflow.save(true)).resolves.toBe(true);
      expect(createItem).toHaveBeenCalledWith(
        "Glacier copy",
        expect.objectContaining({ kind, template }),
        expect.any(Function),
      );
    },
  );

  test("portable saved scenes apply with target IDs while rename and reload preserve their source reference", async () => {
    const candle: SceneSummary = {
      ...firstScene, scene_id: 153, effect_id: 135, display_name: "Candlelight", speed: null,
    };
    const source = libraryItem("portable-candle", candle, "Portable Candle");
    source.content = {kind: "scene_builtin", template: { scene_id: 1042, effect_id: 1104,
    }, speed_index: null};
    const renamed = {...source, version: 2, name: "Renamed Candle"};
    const targetTemplate = {...(source.content as BuiltinSceneContent).template, scene_id: 153, effect_id: 135};
    const recipient = {
      ...deviceFixture("recipient", "TEST-DEST"),
      config_entry_id: "recipient", model: "TEST-DEST",
      effect_compatibilities: {[source.id]: {version: 1, state: "compatible", reasons: [], template: targetTemplate}},
    } as DeviceCapabilities;
    const targetContent: BuiltinSceneContent = {kind: "scene_builtin", template: targetTemplate, speed_index: null};
    const applySavedEffect = vi.fn().mockResolvedValue(undefined);
    const updateItem = vi.fn().mockResolvedValue(renamed);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue({...catalogue, scenes: [candle]}),
      sceneDetail: vi.fn().mockResolvedValue({
        scene: candle, content: targetContent, catalogue_content: targetContent, has_default: false,
      }),
      item: vi.fn().mockResolvedValue(source), applySavedEffect, updateItem,
    } as unknown as EffectStudioApi;
    const {workflow} = harness(api);
    workflow.configure(api, recipient);
    workflow.setLibrary({items: [summary(source)]});
    await workflow.loadCatalogue();
    await expect(workflow.selectCustom(summary(source))).resolves.toBe(true);
    expect(workflow.hasCurrentSceneContent()).toBe(true);
    expect(workflow.previewRequest(true)?.kind).toBe("scene");
    await expect(workflow.applyCurrent(true)).resolves.toBe(true);
    expect(applySavedEffect).toHaveBeenCalledWith("recipient", source);
    expect(workflow.state.content?.template).toEqual(source.content.template);
    workflow.setName(renamed.name);
    await expect(workflow.save(true)).resolves.toBe(true);
    expect(updateItem).toHaveBeenCalledWith(source, renamed.name, expect.objectContaining({template: source.content.template}), expect.any(Function));
    workflow.setLibrary({items: [summary(renamed)]});
    workflow.updateDevice({...recipient, effect_compatibilities: {
      [source.id]: {version: 2, state: "compatible", reasons: [], template: targetTemplate},
    }});
    expect(workflow.state.selectedItem).toEqual(renamed);
    expect(workflow.state.content?.template).toEqual(source.content.template);
    expect(workflow.hasCurrentSceneContent()).toBe(true);
    for (const result of [
      {version: 2, state: "incompatible" as const, reasons: ["Unqualified scene"]},
      {version: 3, state: "compatible" as const, reasons: [], template: targetTemplate},
    ]) {
      workflow.updateDevice({...recipient, effect_compatibilities: {[source.id]: result}});
      expect(workflow.hasCurrentSceneContent()).toBe(false);
      expect(workflow.previewRequest(true)).toBeUndefined();
    }
  });

  test("opens the shared layer editor for layered catalogue content", async () => {
    const scene: SceneSummary = { ...firstScene, parameter_kind: "layers" };
    const layered: LayeredSceneContent = {
      kind: "scene_layered",
      template: content(scene).template,
      layers: [{ ...blankLayer(), excess: "00020001ff" }],
      speed_index: 1,
      padding_len: 0,
    };
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue({ ...catalogue, scenes: [scene] }),
      sceneDetail: vi.fn().mockResolvedValue({
        scene, content: layered, catalogue_content: layered, has_default: false,
      }),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(scene);

    const selection = workflow.edit(true);

    expect(selection?.content).toEqual(layered);
    expect(selection?.catalogue_content).toEqual(layered);
    expect(workflow.state.editingCopy).toBe(false);
    if (selection?.content.kind === "scene_layered") {
      selection.content.layers[0].excess = "";
    }
    expect(layered.layers[0].excess).toBe("00020001ff");
  });

  test("palette scene edits preserve authored colours in copies and previews", async () => {
    const scene = { ...firstScene, parameter_kind: "palette" as const, speed: null };
    const paletteScene: PaletteSceneContent = {
      kind: "scene_palette",
      template: content(scene).template,
      layout: 0,
      colour_stride: 3,
      brightness_flag: true,
      unknown_flag: false,
      steps: [],
      palette: [[1, 2, 3]],
      speed_index: null,
      padding_len: 0,
    };
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue({ ...catalogue, scenes: [scene] }),
      sceneDetail: vi.fn().mockResolvedValue({
        scene, content: paletteScene, catalogue_content: paletteScene, has_default: false,
      }),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(scene);
    const palette: PaletteSceneContent["palette"] = [[9, 8, 7]];

    expect(workflow.startCopy(false)).toBe(false);
    expect(workflow.startCopy(true)).toBe(true);
    workflow.setPalette(palette);
    palette[0][0] = 0;

    expect(workflow.state.name).toBe("Glacier copy");
    expect(workflow.state.content).toMatchObject({
      kind: "scene_palette",
      palette: [[9, 8, 7]],
    });
    expect(workflow.previewRequest(true)).toMatchObject({
      kind: "snapshot",
      content: { kind: "scene_palette", palette: [[9, 8, 7]] },
    });
  });

  test("a stale scene response cannot replace the latest selection", async () => {
    const first = deferred<SceneDetail>();
    const second = deferred<SceneDetail>();
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn((_deviceId: string, sceneId: number) =>
        sceneId === firstScene.scene_id ? first.promise : second.promise,
      ),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();

    const selectFirst = workflow.selectBuiltin(firstScene);
    const selectSecond = workflow.selectBuiltin(secondScene);
    second.resolve(detail(secondScene, 2));
    await expect(selectSecond).resolves.toBe(true);
    first.resolve(detail(firstScene, 0));
    await expect(selectFirst).resolves.toBe(false);

    expect(workflow.state.selectedScene).toEqual(secondScene);
    expect(workflow.state.speedIndex).toBe(2);
  });

  test("untouched native and empty scene states do not report protected work", async () => {
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1)),
    } as unknown as EffectStudioApi;
    const { workflow, workStateChanged } = harness(api);

    await workflow.loadCatalogue();
    expect(workStateChanged).toHaveBeenLastCalledWith(false);

    await workflow.selectBuiltin(firstScene);
    expect(workflow.protectedWorkDirty).toBe(false);
    expect(workStateChanged).toHaveBeenLastCalledWith(false);
  });

  test("an initial saved selection opens once through the custom-scene path", async () => {
    const item = libraryItem("saved-a", firstScene);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      item: vi.fn().mockResolvedValue(item),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene)),
    } as unknown as EffectStudioApi;
    const { workflow, initialSelectionFinished } = harness(api);
    workflow.updateDevice({
      ...device,
      effect_compatibilities: {
        [item.id]: { state: "compatible", reasons: [], version: item.version },
      },
    });
    workflow.setLibrary({ items: [summary(item)] });
    workflow.setInitialSelection({ kind: "saved", itemId: item.id });

    await workflow.loadCatalogue();
    await workflow.openInitialSelection();

    expect(workflow.state.selectedItem).toEqual(item);
    expect(workflow.state.content).not.toBe(item.content);
    expect(initialSelectionFinished).toHaveBeenCalledOnce();
    expect(initialSelectionFinished).toHaveBeenCalledWith(true);
  });

  test("a subscription reload cannot replace edits made while its detail is loading", async () => {
    const original = {
      ...libraryItem("saved-a", firstScene),
      content: content(firstScene, 1),
    };
    const remote = {
      ...original,
      version: 2,
      updated_at: "2026-08-18T00:00:01Z",
      name: "Remote name",
    };
    const remoteItem = deferred<LibraryItem>();
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      item: vi
        .fn()
        .mockResolvedValueOnce(original)
        .mockReturnValueOnce(remoteItem.promise),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene)),
    } as unknown as EffectStudioApi;
    const { workflow, error } = harness(api);
    workflow.setLibrary({ items: [summary(original)] });
    await workflow.loadCatalogue();
    await workflow.selectCustom(summary(original));

    workflow.setLibrary({ items: [summary(remote)] });
    workflow.setName("Local edit");
    remoteItem.resolve(remote);
    await vi.waitFor(() => expect(api.sceneDetail).toHaveBeenCalledTimes(2));
    await Promise.resolve();

    expect(workflow.state.selectedItem?.version).toBe(original.version);
    expect(workflow.state.name).toBe("Local edit");
    expect(error).toHaveBeenCalledWith(
      "This custom scene changed elsewhere. Reload it before saving.",
      expect.objectContaining({ title: "Scene operation failed" }),
    );
  });

  test("saving owns persistence payloads and commits the returned library item", async () => {
    const saved = libraryItem("saved-copy", firstScene, "Glacier custom");
    const createItem = vi.fn().mockResolvedValue(saved);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene)),
      createItem,
    } as unknown as EffectStudioApi;
    const { workflow, libraryItemSaved } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.startCopy(true);
    workflow.setName("  Glacier custom  ");
    workflow.setSpeedIndex(2);

    await workflow.save(true);

    expect(createItem).toHaveBeenCalledWith(
      "Glacier custom",
      expect.objectContaining({ kind: "scene_builtin", speed_index: 2 }),
      expect.any(Function),
    );
    expect(libraryItemSaved).toHaveBeenCalledWith(saved, "device-a", true, 0);
    expect(workflow.state.selectedItem).toEqual(saved);
    expect(workflow.state.category).toBe("custom");
    expect(workflow.state.notice).toBeUndefined();
  });

  test("an owned source save survives a live device update", async () => {
    const pending = deferred<LibraryItem>();
    const original = libraryItem("saved-copy", firstScene, "Glacier custom");
    const saved = {
      ...original,
      version: original.version + 1,
      updated_at: "2026-08-27T00:00:00Z",
      name: "Renamed",
    };
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene)),
      item: vi.fn().mockResolvedValue(original),
      updateItem: vi.fn().mockReturnValue(pending.promise),
    } as unknown as EffectStudioApi;
    const { workflow, libraryItemSaved } = harness(api);
    workflow.setLibrary({ items: [summary(original)] });
    await workflow.loadCatalogue();
    await workflow.selectCustom(summary(original));
    workflow.setName("Renamed");

    const save = workflow.save(true);
    workflow.updateDevice({...device});
    workflow.setName("Ignored");
    workflow.setSpeedIndex(2);
    pending.resolve(saved);
    await save;

    expect(libraryItemSaved).toHaveBeenCalledWith(saved, "device-a", true, 0);
    expect(workflow.state.selectedItem).toEqual(saved);
    expect(workflow.state.name).toBe("Renamed");
    expect(workflow.state.speedIndex).not.toBe(2);
  });

  test("cancelling a scene copy restores the selected catalogue scene", async () => {
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1)),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.startCopy(true);
    workflow.setName("Changed copy");
    workflow.setSpeedIndex(2);

    await expect(workflow.cancelCopy()).resolves.toBe(true);

    expect(workflow.state.editingCopy).toBe(false);
    expect(workflow.state.name).toBe(firstScene.display_name);
    expect(workflow.state.speedIndex).toBe(1);
    expect(api.sceneDetail).toHaveBeenCalledTimes(2);
  });

  test("setting a default immediately adopts the selected speed without shared saving state", async () => {
    const pending = deferred<SceneDetail>();
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1)),
      setSceneDefault: vi.fn().mockReturnValue(pending.promise),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);

    expect(workflow.sceneDefaultDirty).toBe(true);
    const saving = workflow.setCurrentDefault(true);

    expect(api.setSceneDefault).toHaveBeenCalledWith(
      device.config_entry_id,
      expect.objectContaining({ speed_index: 2 }),
    );
    expect(workflow.sceneDefaultDirty).toBe(true);
    expect(workflow.state.hasDefault).toBe(false);
    expect(workflow.state.content?.speed_index).toBe(2);
    expect(workflow.state.saving).toBe(false);

    pending.resolve(detail(firstScene, 2, true));
    await saving;

    expect(workflow.state.notice).toBeUndefined();
  });

  test("queued Live persistence stays dirty until storage completion", async () => {
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1, false)),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);

    expect(workflow.previewRequest(true, true)).toMatchObject({
      persistDefault: true,
    });
    workflow.previewStatusChanged({
      session_id: "session-a",
      revision: 1,
      sequence: 1,
      config_entry_id: device.config_entry_id,
      phase: "queued",
      content_kind: "scene_builtin",
      confidence: "unknown",
      error_code: null,
      error_message: null,
      write_disposition: "not_started",
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set",
    });

    expect(workflow.state.hasDefault).toBe(false);
    expect(workflow.sceneDefaultDirty).toBe(true);
    expect(workflow.defaultWritePending).toBe(true);

    workflow.previewStatusChanged(undefined);

    expect(workflow.state.hasDefault).toBe(false);
    expect(workflow.state.speedIndex).toBe(2);
    expect(workflow.sceneDefaultDirty).toBe(true);
    expect(workflow.defaultWritePending).toBe(true);
  });

  test("empty reconnect snapshot releases an abandoned scene save", async () => {
    const sceneDetail = vi
      .fn()
      .mockResolvedValueOnce(detail(firstScene, 1, false))
      .mockResolvedValueOnce(detail(firstScene, 1, false));
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);
    workflow.previewStatusChanged({
      session_id: "session-a",
      revision: 1,
      sequence: 1,
      config_entry_id: device.config_entry_id,
      phase: "queued",
      content_kind: "scene_builtin",
      confidence: "unknown",
      error_code: null,
      error_message: null,
      write_disposition: "not_started",
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set",
    });
    workflow.previewStatusChanged(undefined);
    await workflow.previewSnapshotComplete();

    await vi.waitFor(() => expect(sceneDetail).toHaveBeenCalledTimes(2));
    expect(workflow.defaultWritePending).toBe(false);
  });

  test("snapshot reconciliation does not clear a newer scene save", async () => {
    const oldRefresh = deferred<SceneDetail>();
    const sceneDetail = vi
      .fn()
      .mockResolvedValueOnce(detail(firstScene, 1, false))
      .mockReturnValueOnce(oldRefresh.promise);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);
    const base = {
      config_entry_id: device.config_entry_id,
      content_kind: "scene_builtin" as const,
      confidence: "unknown" as const,
      error_code: null,
      error_message: null,
      write_disposition: "not_started" as const,
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set" as const,
    };
    workflow.previewStatusChanged({
      ...base,
      session_id: "session-a",
      revision: 1,
      sequence: 1,
      phase: "queued",
    });
    workflow.previewStatusChanged(undefined);
    const reconciliation = workflow.previewSnapshotComplete();
    await vi.waitFor(() => expect(sceneDetail).toHaveBeenCalledTimes(2));
    workflow.previewStatusChanged({
      ...base,
      session_id: "session-b",
      revision: 2,
      sequence: 2,
      phase: "queued",
    });
    oldRefresh.resolve(detail(firstScene, 1, false));
    await reconciliation;

    workflow.previewStatusChanged({
      ...base,
      session_id: "session-b",
      revision: 3,
      sequence: 2,
      phase: "failed",
      error_code: "storage_failed",
    });

    expect(workflow.defaultWritePending).toBe(false);
    expect(workflow.state.defaultSaveFailed).toBe(true);
  });

  test("confirmed Live persistence refreshes the scene default baseline", async () => {
    const sceneDetail = vi
      .fn()
      .mockResolvedValueOnce(detail(firstScene, 1, false))
      .mockResolvedValueOnce(detail(firstScene, 2, true));
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);

    workflow.previewStatusChanged({
      session_id: "session-a",
      revision: 1,
      sequence: 1,
      config_entry_id: device.config_entry_id,
      phase: "queued",
      content_kind: "scene_builtin",
      confidence: "unknown",
      error_code: null,
      error_message: null,
      write_disposition: "not_started",
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set",
    });
    workflow.previewStatusChanged({
      session_id: "session-a",
      revision: 2,
      sequence: 1,
      config_entry_id: device.config_entry_id,
      phase: "confirmed",
      content_kind: "scene_builtin",
      confidence: "write_completed",
      error_code: null,
      error_message: null,
      write_disposition: "completed",
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set",
    });

    await vi.waitFor(() => expect(sceneDetail).toHaveBeenCalledTimes(2));
    expect(workflow.sceneDefaultDirty).toBe(false);
    expect(workflow.state.hasDefault).toBe(true);
  });

  test("storage-only completion refreshes after Live cancellation", async () => {
    const sceneDetail = vi
      .fn()
      .mockResolvedValueOnce(detail(firstScene, 1, false))
      .mockResolvedValueOnce(detail(firstScene, 2, true));
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);
    const base = {
      session_id: "session-a",
      sequence: 1,
      config_entry_id: device.config_entry_id,
      content_kind: "scene_builtin" as const,
      confidence: "unknown" as const,
      error_code: null,
      error_message: null,
      write_disposition: "not_started" as const,
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set" as const,
    };

    workflow.previewStatusChanged({
      ...base,
      revision: 1,
      phase: "queued",
    });
    workflow.previewStatusChanged({
      ...base,
      config_entry_id: "other-device",
      revision: 2,
      phase: "failed",
      error_code: "storage_failed",
      storage_only: true,
    });
    expect(workflow.defaultWritePending).toBe(true);
    expect(workflow.sceneDefaultDirty).toBe(true);
    workflow.previewStatusChanged({
      ...base,
      revision: 3,
      phase: "cancelled",
    });
    workflow.previewStatusChanged({
      ...base,
      revision: 4,
      phase: "written",
      confidence: "write_completed",
      write_disposition: "completed",
      storage_only: true,
    });

    await vi.waitFor(() => expect(sceneDetail).toHaveBeenCalledTimes(2));
    await vi.waitFor(() => expect(workflow.defaultWritePending).toBe(false));
    expect(workflow.state.hasDefault).toBe(true);
  });

  test("another Live writer supersedes a pending scene default", async () => {
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1, false)),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);

    workflow.previewStatusChanged({
      session_id: "local-session",
      revision: 1,
      sequence: 1,
      config_entry_id: device.config_entry_id,
      phase: "queued",
      content_kind: "scene_builtin",
      confidence: "unknown",
      error_code: null,
      error_message: null,
      write_disposition: "not_started",
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set",
    });
    expect(workflow.defaultWritePending).toBe(true);

    workflow.previewStatusChanged({
      session_id: "other-session",
      revision: 2,
      sequence: 1,
      config_entry_id: device.config_entry_id,
      phase: "queued",
      content_kind: "scene_builtin",
      confidence: "unknown",
      error_code: null,
      error_message: null,
      write_disposition: "not_started",
      persist_default: true,
      scene_id: 999,
      effect_id: 999,
      default_action: "set",
    });

    expect(workflow.defaultWritePending).toBe(false);
  });

  test("another Live writer replaces pending scene persistence for the same scene", async () => {
    const sceneDetail = vi
      .fn()
      .mockResolvedValueOnce(detail(firstScene, 1, false))
      .mockResolvedValueOnce(detail(firstScene, 2, true));
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);
    const status = {
      sequence: 1,
      config_entry_id: device.config_entry_id,
      content_kind: "scene_builtin" as const,
      confidence: "unknown" as const,
      error_code: null,
      error_message: null,
      write_disposition: "not_started" as const,
      persist_default: true,
      scene_id: firstScene.scene_id,
      effect_id: firstScene.effect_id,
      default_action: "set" as const,
    };

    workflow.previewStatusChanged({
      ...status,
      session_id: "session-a",
      revision: 1,
      phase: "queued",
    });
    workflow.previewStatusChanged({
      ...status,
      session_id: "session-b",
      revision: 2,
      phase: "queued",
    });
    expect(workflow.defaultWritePending).toBe(true);

    workflow.previewStatusChanged({
      ...status,
      session_id: "session-b",
      revision: 3,
      phase: "written",
      confidence: "write_completed",
      write_disposition: "completed",
    });

    await vi.waitFor(() => expect(sceneDetail).toHaveBeenCalledTimes(2));
    await vi.waitFor(() => expect(workflow.defaultWritePending).toBe(false));
    expect(workflow.state.hasDefault).toBe(true);
  });

  test("rapid auto-save speed changes stay interactive and coalesce to the latest request", async () => {
    const firstWrite = deferred<SceneDetail>();
    const latestWrite = deferred<SceneDetail>();
    const setSceneDefault = vi
      .fn()
      .mockReturnValueOnce(firstWrite.promise)
      .mockReturnValueOnce(latestWrite.promise);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1)),
      setSceneDefault,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);

    workflow.setSpeedIndex(0);
    const first = workflow.setCurrentDefault(true);
    workflow.setSpeedIndex(1);
    const replaced = workflow.setCurrentDefault(true);
    workflow.setSpeedIndex(2);
    const latest = workflow.setCurrentDefault(true);

    expect(
      setSceneDefault.mock.calls.map((call) => call[1].speed_index),
    ).toEqual([0]);
    expect(workflow.state.speedIndex).toBe(2);
    expect(workflow.state.content?.speed_index).toBe(2);
    expect(workflow.state.saving).toBe(false);

    firstWrite.resolve(detail(firstScene, 0, true));
    await first;
    await replaced;

    expect(
      setSceneDefault.mock.calls.map((call) => call[1].speed_index),
    ).toEqual([0, 2]);
    expect(workflow.state.speedIndex).toBe(2);
    expect(workflow.state.content?.speed_index).toBe(2);

    latestWrite.resolve(detail(firstScene, 1, true));
    await latest;

    expect(workflow.state.speedIndex).toBe(1);
    expect(workflow.state.content?.speed_index).toBe(1);
    expect(workflow.state.hasDefault).toBe(true);
  });

  test("state-update failure invalidates queued scene-default writes", async () => {
    const firstWrite = deferred<SceneDetail>();
    const setSceneDefault = vi.fn().mockReturnValue(firstWrite.promise);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1)),
      setSceneDefault,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);

    workflow.setSpeedIndex(0);
    const first = workflow.setCurrentDefault(true);
    workflow.setSpeedIndex(2);
    const queued = workflow.setCurrentDefault(true);
    workflow.setStateUpdatesAvailable(false);
    firstWrite.resolve(detail(firstScene, 0, true));
    await first;
    await queued;

    expect(
      setSceneDefault.mock.calls.map((call) => call[1].speed_index),
    ).toEqual([0]);
    expect(workflow.defaultWritePending).toBe(false);
  });

  test("scene work reports dirty state and becomes immutable after update failure", async () => {
    const original = libraryItem("saved-copy", firstScene, "Glacier custom");
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene)),
      item: vi.fn().mockResolvedValue(original),
    } as unknown as EffectStudioApi;
    const { workflow, workStateChanged } = harness(api);
    workflow.setLibrary({ items: [summary(original)] });
    await workflow.loadCatalogue();
    await workflow.selectCustom(summary(original));

    workflow.setName("Changed");
    expect(workStateChanged).toHaveBeenLastCalledWith(true);

    workflow.setStateUpdatesAvailable(false);
    workflow.setName("Ignored");
    workflow.setSpeedIndex(2);

    expect(workflow.state.name).toBe("Changed");
    expect(workflow.state.speedIndex).not.toBe(2);
    expect(workflow.state.notice).toBeUndefined();
  });

  test("reset restores the catalogue locally without persisting it", async () => {
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 2, true)),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);

    const reset = workflow.resetToCatalogue(true);

    expect(workflow.state.speedIndex).toBe(firstScene.speed?.default_index);
    expect(workflow.state.content?.speed_index).toBe(firstScene.speed?.default_index);
    expect(workflow.state.hasDefault).toBe(true);
    expect(workflow.sceneDefaultDirty).toBe(true);
    expect(workflow.state.saving).toBe(false);

    await reset;

    expect(workflow.state.notice).toBeUndefined();
  });

  test("manual Apply writes the exact current scene without saving its default", async () => {
    const applySnapshot = vi.fn().mockResolvedValue(undefined);
    const setSceneDefault = vi.fn();
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1, true)),
      applySnapshot,
      setSceneDefault,
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);

    await expect(workflow.applyCurrent(true)).resolves.toBe(true);

    expect(applySnapshot).toHaveBeenCalledWith(
      device.config_entry_id,
      firstScene.display_name,
      expect.objectContaining({ speed_index: 2 }),
    );
    expect(setSceneDefault).not.toHaveBeenCalled();
    expect(workflow.sceneDefaultDirty).toBe(true);
  });

  test("the latest failed default write rolls back only its optimistic baseline fields", async () => {
    const pending = deferred<SceneDetail>();
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1, false)),
      setSceneDefault: vi.fn().mockReturnValue(pending.promise),
    } as unknown as EffectStudioApi;
    const { workflow, error } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.setSpeedIndex(2);

    const saving = workflow.setCurrentDefault(true);
    pending.reject(new Error("offline"));
    await saving;

    expect(workflow.state.speedIndex).toBe(2);
    expect(workflow.state.content?.speed_index).toBe(2);
    expect(workflow.state.hasDefault).toBe(false);
    expect(workflow.sceneDefaultDirty).toBe(true);
    expect(error).toHaveBeenCalledWith(
      "Save failed: offline",
      expect.anything(),
    );
    expect(workflow.state.saving).toBe(false);
  });

  test("a latest failure rolls back past an earlier stale failure", async () => {
    const firstWrite = deferred<SceneDetail>();
    const latestWrite = deferred<SceneDetail>();
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene, 1, false)),
      setSceneDefault: vi
        .fn()
        .mockReturnValueOnce(firstWrite.promise)
        .mockReturnValueOnce(latestWrite.promise),
    } as unknown as EffectStudioApi;
    const { workflow, error } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);

    workflow.setSpeedIndex(0);
    const first = workflow.setCurrentDefault(true);
    workflow.setSpeedIndex(2);
    const latest = workflow.setCurrentDefault(true);
    firstWrite.reject(new Error("first failed"));
    await first;

    expect(workflow.state.notice).toBeUndefined();
    expect(workflow.state.content?.speed_index).toBe(2);

    latestWrite.reject(new Error("latest failed"));
    await latest;

    expect(workflow.state.speedIndex).toBe(2);
    expect(workflow.state.content?.speed_index).toBe(2);
    expect(workflow.state.hasDefault).toBe(false);
    expect(error).toHaveBeenCalledWith(
      "Save failed: latest failed",
      expect.anything(),
    );
  });

  test("a stale preview refresh cannot replace newer optimistic default state", async () => {
    const refresh = deferred<SceneDetail>();
    const save = deferred<SceneDetail>();
    const sceneDetail = vi
      .fn()
      .mockResolvedValueOnce(detail(firstScene, 1, false))
      .mockReturnValueOnce(refresh.promise);
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail,
      setSceneDefault: vi.fn().mockReturnValue(save.promise),
    } as unknown as EffectStudioApi;
    const { workflow } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);

    const refreshing = workflow.refreshSelectedDefault();
    workflow.setSpeedIndex(2);
    const saving = workflow.setCurrentDefault(true);
    refresh.resolve(detail(firstScene, 1, false));
    await refreshing;

    expect(workflow.state.speedIndex).toBe(2);
    expect(workflow.state.content?.speed_index).toBe(2);
    expect(workflow.state.hasDefault).toBe(false);

    save.resolve(detail(firstScene, 2, true));
    await saving;
  });

  test("a completed stale save is announced without restoring its old selection", async () => {
    const pendingSave = deferred<LibraryItem>();
    const saved = libraryItem("saved-copy", firstScene, "Glacier copy");
    const api = {
      sceneCatalogue: vi.fn().mockResolvedValue(catalogue),
      sceneDetail: vi.fn().mockResolvedValue(detail(firstScene)),
      createItem: vi.fn().mockReturnValue(pendingSave.promise),
    } as unknown as EffectStudioApi;
    const { workflow, libraryItemSaved } = harness(api);
    await workflow.loadCatalogue();
    await workflow.selectBuiltin(firstScene);
    workflow.startCopy(true);

    const save = workflow.save(true);
    workflow.setCategory("custom");
    pendingSave.resolve(saved);
    await save;

    expect(libraryItemSaved).toHaveBeenCalledWith(saved, "device-a", false, 0);
    expect(workflow.state.selectedItem).toBeUndefined();
    expect(workflow.state.category).toBe("custom");
  });
});
