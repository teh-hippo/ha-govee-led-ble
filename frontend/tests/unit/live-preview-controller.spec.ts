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

test("Live off keeps the channel and eligible Cancel across two cycles", async () => {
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
    stopPreview: vi.fn().mockResolvedValue(undefined),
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
  subscribed[0]({ ...status(1, "confirmed", sessionIds[0]), can_cancel: true });

  preview.toggle();
  expect(api.stopPreview).toHaveBeenCalledWith(sessionIds[0], 1);
  expect(model.previewStatus?.can_cancel).toBe(true);

  preview.toggle();
  await vi.waitFor(() => expect(previewSnapshot).toHaveBeenCalledTimes(2));
  expect(previewSnapshot.mock.calls[1][0]).toBe(sessionIds[0]);
  subscribed[0]({ ...status(2, "confirmed", sessionIds[0]), can_cancel: true });

  preview.discardDraftPreview();
  expect(model.previewStatus?.can_cancel).toBe(true);
  expect(previewSnapshot).toHaveBeenCalledTimes(2);
  expect(api.cancelPreview).not.toHaveBeenCalled();

  preview.toggle();
  expect(api.stopPreview).toHaveBeenCalledWith(sessionIds[0], 2);
  await preview.cancel();
  expect(sessionIds).toHaveLength(2);
  expect(api.cancelPreview).toHaveBeenCalledOnce();
});

test("Live cancellation is not sent without exact recovery", async () => {
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    cancelPreview: vi.fn(),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);

  await preview.cancel();

  expect(api.cancelPreview).not.toHaveBeenCalled();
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
    can_cancel: false,
    scene_id: null,
    effect_id: null,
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
    provenance,
  );
});

test("an unsaved default remains dirty when Live is cancelled", async () => {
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
    can_cancel: true,
  });
  expect(model.builtInDefaultDirty).toBe(true);

  await preview.cancel();

  expect(model.builtInDefaultDirty).toBe(true);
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
    stopPreview: vi.fn().mockReturnValue(cancellation.promise),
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
  );
});

test("editor transitions invalidate deferred scene previews", async () => {
  const cancellation = deferred<void>();
  const previewScene = vi.fn().mockResolvedValue(undefined);
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    releasePreview: vi.fn().mockReturnValue(cancellation.promise),
    previewScene,
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  const preview = new PanelPreviewController(model);
  await preview.open(api, () => undefined);
  const cancel = preview.finish();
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

test("selecting another device does not display the previous device's status", async () => {
  let subscribed!: (status: PreviewStatus) => void;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (
        _sessionId: string,
        callback: (status: PreviewStatus) => void,
      ) => {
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
  expect(model.previewStatus).toEqual(takeover);

  model.selectedDeviceId = "entry-b";
  preview.deviceSelected("entry-b");
  expect(model.previewStatus).toBeUndefined();
  model.selectedDeviceId = "entry-a";
  preview.deviceSelected("entry-a");

  expect(model.previewStatus).toEqual(takeover);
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
    releasePreview: vi.fn().mockResolvedValue(undefined),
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
  expect(api.releasePreview).toHaveBeenCalledWith(channelId);
});

test("closing an expired preview channel does not log a warning", async () => {
  const api = {
    subscribePreview: vi.fn().mockResolvedValue(() => undefined),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    releasePreview: vi.fn().mockRejectedValue({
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
    expect(api.releasePreview).toHaveBeenCalledOnce();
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

test("Live explains an outside change and ignores an older edit's result", async () => {
  vi.stubGlobal("window", globalThis);
  let subscribed!: (value: PreviewStatus) => void;
  const api = {
    subscribePreview: vi.fn().mockImplementation(
      async (_sessionId: string, callback: (value: PreviewStatus) => void) => {
        subscribed = callback;
        return () => undefined;
      },
    ),
    onConnectionReady: vi.fn().mockReturnValue(() => undefined),
    releasePreview: vi.fn().mockResolvedValue(undefined),
    cancelPreview: vi.fn().mockResolvedValue(undefined),
  } as unknown as EffectStudioApi;
  const model = new PanelModel(() => undefined);
  model.selectedDeviceId = "entry-a";
  model.liveApplyEnabled = true;
  const reportError = vi.spyOn(model, "reportError");
  const preview = new PanelPreviewController(model);
  await preview.open(api, vi.fn());

  subscribed({ ...status(2, "queued", "session-a", "entry-a"), revision: 2 });
  subscribed({ ...status(1, "failed", "session-a", "entry-a"), revision: 3 });
  expect(model.previewStatus).toMatchObject({ sequence: 2, phase: "queued" });
  expect(reportError).not.toHaveBeenCalled();

  subscribed({
    ...status(2, "cancelled", "session-a", "entry-a"),
    error_code: "changed_outside",
    revision: 4,
  });
  expect(model.liveApplyEnabled).toBe(false);
  expect(reportError).toHaveBeenCalledWith(
    expect.stringContaining("changed outside Studio"),
    expect.objectContaining({ title: "Live stopped" }),
  );
  preview.dispose();
  vi.unstubAllGlobals();
});
