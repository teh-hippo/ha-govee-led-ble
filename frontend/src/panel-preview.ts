import { EffectStudioApi } from "./api";
import type { LivePreviewRequest } from "./live-preview-controller";
import type { ScenePreviewRequest } from "./scene-browser";
import type { EditorSource } from "./editor-state";
import type {
  EffectContent,
  DiyDestinationConsent,
  PreviewSnapshotProvenance,
  PreviewStatus,
} from "./types";
import { errorCode } from "./ui-utils";

export type PanelPreviewRequest = LivePreviewRequest &
  (
    | {
        kind: "snapshot";
        configEntryId: string;
        name: string;
        content: EffectContent;
        provenance?: PreviewSnapshotProvenance;
        diyCode?: number;
        destinationConsent?: DiyDestinationConsent;
      }
    | {
        kind: "scene";
        configEntryId: string;
        scene: ScenePreviewRequest & { kind: "scene" };
      }
  );

export function snapshotPreviewRequest(
  configEntryId: string,
  name: string,
  content: EffectContent,
  persistDefault = false,
  provenance?: PreviewSnapshotProvenance,
  diyCode?: number,
  destinationConsent?: DiyDestinationConsent,
): PanelPreviewRequest {
  return {
    kind: "snapshot",
    configEntryId,
    name,
    content,
    ...(provenance ? { provenance } : {}),
    ...(diyCode === undefined ? {} : { diyCode }),
    ...(destinationConsent === undefined ? {} : { destinationConsent }),
    fingerprint: JSON.stringify({
      configEntryId,
      name,
      content,
      provenance,
      persistDefault,
      diyCode,
      destinationConsent,
    }),
    persistDefault,
  };
}

export function editorSnapshotProvenance(
  source: EditorSource,
): PreviewSnapshotProvenance | undefined {
  return source.kind === "catalogue"
    ? {
        origin_kind: "catalogue_template",
        origin_id: source.selectionIdentity,
      }
    : undefined;
}

export function scenePreviewRequest(
  request: ScenePreviewRequest,
  configEntryId: string,
): PanelPreviewRequest {
  if (request.kind !== "scene") {
    return snapshotPreviewRequest(
      configEntryId,
      request.name,
      request.content,
      request.persistDefault === true,
    );
  }
  return {
    kind: "scene",
    configEntryId,
    scene: request,
    fingerprint: JSON.stringify({
      configEntryId,
      sceneId: request.scene.scene_id,
      effectId: request.scene.effect_id,
      speedIndex: request.speedIndex,
      persistDefault: request.persistDefault === true,
    }),
    persistDefault: request.persistDefault,
  };
}

interface PreviewSubmission {
  request: PanelPreviewRequest;
  sequence: number;
}

function isConnectionLost(error: unknown): boolean {
  if (error === 3) {
    return true;
  }
  if (typeof error !== "object" || error === null) {
    return false;
  }
  if ("code" in error && error.code === 3) {
    return true;
  }
  return (
    "error" in error &&
    typeof error.error === "object" &&
    error.error !== null &&
    "code" in error.error &&
    error.error.code === 3
  );
}

export function createPreviewChannelId(
  randomUuid: (() => string) | null | undefined =
    typeof crypto.randomUUID === "function"
      ? crypto.randomUUID.bind(crypto)
      : undefined,
  randomValues: (
    values: Uint8Array<ArrayBuffer>,
  ) => Uint8Array<ArrayBuffer> = (values) =>
    crypto.getRandomValues(values),
): string {
  if (randomUuid) {
    return randomUuid();
  }
  const bytes = randomValues(new Uint8Array(new ArrayBuffer(16)));
  bytes[6] = (bytes[6] & 0x0f) | 0x40;
  bytes[8] = (bytes[8] & 0x3f) | 0x80;
  const hex = [...bytes].map((value) => value.toString(16).padStart(2, "0"));
  return [
    hex.slice(0, 4).join(""),
    hex.slice(4, 6).join(""),
    hex.slice(6, 8).join(""),
    hex.slice(8, 10).join(""),
    hex.slice(10).join(""),
  ].join("-");
}

export class EffectStudioPreviewSession {
  private sessionId = createPreviewChannelId();
  private readyState = false;
  private sequence = 0;
  private generation = 0;
  private readonly latestStatusRevision = new Map<string, number>();
  private unsubscribe?: () => void;
  private unsubscribeConnectionReady?: () => void;
  private desired?: PreviewSubmission;
  private inFlight?: PreviewSubmission;
  private drainTask?: Promise<void>;
  private waitingForConnection = false;
  private connectionRevision = 0;

  public constructor(
    private readonly api: EffectStudioApi,
    private readonly statusChanged: (
      status: PreviewStatus | undefined,
    ) => void,
    private readonly subscriptionFailed: (error: Error) => void,
    private readonly requestFailed: (error: unknown) => void = () => undefined,
    private readonly statusSnapshotReset: () => void = () => undefined,
    private readonly statusSnapshotComplete: () => void = () => undefined,
  ) {}

  public get ready(): boolean {
    return this.readyState;
  }

  public get id(): string {
    return this.sessionId;
  }

  public hasPendingSequence(sequence: number): boolean {
    return (
      this.desired?.sequence === sequence ||
      this.inFlight?.sequence === sequence
    );
  }

  public async open(): Promise<boolean> {
    const generation = this.generation;
    const unsubscribe = await this.api.subscribePreview(
      this.sessionId,
      (status) => this.acceptStatus(status),
      (error) => {
        if (this.readyState) {
          this.subscriptionFailed(error);
        }
      },
      () => this.statusSnapshotComplete(),
    );
    if (generation !== this.generation) {
      unsubscribe();
      await this.closeRemoteSession(this.sessionId);
      return false;
    }
    this.unsubscribe = unsubscribe;
    this.unsubscribeConnectionReady = this.api.onConnectionReady(() => {
      this.connectionRevision += 1;
      this.waitingForConnection = false;
      this.latestStatusRevision.clear();
      this.statusSnapshotReset();
      this.drain();
    });
    this.readyState = true;
    return true;
  }

  public submit(request: PanelPreviewRequest): number | undefined {
    if (!this.readyState) {
      return undefined;
    }
    const sequence = ++this.sequence;
    this.desired = {
      request,
      sequence,
    };
    this.drain();
    return sequence;
  }

  public async cancel(configEntryId?: string): Promise<string[]> {
    const generation = ++this.generation;
    this.desired = undefined;
    this.waitingForConnection = false;
    this.readyState = false;
    this.statusChanged(undefined);
    const sessionId = this.sessionId;
    this.detachSubscription();
    let outcomes: string[] = [];
    try {
      outcomes = (await this.api.cancelPreview(sessionId, configEntryId)) ?? [];
    } finally {
      if (generation === this.generation) {
        this.sessionId = createPreviewChannelId();
        this.latestStatusRevision.clear();
        await this.open();
      }
    }
    return outcomes;
  }

  public transition(): void {
    this.generation += 1;
    this.desired = undefined;
    this.waitingForConnection = false;
    this.statusChanged(undefined);
  }

  public close(): void {
    this.generation += 1;
    this.readyState = false;
    this.desired = undefined;
    this.waitingForConnection = false;
    this.statusChanged(undefined);
    this.detachSubscription();
    void this.closeRemoteSession(this.sessionId);
  }

  private drain(): void {
    if (
      !this.readyState ||
      this.waitingForConnection ||
      this.drainTask ||
      !this.desired
    ) {
      return;
    }
    const generation = this.generation;
    const task = this.drainDesired(generation).finally(() => {
      if (this.drainTask === task) {
        this.drainTask = undefined;
        if (
          this.readyState &&
          !this.waitingForConnection &&
          this.desired
        ) {
          queueMicrotask(() => this.drain());
        }
      }
    });
    this.drainTask = task;
  }

  private async drainDesired(generation: number): Promise<void> {
    while (
      this.readyState &&
      !this.waitingForConnection &&
      generation === this.generation &&
      this.desired
    ) {
      const submission = this.desired;
      const connectionRevision = this.connectionRevision;
      this.inFlight = submission;
      try {
        await this.send(submission);
        if (this.desired === submission) {
          this.desired = undefined;
        }
      } catch (error) {
        if (generation !== this.generation) {
          return;
        }
        if (isConnectionLost(error)) {
          if (connectionRevision === this.connectionRevision) {
            this.waitingForConnection = true;
            return;
          }
          continue;
        }
        if (this.desired !== submission) {
          continue;
        }
        if (this.desired === submission) {
          this.desired = undefined;
        }
        this.requestFailed(error);
      } finally {
        if (this.inFlight === submission) {
          this.inFlight = undefined;
        }
      }
    }
  }

  private async send(submission: PreviewSubmission): Promise<void> {
    const { request, sequence } = submission;
    if (request.kind === "scene") {
      await this.api.previewScene(
        this.sessionId,
        sequence,
        request.configEntryId,
        request.scene.scene,
        request.scene.speedIndex,
        request.persistDefault,
      );
      return;
    }
    if (request.destinationConsent === undefined && request.diyCode === undefined) {
      await this.api.previewSnapshot(
        this.sessionId,
        sequence,
        request.configEntryId,
        request.name,
        request.content,
        request.persistDefault,
        request.provenance,
      );
    } else {
      await this.api.previewSnapshot(
        this.sessionId,
        sequence,
        request.configEntryId,
        request.name,
        request.content,
        request.persistDefault,
        request.provenance,
        request.diyCode,
        request.destinationConsent,
      );
    }
  }

  private acceptStatus(status: PreviewStatus): void {
    if (
      status.revision <=
      (
        this.latestStatusRevision.get(
          `${status.config_entry_id}:${status.storage_only === true}`,
        ) ?? -1
      )
    ) {
      return;
    }
    this.latestStatusRevision.set(
      `${status.config_entry_id}:${status.storage_only === true}`,
      status.revision,
    );
    this.statusChanged(status);
  }

  private async closeRemoteSession(sessionId: string): Promise<void> {
    try {
      await this.api.cancelPreview(sessionId);
    } catch (error) {
      if (errorCode(error) !== "preview_session_not_found") {
        console.warn("Could not close Effect Studio preview session", error);
        this.requestFailed(error);
      }
    }
  }

  private detachSubscription(): void {
    this.unsubscribeConnectionReady?.();
    this.unsubscribeConnectionReady = undefined;
    this.unsubscribe?.();
    this.unsubscribe = undefined;
  }
}
