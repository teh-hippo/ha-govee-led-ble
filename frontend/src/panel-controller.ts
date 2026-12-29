import { EffectStudioApi } from "./api";
import { AsyncRequestController, type AsyncRequestToken } from "./async-request-controller";
import { cloneBuiltInDefaultBaselines } from "./built-in-default-state";
import { sceneGroupsCatalogue } from "./scene-groups-editor";
import { SINGLE_TEMPLATE_PREFIX, singleTemplateId, type CustomEffectListEntry } from "./custom-effect-list";
import {
  blankCustomEffect, captureChoices, carryChoices, cloneEditableEffect, customEffectCategoryForItem, isEditableEffectContent,
  libraryItemSyncResult, sameLibraryItemVersion, serialiseEditable, upsertSummary, type CustomEffectCategory,
} from "./effect-editor-model";
import type { EditorOwner } from "./editor-state";
import { PanelEditorController } from "./panel-editor-controller";
import { PanelModalController } from "./panel-modal-controller";
import { PanelModel } from "./panel-model";
import { PanelPreviewController } from "./panel-preview-controller";
import { snapshotPreviewRequest } from "./panel-preview";
import {
  activeStudioContext,
  editorDevicePath,
  initialDeviceId,
  rememberedStudioSection,
  type StudioSection,
} from "./studio-navigation";
import type {
  CatalogueTemplateContent,
  DeviceCapabilities,
  EffectUserState,
  GroupedContent,
  HomeAssistant,
  LibraryItem,
  LibrarySummary,
  LibrarySnapshot,
  PaletteContent,
} from "./types";
import type { SceneEditSelection } from "./scene-browser-workflow";
import type { ScenePreviewRequest } from "./scene-browser";
import { isSceneContent } from "./scene-browser-model";
import { errorCode, errorMessage } from "./ui-utils";
import { isCompatibleIntegrationVersion } from "./validation";

type LoadRequest = AsyncRequestToken<{ api: EffectStudioApi }>;
interface LibraryReloadGuard {
  itemId: string;
  version: number;
  document: string;
}

interface PendingTransition {
  epoch: number;
  itemId?: string;
  execute: () => void | Promise<void>;
  save?: () => Promise<boolean>;
}

interface PanelControllerOptions {
  connected(): boolean;
  pathname(): string;
  replacePath(path: string): void;
  saveSceneWork?(): Promise<boolean>;
}

export class PanelController {
  public api?: EffectStudioApi;

  private unsubscribeLibrary?: () => void;
  private unsubscribeDevice?: () => void;
  private lastSaveCancelled = false;
  private stateUpdatesGeneration = 0;
  private compatibilityRunning = false;
  private compatibilityQueued?: {
    api: EffectStudioApi;
    deviceId: string;
    content: import("./types").EffectContent;
    sceneGroups?: import("./types").SceneGroupsCatalogue;
    geometryRevision: number;
    previewAfterValidation: boolean;
  };
  private compatibilityRequested?: PanelController["compatibilityQueued"];
  private geometryRevision = 0;
  private sceneGroupsRevision = 0;
  private pendingTransition?: PendingTransition;
  private deviceRefresh?: {
    api: EffectStudioApi;
    configEntryId: string;
    promise: Promise<DeviceCapabilities | undefined>;
  };
  private readonly loadRequests = new AsyncRequestController<{ api: EffectStudioApi }>(
    (left, right) => left.api === right.api,
  );
  private readonly deviceRequests = new AsyncRequestController<{
    api: EffectStudioApi | undefined;
    configEntryId: string | undefined;
  }>((left, right) =>
    left.api === right.api && left.configEntryId === right.configEntryId,
  );
  private readonly deviceSubscriptions = new AsyncRequestController<{
    api: EffectStudioApi | undefined;
    configEntryId: string | undefined;
  }>((left, right) =>
    left.api === right.api && left.configEntryId === right.configEntryId,
  );

  public constructor(
    private readonly model: PanelModel,
    private readonly editor: PanelEditorController,
    private readonly preview: PanelPreviewController,
    private readonly modal: PanelModalController,
    private readonly options: PanelControllerOptions,
  ) {
    this.modal.setTransitionDialogTeardown(() => {
      this.pendingTransition = undefined;
    });
  }

  public refreshContentCompatibility(): void {
    const api = this.api;
    const device = this.model.selectedDevice;
    if (this.model.geometryPending || !api || !device || device.effect_compatibilities === undefined ||
        this.model.editorSource.kind === "none" || !isEditableEffectContent(this.model.content)) return;
    const previous = this.compatibilityRequested;
    const content = this.model.content;
    const sceneGroups = content.kind === "scene_groups" ? sceneGroupsCatalogue(device.catalogue) : undefined;
    const geometryRevision = this.geometryRevision;
    const geometryOnly = previous?.api === api && previous.deviceId === device.config_entry_id && previous.content === content;
    if (geometryOnly && previous.sceneGroups === sceneGroups && previous.geometryRevision === geometryRevision) return;
    const request = {api, deviceId: device.config_entry_id, content, sceneGroups, geometryRevision, previewAfterValidation: !geometryOnly};
    this.compatibilityRequested = request;
    this.model.contentCompatibility = undefined;
    if (content.kind === "scene_groups") {
      this.preview.discardDraftPreview();
      if (this.model.sceneGroupsDraftError) {
        this.compatibilityQueued = undefined;
        return;
      }
    }
    const item = this.model.currentItem;
    const saved = !geometryOnly && item && !this.model.dirty ? device.effect_compatibilities[item.id] : undefined;
    if (saved && item && saved.version === item.version) {
      this.compatibilityQueued = undefined;
      this.model.contentCompatibility = {deviceId: request.deviceId, content: request.content, result: saved};
      return;
    }
    this.compatibilityQueued = request;
    if (!this.compatibilityRunning) void this.resolveContentCompatibility();
  }

  private async resolveContentCompatibility(): Promise<void> {
    this.compatibilityRunning = true;
    try {
      while (this.compatibilityQueued) {
        const request = this.compatibilityQueued;
        this.compatibilityQueued = undefined;
        let result: import("./types").EffectCompatibility;
        try {
          result = await request.api.contentCompatibility(request.deviceId, request.content);
        } catch (error) {
          result = {state: "incompatible", reasons: [errorMessage(error)], version: 0};
        }
        if (request.geometryRevision !== this.geometryRevision || this.api !== request.api || this.model.selectedDeviceId !== request.deviceId ||
            this.model.content !== request.content || this.compatibilityRequested !== request) continue;
        this.model.patch({contentCompatibility: {deviceId: request.deviceId, content: request.content, result}});
        if (result.state === "compatible" && request.previewAfterValidation) this.preview.scheduleEdited();
      }
    } finally {
      this.compatibilityRunning = false;
    }
  }

  public async load(hass: HomeAssistant, isAdmin: boolean): Promise<void> {
    this.deviceRequests.invalidate();
    this.stateUpdatesGeneration += 1;
    this.model.patch({
      loading: true,
      error: undefined,
      previewStatus: undefined,
      stateUpdatesUnavailable: false,
      sceneWorkDirty: false,
      isAdmin,
    });
    const api = new EffectStudioApi(hass);
    api.setLibrarySnapshotHandler((snapshot) =>
      this.libraryChanged(snapshot),
    );
    api.setOverwriteConfirmation((effectName) =>
      this.confirmOverwrite(effectName),
    );
    this.api = api;
    const request = this.loadRequests.begin({ api });
    try {
      const [deviceResponse, library, userState] = await Promise.all([
        api.devices(), api.library(), api.userState(),
      ]);
      if (!this.loadIsCurrent(request)) return;
      if (!isCompatibleIntegrationVersion(deviceResponse.integration_version)) {
        throw new Error("This editor bundle is not compatible with the installed backend.");
      }
      this.model.patch({
        devices: deviceResponse.devices,
        library,
        userState,
      });
      await this.initialiseSelectedDevice();
      if (!this.model.customEffectsAvailable) this.model.patch({ section: "scenes" });
      const unsubscribeLibrary = await api.subscribeLibrary(
        (snapshot) => void this.libraryChanged(snapshot),
        (error) => this.subscriptionFailed(error, request),
      );
      if (
        !this.loadIsCurrent(request) ||
        this.model.error ||
        this.model.stateUpdatesUnavailable
      ) {
        unsubscribeLibrary();
        return;
      }
      this.unsubscribeLibrary = unsubscribeLibrary;
      await this.subscribeSelectedDevice(api);
      if (
        !this.loadIsCurrent(request) ||
        this.model.error ||
        this.model.stateUpdatesUnavailable
      ) {
        return;
      }
      if (
        this.model.canControlSelectedDevice &&
        this.model.interactiveEffectsAvailable &&
        this.preview.canOpen(api) &&
        !this.preview.ready
      ) {
        const opened = await this.preview.open(api, (error) => this.subscriptionFailed(error, request));
        if (
          !opened ||
          !this.loadIsCurrent(request) ||
          this.model.error ||
          this.model.stateUpdatesUnavailable
        ) {
          this.preview.dispose();
          return;
        }
      }
      await this.openInitialContext();
    } catch (error) {
      if (this.loadIsCurrent(request)) {
        this.stopSubscriptions();
        this.model.patch({ error: errorMessage(error) });
      }
    } finally {
      if (this.loadIsCurrent(request)) this.model.patch({ loading: false });
    }
  }

  public disconnect(): void {
    this.pendingTransition = undefined;
    this.modal.closeTransition(false);
    this.loadRequests.invalidate();
    this.deviceRequests.invalidate();
    this.stopSubscriptions();
    this.api = undefined;
  }

  public async deviceChanged(
    selectedDeviceId: string,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    if (
      !selectedDeviceId || selectedDeviceId === this.model.selectedDeviceId ||
      !this.model.devices.some((device) => device.config_entry_id === selectedDeviceId)
    ) return;
    await this.requestTransition(
      () => this.performDeviceChange(selectedDeviceId),
      returnFocus,
    );
  }

  private async performDeviceChange(selectedDeviceId: string): Promise<void> {
    this.deviceRefresh = undefined;
    this.deviceSubscriptions.invalidate();
    const transitionEpoch = this.editor.beginTransition();
    this.editor.clearSelection(transitionEpoch);
    this.model.patch({
      selectedDeviceId,
      previewStatus: undefined,
      notice: undefined,
      sceneWorkDirty: false,
    });
    this.openRootCreateView();
    const rootEpoch = this.model.editorTransitionEpoch;
    const api = this.api;
    const updatesGeneration = this.stateUpdatesGeneration;
    const request = this.deviceRequests.begin({ api, configEntryId: selectedDeviceId });
    const isCurrent = () =>
      this.deviceRequests.isCurrent(request, {
        api: this.api,
        configEntryId: this.model.selectedDeviceId,
      }) &&
      !this.model.stateUpdatesUnavailable &&
      updatesGeneration === this.stateUpdatesGeneration;
    await this.preview.waitForRelease();
    if (!isCurrent()) return;
    if (typeof api?.device === "function") {
      const refreshed = await this.refreshSelectedDevice(rootEpoch);
      if (!isCurrent()) return;
      if (refreshed && rootEpoch === this.model.editorTransitionEpoch) this.applyRootSectionPreferences();
    }
    this.preview.deviceSelected(selectedDeviceId);
    if (api) {
      await this.subscribeSelectedDevice(api);
    }
    if (!isCurrent()) return;
    if (
      api &&
      this.model.canControlSelectedDevice &&
      this.model.interactiveEffectsAvailable &&
      this.preview.canOpen(api) &&
      !this.preview.ready
    ) {
      const opened = await this.preview.open(api, (error) => {
        if (isCurrent()) this.stateUpdatesFailed(error);
      });
      if (!opened || !isCurrent()) {
        this.preview.dispose();
        return;
      }
    }
    this.options.replacePath(editorDevicePath(selectedDeviceId));
    try {
      const userState = await api?.updateUserState(
        selectedDeviceId,
        this.navigationPreferences,
      );
      if (
        userState && isCurrent()
      ) {
        this.model.patch({ userState });
      }
    } catch (error) {
      console.warn("Could not remember the selected light", error);
    }
    if (isCurrent() && rootEpoch === this.model.editorTransitionEpoch) {
      await this.restoreActiveSelection(rootEpoch, true);
    }
  }

  public async selectSection(
    section: StudioSection,
    customEffectCategory?: CustomEffectCategory,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    if (
      (section === "scenes" && !this.model.scenesAvailable) ||
      (section === "custom" &&
        (!this.model.customEffectsAvailable ||
          (customEffectCategory !== undefined &&
            !this.model.customEffectCategoryAvailable(customEffectCategory)))) ||
      (section === "video" && !this.model.videoAvailable)
    ) return;
    const nextCategory =
      section === "custom" && customEffectCategory !== undefined
        ? customEffectCategory
        : this.model.customEffectCategory;
    const previousSection = this.model.section;
    const navigationChanged =
      section !== this.model.section ||
      (section === "custom" &&
        nextCategory !== this.model.customEffectCategory);
    const selectionOwned =
      this.model.editorOwnedByActiveView &&
      section === this.model.section &&
      (section !== "custom" ||
        nextCategory === this.model.customEffectCategory);
    if (!navigationChanged && selectionOwned) {
      if (section === "scenes" && this.model.sceneEditorOpen) {
        this.editor.cancelSceneEdit();
      }
      return;
    }
    await this.requestTransition(() =>
      this.performSectionChange(section, nextCategory, previousSection),
      returnFocus,
    );
  }

  private async performSectionChange(
    section: StudioSection,
    nextCategory: CustomEffectCategory,
    previousSection: StudioSection,
  ): Promise<void> {
    const transitionEpoch = this.editor.beginTransition();
    this.model.patch({
      sceneEditorOpen: false,
      sceneInitialSelection: undefined,
      section,
      customEffectCategory: nextCategory,
      notice: undefined,
    });
    const preserveWhileBrowsingScenes =
      section === "scenes" && this.model.editorSource.kind !== "scene";
    const returningToRetainedSelection =
      previousSection === "scenes" && this.model.editorOwnedByActiveView;
    if (
      this.model.editorSource.kind === "scene" ||
      (!preserveWhileBrowsingScenes && !returningToRetainedSelection)
    ) {
      this.editor.clearSelection(transitionEpoch);
    }
    this.remember();
    await this.restoreActiveSelection(transitionEpoch);
  }

  public async selectCustomEffectEntry(
    entry: CustomEffectListEntry,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    if (entry.kind === "scene_groups" || entry.kind === "grouped") {
      await this.requestTransition(() => this.editor.newEffect(entry.kind), returnFocus);
      return;
    }
    if (entry.kind !== "saved" && entry.kind !== "spatial" && entry.kind !== "projection" && entry.kind !== "drawing" && entry.kind !== "gif") {
      await this.requestTransition(
        async () => {
          const owner: EditorOwner = {
            section: "custom",
            category: entry.category,
          };
          await this.openCatalogueTemplate(
            entry.key,
            entry.label,
            owner,
            this.editor.beginSelectionTransition(),
            true,
          );
        },
        returnFocus,
      );
      return;
    }
    await this.requestTransition(
      () => this.editor.selectCustomEffectEntry(entry),
      returnFocus,
    );
  }

  public async newCustomEffect(
    category: CustomEffectCategory,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    const catalogue = this.model.modelCatalogue;
    if (category === "single-layer" && !catalogue?.painted?.effects.length && !catalogue?.palette?.effects.length) {
      const preset = catalogue?.accumulations?.find(item => item.id === catalogue.accumulation_start)
        ?? catalogue?.dual_sections?.find(item => item.id === catalogue.dual_section_start)
        ?? catalogue?.fades?.find(item => item.id === catalogue.fade_start);
      if (preset) {
        await this.requestTransition(async () => {
          await this.openCatalogueTemplate(
            preset.id, preset.label, { section: "custom", category }, this.editor.beginSelectionTransition(), true,
          );
        }, returnFocus);
        return;
      }
    }
    if (category === "music") {
      const music = this.model.modelCatalogue?.music;
      const mode = music?.modes.find(candidate => candidate.id === music.start_mode);
      if (mode) {
        await this.requestTransition(async () => {
          await this.openCatalogueTemplate(
            `template:music:${mode.id}`,
            mode.label,
            { section: "custom", category: "music" },
            this.editor.beginSelectionTransition(),
            true,
          );
        }, returnFocus);
        return;
      }
    }
    await this.requestTransition(
      () => this.editor.newCustomEffect(category),
      returnFocus,
    );
  }

  public async openSceneEditor(
    detail: SceneEditSelection,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    await this.requestTransition(
      () => {
        this.model.patch({ sceneWorkDirty: false });
        this.editor.openSceneEditor(detail);
      },
      returnFocus,
    );
  }

  public async selectVideoTemplate(
    templateId: string,
    label: string,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    await this.requestTransition(
      async () => {
        await this.openCatalogueTemplate(
          templateId,
          label,
          { section: "video" },
          this.editor.beginSelectionTransition(),
          true,
        );
      },
      returnFocus,
    );
  }

  public async selectCatalogueTemplate(
    templateId: string,
    label: string,
    owner: EditorOwner,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    await this.requestTransition(
      async () => {
        await this.openCatalogueTemplate(
          templateId,
          label,
          owner,
          this.editor.beginSelectionTransition(),
          true,
        );
      },
      returnFocus,
    );
  }

  public async selectItemFromList(
    itemId: string,
    returnFocus?: HTMLElement,
  ): Promise<void> {
    await this.requestTransition(
      async () => {
        await this.selectItem(
          itemId,
          this.editor.beginSelectionTransition(),
        );
      },
      returnFocus,
    );
  }

  public async selectScene(
    selection: () => void | Promise<void>,
    returnFocus?: HTMLElement,
    save?: () => Promise<boolean>,
  ): Promise<void> {
    await this.requestTransition(async () => {
      if (this.model.editorSource.kind !== "none") {
        const transitionEpoch = this.editor.beginTransition();
        this.editor.clearSelection(transitionEpoch);
        this.model.patch({ sceneEditorOpen: false });
      }
      await selection();
    }, returnFocus, save);
  }

  public async openInitialContext(): Promise<void> {
    this.openRootCreateView();
    await this.restoreActiveSelection(this.model.editorTransitionEpoch, true);
  }

  private async restoreActiveSelection(
    transitionEpoch: number,
    navigateToContext = false,
  ): Promise<void> {
    const device = this.model.selectedDevice;
    if (
      !device ||
      transitionEpoch !== this.model.editorTransitionEpoch
    ) {
      return;
    }
    const context = activeStudioContext(
      device,
      this.model.library.items,
      (candidate) =>
        candidate.kind === "scene_builtin" || candidate.kind === "scene_palette" || candidate.kind === "scene_layered" ||
          (candidate.kind === "native_diy" || candidate.kind === "native_paint") && candidate.template !== undefined
          ? device.effect_compatibilities?.[candidate.id]?.version === candidate.version &&
            device.effect_compatibilities[candidate.id].state === "compatible"
          : this.model.libraryItemAvailable(candidate),
    );
    if (this.model.section === "scenes") {
      this.model.patch({ sceneInitialSelection: { kind: "none" } });
    }
    if (context.kind === "root") {
      return;
    }
    const item = context.item;
    if (
      item.kind === "scene_builtin" || item.kind === "scene_palette" || item.kind === "scene_layered" ||
      (item.kind === "native_diy" || item.kind === "native_paint") && item.template !== undefined
    ) {
      if (!this.model.scenesAvailable) {
        return;
      }
      if (navigateToContext) {
        this.model.patch({
          section: "scenes",
          sceneEditorOpen: false,
          notice: undefined,
        });
      }
      if (this.model.section === "scenes") {
        this.model.patch({ sceneInitialSelection: { kind: "saved", itemId: item.id } });
      }
      return;
    }
    const category = item.kind === "video" ? undefined : this.categoryForItem(item);
    if (category === undefined ? !this.model.videoAvailable : !this.model.customEffectsAvailable) return;
    if (navigateToContext) {
      this.model.patch(
        category === undefined
          ? {
              section: "video",
              sceneEditorOpen: false,
              notice: undefined,
            }
          : {
              section: "custom",
              customEffectCategory: category,
              sceneEditorOpen: false,
              notice: undefined,
            },
      );
    }
    if (
      category === undefined
        ? this.model.section !== "video"
        : this.model.section !== "custom" || category !== this.model.customEffectCategory
    ) {
      return;
    }
    if (!(await this.selectItem(item.id, transitionEpoch, false))) {
      this.editor.clearSelection(transitionEpoch);
    }
  }

  private async openCatalogueTemplate(
    templateId: string,
    label: string,
    owner: EditorOwner,
    transitionEpoch: number,
    preview: boolean,
  ): Promise<boolean> {
    const api = this.api;
    const device = this.model.selectedDevice;
    const catalogue = this.model.modelCatalogue;
    if (!api || !device) {
      return false;
    }
    try {
      if (
        templateId === "template:paint" ||
        templateId.startsWith(SINGLE_TEMPLATE_PREFIX)
      ) {
        let direct: import("./types").EffectContent | undefined;
        const current = this.model.editorSource.kind === "none" ? undefined : this.model.content;
        if (templateId === "template:paint" && catalogue) {
          captureChoices(this.editor.carried, catalogue, current);
          direct = blankCustomEffect("painted", catalogue, this.model.paintedSegmentCount);
        } else if (catalogue) {
          for (const effect of catalogue.palette?.effects ?? []) {
            const match = effect.styles.find(option => singleTemplateId(effect.family, option.style) === templateId);
            if (!match) continue;
            direct = carryChoices(this.editor.carried, catalogue, current,
              blankCustomEffect("palette", catalogue, effect.family, match.style) as PaletteContent);
            break;
          }
        }
        if (!direct || !isEditableEffectContent(direct)) return false;
        this.editor.openEditableDraft(
          label,
          cloneEditableEffect(direct),
          templateId,
          owner,
          preview,
          transitionEpoch,
        );
        return true;
      }
      const detail = await api.templateDefault(
        device.config_entry_id,
        templateId,
      );
      if (
        api !== this.api ||
        transitionEpoch !== this.model.editorTransitionEpoch ||
        device.config_entry_id !== this.model.selectedDeviceId ||
        !isEditableEffectContent(detail.content) ||
        !isEditableEffectContent(detail.catalogue_content)
      ) {
        return false;
      }
      if (templateId.startsWith("template:native-diy:") || templateId.startsWith("template:native:") || detail.content.kind === "dual_section" ||
          detail.content.kind === "source_fade" || detail.content.kind === "section_fade") {
        this.editor.openEditableDraft(
          label,
          cloneEditableEffect(detail.content),
          templateId,
          owner,
          preview,
          transitionEpoch,
        );
      } else {
        this.editor.openEditableTemplate(
          label,
          detail.content,
          templateId,
          owner,
          preview,
          transitionEpoch,
          detail.catalogue_content,
          detail.has_default,
        );
      }
      return true;
    } catch (error) {
      if (transitionEpoch === this.model.editorTransitionEpoch) {
        this.model.patch({
          notice: `Could not load the built-in default: ${errorMessage(error)}`,
        });
      }
      return false;
    }
  }

  public sceneInitialSelectionOpened(): void {
    this.model.patch({ section: "scenes", sceneInitialSelection: undefined });
  }

  public sceneInitialSelectionFailed(): void {
    this.model.patch({ sceneInitialSelection: undefined });
  }

  public remember(): void {
    void this.rememberNavigation();
  }

  public get unloadProtectionRequired(): boolean {
    return this.model.localWorkNeedsProtection;
  }

  public async requestTransition(
    execute: () => void | Promise<void>,
    returnFocus?: HTMLElement,
    save?: () => Promise<boolean>,
  ): Promise<boolean> {
    if (this.pendingTransition || this.modal.open) {
      return false;
    }
    if (this.model.stateUpdatesUnavailable) {
      this.modal.showError("Reload the page before continuing.", {
        title: "State updates stopped",
        key: "subscription:reload-before-transition",
        resumeWorkflow: false,
      });
      return false;
    }
    const panelOwnsDirtyWork =
      this.model.editorOwnedByActiveView &&
      (this.model.builtInDefaultSource
        ? this.model.builtInDefaultDirty
        : this.model.dirty || this.model.resetDirty);
    const saveWork =
      save ??
      (this.model.sceneWorkDirty && !panelOwnsDirtyWork
        ? this.options.saveSceneWork ??
          (() => Promise.resolve(false))
        : undefined);
    const owner: PendingTransition = {
      epoch: this.model.editorTransitionEpoch,
      itemId: this.model.currentItem?.id,
      execute,
      save: saveWork,
    };
    if (!this.model.localWorkNeedsProtection) {
      await this.executeOwnedTransition(owner);
      return true;
    }
    this.pendingTransition = owner;
    this.modal.requestTransition(
      this.model.name.trim(),
      !saveWork && this.model.editorSource.kind === "new",
      returnFocus,
      this.model.isAdmin,
      panelOwnsDirtyWork ? this.model.sceneContentsEdited : this.model.sceneWorkDirty && this.model.sceneWorkSaveAsOnly,
    );
    return false;
  }

  public cancelPendingTransition(): void {
    if (
      !this.pendingTransition ||
      this.model.pendingTransitionDialog?.busy
    ) {
      return;
    }
    this.pendingTransition = undefined;
    this.modal.closeTransition(true);
  }

  public async declinePendingTransition(): Promise<void> {
    if (this.model.stateUpdatesUnavailable) {
      return;
    }
    const pending = this.takePendingTransition();
    if (
      pending &&
      pending.epoch === this.model.editorTransitionEpoch &&
      pending.itemId === this.model.currentItem?.id
    ) {
      this.editor.clearSelection(pending.epoch);
      await pending.execute();
    }
  }

  public async savePendingTransition(): Promise<void> {
    const pending = this.pendingTransition;
    const updatesGeneration = this.stateUpdatesGeneration;
    const dialog = this.model.pendingTransitionDialog;
    if (!pending || !dialog || dialog.busy || !dialog.canSave || !this.model.isAdmin) {
      return;
    }
    const name = dialog.saveName.trim();
    if (dialog.requiresName && !name) {
      this.modal.showError("Enter an effect name.", {
        title: "Effect name required",
        key: `transition-name-required:${pending.epoch}`,
      });
      return;
    }
    if (dialog.requiresName) {
      this.model.patch({ name });
    }
    this.modal.updateTransition({ busy: true, error: undefined });
    const saved = pending.save ? await pending.save() : await this.save();
    if (
      this.model.stateUpdatesUnavailable ||
      updatesGeneration !== this.stateUpdatesGeneration
    ) {
      return;
    }
    if (!saved) {
      if (this.lastSaveCancelled) {
        this.modal.updateTransition({ busy: false, error: undefined });
        return;
      }
      const errorAlreadyVisible =
        this.model.modalState?.kind === "error" &&
        this.model.modalState.resume?.kind === "pending-transition";
      this.modal.updateTransition({ busy: false, error: undefined });
      if (errorAlreadyVisible) {
        return;
      }
      if (this.model.modalState?.kind === "pending-transition") {
        this.modal.showError("The effect could not be saved.", {
          title: "Save failed",
          key: `transition-save-failed:${pending.epoch}`,
        });
      }
      return;
    }
    const owned = this.takePendingTransition();
    if (owned?.epoch === this.model.editorTransitionEpoch) {
      await owned.execute();
    }
  }

  private takePendingTransition(): PendingTransition | undefined {
    const pending = this.pendingTransition;
    this.pendingTransition = undefined;
    this.modal.closeTransition(false);
    return pending;
  }

  private async executeOwnedTransition(
    pending: PendingTransition,
  ): Promise<void> {
    if (
      this.model.stateUpdatesUnavailable ||
      pending.epoch !== this.model.editorTransitionEpoch ||
      pending.itemId !== this.model.currentItem?.id
    ) {
      return;
    }
    await pending.execute();
  }

  public async libraryChanged(snapshot: LibrarySnapshot): Promise<boolean> {
    if (
      (snapshot.generation ?? 0) <
      (this.model.library.generation ?? 0)
    ) {
      return false;
    }
    this.model.patch({ library: snapshot });
    if (this.model.content.kind === "grouped" && snapshot.items.some(item =>
      (item.kind === "drawing" || item.kind === "palette") &&
      this.model.selectedDevice?.effect_compatibilities?.[item.id]?.version !== item.version)) {
      void this.refreshSelectedDevice(this.model.editorTransitionEpoch);
    }
    if (this.model.saving) {
      return true;
    }
    if (this.model.currentItem && !this.model.editorOwnedByActiveView) {
      const summary = snapshot.items.find(
        (item) => item.id === this.model.currentItem?.id,
      );
      if (
        !summary ||
        summary.version !== this.model.currentItem.version
      ) {
        this.editor.clearRetainedSelection();
      }
      return true;
    }
    const sync = libraryItemSyncResult(this.model.currentItem, snapshot.items, this.model.dirty, this.model.deletingItemId);
    if (sync.action === "none") return true;
    if (sync.action === "removed") {
      this.model.patch({ notice: undefined });
      return true;
    }
    if (sync.action === "conflict") {
      this.model.patch({ notice: "This effect changed elsewhere. Reload it before saving." });
      return true;
    }
    const currentItem = this.model.currentItem;
    if (!currentItem) {
      return true;
    }
    const guard: LibraryReloadGuard = {
      itemId: currentItem.id,
      version: currentItem.version,
      document: this.currentEditorDocument(),
    };
    const transitionEpoch = this.editor.beginTransition();
    const selected = await this.selectItem(
      sync.summary.id,
      transitionEpoch,
      false,
      guard,
    );
    if (selected && transitionEpoch === this.model.editorTransitionEpoch) {
      this.model.patch({ notice: undefined });
    } else if (
      transitionEpoch === this.model.editorTransitionEpoch &&
      this.model.currentItem?.id === guard.itemId &&
      this.currentEditorDocument() !== guard.document
    ) {
      this.model.patch({ notice: "This effect changed elsewhere. Reload it before saving." });
    }
    return true;
  }

  public async sceneItemSaved(
    item: LibraryItem,
    configEntryId: string,
    selectionIsCurrent: boolean,
    panelTransitionEpoch: number,
  ): Promise<void> {
    this.model.patch({
      library: {
        ...this.model.library,
        items: upsertSummary(this.model.library.items, item),
      },
    });
    if (
      selectionIsCurrent &&
      this.model.liveApplyEnabled &&
      this.model.selectedDeviceId === configEntryId &&
      this.model.section === "scenes" &&
      this.model.editorTransitionEpoch === panelTransitionEpoch
    ) {
      this.previewSavedItem(item, this.model.editorTransitionEpoch);
    }
  }

  public async toggleLive(scene?: ScenePreviewRequest): Promise<void> {
    if (this.model.stateUpdatesUnavailable) {
      return;
    }
    if (this.model.liveApplyEnabled) {
      this.preview.toggle(scene);
      this.model.rememberLiveApplyChoice();
      return;
    }
    const currentItem = this.model.currentItem;
    if (
      currentItem &&
      this.model.editorSource.kind === "saved" &&
      this.model.editorOwnedByActiveView &&
      !this.model.dirty
    ) {
      this.model.patch({ liveApplyEnabled: true });
      this.model.rememberLiveApplyChoice();
      this.previewSavedItem(currentItem, this.model.editorTransitionEpoch);
      return;
    }
    this.preview.toggle(scene);
    this.model.rememberLiveApplyChoice();
  }

  public async applyCurrentDraft(): Promise<boolean> {
    const api = this.api;
    const device = this.model.selectedDevice;
    if (
      !api ||
      !device ||
      !this.model.canControlSelectedDevice ||
      !this.model.canApplyCurrentContent ||
      this.model.liveApplyEnabled ||
      this.model.stateUpdatesUnavailable ||
      this.model.applying ||
      this.model.saving
    ) {
      return false;
    }
    const transitionEpoch = this.model.editorTransitionEpoch;
    this.model.patch({ applying: true, notice: undefined });
    try {
      if (
        this.model.editorSource.kind === "saved" &&
        this.model.currentItem &&
        !this.model.dirty
      ) {
        await api.applySavedEffect(device.config_entry_id, this.model.currentItem);
      } else {
        if (!isEditableEffectContent(this.model.content)) return false;
        const content = cloneEditableEffect(this.model.content);
        const provenance =
          this.model.editorSource.kind === "catalogue"
            ? {
                origin_kind: "catalogue_template" as const,
                origin_id: this.model.editorSource.selectionIdentity,
              }
            : undefined;
        await api.applySnapshot(
          device.config_entry_id,
          this.model.name.trim() || "Effect Studio draft",
          content,
          provenance,
        );
      }
      if (transitionEpoch === this.model.editorTransitionEpoch) {
        await this.refreshSelectedDevice(transitionEpoch);
      }
      return true;
    } catch (error) {
      if (transitionEpoch === this.model.editorTransitionEpoch) {
        this.model.reportError(`Apply failed: ${errorMessage(error)}`, {
          title: "Apply failed",
          key: `apply:${transitionEpoch}:${errorCode(error)}`,
        });
      }
      return false;
    } finally {
      this.model.patch({ applying: false });
    }
  }

  public async selectItem(
    itemId: string,
    existingTransitionEpoch?: number,
    applyLive = true,
    reloadGuard?: LibraryReloadGuard,
  ): Promise<boolean> {
    if (existingTransitionEpoch === undefined) {
      let selected = false;
      await this.requestTransition(async () => {
        selected = await this.selectItem(itemId, this.editor.beginSelectionTransition(), applyLive, reloadGuard);
      });
      return selected;
    }
    const transitionEpoch =
      existingTransitionEpoch;
    if (!this.api) return false;
    try {
      const item = await this.api.item(itemId);
      if (
        transitionEpoch !== this.model.editorTransitionEpoch ||
        (reloadGuard !== undefined &&
          (this.model.saving ||
            this.model.currentItem?.id !== reloadGuard.itemId ||
            this.model.currentItem.version !== reloadGuard.version ||
            this.currentEditorDocument() !== reloadGuard.document)) ||
        !this.editor.applyLibraryItem(item)
      ) {
        return false;
      }
      if (applyLive && this.model.liveApplyEnabled) {
        this.previewSavedItem(item, transitionEpoch);
      }
      return transitionEpoch === this.model.editorTransitionEpoch;
    } catch (error) {
      if (transitionEpoch === this.model.editorTransitionEpoch) this.model.patch({ notice: errorMessage(error) });
      return false;
    }
  }

  public async confirmDelete(): Promise<void> {
    const candidate = this.modal.deleteCandidate;
    if (
      !candidate ||
      !this.api ||
      !this.model.isAdmin ||
      this.model.stateUpdatesUnavailable ||
      this.model.deletingItemId !== undefined
    ) return;
    this.modal.takeDeleteCandidate();
    this.model.patch({ deletingItemId: candidate.id, notice: undefined });
    try {
      await this.api.deleteItem(candidate);
      this.model.patch({
        library: {
          ...this.model.library,
          items: this.model.library.items.filter(
            (item) => item.id !== candidate.id,
          ),
        },
      });
      if (this.model.currentItem?.id === candidate.id && this.model.currentItem.version === candidate.version) {
        this.editor.clearCurrentAfterDelete();
      }
      this.model.patch({ notice: undefined });
    } catch (error) {
      const conflict = errorCode(error) === "conflict";
      const message = conflict
        ? "This effect or library changed elsewhere. Reload before deleting."
        : `Delete failed: ${errorMessage(error)}`;
      let finalMessage = message;
      if (conflict) {
        try {
          this.model.patch({ library: await this.api.library() });
        } catch (refreshError) {
          finalMessage = `${message} Library refresh failed: ${errorMessage(refreshError)}`;
        }
      }
      this.model.patch({ notice: finalMessage });
    } finally {
      this.model.patch({ deletingItemId: undefined });
      this.modal.focusActiveSectionIfNeeded();
    }
  }

  /** Deletes a bulb look.  The open effect keeps how its bulbs look, as unsaved edits on the version the deletion wrote. */
  public async deleteLook(look: LibraryItem, shown: GroupedContent["groups"]): Promise<void> {
    const { currentItem: current, editorTransitionEpoch: epoch, selectedDevice: device, dirty } = this.model;
    if (!this.api || !device || !this.model.isAdmin || this.model.saving || this.model.stateUpdatesUnavailable) throw new Error("The look cannot be deleted right now.");
    this.model.patch({ saving: true, notice: undefined });
    try {
      const kept = await this.api.deleteItem(look, current && { configEntryId: device.config_entry_id, item: current });
      const { content } = this.model;
      if (epoch !== this.model.editorTransitionEpoch || content.kind !== "grouped") return;
      this.editor.clearUndo();
      const saved = kept && isEditableEffectContent(kept.content) ? kept.content : undefined;
      this.model.patch({
        content: saved && !dirty ? cloneEditableEffect(saved)
          : { ...content, groups: shown.map(group => group.design_id === look.id ? { bulbs: group.bulbs, child: group.child } : group) },
        ...(kept && saved ? {
          currentItem: kept, savedBaseline: serialiseEditable(kept.name, saved), resetBaseline: cloneEditableEffect(saved),
        } : {}),
      });
      const latest = current && this.model.library.items.find(item => item.id === current.id);
      if (latest && latest.version !== this.model.currentItem?.version) {
        this.model.patch({ notice: "This effect changed elsewhere. Reload it before saving." });
      }
    } catch (error) {
      throw errorCode(error) === "conflict" ? new Error("The look or this effect changed elsewhere.  Reload before deleting.") : error;
    } finally {
      this.model.patch({ saving: false });
    }
  }

  public async save(): Promise<boolean> {
    if (this.model.builtInDefaultSource) {
      return this.saveBuiltInDefault();
    }
    if (
      !this.api || !this.model.isAdmin || !this.model.canSaveCurrentDraft || this.model.saving ||
      this.model.stateUpdatesUnavailable || this.model.deletingCurrentItem ||
      !isEditableEffectContent(this.model.content)
    ) return false;
    const name = this.model.name.trim();
    if (!name) {
      this.model.patch({ notice: "Give this effect a name before saving." });
      return false;
    }

    const transitionEpoch = this.model.editorTransitionEpoch;
    this.lastSaveCancelled = false;
    const originatingItem = this.model.currentItem;
    const content = cloneEditableEffect(this.model.content);
    const api = this.api;
    const selectedDeviceId = this.model.selectedDeviceId;
    const sourceDocument = serialiseEditable(name, content);
    const updatesGeneration = this.stateUpdatesGeneration;
    const geometryRevision = this.geometryRevision;
    const guard = () =>
      geometryRevision === this.geometryRevision &&
      api === this.api &&
      !this.model.stateUpdatesUnavailable &&
      updatesGeneration === this.stateUpdatesGeneration &&
      transitionEpoch === this.model.editorTransitionEpoch &&
      selectedDeviceId === this.model.selectedDeviceId &&
      sameLibraryItemVersion(this.model.currentItem, originatingItem) &&
      this.model.completeDraft &&
      isEditableEffectContent(this.model.content) &&
      this.currentEditorDocument() === sourceDocument;
    const savingSceneEditor = this.model.sceneEditorOpen;
    this.model.patch({ saving: true, notice: undefined });
    try {
      const result = originatingItem
        ? await api.updateItem(originatingItem, name, content, guard, selectedDeviceId)
        : await api.createItem(name, content, guard, selectedDeviceId);
      if (!isEditableEffectContent(result.content)) {
        throw new Error("The saved effect returned an unsupported definition.");
      }
      const savedContent = result.content;
      const savingScene = savingSceneEditor && isSceneContent(savedContent);
      this.model.patch({
        library: {
          ...this.model.library,
          items: upsertSummary(this.model.library.items, result),
        },
      });
      const originIsCurrent =
        transitionEpoch === this.model.editorTransitionEpoch &&
        sameLibraryItemVersion(this.model.currentItem, originatingItem) &&
        isEditableEffectContent(this.model.content) &&
        serialiseEditable(this.model.name, this.model.content) === serialiseEditable(name, content);
      if (originIsCurrent) {
        const source = this.savedEditorSource(result);
        this.model.patch({
          currentItem: result,
          editorSource: source,
          name: result.name, content: cloneEditableEffect(savedContent),
          savedBaseline: serialiseEditable(result.name, savedContent),
          resetBaseline: cloneEditableEffect(savedContent),
          resetNameBaseline: undefined,
          sceneEditorOpen: savingScene ? false : this.model.sceneEditorOpen,
          section: savingScene ? "custom" : this.model.section,
          customEffectCategory: savingScene && source.owner.section === "custom"
            ? source.owner.category
            : this.model.customEffectCategory,
          savedSceneSelection: originatingItem && isSceneContent(savedContent) ? result : this.model.savedSceneSelection,
        });
        if (savingScene) this.remember();
        if (
          this.model.liveApplyEnabled &&
          !this.previewSavedItem(result, transitionEpoch)
        ) {
          return true;
        }
      }

      const savedResultIsCurrent =
        transitionEpoch === this.model.editorTransitionEpoch &&
        sameLibraryItemVersion(this.model.currentItem, result) &&
        isEditableEffectContent(this.model.content) &&
        serialiseEditable(this.model.name, this.model.content) === serialiseEditable(result.name, savedContent);
      if (savedResultIsCurrent) {
        this.model.patch({ notice: undefined });
        return true;
      }
      return false;
    } catch (error) {
      const code = errorCode(error);
      if (code === "save_cancelled") {
        this.lastSaveCancelled = true;
      } else if (code === "conflict") {
        const conflictNotice = "This effect or library changed elsewhere. Reload before saving.";
        if (transitionEpoch === this.model.editorTransitionEpoch) this.model.patch({ notice: conflictNotice });
        try {
          this.model.patch({ library: await this.api.library() });
        } catch (refreshError) {
          if (transitionEpoch === this.model.editorTransitionEpoch) {
            this.model.patch({ notice: `${conflictNotice} Library refresh failed: ${errorMessage(refreshError)}` });
          }
        }
      } else if (transitionEpoch === this.model.editorTransitionEpoch) {
        this.model.patch({
          notice:
            code === "reserved_name"
              ? errorMessage(error)
              : `Save failed: ${errorMessage(error)}`,
        });
      }
      return false;
    } finally {
      this.model.patch({ saving: false });
    }
  }

  private async saveBuiltInDefault(): Promise<boolean> {
    const api = this.api;
    const configEntryId = this.model.selectedDeviceId;
    const source = this.model.editorSource;
    if (
      !api ||
      !configEntryId ||
      !this.model.isAdmin ||
      this.model.stateUpdatesUnavailable ||
      this.model.saving ||
      this.model.applying ||
      this.model.geometryPending ||
      !this.model.builtInDefaultDirty ||
      this.model.sceneContentsEdited ||
      !isEditableEffectContent(this.model.content)
    ) {
      return false;
    }
    const transitionEpoch = this.model.editorTransitionEpoch;
    const content = cloneEditableEffect(this.model.content);
    this.model.patch({
      saving: true,
      notice: undefined,
    });
    try {
      if (source.kind === "catalogue") {
        const detail = await api.setTemplateDefault(
          configEntryId,
          source.selectionIdentity,
          content as CatalogueTemplateContent,
        );
        if (
          transitionEpoch === this.model.editorTransitionEpoch &&
          this.model.editorSource.kind === "catalogue" &&
          this.model.editorSource.selectionIdentity === source.selectionIdentity &&
          isEditableEffectContent(detail.content) &&
          isEditableEffectContent(detail.catalogue_content)
        ) {
          this.model.patch({
            builtInBaselines: cloneBuiltInDefaultBaselines(
              detail.catalogue_content,
              detail.content,
              detail.has_default,
            ),
            resetBaseline: cloneEditableEffect(detail.catalogue_content),
          });
        }
      } else if (
        source.kind === "scene" &&
        source.itemId === undefined &&
        isSceneContent(content)
      ) {
        const detail = await api.setSceneDefault(configEntryId, content);
        if (
          transitionEpoch === this.model.editorTransitionEpoch &&
          this.model.editorSource.kind === "scene" &&
          this.model.editorSource.itemId === undefined &&
          isEditableEffectContent(detail.content) &&
          isEditableEffectContent(detail.catalogue_content)
        ) {
          this.model.patch({
            builtInBaselines: cloneBuiltInDefaultBaselines(
              detail.catalogue_content,
              detail.content,
              detail.has_default,
            ),
            resetBaseline: cloneEditableEffect(detail.catalogue_content),
          });
        }
      } else {
        return false;
      }
      return true;
    } catch (error) {
      if (transitionEpoch === this.model.editorTransitionEpoch) {
        this.model.patch({
          notice: `Save failed: ${errorMessage(error)}`,
        });
      }
      return false;
    } finally {
      this.model.patch({ saving: false });
    }
  }

  public async saveAs(name: string): Promise<boolean> {
    if (
      !this.model.completeDraft ||
      !this.api ||
      !this.model.isAdmin ||
      this.model.stateUpdatesUnavailable ||
      this.model.saving ||
      this.model.deletingCurrentItem ||
      !isEditableEffectContent(this.model.content)
    ) {
      return false;
    }
    const content = cloneEditableEffect(this.model.content);
    this.lastSaveCancelled = false;
    const transitionEpoch = this.model.editorTransitionEpoch;
    const api = this.api;
    const sourceItemId = this.model.currentItem?.id;
    const sourceDocument = this.currentEditorDocument();
    const selectedDeviceId = this.model.selectedDeviceId;
    const updatesGeneration = this.stateUpdatesGeneration;
    const geometryRevision = this.geometryRevision;
    const guard = () =>
      geometryRevision === this.geometryRevision &&
      api === this.api &&
      !this.model.stateUpdatesUnavailable &&
      updatesGeneration === this.stateUpdatesGeneration &&
      transitionEpoch === this.model.editorTransitionEpoch &&
      this.model.currentItem?.id === sourceItemId &&
      this.model.selectedDeviceId === selectedDeviceId &&
      this.model.completeDraft &&
      this.currentEditorDocument() === sourceDocument;
    this.model.patch({ saving: true, notice: undefined });
    try {
      const result = await api.createItem(name, content, guard, selectedDeviceId);
      this.model.patch({
        library: {
          ...this.model.library,
          items: upsertSummary(this.model.library.items, result),
        },
      });
      if (
        transitionEpoch === this.model.editorTransitionEpoch &&
        this.model.currentItem?.id === sourceItemId &&
        this.model.selectedDeviceId === selectedDeviceId &&
        this.currentEditorDocument() === sourceDocument
      ) {
        this.editor.applyLibraryItem(result);
        this.model.patch({
          ...(result.content.kind === "video"
            ? {}
            : {
                section: "custom" as const,
                customEffectCategory: this.categoryForItem(result),
              }),
        });
        this.remember();
        if (
          this.model.liveApplyEnabled &&
          !this.previewSavedItem(result, transitionEpoch)
        ) {
          return true;
        }
        return true;
      }
      return false;
    } catch (error) {
      const code = errorCode(error);
      if (code === "save_cancelled") {
        this.lastSaveCancelled = true;
      } else if (transitionEpoch === this.model.editorTransitionEpoch) {
        this.model.patch({
          notice:
            code === "reserved_name"
              ? errorMessage(error)
              : `Save As failed: ${errorMessage(error)}`,
        });
      }
      return false;
    } finally {
      this.model.patch({ saving: false });
    }
  }

  public async initialiseSelectedDevice(): Promise<string | undefined> {
    const userState = this.model.userState;
    const selectedDeviceId = initialDeviceId(this.options.pathname(), this.model.devices, userState?.selected_config_entry_id);
    this.model.update((model) => {
      model.selectedDeviceId = selectedDeviceId;
      model.notice = undefined;
    });
    if (!userState || !this.model.selectedDevice || selectedDeviceId === userState.selected_config_entry_id) return undefined;
    try {
      const updated = await this.api?.updateUserState(
        selectedDeviceId,
        {
          section: userState.navigation.section,
          custom_category: userState.navigation.custom_category,
        },
      );
      if (updated) this.model.patch({ userState: updated });
      return undefined;
    } catch (error) {
      console.warn("Could not remember the selected light", error);
      return undefined;
    }
  }

  private openRootCreateView(): void {
    this.editor.reset();
    this.applyRootSectionPreferences();
  }

  private applyRootSectionPreferences(): void {
    const navigation = this.model.userState?.navigation ?? {};
    this.model.patch({
      section: rememberedStudioSection(navigation, {
        scenes: this.model.scenesAvailable,
        custom: this.model.customEffectsAvailable,
        video: this.model.videoAvailable,
      }),
      customEffectCategory: this.model.resolveCustomCategory(navigation.custom_category),
      notice: undefined,
    });
  }

  private async rememberNavigation(): Promise<void> {
    if (
      !this.api ||
      !this.model.userState ||
      this.model.stateUpdatesUnavailable
    ) return;
    const updatesGeneration = this.stateUpdatesGeneration;
    try {
      const userState = await this.api.updateUserState(this.model.selectedDeviceId, {
        ...this.navigationPreferences,
      });
      if (
        !this.model.stateUpdatesUnavailable &&
        updatesGeneration === this.stateUpdatesGeneration
      ) {
        this.model.patch({ userState });
      }
    } catch (error) {
      console.warn("Could not remember Studio navigation", error);
    }
  }

  private async confirmOverwrite(effectName: string): Promise<boolean> {
    const generation = this.stateUpdatesGeneration;
    const confirmed = await this.modal.requestOverwrite(effectName);
    return (
      confirmed &&
      !this.model.stateUpdatesUnavailable &&
      generation === this.stateUpdatesGeneration
    );
  }

  private get navigationPreferences(): EffectUserState["navigation"] {
    return {
      section: this.model.section,
      custom_category: this.model.customEffectCategory,
    };
  }

  private currentEditorDocument(): string {
    return isEditableEffectContent(this.model.content)
      ? serialiseEditable(this.model.name, this.model.content)
      : JSON.stringify({
          name: this.model.name,
          content: this.model.content,
        });
  }

  private savedEditorSource(item: LibraryItem): Extract<PanelModel["editorSource"], { kind: "saved" }> {
    return {
      kind: "saved",
      owner: item.content.kind === "video"
        ? { section: "video" }
        : { section: "custom", category: this.categoryForItem(item) },
      itemId: item.id,
    };
  }

  private categoryForItem(item: LibraryItem | LibrarySummary): CustomEffectCategory {
    const category = customEffectCategoryForItem(item);
    return this.model.resolveCustomCategory(category);
  }

  private previewSavedItem(
    item: LibraryItem,
    transitionEpoch: number,
  ): boolean {
    const device = this.model.selectedDevice;
    if (item.content.kind === "opaque" || !this.api || !device || !this.model.canControlSelectedDevice ||
        !this.model.liveApplyEnabled || transitionEpoch !== this.model.editorTransitionEpoch) {
      return false;
    }
    if (item.content.kind === "scene_groups") {
      if (this.model.currentItem !== item || !this.model.canApplyCurrentContent) return false;
      this.preview.scheduleEdited();
      return true;
    }
    const configEntryId = device.config_entry_id;
    this.preview.submit(snapshotPreviewRequest(configEntryId, item.name, item.content));
    return true;
  }

  private async refreshSelectedDevice(
    transitionEpoch: number,
  ): Promise<DeviceCapabilities | undefined> {
    const api = this.api;
    const selectedDeviceId = this.model.selectedDeviceId;
    if (!api || !selectedDeviceId) {
      return undefined;
    }
    const current = this.deviceRefresh;
    if (current?.api === api && current.configEntryId === selectedDeviceId) return current.promise;
    const sceneGroupsRevision = this.sceneGroupsRevision;
    const previous = this.model.selectedDevice;
    const isCurrent = () => this.deviceRefresh?.promise === promise && api === this.api &&
      selectedDeviceId === this.model.selectedDeviceId && !this.model.stateUpdatesUnavailable;
    const promise: Promise<DeviceCapabilities | undefined> = api.device(selectedDeviceId).then(refreshed => {
      if (!isCurrent()) return undefined;
      const device = this.model.selectedDevice;
      if (!device || refreshed.config_entry_id !== selectedDeviceId) return undefined;
      const expected = device.geometryPending;
      if ((expected?.segment_count !== undefined && refreshed.segment_count !== expected.segment_count) ||
          (expected?.light_count !== undefined && refreshed.light_count !== expected.light_count)) return undefined;
      const next = device === previous ? refreshed : {
        ...refreshed,
        can_control: device.can_control,
        active_state: device.active_state,
        retained_music_edit: device.retained_music_edit,
        effect_compatibilities: device.effect_compatibilities,
        catalogue: sceneGroupsRevision === this.sceneGroupsRevision ? refreshed.catalogue :
          this.withSceneGroups(refreshed.catalogue, device.catalogue.scene_groups),
      };
      this.model.patch({ devices: this.model.devices.map(entry => entry === device ? next : entry) });
      return next;
    }, (error: unknown) => {
      if (isCurrent() && transitionEpoch === this.model.editorTransitionEpoch) {
        this.model.patch({ notice: `Refresh failed: ${errorMessage(error)}` });
      }
      return undefined;
    }).finally(() => {
      if (this.deviceRefresh?.promise === promise) this.deviceRefresh = undefined;
    });
    this.deviceRefresh = { api, configEntryId: selectedDeviceId, promise };
    return promise;
  }

  public sceneGroupsChanged(configEntryId: string, sceneGroups: import("./types").SceneGroupsCatalogue | null) {
    const previous = this.model.devices.find(device => device.config_entry_id === configEntryId);
    if (!previous) return;
    const catalogue = this.revisedSceneGroups(previous.catalogue, sceneGroups);
    if (catalogue === previous.catalogue) return;
    this.model.patch({
      devices: this.model.devices.map(device => device.config_entry_id === configEntryId ? { ...device, catalogue } : device),
    });
  }

  private revisedSceneGroups(
    catalogue: DeviceCapabilities["catalogue"], sceneGroups: import("./types").SceneGroupsCatalogue | null,
  ): DeviceCapabilities["catalogue"] {
    const next = sceneGroups ?? undefined;
    if (JSON.stringify(next) === JSON.stringify(catalogue.scene_groups)) return catalogue;
    this.sceneGroupsRevision += 1;
    return this.withSceneGroups(catalogue, next);
  }

  private withSceneGroups(catalogue: DeviceCapabilities["catalogue"], sceneGroups: DeviceCapabilities["catalogue"]["scene_groups"]) {
    const customKinds = catalogue.custom_kinds.filter(kind => kind !== "scene_groups");
    return { ...catalogue, scene_groups: sceneGroups, custom_kinds: sceneGroups ? [...customKinds, "scene_groups" as const] : customKinds };
  }

  private loadIsCurrent(request: LoadRequest): boolean {
    return this.options.connected() && this.api !== undefined && this.loadRequests.isCurrent(request, { api: this.api });
  }

  private subscriptionFailed(error: Error, request: LoadRequest): void {
    if (!this.loadIsCurrent(request)) return;
    this.stateUpdatesFailed(error);
  }

  public stateUpdatesFailed(error: Error): void {
    this.stateUpdatesGeneration += 1;
    this.pendingTransition = undefined;
    this.model.patch({
      liveApplyEnabled: false,
      stateUpdatesUnavailable: true,
      previewStatus: undefined,
      previewProgressVisible: false,
    });
    this.modal.showError(
      `${error.message} Reload the page before making further changes.`,
      {
        title: "State updates stopped",
        key: `subscription:${error.message}`,
        resumeWorkflow: false,
      },
    );
    queueMicrotask(() => this.stopSubscriptions());
  }

  private async subscribeSelectedDevice(api: EffectStudioApi): Promise<void> {
    const configEntryId = this.model.selectedDeviceId;
    const request = this.deviceSubscriptions.begin({ api, configEntryId });
    const isCurrent = () => this.deviceSubscriptions.isCurrent(request, {
      api: this.api, configEntryId: this.model.selectedDeviceId,
    });
    this.unsubscribeDevice?.();
    this.unsubscribeDevice = undefined;
    if (!configEntryId) {
      return;
    }
    const updatesGeneration = this.stateUpdatesGeneration;
    let unsubscribe: () => void;
    try {
      unsubscribe = await api.subscribeDevice(
        configEntryId,
        (deviceState) => {
          if (
            !isCurrent() ||
            this.model.stateUpdatesUnavailable ||
            deviceState.config_entry_id !== this.model.selectedDeviceId
          ) {
            return;
          }
          const previous = this.model.devices.find(
            (current) => current.config_entry_id === deviceState.config_entry_id,
          );
          const { capabilities_changed, scene_groups: sceneGroups, ...state } = deviceState;
          const capabilitiesChanged =
            previous !== undefined &&
            (capabilities_changed === true ||
              (deviceState.segment_count !== undefined && deviceState.segment_count !== previous.segment_count) ||
              (deviceState.light_count !== undefined && deviceState.light_count !== previous.light_count));
          if (capabilitiesChanged) {
            this.deviceRefresh = undefined;
            this.compatibilityQueued = undefined;
            this.geometryRevision += 1;
            this.model.contentCompatibility = undefined;
            this.preview.discardDraftPreview();
          }
          const geometryPending = capabilitiesChanged ? {
            ...previous.geometryPending,
            ...(deviceState.segment_count === undefined ? {} : {segment_count: deviceState.segment_count}),
            ...(deviceState.light_count === undefined ? {} : {light_count: deviceState.light_count}),
          } : previous?.geometryPending;
          const catalogue = previous && sceneGroups !== undefined
            ? this.revisedSceneGroups(previous.catalogue, sceneGroups) : previous?.catalogue;
          this.model.patch({
            devices: this.model.devices.map((current) =>
              current.config_entry_id === deviceState.config_entry_id
                ? { ...current, ...state, geometryPending, catalogue: catalogue ?? current.catalogue }
                : current,
            ),
          });
          if (this.model.geometryPending && !this.deviceRefresh) {
            void this.refreshSelectedDevice(this.model.editorTransitionEpoch);
          }
        },
        (error) => {
          if (isCurrent()) {
            this.stateUpdatesFailed(error);
          }
        },
      );
    } catch (error) {
      if (
        isCurrent()
      ) {
        this.stateUpdatesFailed(
          error instanceof Error
            ? error
            : new Error("Device state subscription failed."),
        );
      }
      return;
    }
    if (
      !isCurrent() ||
      this.model.stateUpdatesUnavailable ||
      updatesGeneration !== this.stateUpdatesGeneration ||
      configEntryId !== this.model.selectedDeviceId
    ) {
      unsubscribe();
      return;
    }
    this.unsubscribeDevice = unsubscribe;
  }

  private stopSubscriptions(): void {
    this.deviceRefresh = undefined;
    this.deviceSubscriptions.invalidate();
    this.unsubscribeLibrary?.();
    this.unsubscribeLibrary = undefined;
    this.unsubscribeDevice?.();
    this.unsubscribeDevice = undefined;
    this.preview.dispose();
  }
}
