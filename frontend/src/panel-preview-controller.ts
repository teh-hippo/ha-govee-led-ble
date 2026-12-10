import { EffectStudioApi } from "./api";
import { cloneBuiltInDefaultBaselines } from "./built-in-default-state";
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
import { isSceneContent } from "./scene-browser-model";
import {
  cloneEditableEffect,
  isEditableEffectContent,
} from "./effect-editor-model";
import { errorCode, errorMessage } from "./ui-utils";
import type {
  CatalogueTemplateDefaultDetail,
  EffectContent,
  PreviewStatus,
  SceneDetail,
} from "./types";

export function previewStatusMessage(
  status: PreviewStatus | undefined,
): string | undefined {
  if (
    status === undefined ||
    (status.phase !== "failed" && status.phase !== "unconfirmed")
  ) {
    return undefined;
  }
  if (status.error_message) {
    return status.error_message;
  }
  switch (status.error_code) {
    case "transport_failed":
      return "Live apply could not reach the light. Turn Live off and on to try again.";
    case "compilation_failed":
      return "Live apply could not prepare this effect.";
    case "storage_failed":
      return "The light changed, but its scene default could not be saved.";
    case "device_state_mismatch":
      return "The light accepted the write, but its reported state did not match the requested change.";
    case "device_readback_unknown":
      return "The light accepted the write, but did not provide state readback to confirm it.";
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
    default:
      return {
        title: "Live unavailable",
        message: `Could not apply the latest Live change: ${errorMessage(error)}`,
      };
  }
}

export class PanelPreviewController {
  private readonly pendingDefaults = new Map<
    number,
    { configEntryId: string; sourceIdentity: string }
  >();
  private api?: EffectStudioApi;
  private session?: EffectStudioPreviewSession;
  private rejectedRequestSequence = 0;
  private readonly deviceStatuses = new Map<string, PreviewStatus>();
  private readonly refreshedDefaultSequences = new Set<string>();
  private readonly snapshotDefaultSequences = new Set<number>();
  private readonly reportedPreviewErrors = new Set<string>();
  private cancellation?: Promise<string[]>;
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
    this.api = api;
    this.deferredPreviewRequest = undefined;
    this.reportedPreviewErrors.clear();
    this.refreshedDefaultSequences.clear();
    this.deviceStatuses.clear();
    this.pendingDefaults.clear();
    this.model.patch({ previewDefaultStatus: undefined });
    const session = new EffectStudioPreviewSession(
      api,
      (status) => {
        if (status !== undefined) {
          if (status.storage_only === true) {
            if (status.session_id === session.id) {
              this.model.patch({ previewDefaultStatus: status });
            }
            this.updateBuiltInDefaultStatus(status);
            return;
          }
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
          previewNotice: undefined,
          previewProgressVisible: false,
        });
        this.rejectedRequestSequence += 1;
        const failure = previewRequestFailure(error);
        this.model.reportError(failure.message, {
          title: failure.title,
          key: `preview-rejected:${this.rejectedRequestSequence}`,
        });
      },
      () => {
        this.deviceStatuses.clear();
        this.snapshotDefaultSequences.clear();
        this.acceptStatus(undefined);
      },
      () => this.completeStatusSnapshot(),
    );
    this.session = session;
    this.progress.reset();
    const opened = await session.open();
    if (!opened || this.session !== session) {
      session.close();
      if (this.session === session) {
        this.api = undefined;
      }
      return false;
    }
    return true;
  }

  public deviceSelected(configEntryId: string): void {
    this.acceptStatus(this.deviceStatuses.get(configEntryId));
  }

  private acceptStatus(status: PreviewStatus | undefined): void {
    if (status) {
      this.progress.accept(status);
    } else {
      this.progress.clear();
    }
    this.model.update((model) => {
      model.previewStatus =
        status?.persist_default &&
        status.session_id !== this.session?.id
          ? {
              ...status,
              persist_default: false,
              default_action: null,
            }
          : status;
      model.previewNotice = undefined;
    });
    this.updateBuiltInDefaultStatus(status);
    const message = previewStatusMessage(status);
    if (message && status) {
      const key = `preview:${status.session_id}:${status.sequence}:${status.phase}:${status.error_code ?? ""}`;
      if (!this.reportedPreviewErrors.has(key)) {
        this.reportedPreviewErrors.add(key);
        this.model.reportError(message, {
          title: "Live change failed",
          key,
        });
      }
    }
  }

  public beginEditorTransition(cancelBackend = true): number {
    const editorTransitionEpoch = this.model.editorTransitionEpoch + 1;
    this.deferredPreviewRequest = undefined;
    if (cancelBackend) {
      void this.cancel();
    } else {
      this.session?.transition();
    }
    this.progress.clear();
    this.refreshedDefaultSequences.clear();
    this.model.patch({
      editorTransitionEpoch,
      previewStatus: undefined,
      previewDefaultStatus: undefined,
      previewNotice: undefined,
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
    await this.cancel();
    const request = this.currentRequest();
    if (request) {
      this.submit(request);
    }
  }

  public toggle(scene?: ScenePreviewRequest): void {
    if (this.model.liveApplyEnabled) {
      this.model.update((model) => {
        model.liveApplyEnabled = false;
        model.previewStatus = undefined;
        model.previewDefaultStatus = undefined;
        model.previewNotice = undefined;
        model.previewProgressVisible = false;
      });
      this.progress.clear();
      void this.cancel();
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

  public async cancel(
    configEntryId = this.model.selectedDeviceId,
    propagateErrors = false,
  ): Promise<void> {
    const session = this.session;
    if (!session) {
      return;
    }
    const cancellation = this.cancellation ?? session.cancel(configEntryId);
    this.cancellation = cancellation;
    let succeeded = false;
    try {
      const outcomes = await cancellation;
      succeeded = true;
      const notice =
        outcomes.includes("live_only")
          ? "Live stopped, but the light stayed on the preview because its previous appearance could not be restored."
          : outcomes.includes("restored_static")
            ? "Live stopped and restored the light's static appearance. The previous effect could not be restarted."
            : undefined;
      if (notice) {
        this.model.patch({ previewNotice: notice });
      }
    } catch (error) {
      if (errorCode(error) !== "preview_session_not_found") {
        if (propagateErrors) throw error;
        this.model.update((model) => {
          model.notice = `Could not cancel Live: ${errorMessage(error)}`;
        });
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

  public dispose(): void {
    this.progress.reset();
    this.deferredPreviewRequest = undefined;
    this.session?.close();
    this.session = undefined;
    this.api = undefined;
    this.reportedPreviewErrors.clear();
    this.refreshedDefaultSequences.clear();
    this.pendingDefaults.clear();
    this.model.update((model) => {
      model.previewStatus = undefined;
    model.previewDefaultStatus = undefined;
      model.previewNotice = undefined;
      model.previewProgressVisible = false;
    });
  }

  public submit(request: PanelPreviewRequest): void {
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
      const sequence = this.session?.submit(request);
      const sourceIdentity = this.pendingDefaultIdentity(request);
      if (
        sequence !== undefined &&
        request.persistDefault === true &&
        request.kind === "snapshot" &&
        sourceIdentity !== undefined
      ) {
        this.pendingDefaults.set(sequence, {
          configEntryId: request.configEntryId,
          sourceIdentity,
        });
      }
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
      this.model.isAdmin &&
        this.model.autoSaveEnabled &&
        this.model.builtInDefaultDirty,
      editorSnapshotProvenance(this.model.editorSource),
      undefined,
      this.model.diyDestinationConsent,
    );
  }

  private updateBuiltInDefaultStatus(status: PreviewStatus | undefined): void {
    if (!status?.persist_default || status.session_id !== this.session?.id) {
      return;
    }
    const pending = this.pendingDefaults.get(status.sequence);
    const sourceIdentity = this.currentBuiltInSourceIdentity();
    if (
      !pending ||
      pending.configEntryId !== this.model.selectedDeviceId ||
      pending.sourceIdentity !== sourceIdentity ||
      status.config_entry_id !== pending.configEntryId ||
      !this.model.builtInDefaultSource ||
      !isEditableEffectContent(this.model.content)
    ) {
      return;
    }
    this.snapshotDefaultSequences.add(status.sequence);
    if (status.phase === "failed") {
      this.pendingDefaults.delete(status.sequence);
      this.model.patch({ autoSaveFailed: true });
      return;
    }
    if (status.phase !== "written" && status.phase !== "confirmed") {
      return;
    }
    const key = `${status.session_id}:${status.sequence}`;
    if (this.refreshedDefaultSequences.has(key)) {
      return;
    }
    this.refreshedDefaultSequences.add(key);
    void this.refreshBuiltInDefault(key, status.sequence);
  }

  private completeStatusSnapshot(): void {
    this.model.update((model) => {
      model.previewSnapshotRevision += 1;
    });
    const sourceIdentity = this.currentBuiltInSourceIdentity();
    const selectedDeviceId = this.model.selectedDeviceId;
    const unresolved = [...this.pendingDefaults.entries()].filter(
      ([sequence, pending]) =>
        pending.configEntryId === selectedDeviceId &&
        pending.sourceIdentity === sourceIdentity &&
        !this.snapshotDefaultSequences.has(sequence) &&
        this.session?.hasPendingSequence(sequence) !== true,
    );
    for (const [sequence] of unresolved) {
      this.pendingDefaults.delete(sequence);
    }
    if (unresolved.length > 0) {
      const key = `snapshot:${sourceIdentity}:${selectedDeviceId}`;
      if (!this.refreshedDefaultSequences.has(key)) {
        this.refreshedDefaultSequences.add(key);
        void this.refreshBuiltInDefault(key, -1);
      }
    }
  }

  private async refreshBuiltInDefault(
    key: string,
    sequence: number,
  ): Promise<void> {
    const api = this.api;
    const configEntryId = this.model.selectedDeviceId;
    const transitionEpoch = this.model.editorTransitionEpoch;
    const source = this.model.editorSource;
    const sourceIdentity = this.currentBuiltInSourceIdentity();
    const content = isEditableEffectContent(this.model.content)
      ? cloneEditableEffect(this.model.content)
      : undefined;
    if (!api || !configEntryId || !content) {
      return;
    }
    try {
      const detail =
        source.kind === "catalogue"
          ? await api.templateDefault(
              configEntryId,
              source.selectionIdentity,
            )
          : source.kind === "scene" &&
              source.itemId === undefined &&
              isSceneContent(content)
            ? await api.sceneDetail(
                configEntryId,
                content.template.scene_id,
                content.template.effect_id,
              )
            : undefined;
      if (
        !detail ||
        api !== this.api ||
        configEntryId !== this.model.selectedDeviceId ||
        transitionEpoch !== this.model.editorTransitionEpoch ||
        !this.sameBuiltInSource(source, sourceIdentity) ||
        !isEditableEffectContent(detail.content) ||
        !isEditableEffectContent(detail.catalogue_content)
      ) {
        return;
      }
      this.installBuiltInDefaultDetail(detail);
      this.pendingDefaults.delete(sequence);
    } catch (error) {
      if (
        api === this.api &&
        configEntryId === this.model.selectedDeviceId &&
        transitionEpoch === this.model.editorTransitionEpoch &&
        this.sameBuiltInSource(source, sourceIdentity)
      ) {
        this.model.patch({
          autoSaveFailed: true,
          notice: `The default was saved, but its state could not be refreshed: ${errorMessage(error)}`,
        });
      }
    } finally {
      this.refreshedDefaultSequences.delete(key);
    }
  }

  private sameBuiltInSource(
    source: PanelModel["editorSource"],
    sourceIdentity: string | undefined,
  ): boolean {
    const current = this.model.editorSource;
    return (
      (source.kind === "catalogue" &&
        current.kind === "catalogue" &&
        current.selectionIdentity === source.selectionIdentity) ||
      (source.kind === "scene" &&
        source.itemId === undefined &&
        current.kind === "scene" &&
        current.itemId === undefined &&
        this.currentBuiltInSourceIdentity() === sourceIdentity)
    );
  }

  private pendingDefaultIdentity(
    request: PanelPreviewRequest,
  ): string | undefined {
    if (request.kind !== "snapshot") {
      return undefined;
    }
    const source = this.model.editorSource;
    if (
      source.kind === "catalogue" &&
      request.provenance?.origin_kind === "catalogue_template" &&
      request.provenance.origin_id === source.selectionIdentity
    ) {
      return `catalogue:${source.selectionIdentity}`;
    }
    if (source.kind === "scene" && source.itemId === undefined) {
      return this.sceneSourceIdentity(request.content);
    }
    return undefined;
  }

  private currentBuiltInSourceIdentity(): string | undefined {
    const source = this.model.editorSource;
    if (source.kind === "catalogue") {
      return `catalogue:${source.selectionIdentity}`;
    }
    return source.kind === "scene" && source.itemId === undefined
      ? this.sceneSourceIdentity(this.model.content)
      : undefined;
  }

  private sceneSourceIdentity(content: EffectContent): string | undefined {
    if (!isSceneContent(content)) {
      return undefined;
    }
    return `scene:${content.template.scene_id}:${content.template.effect_id}`;
  }

  private installBuiltInDefaultDetail(
    detail: CatalogueTemplateDefaultDetail | SceneDetail,
  ): void {
    if (
      !isEditableEffectContent(detail.content) ||
      !isEditableEffectContent(detail.catalogue_content)
    ) {
      return;
    }
    this.model.patch({
      builtInBaselines: cloneBuiltInDefaultBaselines(
        detail.catalogue_content,
        detail.content,
        detail.has_default,
      ),
      resetBaseline: cloneEditableEffect(detail.catalogue_content),
      autoSaveFailed: false,
    });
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
