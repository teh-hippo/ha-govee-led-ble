import { customEffectCategoryAvailable, customEffectKindAvailable, libraryItemAvailable, type CustomEffectListContext } from "./custom-effect-list";
import {
  builtInCatalogueDirty,
  builtInDefaultDirty,
  type BuiltInDefaultBaselines,
} from "./built-in-default-state";
import {
  editorActionDescriptors,
  editorOwnerMatches,
  newEditorSourceSelected,
  reactiveEffectSelectorVisible,
  NO_EDITOR_SOURCE,
  serialiseEditableContent,
  type EditorAction,
  type EditorSource,
} from "./editor-state";
import {
  blankPainted,
  isEditableEffectContent,
  serialiseEditable,
  type CustomEffectCategory,
  type EditableEffectContent,
  type PaintedSegmentDraft,
} from "./effect-editor-model";
import type { SceneInitialSelection } from "./scene-browser";
import {
  videoCatalogueTemplate,
  videoCatalogueTemplates,
  type StudioSection,
} from "./studio-navigation";
import type {
  DeviceCapabilities, DiyEffectFamily, EffectContent, EffectUserState, LibraryItem, LibrarySnapshot,
  LibrarySummary, HomeAssistant, ModelEffectCatalogue, ModelSku, PreviewStatus, RGB,
  DiyDestination, DiyDestinationConsent, CustomEffectKind,
} from "./types";
const LIVE_APPLY_STORAGE_KEY = "ha_govee_led_ble/effect_studio/live_apply";

function restoredLiveApply(): boolean {
  try {
    return localStorage.getItem(LIVE_APPLY_STORAGE_KEY) !== "false";
  } catch {
    return true;
  }
}

export type DeleteCandidate = Pick<LibrarySummary, "id" | "version" | "updated_at" | "name"> & {
  discardsOpenEdits?: boolean;
};

export interface PendingTransitionDialog {
  primaryLabel: "Save" | "Save As";
  saveName: string;
  requiresName: boolean;
  canSave: boolean;
  busy: boolean;
  error?: string;
}

export interface SaveNameDialog {
  kind: "save-name";
  busy: boolean;
}

export interface DeleteDialog {
  kind: "delete";
  candidate: DeleteCandidate;
}

export interface PendingTransitionModal extends PendingTransitionDialog {
  kind: "pending-transition";
}

export interface ErrorDialog {
  kind: "error";
  title: string;
  message: string;
  key: string;
  resume?: Exclude<PanelModalState, ErrorDialog>;
}

export interface OverwriteDialog {
  kind: "overwrite";
  effectName: string;
  resume?: SaveNameDialog | PendingTransitionModal;
}

export interface FeedbackDialog {
  kind: "feedback";
  device: DeviceCapabilities;
  report: string;
  copyMessage?: string;
}

export interface PowerOnDialog {
  kind: "power-on";
  deviceName: string;
  busy: boolean;
}

export type PanelModalState =
  | SaveNameDialog
  | DeleteDialog
  | PendingTransitionModal
  | ErrorDialog
  | OverwriteDialog
  | FeedbackDialog
  | PowerOnDialog;

export class PanelModel {
  public loading = true;
  public error?: string;
  public notice?: string;
  public devices: DeviceCapabilities[] = [];
  public selectedDeviceId?: string;
  public integrationVersion?: string;
  public sessionHiddenFeedback = new Set<string>();
  public userState?: EffectUserState;
  public sceneInitialSelection?: SceneInitialSelection;
  public section: StudioSection = "custom";
  public customEffectCategory: CustomEffectCategory = "single-layer";
  public sceneEditorOpen = false;
  public editorSource: EditorSource = NO_EDITOR_SOURCE;
  public library: LibrarySnapshot = { items: [] };
  public currentItem?: LibraryItem;
  public savedSceneSelection?: LibraryItem;
  public name = "";
  public content: EffectContent = blankPainted();
  public contentCompatibility?: {
    deviceId: string;
    content: EffectContent;
    result: import("./types").EffectCompatibility;
  };
  public diyDestination?: number;
  public diyDestinationApproval?: DiyDestinationConsent;
  public paintColour: RGB = [255, 69, 58];
  public paintBrushOff = false;
  public saving = false;
  public applying = false;
  public modalState?: PanelModalState;
  public saveNameValue = "";
  public saveNameError?: string;
  public deletingItemId?: string;
  public liveApplyEnabled = restoredLiveApply();
  public autoSaveEnabled = false;
  public autoSaveInProgress = false;
  public autoSaveFailed = false;
  public previewStatus?: PreviewStatus;
  public previewDefaultStatus?: PreviewStatus;
  public previewSnapshotRevision = 0;
  public previewNotice?: string;
  public previewProgressVisible = false;
  public stateUpdatesUnavailable = false;
  public sceneWorkDirty = false;
  public savedBaseline?: string;
  public resetBaseline?: EditableEffectContent;
  public resetNameBaseline?: string;
  public builtInBaselines?: BuiltInDefaultBaselines;
  public editorTransitionEpoch = 0;
  public isAdmin = false;
  private errorHandler?: (
    message: string,
    options?: { title?: string; key?: string },
  ) => void;
  private errorSequence = 0;

  public constructor(private readonly changed: () => void) {}

  public rememberLiveApplyChoice(): void {
    try {
      localStorage.setItem(LIVE_APPLY_STORAGE_KEY, String(this.liveApplyEnabled));
    } catch {
      return;
    }
  }

  public update(change: (model: PanelModel) => void): void {
    change(this);
    this.flushReportedErrors();
    this.changed();
  }

  public patch(change: Partial<PanelModel>): void {
    Object.assign(this, change);
    this.flushReportedErrors();
    this.changed();
  }

  public setErrorHandler(
    handler: (
      message: string,
      options?: { title?: string; key?: string },
    ) => void,
  ): void {
    this.errorHandler = handler;
    this.flushReportedErrors();
  }

  public reportError(
    message: string,
    options?: { title?: string; key?: string },
  ): void {
    if (this.errorHandler) {
      this.errorHandler(message, options);
      return;
    }
    this.notice = message;
    this.changed();
  }

  public get saveNameDialogOpen(): boolean {
    return this.modalState?.kind === "save-name";
  }

  public set saveNameDialogOpen(open: boolean) {
    if (open) {
      this.modalState = { kind: "save-name", busy: false };
    } else if (this.modalState?.kind === "save-name") {
      this.modalState = undefined;
    }
  }

  public get pendingTransitionDialog(): PendingTransitionDialog | undefined {
    return this.modalState?.kind === "pending-transition"
      ? this.modalState
      : undefined;
  }

  public set pendingTransitionDialog(
    dialog: PendingTransitionDialog | undefined,
  ) {
    if (dialog) {
      this.modalState = { kind: "pending-transition", ...dialog };
    } else if (this.modalState?.kind === "pending-transition") {
      this.modalState = undefined;
    }
  }

  public get deleteCandidate(): DeleteCandidate | undefined {
    return this.modalState?.kind === "delete"
      ? this.modalState.candidate
      : undefined;
  }

  public set deleteCandidate(candidate: DeleteCandidate | undefined) {
    if (candidate) {
      this.modalState = { kind: "delete", candidate };
    } else if (this.modalState?.kind === "delete") {
      this.modalState = undefined;
    }
  }

  private flushReportedErrors(): void {
    const message = this.notice ?? this.previewNotice;
    if (!message || !this.errorHandler) {
      return;
    }
    const preview = this.previewNotice === message;
    this.notice = undefined;
    this.previewNotice = undefined;
    this.errorHandler(message, {
      title: preview ? "Live change failed" : "Effect Studio error",
      key: preview
        ? `preview:${message}`
        : `studio:${++this.errorSequence}`,
    });
  }

  public syncAdmin(hass?: HomeAssistant): void {
    const isAdmin = hass?.user?.is_admin === true;
    if (this.isAdmin !== isAdmin) {
      this.isAdmin = isAdmin;
      this.changed();
    }
  }

  public get selectedDevice(): DeviceCapabilities | undefined {
    return this.devices.find(
      (device) => device.config_entry_id === this.selectedDeviceId,
    );
  }

  public get canControlSelectedDevice(): boolean {
    return this.selectedDevice?.can_control === true;
  }

  public get selectedModel(): ModelSku | undefined {
    return this.selectedDevice?.model;
  }

  public get experimentalSupport(): boolean {
    return this.selectedDevice?.support_quality === "experimental";
  }

  public get showFeedbackNotice(): boolean {
    const device = this.selectedDevice;
    return this.experimentalSupport && device !== undefined &&
      device.show_experimental_feedback !== false && !this.sessionHiddenFeedback.has(device.config_entry_id);
  }

  public deviceFeedbackReport(device: DeviceCapabilities): string {
    const unknown = "not yet observed";
    return [
      "### Device details",
      `- Model: ${device.model}`,
      `- Hardware version: ${device.hw_version ?? unknown}`,
      `- Firmware version: ${device.fw_version ?? unknown}`,
      ...(device.wifi_fw_version !== null ? [`- Wi-Fi firmware version: ${device.wifi_fw_version}`] : []),
      ...(device.wifi_hw_version !== null ? [`- Wi-Fi hardware version: ${device.wifi_hw_version}`] : []),
      `- Integration version: ${this.integrationVersion ?? "not available (fill from Home Assistant)"}`,
      "- Version source: integration observations; fill missing versions from the vendor app and identify any changes.",
      "",
      "### Observations",
      "- What I tried:",
      "- What visibly worked:",
      "- What failed or behaved unexpectedly:",
      "- Anything unexpected in Home Assistant state, Live changes or effect off:",
      "- What I did not test:",
      "",
      "### Follow-up",
      "- Available to test a follow-up fix: yes / no",
      "- Diagnostics attached: yes / no",
    ].join("\n");
  }

  public destinationRangeFor(content: EffectContent): DiyDestination | undefined {
    return this.modelCatalogue?.destinations[content.kind as CustomEffectKind];
  }

  public destinationConsentFor(content: EffectContent): DiyDestinationConsent | undefined {
    const range = this.destinationRangeFor(content);
    const approval = this.diyDestinationApproval;
    const device = this.selectedDevice;
    if (
      range === undefined ||
      approval === undefined ||
      device === undefined ||
      approval.config_entry_id !== device.config_entry_id ||
      approval.destination !== this.diyDestination ||
      approval.minimum !== range.min ||
      approval.maximum !== range.max
    ) {
      return undefined;
    }
    return approval;
  }

  public get diyDestinationRequired(): boolean {
    return this.diyDestinationRange !== undefined;
  }

  public get diyDestinationRange(): DiyDestination | undefined {
    return this.destinationRangeFor(this.content);
  }

  public get diyDestinationConsent(): DiyDestinationConsent | undefined {
    return this.destinationConsentFor(this.content);
  }

  public get observedDiyDestination(): number | undefined {
    if (!this.diyDestinationRequired) {
      return undefined;
    }
    const code = this.selectedDevice?.active_state?.diy_code;
    const minimum = this.diyDestinationRange?.min ?? 0;
    const maximum = this.diyDestinationRange?.max ?? 0xffff;
    return typeof code === "number" &&
      Number.isSafeInteger(code) &&
      code >= minimum &&
      code <= maximum
      ? code
      : undefined;
  }

  public get diyDestinationApprovalMessage(): string {
    return `Choose an allowed ${this.selectedModel ?? "device"} DIY destination and explicitly approve overwriting it before Apply or Live preview.`;
  }

  public get showDeviceSelector(): boolean {
    return (
      this.devices.length > 1 ||
      (this.devices.length > 0 &&
        this.selectedDeviceId !== undefined &&
        this.selectedDevice === undefined)
    );
  }

  public get editorReadOnly(): boolean {
    return !this.canControlSelectedDevice || this.stateUpdatesUnavailable;
  }

  public get editorOwnedByActiveView(): boolean {
    return editorOwnerMatches(
      this.editorSource,
      this.section,
      this.customEffectCategory,
    );
  }

  public get templateSelection(): string | undefined {
    return this.editorSource.kind === "catalogue"
      ? this.editorSource.selectionIdentity
      : undefined;
  }

  public get catalogueSourceLabel(): string | undefined {
    return this.editorSource.kind === "catalogue"
      ? this.editorSource.label
      : undefined;
  }

  public get newCustomEffectSelected(): boolean {
    return newEditorSourceSelected(
      this.editorSource,
      this.customEffectCategory,
    );
  }

  public get showReactiveEffectSelector(): boolean {
    return reactiveEffectSelectorVisible(this.editorSource);
  }

  public get modelCatalogue(): ModelEffectCatalogue | undefined {
    return this.selectedDevice?.catalogue;
  }

  public get editorCatalogue(): ModelEffectCatalogue | undefined {
    return this.modelCatalogue;
  }

  public get compatibilityNotice(): string | undefined {
    const result = this.contentCompatibility;
    return result !== undefined && result.deviceId === this.selectedDeviceId && result.content === this.content && result.result.state !== "compatible"
      ? result.result.reasons.join(" ") : undefined;
  }

  public get videoAvailable(): boolean {
    return (
      this.effectCategoryEnabled("video") &&
      this.videoTemplates.length > 0
    );
  }

  public get videoTemplates() {
    if (
      !this.effectCategoryEnabled("video") ||
      !this.selectedDevice
    ) {
      return [];
    }
    return videoCatalogueTemplates(this.modelCatalogue);
  }

  public videoTemplate(mode: string) {
    return videoCatalogueTemplate(this.modelCatalogue, mode);
  }

  public get customEffectsAvailable(): boolean {
    const catalogue = this.modelCatalogue;
    return Boolean(
      this.customEffectCategoryAvailable("static") ||
      catalogue && (this.customEffectCategoryAvailable("single-layer") ||
          this.customEffectCategoryAvailable("multi-layer") ||
          this.customEffectCategoryAvailable("music") ||
          this.customEffectCategoryAvailable("advanced")),
    );
  }

  public get interactiveEffectsAvailable(): boolean {
    return this.scenesAvailable || this.videoAvailable || this.customEffectsAvailable;
  }

  public get customEffectListContext(): CustomEffectListContext {
    return {
      catalogue: this.modelCatalogue,
      libraryItems: this.library.items,
      compatibilities: this.selectedDevice?.effect_compatibilities,
    };
  }

  public get dirty(): boolean {
    if (this.builtInDefaultSource) {
      return false;
    }
    return (
      this.editorSource.kind !== "none" &&
      this.editorSource.kind !== "catalogue" &&
      isEditableEffectContent(this.content) &&
      this.savedBaseline !== serialiseEditable(this.name, this.content)
    );
  }

  public get localWorkNeedsProtection(): boolean {
    if (this.builtInDefaultSource) {
      return this.builtInDefaultDirty;
    }
    if (this.sceneWorkDirty) {
      return true;
    }
    if (
      this.editorSource.kind === "saved" ||
      this.editorSource.kind === "scene"
    ) {
      return this.dirty;
    }
    if (this.liveApplyEnabled) {
      return false;
    }
    if (this.editorSource.kind === "catalogue") {
      return this.resetDirty;
    }
    return this.editorSource.kind === "new" && this.dirty;
  }

  public get canSaveCurrentDraft(): boolean {
    if (this.content.kind === "static_rgb" && this.content.segments.some(colour => colour === null)) return false;
    return (
      this.builtInDefaultDirty ||
      this.dirty ||
      this.editorSource.kind === "new" ||
      (this.editorSource.kind === "scene" &&
        this.editorSource.itemId === undefined)
    );
  }

  public get resetDirty(): boolean {
    return this.resetContentDirty || this.resetNameDirty;
  }

  public get resetContentDirty(): boolean {
    if (
      this.builtInDefaultSource &&
      isEditableEffectContent(this.content)
    ) {
      return builtInCatalogueDirty(this.content, this.builtInBaselines);
    }
    return (
      isEditableEffectContent(this.content) &&
      this.resetBaseline !== undefined &&
      serialiseEditableContent(this.content) !==
        serialiseEditableContent(this.resetBaseline)
    );
  }

  public get resetNameDirty(): boolean {
    return (
      this.editorSource.kind === "new" &&
      this.resetNameBaseline !== undefined &&
      this.name.trim() !== this.resetNameBaseline.trim()
    );
  }

  public get editorActions() {
    return editorActionDescriptors(
      this.editorSource,
      {
        resetAvailable: this.resetBaseline !== undefined,
        resetDirty: this.resetDirty,
        defaultDirty: this.builtInDefaultDirty,
        autoSaveEnabled: this.autoSaveEnabled,
        autoSaveFailed: this.autoSaveFailed,
        liveApplyEnabled: this.liveApplyEnabled,
        canApply:
          isEditableEffectContent(this.content) &&
          this.canApplyCurrentContent &&
          this.canControlSelectedDevice &&
          !this.stateUpdatesUnavailable &&
          (!this.diyDestinationRequired ||
            this.diyDestinationConsent !== undefined),
        canSave: this.canSaveCurrentDraft,
        canSaveAs: this.content.kind !== "static_rgb" || this.content.segments.every(colour => colour !== null),
        canMutate: this.isAdmin && !this.stateUpdatesUnavailable,
        busy: this.saving || this.applying || this.deletingCurrentItem,
      },
    );
  }

  public editorAction(id: EditorAction) {
    return this.editorActions.find((action) => action.id === id);
  }

  public get builtInDefaultSource(): boolean {
    return (
      this.editorSource.kind === "catalogue" ||
      (this.editorSource.kind === "scene" &&
        this.editorSource.itemId === undefined)
    );
  }

  public get builtInDefaultDirty(): boolean {
    return (
      this.builtInDefaultSource &&
      isEditableEffectContent(this.content) &&
      builtInDefaultDirty(this.content, this.builtInBaselines)
    );
  }

  public get showSingleEffectSelector(): boolean {
    return (
      this.editorSource.kind === "new" ||
      this.editorSource.kind === "saved"
    );
  }

  public get canApplyCurrentContent(): boolean {
    const result = this.contentCompatibility;
    if (!result) return false;
    return this.previewCapability === "supported" &&
      result.deviceId === this.selectedDeviceId &&
      result.content === this.content;
  }

  public get previewCapability() {
    if (!isEditableEffectContent(this.content) || !this.selectedDevice) return undefined;
    const result = this.contentCompatibility;
    if (!result || result.deviceId !== this.selectedDeviceId || result.content !== this.content) return undefined;
    return result.result.state === "compatible" ? "supported" : "unsupported";
  }

  public get deletingCurrentItem(): boolean {
    return (
      this.deletingItemId !== undefined &&
      this.currentItem?.id === this.deletingItemId
    );
  }

  public get selectedSingleEffectFamily(): DiyEffectFamily | undefined {
    if (this.content.kind !== "palette") return undefined;
    const family = this.content.family;
    return this.modelCatalogue?.palette?.effects.find(
      (effect) => effect.family === family,
    );
  }

  public libraryItemAvailable(item: LibrarySummary): boolean {
    return libraryItemAvailable(this.customEffectListContext, item);
  }

  public customEffectCategoryAvailable(
    category: CustomEffectCategory,
  ): boolean {
    return (
      this.effectCategoryEnabled(category) &&
      customEffectCategoryAvailable(this.customEffectListContext, category)
    );
  }

  public get scenesAvailable(): boolean {
    return this.effectCategoryEnabled("scenes");
  }

  private effectCategoryEnabled(category: CustomEffectCategory | "scenes" | "video"): boolean {
    if (category === "static") {
      return this.modelCatalogue?.custom_kinds.includes("static_rgb") === true &&
        this.selectedDevice?.effect_categories.includes("effects") === true;
    }
    const option = {
      scenes: "scenes",
      video: "video",
      "single-layer": "effects",
      "multi-layer": "multi_layered",
      music: "reactive",
      advanced: "advanced",
      all: "",
      "my-effects": "",
    }[category];
    return option !== "" && this.selectedDevice?.effect_categories.includes(option) === true;
  }

  public defaultCustomEffectCategory(): CustomEffectCategory {
    return (
      ["single-layer", "static", "multi-layer", "music", "advanced"].find(
        (category) =>
          this.customEffectCategoryAvailable(category as CustomEffectCategory),
      ) as CustomEffectCategory | undefined
    ) ?? "single-layer";
  }

  public customEffectKindAvailable(kind: string): boolean {
    return customEffectKindAvailable(this.customEffectListContext, kind);
  }

  public get activePaintBrush(): PaintedSegmentDraft {
    if (!this.paintBrushOff) return [...this.paintColour];
    return this.content.kind === "static_rgb" ? [0, 0, 0] : null;
  }

  public get paintedSegmentCount(): number {
    return this.modelCatalogue?.painted?.count ?? this.selectedDevice?.segment_count ?? 0;
  }

}
