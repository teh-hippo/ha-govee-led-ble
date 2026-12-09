import { expect, test, vi } from "vitest";

import type { EffectStudioApi } from "../../src/api";
import { cloneBuiltInDefaultBaselines } from "../../src/built-in-default-state";
import { LivePreviewProgressController } from "../../src/live-preview-controller";
import { PanelModel } from "../../src/panel-model";
import {
  createPreviewChannelId,
  editorSnapshotProvenance,
  EffectStudioPreviewSession,
  snapshotPreviewRequest,
  type PanelPreviewRequest,
} from "../../src/panel-preview";
import {
  PanelPreviewController,
  previewRequestFailure,
  previewStatusMessage,
} from "../../src/panel-preview-controller";
import type { ScenePreviewRequest } from "../../src/scene-browser-model";
import type { PreviewStatus } from "../../src/types";
import { device, installTestCatalogue, painted } from "./panel-test-support";

test("preview channels fall back to getRandomValues outside secure contexts", () => {
  const channelId = createPreviewChannelId(
    null,
    (values) => {
      values.forEach((_value, index) => {
        values[index] = index;
      });
      return values;
    },
  );

  expect(channelId).toBe("00010203-0405-4607-8809-0a0b0c0d0e0f");
});

test("snapshot provenance uses only exact catalogue template identity", () => {
  const catalogueSource = {
    kind: "catalogue" as const,
    owner: { section: "custom" as const, category: "single-layer" as const },
    selectionIdentity: "template:single:1:0",
    label: "Flow",
  };
  const provenance = editorSnapshotProvenance(catalogueSource);
  const request = snapshotPreviewRequest(
    "entry-a",
    "Flow",
    {
      kind: "palette",
      family: 1,
      variant: 0,
      speed: 50,
      palette: [[255, 0, 0]],
    },
    false,
    provenance,
  );

  expect(provenance).toEqual({
    origin_kind: "catalogue_template",
    origin_id: catalogueSource.selectionIdentity,
  });
  expect(request).toMatchObject({ provenance });
  expect(
    editorSnapshotProvenance({
      kind: "saved",
      owner: catalogueSource.owner,
      itemId: "saved-a",
    }),
  ).toBeUndefined();
  expect(
    editorSnapshotProvenance({
      kind: "new",
      owner: catalogueSource.owner,
    }),
  ).toBeUndefined();
});

test("Live renews and re-subscribes for two on/off cycles", async () => {
  const sessionIds: string[] = [];
  const subscribed: Array<(status: PreviewStatus) => void> = [];
  const previewSnapshot = vi.fn().mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (sessionId: string, callback: (status: PreviewStatus) => void) => {
        sessionIds.push(sessionId);
        subscribed.push(callback);
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue([]),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  const selected = device("entry-a", "TEST-PAINT");
  model.devices = [selected];
  model.selectedDeviceId = selected.config_entry_id;
  installTestCatalogue(model);
  model.editorSource = {
    kind: "new",
    owner: { section: "custom", category: "single-layer" },
  };
  model.content = painted();
  model.contentCompatibility = {
    deviceId: selected.config_entry_id,
    content: model.content,
    result: { state: "compatible", reasons: [], version: 1 },
  };
  model.liveApplyEnabled = false;
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);

  preview.toggle();
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledTimes(1));
  expect(previewSnapshot.mock.calls[0][0]).toBe(sessionIds[0]);

  preview.toggle();
  await vi.waitFor(() => expect(sessionIds).toHaveLength(2));
  expect(sessionIds[1]).not.toBe(sessionIds[0]);

  preview.toggle();
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledTimes(2));
  expect(previewSnapshot.mock.calls[1][0]).toBe(sessionIds[1]);
  subscribed[1](status(2, "written", sessionIds[1]));
  expect(model.previewStatus?.session_id).toBe(sessionIds[1]);

  preview.toggle();
  await vi.waitFor(() => expect(sessionIds).toHaveLength(3));
  expect(sessionIds[2]).not.toBe(sessionIds[1]);
  expect(api.cancelPreview).toHaveBeenCalledTimes(2);
});

test("Live cancellation surfaces partial restoration outcomes", async () => {
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(["restored_static"]),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);

  await preview.cancel("entry-a");

  expect(model.previewNotice).toContain("static appearance");
});

function deferred<T>() {
  let resolve!: (value: T) => void;
  let reject!: (reason: unknown) => void;
  const promise = new Promise<T>((complete, fail) => {
    resolve = complete;
    reject = fail;
  });
  return { promise, resolve, reject };
}

function request(name: string): PanelPreviewRequest & { kind: "snapshot" } {
  return {
    kind: "snapshot",
    configEntryId: "entry-a",
    name,
    content: {
      kind: "palette",
      family: 0,
      variant: 0,
      speed: 50,
      palette: [[255, 0, 0]],
    },
    fingerprint: name,
  };
}

function status(
  sequence: number,
  phase: PreviewStatus["phase"],
  sessionId = "session-a",
  configEntryId = "entry-a",
): PreviewStatus {
  return {
    session_id: sessionId,
    revision: sequence,
    sequence,
    config_entry_id: configEntryId,
    phase,
    content_kind: "layered",
    confidence: "unknown",
    error_code: null,
    error_message: null,
    write_disposition: "unknown",
    persist_default: false,
    scene_id: null,
    effect_id: null,
    default_action: null,
  };
}

test("latest desired request replaces pending admissions without local statuses", async () => {
  const first = deferred<void>();
  const previewSnapshot = vi
    .fn()
    .mockReturnValueOnce(first.promise)
    .mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  const statuses: (PreviewStatus | undefined)[] = [];
  const session = new EffectStudioPreviewSession(
    api,
    (value) => statuses.push(value),
    () => undefined,
  );
  await session.open();

  session.submit(request("First"));
  session.submit(request("Second"));
  session.submit(request("Third"));

  expect(previewSnapshot).toHaveBeenCalledTimes(1);
  expect(previewSnapshot).toHaveBeenNthCalledWith(
    1,
    expect.any(String),
    1,
    "entry-a",
    "First",
    expect.any(Object),
    undefined,
    undefined,
  );
  expect(statuses).toEqual([]);

  first.resolve();
  await vi.waitFor(() => {
    expect(previewSnapshot).toHaveBeenCalledTimes(2);
  });
  expect(previewSnapshot).toHaveBeenNthCalledWith(
    2,
    expect.any(String),
    3,
    "entry-a",
    "Third",
    expect.any(Object),
    undefined,
    undefined,
  );
});

test("obsolete admission rejection waits for the newer desired request", async () => {
  const first = deferred<void>();
  const rejection = {
    code: "invalid_format",
    message: "Preview was superseded during connection preparation",
  };
  const previewSnapshot = vi
    .fn()
    .mockReturnValueOnce(first.promise)
    .mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  const requestFailed = vi.fn();
  const session = new EffectStudioPreviewSession(
    api,
    () => undefined,
    () => undefined,
    requestFailed,
  );
  await session.open();

  session.submit(request("Rejected"));
  session.submit(request("Newest"));
  first.reject(rejection);
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledTimes(2));

  expect(previewSnapshot).toHaveBeenNthCalledWith(
    2,
    expect.any(String),
    2,
    "entry-a",
    "Newest",
    expect.any(Object),
    undefined,
    undefined,
  );
  expect(requestFailed).not.toHaveBeenCalled();
});

test("catalogue provenance reaches snapshot admission unchanged", async () => {
  const previewSnapshot = vi.fn().mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  const session = new EffectStudioPreviewSession(
    api,
    () => undefined,
    () => undefined,
  );
  await session.open();
  const provenance = {
    origin_kind: "catalogue_template" as const,
    origin_id: "template:single:1:0",
  };
  session.submit({
    ...request("Flow"),
    provenance,
  });

  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledOnce());
  expect(previewSnapshot).toHaveBeenCalledWith(
    expect.any(String),
    1,
    "entry-a",
    "Flow",
    expect.any(Object),
    undefined,
    provenance,
  );
});

test("queued default persistence remains dirty when Live is cancelled", async () => {
  vi.stubGlobal("window", {
    setTimeout: vi.fn().mockReturnValue(1),
    clearTimeout: vi.fn(),
  });
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (value: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  const catalogue = {
    kind: "palette" as const,
    family: 0,
    variant: 0,
    speed: 50,
    palette: [[255, 0, 0] as [number, number, number]],
  };
  const edited = { ...catalogue, speed: 75 };
  model.selectedDeviceId = "entry-a";
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "single-layer" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);

  subscribed({
    ...status(1, "queued", channelId),
    content_kind: edited.kind,
    persist_default: true,
    default_action: "set",
  });
  expect(model.builtInDefaultDirty).toBe(true);

  await preview.cancel();

  expect(model.builtInDefaultDirty).toBe(true);
  vi.mocked(api.cancelPreview).mockRejectedValueOnce(new Error("Restore failed"));
  await expect(preview.cancel("entry-a", true)).rejects.toThrow("Restore failed");
  vi.unstubAllGlobals();
});

test("edits wait for Live recovery before starting a new preview epoch", async () => {
  const cancellation = deferred<void>();
  const previewSnapshot = vi.fn().mockResolvedValue(undefined);
  const previewScene = vi.fn().mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    previewSnapshot,
    previewScene,
    cancelPreview: vi.fn().mockReturnValue(cancellation.promise),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.isAdmin = true;
  const selectedDevice = device("entry-a", "TEST-PAINT");
  model.devices = [selectedDevice];
  model.selectedDeviceId = "entry-a";
  installTestCatalogue(model);
  model.modelCatalogue!.painted!.effects = [{ id: "cycle", label: "Cycle" }];
  model.customEffectCategory = "advanced";
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "advanced" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = painted();
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    model.content,
    model.content,
    false,
  );
  model.contentCompatibility = {
    deviceId: model.selectedDeviceId!,
    content: model.content,
    result: { state: "compatible", reasons: [], version: 1 },
  };
  model.liveApplyEnabled = false;
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);

  expect(model.previewCapability).toBe("supported");
  expect(model.editorOwnedByActiveView).toBe(true);
  preview.toggle();
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledOnce());
  preview.toggle();
  model.section = "scenes";
  preview.toggle();
  const scene: ScenePreviewRequest = {
    kind: "scene",
    scene: {
      scene_id: 1,
      effect_id: 2,
      category_id: 3,
      category: "test",
      display_name: "Scene",
      selector_only: true,
      parameter_kind: "none",
      speed: null,
    },
    speedIndex: null,
  };
  preview.scheduleScene(scene);
  expect(previewSnapshot).toHaveBeenCalledOnce();

  cancellation.resolve();
  await vi.waitFor(() => expect(previewScene).toHaveBeenCalledOnce());
  if (scene.kind !== "scene") throw new Error("expected scene preview");
  expect(previewScene).toHaveBeenCalledWith(
    expect.any(String),
    2,
    "entry-a",
    scene.scene,
    null,
    undefined,
  );
});

test("editor transitions invalidate deferred scene previews", async () => {
  const cancellation = deferred<void>();
  const previewScene = vi.fn().mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockReturnValue(cancellation.promise),
    previewScene,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  const cancel = preview.cancel();
  preview.scheduleScene({
    kind: "scene",
    scene: {
      scene_id: 1,
      effect_id: 2,
      category_id: 3,
      category: "test",
      display_name: "Scene",
      selector_only: true,
      parameter_kind: "none",
      speed: null,
    },
    speedIndex: null,
  });
  preview.beginEditorTransition();
  cancellation.resolve();
  await cancel;

  expect(previewScene).not.toHaveBeenCalled();
});

test("confirmed default persistence refreshes the authoritative baseline", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  const catalogue = {
    kind: "palette" as const,
    family: 0,
    variant: 0,
    speed: 50,
    palette: [[255, 0, 0] as [number, number, number]],
  };
  const edited = { ...catalogue, speed: 75 };
  const templateDefault = vi.fn().mockResolvedValue({
    template_id: "template:single:0:0",
    content: edited,
    catalogue_content: catalogue,
    has_default: true,
  });
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (value: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    templateDefault,
    previewSnapshot: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "single-layer" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  preview.submit({
    ...request("Fade"),
    persistDefault: true,
    provenance: {
      origin_kind: "catalogue_template",
      origin_id: "template:single:0:0",
    },
  });

  subscribed({
    ...status(1, "confirmed", channelId),
    content_kind: edited.kind,
    persist_default: true,
    default_action: "set",
  });

  await vi.waitFor(() => expect(templateDefault).toHaveBeenCalledOnce());
  expect(model.builtInDefaultDirty).toBe(false);
  expect(model.builtInBaselines?.hasDefault).toBe(true);
});

test("storage-only completion does not replace the selected device status", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (status: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  const takeover = status(2, "written", "session-b");
  subscribed(takeover);
  subscribed({
    ...status(1, "written", channelId),
    revision: 3,
    persist_default: true,
    storage_only: true,
  });
  expect(model.previewStatus).toEqual(takeover);
  expect(model.previewDefaultStatus?.storage_only).toBe(true);

  model.selectedDeviceId = "entry-b";
  preview.deviceSelected("entry-b");
  model.selectedDeviceId = "entry-a";
  preview.deviceSelected("entry-a");

  expect(model.previewStatus).toEqual(takeover);
});

test("remote scene failure cannot own a local catalogue Auto Save", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  const catalogue = {
    kind: "palette" as const,
    family: 0,
    variant: 0,
    speed: 50,
    palette: [[255, 0, 0] as [number, number, number]],
  };
  const edited = { ...catalogue, speed: 75 };
  const previewSnapshot = vi.fn().mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (value: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "single-layer" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  preview.submit({
    ...request("Local Auto Save"),
    persistDefault: true,
    provenance: {
      origin_kind: "catalogue_template",
      origin_id: "template:single:0:0",
    },
  });
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledOnce());

  subscribed({
    ...status(1, "failed", "remote-session"),
    revision: 1,
    content_kind: "scene_builtin",
    persist_default: true,
    scene_id: 1,
    effect_id: 2,
    default_action: "set",
    error_code: "storage_failed",
  });
  expect(model.autoSaveFailed).toBe(false);

  subscribed({
    ...status(1, "failed", channelId),
    revision: 2,
    persist_default: true,
    default_action: "set",
    error_code: "storage_failed",
  });
  expect(model.autoSaveFailed).toBe(true);
});

test("local save completion survives Live cancellation and reconnect", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let connectionReady!: () => void;
  let channelId!: string;
  const catalogue = {
    kind: "palette" as const,
    family: 0,
    variant: 0,
    speed: 50,
    palette: [[255, 0, 0] as [number, number, number]],
  };
  const edited = { ...catalogue, speed: 75 };
  const templateDefault = vi.fn().mockResolvedValue({
    template_id: "template:single:0:0",
    content: edited,
    catalogue_content: catalogue,
    has_default: true,
  });
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (status: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockImplementation((callback: () => void) => {
      connectionReady = callback;
      return () => undefined;
    }),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot: vi.fn().mockResolvedValue(undefined),
    templateDefault,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "single-layer" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  preview.submit({
    ...request("Reconnect Auto Save"),
    persistDefault: true,
    provenance: {
      origin_kind: "catalogue_template",
      origin_id: "template:single:0:0",
    },
  });
  await preview.cancel();
  connectionReady();

  subscribed({
    ...status(1, "written", channelId),
    persist_default: true,
    default_action: "set",
    storage_only: true,
  });

  await vi.waitFor(() => expect(templateDefault).toHaveBeenCalledOnce());
  expect(model.builtInDefaultDirty).toBe(false);
});

test("a dropped default refresh retries the replayed save outcome", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  let connectionReady!: () => void;
  const catalogue = {
    kind: "palette" as const,
    family: 0,
    variant: 0,
    speed: 50,
    palette: [[255, 0, 0] as [number, number, number]],
  };
  const edited = { ...catalogue, speed: 75 };
  const templateDefault = vi
    .fn()
    .mockRejectedValueOnce(new Error("Connection lost"))
    .mockResolvedValueOnce({
      template_id: "template:single:0:0",
      content: edited,
      catalogue_content: catalogue,
      has_default: true,
    });
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (status: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockImplementation((callback: () => void) => {
      connectionReady = callback;
      return () => undefined;
    }),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot: vi.fn().mockResolvedValue(undefined),
    templateDefault,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "single-layer" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  preview.submit({
    ...request("Retry default refresh"),
    persistDefault: true,
    provenance: {
      origin_kind: "catalogue_template",
      origin_id: "template:single:0:0",
    },
  });
  const completion = {
    ...status(1, "written", channelId),
    persist_default: true,
    default_action: "set" as const,
    storage_only: true,
  };

  subscribed(completion);
  await vi.waitFor(() => expect(templateDefault).toHaveBeenCalledOnce());
  expect(model.builtInDefaultDirty).toBe(true);
  connectionReady();
  subscribed(completion);

  await vi.waitFor(() => expect(templateDefault).toHaveBeenCalledTimes(2));
  expect(model.builtInDefaultDirty).toBe(false);
});

test("snapshot completion retains a save request still waiting to resend", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let snapshotComplete!: () => void;
  let ready!: () => void;
  let channelId!: string;
  const catalogue = {
    kind: "palette" as const,
    family: 0,
    variant: 0,
    speed: 50,
    palette: [[255, 0, 0] as [number, number, number]],
  };
  const edited = { ...catalogue, speed: 75 };
  const previewSnapshot = vi
    .fn()
    .mockRejectedValueOnce({
      type: "result",
      success: false,
      error: { code: 3, message: "Connection lost" },
    })
    .mockResolvedValueOnce(undefined);
  const templateDefault = vi.fn().mockResolvedValue({
    template_id: "template:single:0:0",
    content: edited,
    catalogue_content: catalogue,
    has_default: true,
  });
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (status: PreviewStatus) => void,
        _error: (error: Error) => void,
        complete: () => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        snapshotComplete = complete;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockImplementation((callback: () => void) => {
      ready = callback;
      return () => undefined;
    }),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
    templateDefault,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  model.editorSource = {
    kind: "catalogue",
    owner: { section: "custom", category: "single-layer" },
    selectionIdentity: "template:single:0:0",
    label: "Flow",
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  preview.submit({
    ...request("Retried save"),
    persistDefault: true,
    provenance: {
      origin_kind: "catalogue_template",
      origin_id: "template:single:0:0",
    },
  });
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledOnce());

  snapshotComplete();
  ready();
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledTimes(2));
  subscribed({
    ...status(1, "written", channelId),
    persist_default: true,
    default_action: "set",
    storage_only: true,
  });

  await vi.waitFor(() => expect(templateDefault).toHaveBeenCalledOnce());
  expect(model.builtInDefaultDirty).toBe(false);
});

test("layered scene Auto Save refreshes the advanced editor baseline", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  const catalogue = {
    kind: "scene_layered" as const,
    template: {
      scene_id: 1,
      effect_id: 2,
    },
    layers: [] ,
    speed_index: null,
    padding_len: 0,
  };
  const edited = { ...catalogue, speed_index: 1 };
  const sceneDetail = vi.fn().mockResolvedValue({
    scene: {
      scene_id: 1,
      effect_id: 2,
      category_id: 3,
      category: "test",
      display_name: "Scene",
      selector_only: false,
      parameter_kind: "none",
      speed: null,
    },
    content: edited,
    catalogue_content: catalogue,
    has_default: true,
  });
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (status: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot: vi.fn().mockResolvedValue(undefined),
    sceneDetail,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  model.editorSource = {
    kind: "scene",
    owner: { section: "scenes" },
  };
  model.content = edited;
  model.builtInBaselines = cloneBuiltInDefaultBaselines(
    catalogue,
    catalogue,
    false,
  );
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  preview.submit({
    kind: "snapshot",
    configEntryId: "entry-a",
    name: "Layered Scene",
    content: edited,
    persistDefault: true,
    fingerprint: "layered-scene",
  });

  subscribed({
    ...status(1, "written", channelId),
    content_kind: "scene_layered",
    persist_default: true,
    scene_id: 1,
    effect_id: 2,
    default_action: "set",
  });

  await vi.waitFor(() => expect(sceneDetail).toHaveBeenCalledOnce());
  expect(model.builtInDefaultDirty).toBe(false);
});

test("connection loss retains and resubmits the same desired revision", async () => {
  let ready!: () => void;
  const connectionLost = {
    type: "result",
    success: false,
    error: { code: 3, message: "Connection lost" },
  };
  const previewSnapshot = vi
    .fn()
    .mockRejectedValueOnce(connectionLost)
    .mockResolvedValueOnce(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockImplementation((callback: () => void) => {
      ready = callback;
      return () => undefined;
    }),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot,
  } as unknown as EffectStudioApi;
  const requestFailed = vi.fn();
  const session = new EffectStudioPreviewSession(
    api,
    () => undefined,
    () => undefined,
    requestFailed,
  );
  await session.open();
  session.submit(request("Reconnect"));
  await vi.waitFor(() => {
    expect(previewSnapshot).toHaveBeenCalledTimes(1);
  });

  ready();
  await vi.waitFor(() => {
    expect(previewSnapshot).toHaveBeenCalledTimes(2);
  });

  const first = previewSnapshot.mock.calls[0];
  const second = previewSnapshot.mock.calls[1];
  expect(second.slice(0, 2)).toEqual(first.slice(0, 2));
  expect(requestFailed).not.toHaveBeenCalled();
});

test("definite admission rejection is surfaced without a fabricated status", async () => {
  const rejection = {
    code: "invalid_format",
    message: "The preview effect is invalid.",
  };
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot: vi.fn().mockRejectedValue(rejection),
  } as unknown as EffectStudioApi;
  const statuses: (PreviewStatus | undefined)[] = [];
  const requestFailed = vi.fn();
  const session = new EffectStudioPreviewSession(
    api,
    (value) => statuses.push(value),
    () => undefined,
    requestFailed,
  );
  await session.open();
  session.submit(request("Invalid"));

  await vi.waitFor(() => {
    expect(requestFailed).toHaveBeenCalledWith(rejection);
  });
  expect(statuses).toEqual([]);
});

test("editor transitions reject late status from the stable channel", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  let channelId!: string;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        sessionId: string,
        callback: (value: PreviewStatus) => void,
      ) => {
        channelId = sessionId;
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
    previewSnapshot: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const statuses: (PreviewStatus | undefined)[] = [];
  const session = new EffectStudioPreviewSession(
    api,
    (value) => statuses.push(value),
    () => undefined,
  );
  await session.open();
  session.submit(request("Preview"));
  const failed = {
    ...status(1, "failed", channelId),
    error_code: "transport_failed",
  };

  subscribed(failed);
  session.transition();
  subscribed(failed);

  expect(statuses).toEqual([failed, undefined]);
  session.close();
  expect(api.cancelPreview).toHaveBeenCalledWith(channelId);
});

test("closing an expired preview channel does not log a warning", async () => {
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockRejectedValue({
      code: "preview_session_not_found",
    }),
  } as unknown as EffectStudioApi;
  const warning = vi.spyOn(console, "warn").mockImplementation(() => undefined);
  const session = new EffectStudioPreviewSession(
    api,
    () => undefined,
    () => undefined,
  );
  await session.open();

  session.close();
  await vi.waitFor(() => {
    expect(api.cancelPreview).toHaveBeenCalledOnce();
  });
  expect(warning).not.toHaveBeenCalled();
  warning.mockRestore();
});

test("slow writes show delayed progress and terminal statuses clear it", () => {
  let nextTimer = 1;
  const timers = new Map<number, () => void>();
  const visible: boolean[] = [];
  const progress = new LivePreviewProgressController({
    changed: (value) => visible.push(value),
    now: () => 0,
    setTimer: (callback) => {
      const id = nextTimer++;
      timers.set(id, callback);
      return id;
    },
    clearTimer: (id) => {
      timers.delete(id);
    },
  });

  progress.accept(status(1, "queued"));
  expect(timers.size).toBe(1);
  const [timerId, showProgress] = [...timers.entries()][0];
  timers.delete(timerId);
  showProgress();
  expect(visible).toEqual([true]);
  progress.accept(status(1, "written"));
  expect(visible).toEqual([true, false]);

  progress.accept(status(2, "queued"));
  progress.accept(status(2, "failed"));
  expect(timers.size).toBe(0);
});

test("device changes reset progress ownership", () => {
  let nextTimer = 1;
  const timers = new Map<number, () => void>();
  const progress = new LivePreviewProgressController({
    changed: () => undefined,
    setTimer: (callback) => {
      const id = nextTimer++;
      timers.set(id, callback);
      return id;
    },
    clearTimer: (id) => {
      timers.delete(id);
    },
  });

  progress.accept(status(1, "queued", "session-a", "entry-a"));
  progress.accept(status(2, "queued", "session-a", "entry-b"));

  expect(timers.size).toBe(1);
});

test("preview failure messages distinguish failures from unconfirmed readback", () => {
  expect(
    previewStatusMessage({
      ...status(1, "failed"),
      error_code: "transport_failed",
    }),
  ).toBe(
    "Live apply could not reach the light. Turn Live off and on to try again.",
  );
  expect(
    previewStatusMessage({
      ...status(2, "unconfirmed"),
      error_code: "device_state_mismatch",
    }),
  ).toContain("reported state did not match");
  expect(previewStatusMessage(status(3, "confirmed"))).toBeUndefined();
});

test("Live status is shared across preview sessions per device", async () => {
  let subscribed!: (value: PreviewStatus) => void;
  const updates: PreviewStatus[] = [];
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (_sessionId: string, callback: (value: PreviewStatus) => void) => {
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const session = new EffectStudioPreviewSession(
    api,
    (value) => {
      if (value) {
        updates.push(value);
      }
    },
    vi.fn(),
  );
  await session.open();

  subscribed(status(8, "queued", "other-user-session"));
  subscribed({ ...status(7, "failed", "other-user-session"), revision: 7 });

  expect(updates).toHaveLength(1);
  expect(updates[0].session_id).toBe("other-user-session");
  session.close();
});

test("device and save outcomes use independent reconnect revision streams", async () => {
  let subscribed!: (value: PreviewStatus) => void;
  const updates: PreviewStatus[] = [];
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (_sessionId: string, callback: (value: PreviewStatus) => void) => {
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const session = new EffectStudioPreviewSession(
    api,
    (value) => {
      if (value) updates.push(value);
    },
    vi.fn(),
  );
  await session.open();
  const deviceStatus = {
    ...status(3, "failed"),
    persist_default: true,
    error_code: "storage_failed",
  };

  subscribed(deviceStatus);
  subscribed({ ...deviceStatus, storage_only: true });

  expect(updates).toEqual([
    deviceStatus,
    { ...deviceStatus, storage_only: true },
  ]);
});

test("connection recovery accepts revisions from a restarted backend", async () => {
  let subscribed!: (value: PreviewStatus) => void;
  let connectionReady!: () => void;
  const updates: PreviewStatus[] = [];
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (_sessionId: string, callback: (value: PreviewStatus) => void) => {
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockImplementation((callback: () => void) => {
      connectionReady = callback;
      return () => undefined;
    }),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const session = new EffectStudioPreviewSession(
    api,
    (value) => {
      if (value) updates.push(value);
    },
    vi.fn(),
  );
  await session.open();

  subscribed({ ...status(1, "written"), revision: 42 });
  subscribed({ ...status(2, "confirmed"), revision: 43 });
  connectionReady();
  subscribed({ ...status(3, "written"), revision: 1 });

  expect(updates.map((value) => value.revision)).toEqual([42, 43, 1]);
  session.close();
});

test("selecting a device restores its latest shared Live status", async () => {
  let subscribed!: (value: PreviewStatus) => void;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (_sessionId: string, callback: (value: PreviewStatus) => void) => {
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  const preview = new PanelPreviewController(model);
  await preview.open(api, vi.fn());

  const current = status(1, "confirmed", "other-session", "entry-b");
  subscribed({ ...current, revision: 4 });
  expect(model.previewStatus).toBeUndefined();

  model.selectedDeviceId = "entry-b";
  preview.deviceSelected("entry-b");

  expect(model.previewStatus).toEqual(expect.objectContaining({
    config_entry_id: "entry-b",
    session_id: "other-session",
    revision: 4,
  }));
  preview.dispose();
});

test("reconnect replaces the shared status snapshot when the backend is empty", async () => {
  let subscribed!: (value: PreviewStatus) => void;
  let connectionReady!: () => void;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (_sessionId: string, callback: (value: PreviewStatus) => void) => {
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockImplementation((callback: () => void) => {
      connectionReady = callback;
      return () => undefined;
    }),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  const preview = new PanelPreviewController(model);
  await preview.open(api, vi.fn());

  subscribed({
    ...status(1, "written", "other-session", "entry-a"),
    revision: 4,
  });
  expect(model.previewStatus?.phase).toBe("written");

  connectionReady();
  preview.deviceSelected("entry-a");

  expect(model.previewStatus).toBeUndefined();
  expect(model.previewProgressVisible).toBe(false);
  preview.dispose();
});

test("rejected Live requests explain the recovery action", () => {
  expect(
    previewRequestFailure({
      code: "preview_session_not_found",
    }),
  ).toEqual({
    title: "Live session ended",
    message: "Turn Live off and on to start a new preview.",
  });
  expect(previewRequestFailure(new Error("offline"))).toEqual({
    title: "Live unavailable",
    message: "Could not apply the latest Live change: offline",
  });
});
