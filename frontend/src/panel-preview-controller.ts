import { EffectStudioApi } from "./api";
import {
  LivePreviewProgressController,
  type LivePreviewInteraction,
} from "./live-preview-controller";
import { PanelModel } from "./panel-model";
import {
  editorSnapshotProvenance,
  EffectStudioPreviewSession,
  scenePreviewRequest,
  snapshotPreviewRequest,
  type PanelPreviewRequest,
} from "./panel-preview";
import type { ScenePreviewRequest } from "./scene-browser";
import { isEditableEffectContent } from "./effect-editor-model";
import { deviceErrorMessage, errorCode, errorMessage } from "./ui-utils";
import type { PreviewStatus } from "./types";

export function previewStatusMessage(
  status: PreviewStatus | undefined,
): string | undefined {
  if (status?.phase === "cancelled" && status.error_code === "changed_outside") {
    return "The light was changed outside Studio, so Live stopped. Turn Live on to preview again.";
  }
  if (
    status === undefined ||
    (status.phase !== "failed" && status.phase !== "unconfirmed")
  ) {
    return undefined;
  }
  if (status.error_message) {
    return status.error_message;
  }
  const deviceMessage = deviceErrorMessage(status.error_code);
  if (deviceMessage) return deviceMessage;
  switch (status.error_code) {
    case "transport_failed":
      return "Live apply could not reach the light. Turn Live off and on to try again.";
    case "compilation_failed":
      return "Live apply could not prepare this effect.";
    case "device_state_mismatch":
      return "The light accepted the write, but its reported state did not match the requested change.";
    case "device_readback_unknown":
      return "The light accepted the write, but did not provide state readback to confirm it.";
    case null:
    default:
      return "Effect Studio could not confirm whether the Live change completed.";
  }
}

export function previewRequestFailure(error: unknown): {
  title: string;
  message: string;
} {
  switch (errorCode(error)) {
    case "preview_session_not_found":
      return {
        title: "Live session ended",
        message: "Turn Live off and on to start a new preview.",
      };
    case "preview_session_unauthorized":
      return {
        title: "Live session unavailable",
        message: "Turn Live off and on to reconnect to this preview.",
      };
    case undefined:
    default:
      return {
        title: "Live unavailable",
        message: `Could not apply the latest Live change: ${errorMessage(error)}`,
      };
  }
}

export class PanelPreviewController {
  private session?: EffectStudioPreviewSession;
  private rejectedRequestSequence = 0;
  private readonly deviceStatuses = new Map<string, PreviewStatus>();
  private readonly reportedPreviewErrors = new Set<string>();
  private cancellation?: Promise<void>;
  private deferredPreviewRequest?: PanelPreviewRequest;
  private readonly progress = new LivePreviewProgressController({
    changed: (visible) => {
      this.model.patch({ previewProgressVisible: visible });
    },
  });
  public constructor(
    private readonly model: PanelModel,
    private readonly canSubmit?: () => boolean,
  ) {}

  public get ready(): boolean {
    return this.session?.ready === true;
  }

  public canOpen(api: EffectStudioApi): boolean {
    return typeof api.subscribePreview === "function" &&
      typeof api.cancelPreview === "function";
  }

  public async open(
    api: EffectStudioApi,
    subscriptionFailed: (error: Error) => void,
  ): Promise<boolean> {
    this.deferredPreviewRequest = undefined;
    this.reportedPreviewErrors.clear();
    this.deviceStatuses.clear();
    const session = new EffectStudioPreviewSession(
      api,
      (status) => {
        if (status !== undefined) {
          const current = this.deviceStatuses.get(status.config_entry_id);
          if (current?.session_id === status.session_id && status.sequence < current.sequence) return;
          this.deviceStatuses.set(status.config_entry_id, status);
          if (status.config_entry_id !== this.model.selectedDeviceId) {
            return;
          }
        }
        this.acceptStatus(status);
      },
      subscriptionFailed,
      (error) => {
        this.progress.clear();
        this.model.patch({
          previewStatus: undefined,
          previewProgressVisible: false,
        });
        this.rejectedRequestSequence += 1;
        const failure = previewRequestFailure(error);
        this.model.reportError(failure.message, {
          title: failure.title,
          key: `preview-rejected:${this.rejectedRequestSequence}`,
        });
        if (["preview_session_not_found", "preview_session_unauthorized"].includes(errorCode(error) ?? "")) {
          void this.finish();
        }
      },
      () => {
        this.deviceStatuses.clear();
        this.acceptStatus(undefined);
      },
    );
    this.session = session;
    this.progress.reset();
    const opened = await session.open();
    if (!opened || this.session !== session) {
      session.close();
      return false;
    }
    return true;
  }

  public deviceSelected(configEntryId: string): void {
    this.acceptStatus(this.deviceStatuses.get(configEntryId));
  }

  private acceptStatus(status: PreviewStatus | undefined): void {
    if (status && this.model.liveApplyEnabled) {
      this.progress.accept(status);
    } else {
      this.progress.clear();
    }
    this.model.update((model) => {
      model.previewStatus = status;
    });
    if (status?.phase === "cancelled") {
      if (status.error_code === "changed_outside") this.model.patch({ liveApplyEnabled: false });
      void this.finish();
    }
    const message = previewStatusMessage(status);
    if (message && status) {
      const key = `preview:${status.session_id}:${status.sequence}:${status.phase}:${status.error_code ?? ""}`;
      if (!this.reportedPreviewErrors.has(key)) {
        this.reportedPreviewErrors.add(key);
        this.model.reportError(message, {
          title: status.phase === "cancelled" ? "Live stopped" : "Live change failed",
          key,
        });
      }
    }
  }

  public beginEditorTransition(cancelBackend = true): number {
    const editorTransitionEpoch = this.model.editorTransitionEpoch + 1;
    this.deferredPreviewRequest = undefined;
    if (cancelBackend) {
      void this.finish();
    } else {
      this.session?.transition(true);
    }
    this.progress.clear();
    this.model.patch({
      editorTransitionEpoch,
      previewStatus: cancelBackend ? undefined : this.model.previewStatus,
      previewProgressVisible: false,
    });
    return editorTransitionEpoch;
  }

  public scheduleEdited(
    _interaction: LivePreviewInteraction = "committed",
    scene?: ScenePreviewRequest,
  ): void {
    const request = this.currentRequest(scene);
    if (request) {
      this.submit(request);
    }
  }

  public discardDraftPreview(): void {
    this.deferredPreviewRequest = undefined;
    if (!this.cancellation) this.session?.transition(true);
    this.progress.clear();
  }

  public scheduleTemplateSelection(): void {
    const request = this.currentRequest();
    if (request) {
      this.submit(request);
    }
  }

  public scheduleScene(request: ScenePreviewRequest): void {
    const deviceId = this.model.selectedDeviceId;
    if (!this.model.liveApplyEnabled || !deviceId) {
      return;
    }
    this.submit(scenePreviewRequest(request, deviceId));
  }

  public async destinationConsentChanged(): Promise<void> {
    this.deferredPreviewRequest = undefined;
    const draft = this.model.content;
    try {
      await this.session?.stop();
    } catch (error) {
      this.model.reportError(errorMessage(error), { title: "Could not stop Live" });
      return;
    }
    if (draft !== this.model.content) return;
    const request = this.currentRequest();
    if (request) {
      this.submit(request);
    }
  }

  public toggle(scene?: ScenePreviewRequest): void {
    if (this.model.liveApplyEnabled) {
      this.model.update((model) => {
        model.liveApplyEnabled = false;
        model.previewProgressVisible = false;
      });
      this.progress.clear();
      void this.session?.stop().catch((error) => {
        this.model.reportError(errorMessage(error), { title: "Could not stop Live" });
      });
      return;
    }
    this.model.update((model) => {
      model.liveApplyEnabled = true;
    });
    const request = this.currentRequest(scene);
    if (request) {
      this.submit(request);
    }
  }

  public async cancel(): Promise<void> {
    if (!this.model.previewStatus?.can_cancel) return;
    this.model.patch({ liveApplyEnabled: false });
    this.model.rememberLiveApplyChoice();
    await this.finish(true);
  }

  public async finish(restore = false): Promise<void> {
    const session = this.session;
    if (!session) {
      return;
    }
    const cancellation = this.cancellation ?? session.finish(restore, this.model.selectedDeviceId);
    this.cancellation = cancellation;
    let succeeded = false;
    try {
      await cancellation;
      succeeded = true;
    } catch (error) {
      if (errorCode(error) !== "preview_session_not_found") {
        this.model.reportError(errorMessage(error), { title: restore ? "Could not cancel Live" : "Could not release Live" });
      } else {
        succeeded = true;
      }
    } finally {
      if (this.cancellation === cancellation) {
        this.cancellation = undefined;
        const deferred = this.deferredPreviewRequest;
        this.deferredPreviewRequest = undefined;
        if (succeeded && deferred) {
          this.submit(deferred);
        }
      }
    }
  }

  public async waitForRelease(): Promise<void> {
    await this.cancellation?.catch(() => undefined);
  }

  public dispose(): void {
    this.progress.reset();
    this.deferredPreviewRequest = undefined;
    this.session?.close();
    this.session = undefined;
    this.reportedPreviewErrors.clear();
    this.model.update((model) => {
      model.previewStatus = undefined;
      model.previewProgressVisible = false;
    });
  }

  public submit(request: PanelPreviewRequest): void {
    if (request.kind === "snapshot" && request.content.kind === "scene_groups" &&
        (request.content !== this.model.content || !this.model.canApplyCurrentContent)) return;
    if (request.kind === "snapshot" && this.model.destinationRangeFor(request.content) !== undefined) {
      const current = this.model.destinationConsentFor(request.content);
      if (
        current === undefined ||
        request.destinationConsent?.config_entry_id !== current.config_entry_id ||
        request.destinationConsent?.destination !== current.destination ||
        request.destinationConsent?.minimum !== current.minimum ||
        request.destinationConsent?.maximum !== current.maximum
      ) {
        return;
      }
    }
    if (this.cancellation) {
      this.deferredPreviewRequest = request;
      return;
    }
    if (
      this.model.liveApplyEnabled &&
      request.configEntryId === this.model.selectedDeviceId &&
      (this.canSubmit ? this.canSubmit() : true)
    ) {
      this.session?.submit(request);
    }
  }

  private currentRequest(
    scene?: ScenePreviewRequest,
  ): PanelPreviewRequest | undefined {
    if (!this.model.liveApplyEnabled || !this.model.selectedDeviceId) {
      return undefined;
    }
    if (this.model.section === "scenes" && !this.model.sceneEditorOpen) {
      return scene
        ? scenePreviewRequest(scene, this.model.selectedDeviceId)
        : undefined;
    }
    if (
      !this.canPreview ||
      !this.model.editorOwnedByActiveView ||
      !isEditableEffectContent(this.model.content)
    ) {
      return undefined;
    }
    return snapshotPreviewRequest(
      this.model.selectedDeviceId,
      this.model.name.trim() || "Live preview",
      this.model.content,
      editorSnapshotProvenance(this.model.editorSource),
      undefined,
      this.model.diyDestinationConsent,
    );
  }

  private get canPreview(): boolean {
    return (
      isEditableEffectContent(this.model.content) &&
      this.model.canControlSelectedDevice &&
      !this.model.deletingCurrentItem &&
      this.model.previewCapability === "supported" &&
      (!this.model.diyDestinationRequired ||
        this.model.diyDestinationConsent !== undefined) &&
      this.model.selectedDevice !== undefined &&
      this.session?.ready === true
    );
  }
}
