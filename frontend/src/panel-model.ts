import { customEffectCategoryAvailable, customEffectKindAvailable, libraryItemAvailable, SCENE_GROUPS_ENTRY, type CustomEffectListContext } from "./custom-effect-list";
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
  type StaticSegmentDraft,
} from "./effect-editor-model";
import type { SceneInitialSelection } from "./scene-browser";
import { sceneContentsEdited } from "./scene-browser-model";
import { sceneGroupDraftError, sceneGroupsCatalogue } from "./scene-groups-editor";
import {
  customEffectCategories,
  videoCatalogueTemplates,
  type StudioSection,
} from "./studio-navigation";
import type {
  BulbColours, DeviceCapabilities, DiyEffectFamily, EffectContent, EffectUserState, LibraryItem, LibrarySnapshot,
  LibrarySummary, HomeAssistant, ModelEffectCatalogue, PreviewStatus, RGB,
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
  saveName: string;
  requiresName: boolean;
  canSave: boolean;
  saveAsOnly: boolean;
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
  | PowerOnDialog;

export class PanelModel {
  public loading = true;
  public error?: string;
  public notice?: string;
  public devices: (DeviceCapabilities & { geometryPending?: Partial<Pick<DeviceCapabilities, "segment_count" | "light_count">> })[] = [];
  public selectedDeviceId?: string;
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
  public paintColour?: RGB;  // the user's own brush; unset, the lamp's
  public paintBrushOff = false;
  public paintBlend = false;
  public paintZone = 0;
  public paintBlendColours?: BulbColours;
  public saving = false;
  public applying = false;
  public modalState?: PanelModalState;
  public saveNameValue = "";
  public saveNameError?: string;
  public deletingItemId?: string;
  public liveApplyEnabled = restoredLiveApply();
  public previewStatus?: PreviewStatus;
  public previewProgressVisible = false;
  public stateUpdatesUnavailable = false;
  public sceneWorkDirty = false;
  public sceneWorkSaveAsOnly = false;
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
    const message = this.notice;
    if (!message || !this.errorHandler) {
      return;
    }
    this.notice = undefined;
    this.errorHandler(message, {
      title: "Effect Studio error",
      key: `studio:${++this.errorSequence}`,
    });
  }

  public syncAdmin(hass?: HomeAssistant): void {
    const isAdmin = hass?.user?.is_admin === true;
    if (this.isAdmin !== isAdmin) {
      this.isAdmin = isAdmin;
      this.changed();
    }
  }

  public get selectedDevice(): PanelModel["devices"][number] | undefined {
    return this.devices.find(
      (device) => device.config_entry_id === this.selectedDeviceId,
    );
  }

  public get geometryPending(): boolean {
    return this.selectedDevice?.geometryPending !== undefined;
  }

  public get canControlSelectedDevice(): boolean {
    return !this.geometryPending && this.selectedDevice?.can_control === true;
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
    if (this.editorSource.kind === "new" && this.content.kind === "scene_groups") return SCENE_GROUPS_ENTRY;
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
    return this.content.kind !== "scene_groups" && newEditorSourceSelected(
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
    if (this.geometryPending) return "Waiting for the updated light layout.";
    if (this.draftSizeMismatch) return "This draft has a different number of segments from the light.";
    if (this.sceneGroupsDraftError) return this.sceneGroupsDraftError;
    const result = this.contentCompatibility;
    return result !== undefined && result.deviceId === this.selectedDeviceId && result.content === this.content && result.result.state !== "compatible"
      ? result.result.reasons.join(" ") : undefined;
  }

  public get videoAvailable(): boolean {
    return this.videoTemplates.length > 0;
  }

  public get videoTemplates() {
    if (!this.effectCategoryEnabled("video")) {
      return [];
    }
    return videoCatalogueTemplates(this.modelCatalogue);
  }

  public get availableCustomCategories() {
    return customEffectCategories(category => this.customEffectCategoryAvailable(category));
  }

  public get customEffectsAvailable(): boolean {
    return this.availableCustomCategories.length > 0;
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

  public get sceneGroupsDraftError(): string | undefined {
    return this.content.kind === "scene_groups" ? sceneGroupDraftError(this.content, sceneGroupsCatalogue(this.modelCatalogue)) : undefined;
  }

  private get draftSizeMismatch(): boolean {
    if (!this.selectedDevice || this.editorSource.kind === "none") return false;
    if (this.content.kind === "static_rgb") return this.content.segments.length !== this.selectedDevice.segment_count;
    return this.content.kind === "painted" && this.content.segments.length !== this.paintedSegmentCount;
  }

  public get completeDraft(): boolean {
    if (this.geometryPending || this.draftSizeMismatch) return false;
    if (this.content.kind === "grouped") return this.content.groups.some(group => group.bulbs.length) &&
      this.content.groups.every(group => !group.bulbs.length || group.child.kind !== "drawing" ||
        group.child.layers.every(layer => layer.text || layer.pixels.some(Boolean)));
    if (this.content.kind === "scene_groups") return !this.sceneGroupsDraftError;
    if (this.content.kind === "drawing") return this.content.layers.every(layer => layer.text || layer.pixels.some(Boolean));
    if (this.content.kind === "gif") return this.content.frames.length > 0;
    return this.content.kind !== "static_rgb" || this.content.segments.every(colour => colour !== null);
  }

  public get canSaveCurrentDraft(): boolean {
    if (!this.completeDraft) return false;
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
        defaultDirty: this.builtInDefaultDirty && !this.sceneContentsEdited,
        liveApplyEnabled: this.liveApplyEnabled,
        canApply:
          this.canApplyCurrentContent &&
          this.canControlSelectedDevice &&
          !this.stateUpdatesUnavailable,
        canSave: this.canSaveCurrentDraft,
        canSaveAs: this.completeDraft,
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

  /** A built-in scene's contents are never saved over it, only as a new scene. */
  public get sceneContentsEdited(): boolean {
    const catalogue = this.builtInBaselines?.catalogue;
    return this.editorSource.kind === "scene" && this.editorSource.itemId === undefined &&
      catalogue?.kind === "scene_layered" && this.content.kind === "scene_layered" &&
      sceneContentsEdited(this.content, catalogue);
  }

  public get showSingleEffectSelector(): boolean {
    return (
      this.editorSource.kind === "new" ||
      this.editorSource.kind === "saved"
    );
  }

  public get canApplyCurrentContent(): boolean {
    if (this.content.kind === "opaque") return false;
    const result = this.contentCompatibility;
    if (!result) return false;
    return this.previewCapability === "supported" &&
      result.deviceId === this.selectedDeviceId &&
      result.content === this.content;
  }

  public get previewCapability() {
    if (this.geometryPending || this.draftSizeMismatch) return undefined;
    if ((this.content.kind === "drawing" || this.content.kind === "gif" || this.content.kind === "scene_groups") && !this.completeDraft) return "unsupported";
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
    const option = {
      static: "effects",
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

  public resolveCustomCategory(preferred: unknown): CustomEffectCategory {
    const available = this.availableCustomCategories;
    return available.find(({ category }) => category === preferred)?.category ?? available[0]?.category ?? "single-layer";
  }

  public customEffectKindAvailable(kind: string): boolean {
    return customEffectKindAvailable(this.customEffectListContext, kind);
  }

  public get bulbColoursAvailable(): boolean {
    return this.content.kind === "static_rgb" && this.modelCatalogue?.bulbs !== undefined;
  }

  public get paintBlendActive(): boolean {
    return this.paintBlend && this.bulbColoursAvailable;
  }

  public get brushColour(): RGB {
    return this.paintColour ?? this.modelCatalogue!.brush_colour!;
  }

  public get brushBlend(): BulbColours {
    return this.paintBlendColours ?? this.modelCatalogue!.bulbs!.brush;
  }

  public get activePaintBrush(): StaticSegmentDraft {
    if (!this.paintBrushOff) return structuredClone(this.paintBlendActive ? this.brushBlend : this.brushColour);
    return this.content.kind === "static_rgb" ? [0, 0, 0] : null;
  }

  public get paintedSegmentCount(): number {
    return this.modelCatalogue?.painted?.count ?? this.selectedDevice?.segment_count ?? 0;
  }

}
