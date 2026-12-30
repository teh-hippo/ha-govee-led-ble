import { LitElement, html, nothing } from "lit";
import { property, state } from "lit/decorators.js";
import "./advanced-effect-editor";
import "./custom-effect-browser";
import "./custom-effect-editor";
import "./info-control";
import "./music-profile-editor";
import { bulbGlobe, fillActions } from "./painted-segment-editor";
import "./segmented-control";
import "./scene-browser";
import "./single-colour-field";
import "./slider-control";
import "./video-profile-editor";

import type {
  CustomEffectBrowserCategoryRequest,
  CustomEffectBrowserEntryRequest,
} from "./custom-effect-browser";
import {
  advancedEditorContent,
  effectOriginDescription,
  isAdvancedEditableContent,
  paintedBackgroundBrightness,
} from "./effect-editor-model";
import type { EditorActionDescriptor } from "./editor-state";
import { renderDualSections } from "./dual-section-editor";
import { renderSpatial } from "./spatial-editor";
import { renderGif } from "./gif-editor";
import { renderProjection } from "./projection-editor";
import { renderDrawing, undoIcon } from "./drawing-editor";
import { fadeCompanion, fadeCompanionOptions, fadeDirectionOptions } from "./fade-editor";
import { renderBulbGroups } from "./grouped-effect-editor";
import { fitSceneGroups, renderSceneGroupLayout, renderSceneGroups, sceneGroupsCatalogue } from "./scene-groups-editor";
import type { LivePreviewInteraction } from "./live-preview-controller";
import type { GoveeMusicProfileEditor, MusicModeChange } from "./music-profile-editor";
import { PanelController } from "./panel-controller";
import { PanelEditorController } from "./panel-editor-controller";
import { PanelModalController } from "./panel-modal-controller";
import { PanelModel, type DeleteCandidate } from "./panel-model";
import { PanelPreviewController } from "./panel-preview-controller";
import { effectStudioPanelStyles } from "./panel-styles";
import { rememberRecentColour } from "./recent-colours";
import type {
  GoveeSceneBrowser,
  LibraryItemDeleteRequest,
  ScenePreviewRequest,
} from "./scene-browser";
import type { SceneEditSelection } from "./scene-browser-workflow";
import type { SliderControlChange } from "./slider-control";
import {
  synchroniseDeviceSelect,
  studioNavigationItems,
  type StudioNavigationItem,
} from "./studio-navigation";
import type {
  AdvancedContent,
  FadeContent,
  FadeDirection,
  FadePart,
  FadeTemplate,
  HomeAssistant,
  LibraryItem,
  LibrarySummary,
  MusicProfileContent,
  OpaqueContent,
  PaintedContent,
  PanelConfig,
  RGB,
  VideoProfileContent,
} from "./types";
import {
  brightnessFillPercentage,
  classifyLightEntityState,
  compareLabels,
  hassPanelRenderChanged,
  integrationSettingsPath,
  lightControlEntityId,
  scrollSelectedIntoView,
  showHomeAssistantHeader,
} from "./ui-utils";
const PAINTED_EFFECT_KIND = "painted";
const isPaintedEffectContent = (content: unknown): content is PaintedContent =>
  typeof content === "object" && content !== null && "kind" in content && content.kind === "painted";
const isSinglePaletteEffectContent = (content: unknown): content is import("./types").PaletteContent =>
  typeof content === "object" && content !== null && "kind" in content && content.kind === "palette";
const isSingleEffectKind = (kind: unknown): boolean => kind === "palette";
function customEffectEditorForKind(kind: string): "painted" | "palette" | undefined {
  if (kind === "painted" || kind === "static_rgb") return "painted";
  if (kind === "palette" || kind === "palette_combined") return "palette";
  return undefined;
}


export class GoveeLedEffectStudio extends LitElement {
  @property({ attribute: false })
  public hass?: HomeAssistant;

  @property({ attribute: false })
  public panel?: PanelConfig;

  @property({ type: Boolean })
  public narrow = false;

  @state()
  private modelRevision = 0;

  @state()
  private turningOnLight = false;

  @state()
  private sceneGroupLayoutDraft?: {
    configEntryId: string; base: import("./types").SceneGroup[]; groups: import("./types").SceneGroup[];
  };

  private pendingPowerAction?: () => Promise<unknown>;
  private readonly lightOnWaiters = new Map<string, Set<() => void>>();

  private readonly model = new PanelModel(() => {
    this.controller?.refreshContentCompatibility();
    this.syncUnloadProtection();
    this.modelRevision += 1;
  });
  private readonly preview = new PanelPreviewController(
    this.model,
    () => !this.selectedLightOff,
  );
  private readonly modal = new PanelModalController(this.model, {
    updateComplete: () => this.updateComplete,
    root: () => this.shadowRoot,
    canMutate: () => this.controller?.api !== undefined,
  });
  private readonly editor: PanelEditorController;
  private readonly controller: PanelController;
  private sceneBrowserDeviceId?: string;
  private visibleVideoSelection?: string;
  private unloadListenerRegistered = false;
  private redispatchingNavigation = false;

  public constructor() {
    super();
    this.editor = new PanelEditorController(
      this.model,
      this.preview,
      this.modal,
      {
        apiReady: () => this.controller?.api !== undefined,
        selectItem: (itemId) => void this.controller.selectItem(itemId),
        selectCatalogueTemplate: (templateId, label, owner) =>
          void this.controller?.selectCatalogueTemplate(
            templateId,
            label,
            owner,
          ),
      },
    );
    this.controller = new PanelController(
      this.model,
      this.editor,
      this.preview,
      this.modal,
      {
        connected: () => this.isConnected,
        pathname: () => window.location.pathname,
        replacePath: (path) => {
          window.history.replaceState(window.history.state, "", path);
        },
        saveSceneWork: () =>
          this.shadowRoot
            ?.querySelector<GoveeSceneBrowser>("govee-scene-browser")
            ?.savePendingWork() ?? Promise.resolve(false),
      },
    );
  }

  private get section() { return this.model.section; }
  private get catalogueSourceLabel() { return this.model.catalogueSourceLabel; }
  private get editorSource() { return this.model.editorSource; }
  private get currentItem() { return this.model.currentItem; }
  private get content() { return this.model.content; }
  private get isAdmin() { return this.hass?.user?.is_admin === true; }
  private get canControl() { return this.model.canControlSelectedDevice; }
  private get editorReadOnly() { return this.model.editorReadOnly; }
  private get editorDisabled() {
    return this.editorReadOnly || this.model.saving;
  }
  private get canMutate() {
    return this.isAdmin && !this.model.stateUpdatesUnavailable;
  }

  public override connectedCallback(): void {
    super.connectedCallback();
    this.addEventListener("keydown", this.keyDown);
    window.addEventListener("click", this.navigationClick, true);
    this.syncUnloadProtection();
    this.model.syncAdmin(this.hass);
    if (this.hass && !this.controller.api) {
      void this.controller.load(this.hass, this.isAdmin);
    }
  }

  public override disconnectedCallback(): void {
    this.removeEventListener("keydown", this.keyDown);
    window.removeEventListener("click", this.navigationClick, true);
    this.setUnloadListener(false);
    this.modal.releaseScrollLock();
    this.sceneBrowserDeviceId = undefined;
    super.disconnectedCallback();
    this.editor.beginTransition();
    this.controller.disconnect();
  }

  protected override willUpdate(): void {
    const deviceId = this.model.selectedDeviceId;
    if (
      !this.isConnected ||
      this.model.loading ||
      deviceId === undefined ||
      !this.model.scenesAvailable
    ) {
      this.sceneBrowserDeviceId = undefined;
      return;
    }
    if (
      this.sceneBrowserDeviceId !== undefined &&
      this.sceneBrowserDeviceId !== deviceId
    ) {
      this.sceneBrowserDeviceId = undefined;
    }
    if (this.section === "scenes") {
      this.sceneBrowserDeviceId = deviceId;
    }
  }

  protected override shouldUpdate(changed: Map<PropertyKey, unknown>): boolean {
    if (changed.size !== 1 || !changed.has("hass")) {
      return true;
    }
    return hassPanelRenderChanged(
      this.hass,
      changed.get("hass") as HomeAssistant | undefined,
      lightControlEntityId(this.model.selectedDevice),
    );
  }

  protected override updated(changed: Map<PropertyKey, unknown>): void {
    if (changed.has("hass")) {
      this.model.syncAdmin(this.hass);
      for (const [entityId, waiters] of this.lightOnWaiters) {
        if (classifyLightEntityState(this.hass?.states, entityId) === "on") {
          for (const notify of [...waiters]) {
            notify();
          }
        }
      }
      const device = this.model.selectedDevice;
      const entityId = lightControlEntityId(device);
      const previousHass = changed.get("hass") as HomeAssistant | undefined;
      if (
        device &&
        entityId &&
        this.model.liveApplyEnabled &&
        classifyLightEntityState(previousHass?.states, entityId) === "off" &&
        classifyLightEntityState(this.hass?.states, entityId) === "on"
      ) {
        this.preview.scheduleEdited(
          "committed",
          this.currentScenePreviewRequest(),
        );
      }
    }
    if (changed.has("hass") && this.hass && !this.controller.api) {
      void this.controller.load(this.hass, this.isAdmin);
    }
    if (changed.has("modelRevision")) {
      this.modal.syncScrollLock();
      this.syncSingleEffectSelects();
      this.syncVideoSelectionVisibility();
    }
  }

  protected override render() {
    if (this.model.loading) {
      return html`
        ${this.renderHomeAssistantHeader()}
        <div class="centred" role="status">Loading effect studio...</div>
      `;
    }
    if (this.model.error) {
      return html`
        ${this.renderHomeAssistantHeader()}
        ${this.renderFatalError()}
      `;
    }

    return html`
      <div class="panel-content" ?inert=${this.modal.open}>
        ${this.renderHomeAssistantHeader()}
        <h1 class="visually-hidden">Effect Studio</h1>

        ${this.renderStudioToolbar()}
        ${this.model.compatibilityNotice
          ? html`<p role="status">${this.model.compatibilityNotice}</p>`
          : nothing}

        ${this.model.selectedDevice
          ? this.model.selectedDevice.effect_categories.length
            ? this.renderStudio()
            : this.renderNoEffectCategories()
          : this.renderMissingDevice()}
      </div>
      ${this.model.modalState?.kind === "power-on"
        ? this.renderPowerOnDialog()
        : nothing}
      ${this.model.saveNameDialogOpen ? this.renderSaveNameDialog() : nothing}
      ${this.model.deleteCandidate ? this.renderDeleteConfirmation() : nothing}
      ${this.model.pendingTransitionDialog
        ? this.renderPendingTransitionDialog()
        : nothing}
      ${this.model.modalState?.kind === "overwrite"
        ? this.renderOverwriteDialog()
        : nothing}
      ${this.model.modalState?.kind === "error"
        ? this.renderErrorDialog()
        : nothing}
    `;
  }

  private renderHomeAssistantHeader() {
    if (
      !showHomeAssistantHeader(
        this.narrow,
        this.hass?.dockedSidebar,
        this.hass?.kioskMode,
      )
    ) {
      return nothing;
    }
    return html`
      <header class="home-assistant-header">
        <button
          class="home-assistant-menu"
          type="button"
          aria-label="Open Home Assistant navigation"
          @click=${this.toggleHomeAssistantMenu}
        >
          <svg aria-hidden="true" viewBox="0 0 24 24">
            <path d="M3 18h18v-2H3v2zm0-5h18v-2H3v2zm0-7v2h18V6H3z"></path>
          </svg>
        </button>
        <span>Govee Effect Studio</span>
      </header>
    `;
  }

  private toggleHomeAssistantMenu(): void {
    this.dispatchEvent(
      new CustomEvent("hass-toggle-menu", {
        bubbles: true,
        composed: true,
      }),
    );
  }

  private renderStudio() {
    const showOffWorkspace =
      this.selectedLightOff &&
      this.canControl &&
      this.model.liveApplyEnabled;
    return html`
      ${showOffWorkspace ? this.renderOffWorkspace() : nothing}
      <main
        class="studio ${this.section}-mode"
        ?hidden=${showOffWorkspace}
      >
        <nav class="primary-nav" aria-label="Create">
          ${studioNavigationItems(
            this.model.scenesAvailable,
            this.model.videoAvailable,
            this.model.availableCustomCategories,
          ).map((item) => this.navButton(item))}
        </nav>

        ${this.model.scenesAvailable &&
        this.model.selectedDeviceId !== undefined &&
        this.sceneBrowserDeviceId === this.model.selectedDeviceId
          ? html`
              <govee-scene-browser
                ?hidden=${this.section !== "scenes"}
                .externalEditActive=${this.model.sceneEditorOpen}
                .editorTransitionEpoch=${this.model.editorTransitionEpoch}
                .api=${this.controller.api}
                .device=${this.model.selectedDevice}
                .library=${this.model.library}
                .stateUpdatesAvailable=${!this.model.stateUpdatesUnavailable}
                .isAdmin=${this.canMutate}
                .canControl=${this.canControl}
                .liveApplyEnabled=${this.model.liveApplyEnabled}
                .savedSceneSelection=${this.model.savedSceneSelection}
                .initialSelection=${this.model.sceneInitialSelection}
                .requestTransition=${(
                  transition: () => void | Promise<void>,
                  returnFocus: HTMLElement,
                  save?: () => Promise<boolean>,
                ) =>
                  this.controller.selectScene(
                    transition,
                    returnFocus,
                    save,
                  )}
                .requestApply=${(
                  action: () => Promise<unknown>,
                  returnFocus: HTMLElement,
                ) => this.runWithLightPower(action, returnFocus)}
                @library-item-saved=${this.sceneLibraryItemSaved}
                @library-item-delete-requested=${this.sceneLibraryItemDeleteRequested}
                @scene-edit-selected=${this.sceneTemplateSelected}
                @scene-preview-requested=${(
                  event: CustomEvent<ScenePreviewRequest>,
                ) => this.preview.scheduleScene(event.detail)}
                @scene-external-edit-cancelled=${this.cancelSceneEdit}
                @scene-initial-selection-opened=${this.sceneInitialSelectionOpened}
                @scene-initial-selection-failed=${this.sceneInitialSelectionFailed}
                @studio-error=${(
                  event: CustomEvent<{
                    message: string;
                    title?: string;
                    key?: string;
                  }>,
                ) =>
                  this.modal.showError(event.detail.message, event.detail)}
                @scene-work-state-changed=${(
                  event: CustomEvent<{ dirty: boolean; saveAsOnly: boolean }>,
                ) =>
                  this.model.patch({
                    sceneWorkDirty: this.model.sceneEditorOpen
                      ? false
                      : event.detail.dirty,
                    sceneWorkSaveAsOnly: event.detail.saveAsOnly,
                  })}
              ></govee-scene-browser>
            `
          : nothing}
        ${this.section === "scenes" && this.model.sceneEditorOpen
          ? html`
              <section class="editor-surface editor">
                ${this.renderAdvancedEditor()}
              </section>
            `
          : nothing}
        ${this.section === "video" ? this.renderVideo() : nothing}
        ${this.section === "custom" ? this.renderCustomEffects() : nothing}
      </main>
    `;
  }

  private get selectedLightOff(): boolean {
    const entityId = lightControlEntityId(this.model.selectedDevice);
    return (
      entityId !== undefined &&
      classifyLightEntityState(this.hass?.states, entityId) === "off"
    );
  }

  private waitForEntityOn(entityId: string, timeoutMs = 5000): Promise<boolean> {
    if (classifyLightEntityState(this.hass?.states, entityId) === "on") {
      return Promise.resolve(true);
    }
    return new Promise<boolean>((resolve) => {
      const finish = (ok: boolean) => {
        clearTimeout(timer);
        const set = this.lightOnWaiters.get(entityId);
        set?.delete(onReady);
        if (set?.size === 0) {
          this.lightOnWaiters.delete(entityId);
        }
        resolve(ok);
      };
      const onReady = () => finish(true);
      const timer = setTimeout(() => finish(false), timeoutMs);
      const set = this.lightOnWaiters.get(entityId) ?? new Set<() => void>();
      set.add(onReady);
      this.lightOnWaiters.set(entityId, set);
    });
  }

  private runWithLightPower(
    action: () => Promise<unknown>,
    returnFocus?: HTMLElement,
  ): void {
    const device = this.model.selectedDevice;
    if (this.selectedLightOff && device) {
      const targetEntryId = device.config_entry_id;
      const epoch = this.model.editorTransitionEpoch;
      if (this.modal.requestPowerOn(device.display_name, returnFocus)) {
        this.pendingPowerAction = async () => {
          if (
            this.model.selectedDeviceId !== targetEntryId ||
            this.model.editorTransitionEpoch !== epoch ||
            this.selectedLightOff
          ) {
            return;
          }
          await action();
        };
      }
      return;
    }
    void action();
  }

  private async turnOnSelectedLight(timeoutMs = 5000): Promise<boolean> {
    const device = this.model.selectedDevice;
    const entityId = lightControlEntityId(device);
    if (!device || !entityId || !this.hass || this.turningOnLight) {
      return false;
    }
    this.turningOnLight = true;
    const waitOn = this.waitForEntityOn(entityId, timeoutMs);
    try {
      await this.hass.callService("light", "turn_on", { entity_id: entityId });
      const reportedOn = await waitOn;
      if (!reportedOn) {
        this.modal.showError("The light did not report turning on.", {
          title: "Could not turn light on",
          resumeWorkflow: false,
        });
        return false;
      }
      return true;
    } catch (error) {
      void waitOn;
      this.modal.showError(String(error), {
        title: "Could not turn light on",
        resumeWorkflow: false,
      });
      return false;
    } finally {
      this.turningOnLight = false;
    }
  }

  private async confirmPowerPrompt(): Promise<void> {
    const action = this.pendingPowerAction;
    await this.modal.confirmPowerOn(
      () => this.turnOnSelectedLight(),
      async () => {
        if (this.pendingPowerAction === action) {
          this.pendingPowerAction = undefined;
        }
        await action?.();
      },
    );
  }

  private renderOffWorkspace() {
    const device = this.model.selectedDevice;
    if (!device) {
      return nothing;
    }
    return html`
      <section class="off-workspace" aria-label="Light is off">
        <div class="off-workspace-card">
          <div class="off-workspace-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24">
              <path
                fill-rule="evenodd"
                d="M20 15.31 23.31 12 20 8.69V4h-4.69L12 .69 8.69 4H4v4.69L.69 12 4 15.31V20h4.69L12 23.31 15.31 20H20v-4.69ZM12 6a6 6 0 1 0 0 12 6 6 0 1 0 0-12Z"
              ></path>
            </svg>
          </div>
          <h2>${device.display_name} is off</h2>
          <p>Live preview requires the light to be turned on.</p>
          <div class="off-workspace-actions">
            <button
              class="primary"
              type="button"
              ?disabled=${this.turningOnLight}
              @click=${() => void this.turnOnSelectedLight()}
            >
              ${this.turningOnLight ? "Turning on..." : "Turn on"}
            </button>
            <button
              class="secondary"
              type="button"
              ?disabled=${this.turningOnLight}
              @click=${() =>
                void this.controller.toggleLive(
                  this.currentScenePreviewRequest(),
                )}
            >
              Disable Live
            </button>
          </div>
        </div>
      </section>
    `;
  }

  private renderPowerOnDialog() {
    const dialog = this.model.modalState;
    if (dialog?.kind !== "power-on") {
      return nothing;
    }
    return html`
      <div
        class="dialog-backdrop"
        @click=${() => this.modal.cancelPowerOn()}
      >
        <section
          class="dialog-card power-on-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="power-on-dialog-title"
          tabindex="-1"
          @click=${(event: Event) => event.stopPropagation()}
          @keydown=${(event: KeyboardEvent) =>
            this.modal.dialogKeyDown(event, () =>
              this.modal.cancelPowerOn(),
            )}
        >
          <h2 id="power-on-dialog-title">${dialog.deviceName} is off</h2>
          <p>Turn the light on to apply this effect?</p>
          <div class="dialog-actions">
            <button
              class="secondary"
              type="button"
              ?disabled=${dialog.busy}
              @click=${() => this.modal.cancelPowerOn()}
            >
              Cancel
            </button>
            <button
              class="primary"
              type="button"
              ?disabled=${dialog.busy}
              @click=${() => void this.confirmPowerPrompt()}
            >
              ${dialog.busy ? "Turning on..." : "Turn on"}
            </button>
          </div>
        </section>
      </div>
    `;
  }

  private renderMissingDevice() {
    const linked = this.model.selectedDeviceId !== undefined;
    return html`
      <main class="empty-state">
        <h2>${linked ? "This Govee light is unavailable" : "No Govee lights are available"}</h2>
        <p>
          ${linked
            ? "Choose another light or wait for this config entry to load."
            : "Add or enable a supported Govee Bluetooth light to use Effect Studio."}
        </p>
        ${this.isAdmin
          ? html`<a href=${this.panel?.config?.configuration_path ?? "/config/integrations"}>
              Open integration configuration
            </a>`
          : nothing}
      </main>
    `;
  }

  private renderNoEffectCategories() {
    return html`
      <main class="empty-state">
        <h2>No Effect Studio categories are enabled</h2>
        <p>Enable one or more categories in this light's integration settings.</p>
        ${this.isAdmin && this.model.selectedDevice
          ? this.renderIntegrationSettings(
              this.model.selectedDevice.display_name,
              this.model.selectedDevice.config_entry_id,
            )
          : nothing}
      </main>
    `;
  }

  private renderStudioToolbar() {
    const device = this.model.selectedDevice;
    const lightEntityId = lightControlEntityId(device);
    const showControlControls = this.canControl && device !== undefined;
    const showAdminControls = this.isAdmin && device !== undefined;
    const showReadOnly = device !== undefined && !device.can_control;
    const showLightControl =
      this.canControl && device !== undefined && lightEntityId !== undefined;
    if (
      !this.model.showDeviceSelector &&
      !showReadOnly &&
      !showControlControls &&
      !showAdminControls &&
      !showLightControl
    ) {
      return nothing;
    }
    return html`
      <div class="studio-toolbar">
        <div class="studio-toolbar-device">
          ${this.model.showDeviceSelector
            ? this.renderDeviceSelector()
            : nothing}
        </div>
        <div class="studio-toolbar-controls">
          ${showReadOnly
            ? html`<span class="toolbar-read-only" title="Your Home Assistant account can view but not control this light.">Read only</span>`
            : nothing}
          ${showControlControls ? this.renderLiveApplyControl() : nothing}
          ${showLightControl && device && lightEntityId
            ? this.renderLightControl(device.display_name, lightEntityId)
            : nothing}
          ${showAdminControls && device
            ? this.renderIntegrationSettings(
                device.display_name,
                device.config_entry_id,
              )
            : nothing}
        </div>
      </div>
    `;
  }

  private renderLightControl(displayName: string, entityId: string) {
    const entity = this.hass?.states?.[entityId];
    const state = classifyLightEntityState(this.hass?.states, entityId);
    const brightness = entity?.attributes?.brightness;
    const fillPercentage = brightnessFillPercentage(
      state === "on" &&
        typeof brightness === "number" &&
        Number.isFinite(brightness)
        ? brightness
        : 0,
    );
    const accessibleName = `Control ${displayName} (${state})`;
    return html`
      <button
        class="toolbar-control light-control-button native-light-control light-state-${state}"
        type="button"
        aria-label=${accessibleName}
        title=${accessibleName}
        style=${`--native-light-fill: ${fillPercentage}%`}
        @click=${() => this.showLightControls(entityId)}
      >
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path
            class="native-light-brightness-ring"
            fill-rule="evenodd"
            d="M20 15.31 23.31 12 20 8.69V4h-4.69L12 .69 8.69 4H4v4.69L.69 12 4 15.31V20h4.69L12 23.31 15.31 20H20v-4.69ZM12 6a6 6 0 1 0 0 12 6 6 0 1 0 0-12Z"
          ></path>
        </svg>
      </button>
    `;
  }

  private showLightControls(entityId: string): void {
    this.dispatchEvent(
      new CustomEvent("hass-more-info", {
        bubbles: true,
        composed: true,
        detail: { entityId },
      }),
    );
  }

  private renderIntegrationSettings(
    displayName: string,
    configEntryId: string,
  ) {
    const configurationPath =
      this.panel?.config?.configuration_path ??
      "/config/integrations/integration/ha_govee_led_ble";
    return html`
      <a
        class="toolbar-control light-control-button"
        href=${integrationSettingsPath(configurationPath, configEntryId)}
        aria-label=${`Configure visible effects for ${displayName}`}
        title=${`Configure visible effects for ${displayName}`}
      >
        <svg aria-hidden="true" viewBox="0 0 24 24">
          <path
            d="M19.14 12.94c.04-.31.06-.63.06-.94s-.02-.63-.07-.94l2.03-1.58-1.92-3.32-2.39.96a7.2 7.2 0 0 0-1.62-.94L14.87 3h-3.84l-.36 3.18c-.59.24-1.13.56-1.62.94l-2.39-.96-1.92 3.32 2.03 1.58c-.05.31-.08.64-.08.94s.03.63.08.94l-2.03 1.58 1.92 3.32 2.39-.96c.49.38 1.03.7 1.62.94l.36 3.18h3.84l.36-3.18c.59-.24 1.13-.56 1.62-.94l2.39.96 1.92-3.32-2.02-1.58M13 15.5A3.5 3.5 0 1 1 13 8a3.5 3.5 0 0 1 0 7.5"
          ></path>
        </svg>
      </a>
    `;
  }

  private renderDeviceSelector() {
    if (!this.model.showDeviceSelector) {
      return nothing;
    }
    const selectedUnavailable =
      this.model.selectedDeviceId !== undefined && this.model.selectedDevice === undefined;
    return html`
      <label class="device-selector">
        <select
          aria-label="Light"
          .value=${this.model.selectedDeviceId ?? ""}
          @change=${(event: Event) => {
            const select = event.currentTarget as HTMLSelectElement;
            void this.controller
              .deviceChanged(select.value, select)
              .finally(() =>
                synchroniseDeviceSelect(
                  select,
                  this.model.selectedDeviceId,
                ),
              );
          }}
        >
          ${selectedUnavailable
            ? html`
                <option
                  value=${this.model.selectedDeviceId!}
                  .selected=${true}
                >
                  Unavailable light
                </option>
              `
            : nothing}
          ${[...this.model.devices]
            .sort((left, right) =>
              compareLabels(left.display_name, right.display_name),
            )
            .map(
              (device) => html`
                <option
                  value=${device.config_entry_id}
                  .selected=${device.config_entry_id ===
                  this.model.selectedDeviceId}
                >
                  ${device.display_name} (${device.model})${device.can_control
                    ? ""
                    : " · Read only"}
                </option>
              `,
            )}
        </select>
      </label>
    `;
  }

  private renderLiveApplyControl() {
    const phase = this.model.previewStatus?.phase;
    const pending =
      this.model.previewProgressVisible &&
      (phase === "queued" || phase === "writing");
    const status = pending ? "Applying changes" : undefined;
    return html`
      <div class="live-apply-control">
        <span
          class="live-apply-status ${pending
            ? "pending"
            : "idle"}"
          title=${status ?? nothing}
          aria-hidden="true"
        ></span>
        <button
          class="toolbar-control toolbar-mode-button"
          type="button"
          aria-pressed=${this.model.liveApplyEnabled}
          ?disabled=${this.model.stateUpdatesUnavailable ||
          (!this.model.liveApplyEnabled && this.selectedLightOff)}
          title="Apply committed changes automatically"
          @click=${() =>
            void this.controller.toggleLive(this.currentScenePreviewRequest())}
        >
          Live
        </button>
        ${status
          ? html`<span class="visually-hidden" role="status"
              >${status}</span
            >`
          : nothing}
      </div>
    `;
  }

  private renderFatalError() {
    return html`
      <main class="fatal">
        <h1>Effect Studio is unavailable</h1>
        <p role="alert">${this.model.error}</p>
        <p>Existing light controls are unaffected.</p>
        <a href=${this.panel?.config?.configuration_path ?? "/config/integrations"}>
          Open integration configuration
        </a>
      </main>
    `;
  }

  private navButton(item: StudioNavigationItem) {
    const selected =
      this.section === item.section &&
      (item.section !== "custom" ||
        item.category === this.model.customEffectCategory);
    return html`
      <button
        class="selector ${selected ? "selected" : ""}"
        type="button"
        aria-current=${selected ? "page" : nothing}
        @click=${(event: Event) =>
          void this.controller.selectSection(
            item.section,
            item.category,
            event.currentTarget as HTMLElement,
          )}
      >
        ${item.label}
      </button>
    `;
  }

  private renderCustomEffects() {
    const hasEditor =
      this.model.editorOwnedByActiveView &&
      (this.model.name !== "" || this.currentItem !== undefined);
    return html`
      <govee-custom-effect-browser
        .context=${this.model.customEffectListContext}
        .category=${this.model.customEffectCategory}
        .currentItemId=${this.currentItem?.id}
        .templateSelection=${this.model.templateSelection}
        .newSelected=${this.model.newCustomEffectSelected}
        .canControl=${this.canControl}
        @custom-entry-requested=${(
          event: CustomEvent<CustomEffectBrowserEntryRequest>,
        ) =>
          void this.controller.selectCustomEffectEntry(
            event.detail.entry,
            event.detail.returnFocus,
          )}
        @custom-new-requested=${(
          event: CustomEvent<CustomEffectBrowserCategoryRequest>,
        ) =>
          void this.controller.newCustomEffect(
            event.detail.category,
            event.detail.returnFocus,
          )}
      ></govee-custom-effect-browser>

      ${hasEditor
        ? html`
            <section class="editor-surface editor">
              ${this.renderCurrentCustomEditor()}
            </section>
          `
        : nothing}
    `;
  }

  private renderCurrentCustomEditor() {
    if (this.content.kind === "scene_groups") {
      const spec = sceneGroupsCatalogue(this.model.editorCatalogue);
      const content = spec ? fitSceneGroups(this.content, spec) : this.content;
      return html`${this.renderEditorHeading()}${spec
        ? renderSceneGroups(content, spec, this.editorDisabled, next => this.editor.customContentChanged(next)) : nothing}
        ${spec ? this.renderSceneGroupLayout(spec) : nothing}`;
    }
    if (this.content.kind === "grouped" && this.model.editorCatalogue) {
      return html`${this.renderEditorHeading()}${renderBulbGroups(
        this.content, this.model.editorCatalogue, this.editorDisabled,
        (content, interaction) => this.editor.customContentChanged(content, interaction),
        this.controller.api && {
          api: this.controller.api, admin: this.isAdmin && !this.model.stateUpdatesUnavailable,
          items: this.model.library.items, available: item => this.libraryItemAvailable(item),
          configEntryId: this.model.selectedDeviceId,
          effectId: this.currentItem?.id, remove: (look, shown) => this.controller.deleteLook(look, shown),
          saved: () => { this.editor.clearUndo(); this.requestUpdate(); },
        },
      )}`;
    }
    if (this.content.kind === "drawing") {
      const surface = this.model.modelCatalogue?.drawing;
      if (!surface) return nothing;
      return html`${this.renderEditorHeading()}<section class="card">
        ${renderDrawing(this.content, surface, this.editorDisabled, content => this.editor.customContentChanged(content))}
      </section>`;
    }
    if (this.content.kind === "gif") {
      const gif = this.model.modelCatalogue?.gif;
      if (!gif) return nothing;
      return html`${this.renderEditorHeading()}<section class="card">
        ${renderGif(this.content, gif, this.editorDisabled, (content, interaction) => this.editor.customContentChanged(content, interaction))}
      </section>`;
    }
    if (this.content.kind === "projection") {
      return html`${this.renderEditorHeading()}<section class="card">
        ${renderProjection(this.content, this.model.modelCatalogue?.projection ?? [], this.model.modelCatalogue?.projection_controls,
          this.editorDisabled, content => this.editor.customContentChanged(content))}
      </section>`;
    }
    if (this.content.kind === "spatial") {
      return html`${this.renderEditorHeading()}<section class="card">
        ${renderSpatial(this.content, this.model.modelCatalogue?.spatial ?? [], this.editorDisabled,
          (content, interaction) => this.editor.customContentChanged(content, interaction),
          this.model.modelCatalogue?.spatial_controls?.[this.content.motion])}
      </section>`;
    }
    if (this.content.kind === "dual_section") {
      return html`${this.renderEditorHeading()}<section class="card">
        ${renderDualSections(this.content, this.model.modelCatalogue?.dual_sections ?? [], this.editorDisabled,
          (content, interaction) => this.editor.customContentChanged(content, interaction),
          { start: this.model.modelCatalogue?.dual_section_start, first: this.model.modelCatalogue?.dual_section_first,
            second: this.model.modelCatalogue?.dual_section_second },
          this.model.modelCatalogue?.dual_section_names)}
      </section>`;
    }
    const editor = customEffectEditorForKind(this.content.kind);
    if (editor === "painted") return this.renderPaintedEditor();
    if (editor === "palette") return this.renderPaletteEffectEditor();
    if (this.content.kind === "accumulation" ||
        this.content.kind === "source_fade" || this.content.kind === "section_fade") return this.renderNativePaletteEditor();
    if (this.content.kind === "music") {
      return this.renderMusicProfileEditor();
    }
    if (isAdvancedEditableContent(this.content)) {
      return this.renderAdvancedEditor();
    }
    return this.content.kind === "opaque"
      ? this.renderOpaqueEditor(this.content)
      : nothing;
  }

  private renderNativePaletteEditor() {
    const content = this.content;
    if (content.kind === "source_fade" || content.kind === "section_fade") return this.renderFadeEditor(content);
    if (content.kind !== "accumulation") return nothing;
    const limits = this.model.modelCatalogue?.accumulations?.find(item =>
      item.content.family === content.family && item.content.return_flag === content.return_flag);
    if (!limits) return nothing;
    return html`
        ${this.renderEditorHeading()}
        <section class="card">
          <div class="parameter-stack">
            <div class="parameter-group">
              <span class="parameter-label">Colours</span>
              <govee-palette-editor
                .palette=${content.palette} .minColours=${limits.palette[0]} .maxColours=${limits.palette[1]} .disabled=${this.editorDisabled}
                @palette-changed=${(event: CustomEvent<{ palette: RGB[]; interaction: LivePreviewInteraction }>) =>
                  this.editor.customContentChanged({ ...content, palette: event.detail.palette }, event.detail.interaction)}
              ></govee-palette-editor>
            </div>
            <govee-slider-control
              label="Speed" .value=${content.speed} .minimum=${limits.speed[0]} .maximum=${limits.speed[1]}
              .disabled=${this.editorDisabled}
              @value-changed=${(event: CustomEvent<{ value: number; interaction: LivePreviewInteraction }>) =>
                this.editor.customContentChanged({ ...content, speed: event.detail.value }, event.detail.interaction)}
            ></govee-slider-control>
            <label class="field">
              <span>Direction</span>
              <select .value=${String(content.direction)} ?disabled=${this.editorDisabled}
                @change=${(event: Event) => this.editor.customContentChanged({
                  ...content, direction: Number((event.target as HTMLSelectElement).value),
                })}>
                ${limits.directions.map(({ value, label }) => html`<option value=${value}>${label}</option>`)}
              </select>
            </label>
          </div>
        </section>
    `;
  }

  private renderFadeEditor(content: FadeContent) {
    const fades = this.model.modelCatalogue?.fades ?? [];
    const find = (target: string) => fades.find(item => item.target === target);
    const main = find(content.target);
    const side = content.side;
    return html`
        ${this.renderEditorHeading()}
        <section class="card">
          <div class="parameter-stack">
            <span class="parameter-label">Fade: ${main?.label ?? content.target}</span>
            ${this.renderFadeFields(content, main, (part, interaction) => this.editor.customContentChanged({ ...content, ...part }, interaction))}
          </div>
        </section>
        ${side === undefined ? nothing : html`<section class="card">
          <div class="parameter-stack">
            <label class="field">
              <span>With</span>
              <select ?disabled=${this.editorDisabled}
                @change=${(event: Event) => {
                  const target = (event.target as HTMLSelectElement).value;
                  this.editor.customContentChanged({ ...content, side: fadeCompanion(side, target, find(target), find(side.target)) });
                }}>
                ${fadeCompanionOptions(side, main, find).map(option =>
                  html`<option value=${option.value} .selected=${option.selected}>${option.label}</option>`)}
              </select>
            </label>
            ${this.renderFadeFields(side, find(side.target), (part, interaction) =>
              this.editor.customContentChanged({ ...content, side: { ...side, ...part } }, interaction))}
          </div>
        </section>`}
    `;
  }

  private renderFadeFields(part: FadePart, item: FadeTemplate | undefined, change: (part: Partial<FadePart>, interaction: LivePreviewInteraction) => void) {
    if (!item) return nothing;
    return html`
            <div class="parameter-group">
              <span class="parameter-label">Colours</span>
              <govee-palette-editor
                .palette=${part.palette} .minColours=${item.palette[0]} .maxColours=${item.palette[1]} .disabled=${this.editorDisabled}
                @palette-changed=${(event: CustomEvent<{ palette: RGB[]; interaction: LivePreviewInteraction }>) =>
                  change({ palette: event.detail.palette }, event.detail.interaction)}
              ></govee-palette-editor>
            </div>
            <govee-slider-control
              label="Speed" .value=${part.speed} .minimum=${item.speed[0]} .maximum=${item.speed[1]}
              .disabled=${this.editorDisabled}
              @value-changed=${(event: CustomEvent<{ value: number; interaction: LivePreviewInteraction }>) =>
                change({ speed: event.detail.value }, event.detail.interaction)}
            ></govee-slider-control>
            ${part.flow_rate === undefined ? nothing : html`<govee-slider-control
              label=${item.flow_rate_label} .value=${part.flow_rate} .minimum=${item.flow_rate[0]} .maximum=${item.flow_rate[1]}
              .disabled=${this.editorDisabled}
              @value-changed=${(event: CustomEvent<{ value: number; interaction: LivePreviewInteraction }>) =>
                change({ flow_rate: event.detail.value }, event.detail.interaction)}
            ></govee-slider-control>`}
            ${part.direction === undefined ? nothing : html`<label class="field">
              <span>Direction</span>
              <select ?disabled=${this.editorDisabled}
                @change=${(event: Event) => change({ direction: (event.target as HTMLSelectElement).value as FadeDirection }, "committed")}>
                ${fadeDirectionOptions(part, item).map(option =>
                  html`<option value=${option.value} .selected=${option.selected}>${option.label}</option>`)}
              </select>
            </label>`}
            ${part.background === undefined ? nothing : html`<div class="parameter-group">
              <span class="parameter-label">Background</span>
              <govee-colour-picker
                .colour=${part.background}
                .disabled=${this.editorDisabled}
                @colour-changing=${(event: CustomEvent<{ colour: RGB }>) => change({ background: event.detail.colour }, "changing")}
                @colour-changed=${(event: CustomEvent<{ colour: RGB }>) => change({ background: event.detail.colour }, "committed")}
              ></govee-colour-picker>
            </div>`}
            ${part.colourful === undefined ? nothing : html`<label class="field">
              <span>${item.colourful_label}</span>
              <input type="checkbox" .checked=${part.colourful} ?disabled=${this.editorDisabled}
                @change=${(event: Event) => change({ colourful: (event.target as HTMLInputElement).checked }, "committed")}>
            </label>`}
    `;
  }

  private renderVideo() {
    const catalogue = this.model.modelCatalogue;
    if (!catalogue || !this.model.videoAvailable) {
      return nothing;
    }
    const saved = this.model.library.items
      .filter(
        (item) =>
          item.kind === "video" && this.libraryItemAvailable(item),
      )
      .sort((left, right) => compareLabels(left.name, right.name));
    return html`
      <aside class="sidebar item-sidebar library" aria-label="Video profiles">
        ${this.model.videoTemplates.map((template) =>
          this.videoListButton(
            template.id,
            template.label,
            (returnFocus) =>
              void this.controller.selectVideoTemplate(
                template.id,
                template.label,
                returnFocus,
              ),
          ),
        )}
        ${saved.map((item) =>
          this.videoListButton(
            `saved:${item.id}`,
            item.name,
            (returnFocus) =>
              void this.controller.selectItemFromList(item.id, returnFocus),
            item,
          ),
        )}
      </aside>
      ${this.model.editorOwnedByActiveView &&
      this.content.kind === "video"
        ? html`
            <section class="editor-surface editor">
              ${this.renderVideoProfileEditor()}
            </section>
          `
        : nothing}
    `;
  }

  private syncVideoSelectionVisibility(): void {
    if (this.section !== "video") {
      this.visibleVideoSelection = undefined;
      return;
    }
    const selection = this.currentItem
      ? `saved:${this.currentItem.id}`
      : this.model.templateSelection;
    if (!selection || selection === this.visibleVideoSelection) {
      return;
    }
    if (
      scrollSelectedIntoView(
        this.shadowRoot?.querySelector(
          '.item-sidebar[aria-label="Video profiles"]',
        ) ?? null,
      )
    ) {
      this.visibleVideoSelection = selection;
    }
  }

  private videoListButton(
    key: string,
    label: string,
    select: (returnFocus: HTMLElement) => void,
    item?: LibrarySummary,
  ) {
    const selected = item
      ? this.currentItem?.id === item.id
      : !this.currentItem && this.model.templateSelection === key;
    return html`
      <button
        class="selector item ${selected ? "selected" : ""}"
        type="button"
        ?disabled=${!item && !this.canControl}
        @click=${(event: Event) =>
          select(event.currentTarget as HTMLElement)}
      >
        <span>${label}</span>
      </button>
    `;
  }

  private renderVideoProfileEditor() {
    if (this.content.kind !== "video") {
      return nothing;
    }
    return html`
      ${this.renderProfileHeading()}
      <govee-video-profile-editor
        .content=${this.content}
        .settings=${this.model.modelCatalogue?.video?.settings ?? []}
        .disabled=${this.editorDisabled}
        @content-changed=${(
          event: CustomEvent<{
            content: VideoProfileContent;
            interaction?: LivePreviewInteraction;
          }>,
        ) => {
          this.editor.videoContentChanged(
            event.detail.content,
            event.detail.interaction,
          );
        }}
      ></govee-video-profile-editor>
    `;
  }

  private renderSceneGroupLayout(spec: import("./types").SceneGroupsCatalogue) {
    const configEntryId = this.model.selectedDeviceId;
    const current = this.sceneGroupLayoutDraft?.configEntryId === configEntryId ? this.sceneGroupLayoutDraft : undefined;
    return renderSceneGroupLayout(spec, {
      base: current?.base,
      draft: current?.groups,
      disabled: !this.canControl || this.model.applying,
      change: groups => {
        const base = current?.base ?? spec.groups;
        this.sceneGroupLayoutDraft = groups && configEntryId ? { configEntryId, base, groups } : undefined;
      },
      save: (expected, groups) => void this.saveSceneGroupLayout(expected, groups),
    });
  }

  private async saveSceneGroupLayout(expected: import("./types").SceneGroup[], groups: import("./types").SceneGroup[]) {
    const device = this.model.selectedDevice;
    if (!device || !this.controller.api || !this.canControl) return;
    const entryId = device.config_entry_id;
    try {
      this.model.patch({ applying: true });
      const sceneGroups = await this.controller.api.setSceneGroupLayout(entryId, expected, groups);
      this.controller.sceneGroupsChanged(entryId, sceneGroups);
      this.sceneGroupLayoutDraft = undefined;
    } catch (error) {
      this.model.reportError(String(error));
    } finally {
      this.model.patch({ applying: false });
    }
  }

  private renderMusicProfileEditor() {
    if (this.content.kind !== "music") {
      return nothing;
    }
    return html`
      ${this.renderProfileHeading()}
      <govee-music-profile-editor
        .content=${this.content}
        .catalogue=${this.model.editorCatalogue}
        .retainedEdit=${this.model.selectedDevice?.retained_music_edit}
        .configEntryId=${this.model.selectedDeviceId}
        @retained-music-edit=${async (event: CustomEvent<{
          edit: import("./types").RetainedMusicEdit; parameters: import("./types").JsonObject; calm?: boolean;
        }>) => {
          const device = this.model.selectedDevice;
          const editor = event.currentTarget as GoveeMusicProfileEditor;
          if (!device || !this.controller.api || !this.canControl) return;
          try {
            this.model.patch({ applying: true });
            const entryId = device.config_entry_id;
            const retained = await this.controller.api.editRetainedMusic(
              entryId, event.detail.edit, event.detail.parameters, event.detail.calm);
            this.model.patch({
              devices: this.model.devices.map(item =>
                item.config_entry_id === entryId ? { ...item, retained_music_edit: retained } : item),
            });
            if (editor.configEntryId === device.config_entry_id &&
                editor.retainedEdit?.mode === event.detail.edit.mode &&
                editor.retainedEdit?.revision === event.detail.edit.revision) {
              editor.clearRetainedEdits();
            }
          } catch (error) {
            this.model.reportError(String(error));
          } finally {
            this.model.patch({ applying: false });
          }
        }}
        .disabled=${this.editorDisabled || this.model.applying}
        .modeSelectionEnabled=${this.model.showReactiveEffectSelector}
        @mode-changed=${(event: CustomEvent<MusicModeChange>) =>
          this.editor.musicModeChanged(event.detail.mode)}
        @content-changed=${(
          event: CustomEvent<{
            content: MusicProfileContent;
            interaction?: LivePreviewInteraction;
          }>,
        ) => {
          this.editor.musicContentChanged(
            event.detail.content,
            event.detail.interaction,
          );
        }}
      ></govee-music-profile-editor>
    `;
  }

  private renderProfileHeading() {
    return this.renderEditorHeading();
  }

  private libraryItemAvailable(item: LibrarySummary): boolean {
    return this.model.libraryItemAvailable(item);
  }

  private renderDeleteConfirmation() {
    const candidate = this.model.deleteCandidate!;
    const affected = this.model.library.items.filter(item => item.design_ids?.includes(candidate.id));
    const discardsOpenEdits =
      candidate.discardsOpenEdits === true ||
      (this.currentItem?.id === candidate.id && this.model.dirty);
    return html`
      <div class="dialog-backdrop" @click=${this.cancelDelete}>
        <section
          class="dialog-card delete-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="delete-effect-title"
          tabindex="-1"
          @click=${(event: Event) => event.stopPropagation()}
          @keydown=${this.deleteDialogKeyDown}
        >
          <h2 id="delete-effect-title">Delete effect?</h2>
          <p>
            <strong>${candidate.name}</strong> will be permanently removed
            from the shared Effect Studio library. This cannot be undone.
          </p>
          ${affected.length ? html`<p>${affected.map(item => item.name).join(", ")} will use warm white instead.</p>` : nothing}
          ${discardsOpenEdits
            ? html`<p>Unsaved changes in the open effect will be discarded.</p>`
            : nothing}
          <div class="dialog-actions">
            <button
              class="secondary"
              type="button"
              @click=${this.cancelDelete}
            >
              Cancel
            </button>
            <button
              class="danger delete-action"
              type="button"
              @click=${() => void this.controller.confirmDelete()}
            >
              Delete effect
            </button>
          </div>
        </section>
      </div>
    `;
  }

  private renderSaveNameDialog() {
    return html`
      <div class="dialog-backdrop" @click=${this.cancelSaveName}>
        <form
          class="dialog-card save-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="save-effect-title"
          tabindex="-1"
          @click=${(event: Event) => event.stopPropagation()}
          @keydown=${this.saveNameDialogKeyDown}
          @submit=${(event: SubmitEvent) => {
            event.preventDefault();
            void this.modal.confirmNamedSave(
              (name) => this.controller.saveAs(name),
            );
          }}
        >
          <h2 id="save-effect-title">Save Effect As</h2>
          <label class="field">
            <span>Name</span>
            <input
              aria-label="Name"
              maxlength="128"
              autocomplete="off"
              .value=${this.model.saveNameValue}
              ?disabled=${this.model.modalState?.kind === "save-name" &&
              this.model.modalState.busy}
              @input=${(event: Event) => {
                this.modal.saveNameChanged(
                  (event.target as HTMLInputElement).value,
                );
              }}
            />
          </label>
          <div class="dialog-actions">
            <button
              class="secondary"
              type="button"
              ?disabled=${this.model.modalState?.kind === "save-name" &&
              this.model.modalState.busy}
              @click=${this.cancelSaveName}
            >
              Cancel
            </button>
            <button
              class="primary"
              type="submit"
              ?disabled=${this.model.modalState?.kind === "save-name" &&
              this.model.modalState.busy}
            >
              ${this.model.modalState?.kind === "save-name" &&
              this.model.modalState.busy
                ? "Saving..."
                : "Save As"}
            </button>
          </div>
        </form>
      </div>
    `;
  }

  private renderPendingTransitionDialog() {
    const dialog = this.model.pendingTransitionDialog!;
    return html`
      <div
        class="dialog-backdrop"
        @click=${() => this.controller.cancelPendingTransition()}
      >
        <section
          class="dialog-card transition-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="pending-transition-title"
          tabindex="-1"
          @click=${(event: Event) => event.stopPropagation()}
          @keydown=${(event: KeyboardEvent) =>
            this.modal.dialogKeyDown(event, () =>
              this.controller.cancelPendingTransition(),
            )}
        >
          <h2 id="pending-transition-title">${dialog.canSave ? "Save changes?" : "Discard local changes?"}</h2>
          <p>
            ${dialog.canSave
              ? "This effect has unsaved changes.  Save them before leaving, discard the local draft, or cancel to keep editing."
              : dialog.saveAsOnly
              ? "This scene has edited contents, which are kept only as a new scene.  Cancel and choose Save As, or discard them."
              : "This effect has local changes.  Your account can control this light but cannot save shared Studio content."}
          </p>
          ${dialog.requiresName
            ? html`
                <label class="field">
                  <span>Name</span>
                  <input
                    aria-label="Name"
                    maxlength="128"
                    autocomplete="off"
                    .value=${dialog.saveName}
                    ?disabled=${dialog.busy}
                    @input=${(event: Event) =>
                      this.modal.updateTransitionName(
                        (event.target as HTMLInputElement).value,
                      )}
                  />
                </label>
              `
            : nothing}
          <div class="dialog-actions">
            <button
              class="secondary"
              type="button"
              ?disabled=${dialog.busy}
              @click=${() => this.controller.cancelPendingTransition()}
            >
              Cancel
            </button>
            <button
              class="secondary"
              type="button"
              ?disabled=${dialog.busy}
              @click=${() =>
                void this.controller.declinePendingTransition()}
            >
              Discard
            </button>
            ${dialog.canSave
              ? html`<button
                  class="primary"
                  type="button"
                  ?disabled=${dialog.busy}
                  @click=${() => void this.controller.savePendingTransition()}
                >
                  Save
                </button>`
              : nothing}
          </div>
        </section>
      </div>
    `;
  }

  private renderOverwriteDialog() {
    const dialog = this.model.modalState;
    if (dialog?.kind !== "overwrite") {
      return nothing;
    }
    return html`
      <div class="dialog-backdrop" @click=${() => this.modal.cancelOverwrite()}>
        <section
          class="dialog-card overwrite-dialog"
          role="dialog"
          aria-modal="true"
          aria-labelledby="overwrite-effect-title"
          aria-describedby="overwrite-effect-description"
          tabindex="-1"
          @click=${(event: Event) => event.stopPropagation()}
          @keydown=${(event: KeyboardEvent) =>
            this.modal.dialogKeyDown(event, () =>
              this.modal.cancelOverwrite(),
            )}
        >
          <h2 id="overwrite-effect-title">Effect already exists</h2>
          <p id="overwrite-effect-description">
            An effect named <strong>${dialog.effectName}</strong> already
            exists. Overwrite it with this effect?
          </p>
          <div class="dialog-actions">
            <button
              class="secondary"
              type="button"
              @click=${() => this.modal.cancelOverwrite()}
            >
              Cancel
            </button>
            <button
              class="danger delete-action"
              type="button"
              @click=${() => this.modal.confirmOverwrite()}
            >
              Overwrite
            </button>
          </div>
        </section>
      </div>
    `;
  }

  private renderErrorDialog() {
    const dialog = this.model.modalState;
    if (dialog?.kind !== "error") {
      return nothing;
    }
    return html`
      <div class="dialog-backdrop" @click=${() => this.modal.closeError()}>
        <section
          class="dialog-card error-dialog"
          role="alertdialog"
          aria-modal="true"
          aria-labelledby="effect-error-title"
          aria-describedby="effect-error-description"
          tabindex="-1"
          @click=${(event: Event) => event.stopPropagation()}
          @keydown=${(event: KeyboardEvent) =>
            this.modal.dialogKeyDown(event, () =>
              this.modal.closeError(),
            )}
        >
          <h2 id="effect-error-title">${dialog.title}</h2>
          <p id="effect-error-description">${dialog.message}</p>
          <div class="dialog-actions">
            <button
              class="secondary"
              type="button"
              @click=${() => this.modal.closeError()}
            >
              Close
            </button>
          </div>
        </section>
      </div>
    `;
  }

  private renderAdvancedEditor() {
    if (!isAdvancedEditableContent(this.content)) {
      return nothing;
    }
    return html`
      ${this.renderEditorHeading()}

      <govee-advanced-effect-editor
        .content=${advancedEditorContent(this.content)}
        .disabled=${this.editorDisabled}
        .limits=${this.model.modelCatalogue?.layer_limits ?? undefined}
        .scene=${this.content.kind === "scene_layered"}
        .templates=${this.model.modelCatalogue?.layered?.templates ?? []}
        .segmentCount=${this.model.selectedDevice!.segment_count}
        @content-changed=${(
          event: CustomEvent<{
            content: AdvancedContent;
            interaction?: LivePreviewInteraction;
          }>,
        ) => {
          this.editor.advancedContentChanged(
            event.detail.content,
            event.detail.interaction,
            this.currentScenePreviewRequest(),
          );
        }}
      ></govee-advanced-effect-editor>
    `;
  }

  private renderOpaqueEditor(content: OpaqueContent) {
    return html`
      ${this.renderEditorHeading({
        save: false,
        title: html`<div class="mobile-redundant-heading">
          <h2>${this.model.name}</h2>
        </div>`,
      })}
      <p class="read-only-copy">
        This effect definition can be inspected, but this editor cannot change,
        save or preview it.
      </p>
      <section class="card opaque-content">
        <h3 class="section-title">Source kind</h3>
        <p><code>${content.source_kind}</code></p>
        <h3 class="section-title">Preserved content</h3>
        <pre aria-label="Preserved opaque content">${JSON.stringify(
          content.body,
          null,
          2,
        )}</pre>
      </section>
    `;
  }

  private renderBulbBrush(blend: boolean) {
    const { zones, looks } = this.model.modelCatalogue!.bulbs!;
    return html`
      <govee-segmented-control label="Each bulb" .value=${blend} .disabled=${this.editorDisabled}
        .options=${[{ value: false, label: looks.one }, { value: true, label: looks.three }]}
        @value-changed=${(event: CustomEvent<{ value: boolean }>) =>
          this.model.patch({ paintBlend: event.detail.value, paintBrushOff: false })}></govee-segmented-control>
      ${blend ? html`<div class="bulb-brush">
        ${bulbGlobe(this.model.brushBlend)}
        <govee-segmented-control label="Part of the bulb" .value=${this.model.paintZone} .disabled=${this.editorDisabled}
          .options=${zones.map((label, value) => ({ value, label }))}
          @value-changed=${(event: CustomEvent<{ value: number }>) =>
            this.model.patch({ paintZone: event.detail.value })}></govee-segmented-control>
      </div>` : nothing}`;
  }

  private renderPaintedEditor() {
    if (!isPaintedEffectContent(this.content) && this.content.kind !== "static_rgb") {
      return nothing;
    }
    const content = this.content;
    const isStatic = content.kind === "static_rgb";
    const physical = isPaintedEffectContent(content);
    const blend = this.model.paintBlendActive;
    return html`
      ${this.renderEditorHeading()}

      ${isStatic ? nothing : this.renderSingleEffectSelector()}

      <govee-painted-segment-editor
        .segments=${this.content.segments}
        .background=${isPaintedEffectContent(content) ? content.background ?? this.model.editorCatalogue?.painted?.background : [0, 0, 0]}
        .physical=${physical}
        .zones=${this.model.bulbColoursAvailable ? this.model.modelCatalogue!.bulbs!.zones : undefined}
        .disabled=${this.editorDisabled}
        @segment-selected=${(
          event: CustomEvent<{
            index: number;
            interaction: LivePreviewInteraction;
          }>,
        ) => {
          const changed = this.editor.setSegmentColour(
            event.detail.index,
            event.detail.interaction,
          );
          if (changed && !this.model.paintBrushOff) {
            for (const colour of blend ? this.model.brushBlend : [this.model.brushColour]) rememberRecentColour(colour);
          }
        }}
      ></govee-painted-segment-editor>

      <div class="controls">
        <section class="card">
          ${this.model.bulbColoursAvailable ? this.renderBulbBrush(blend) : nothing}
          <govee-single-colour-field
            label=${blend ? `${this.model.modelCatalogue!.bulbs!.zones[this.model.paintZone]} colour` : "Paint colour"}
            .colour=${blend ? this.model.brushBlend[this.model.paintZone] : this.model.brushColour}
            .disabled=${this.editorDisabled}
            .selectionActive=${!this.model.paintBrushOff}
            .rememberOnCommit=${false}
            @colour-changing=${(event: CustomEvent<{ colour: RGB }>) =>
              this.editor.paintColourChanged(event.detail.colour)}
            @colour-changed=${(event: CustomEvent<{ colour: RGB }>) =>
              this.editor.paintColourChanged(event.detail.colour)}
          ></govee-single-colour-field>
          <div class="paint-actions">
            <button
              class="paint-off ${this.model.paintBrushOff ? "active" : ""}"
              type="button"
              ?disabled=${this.editorDisabled}
              aria-pressed=${this.model.paintBrushOff}
              @click=${() => this.editor.selectPaintOff()}
            >
              <span class="paint-off-swatch" aria-hidden="true"></span>
              ${physical ? "Background" : "Off"}
            </button>
            ${isStatic ? fillActions(this.editorDisabled, () => this.editor.fillStaticSegments(this.model.activePaintBrush),
              () => this.editor.fillStaticSegments([0, 0, 0])) : nothing}
          </div>
        </section>

        ${!isStatic ? html`<section class="card">
          <div class="parameter-stack">
            ${this.renderPaintedEffectField()}
            ${physical ? html`
              <govee-single-colour-field
                label="Background colour"
                .colour=${content.background ?? this.model.editorCatalogue?.painted?.background}
                .disabled=${this.editorDisabled}
                @colour-changing=${(event: CustomEvent<{ colour: RGB }>) =>
                  this.editor.updatePaintedContent({ background: event.detail.colour }, "changing")}
                @colour-changed=${(event: CustomEvent<{ colour: RGB }>) =>
                  this.editor.updatePaintedContent({ background: event.detail.colour }, "committed")}
              ></govee-single-colour-field>
            ` : nothing}
            ${isPaintedEffectContent(content) ? html`
            ${this.sliderField("Speed", "speed", content.speed)}
            ${this.sliderField(
              "Brightness",
              "brightness",
              content.brightness,
            )}
            ${this.renderPaintedBackgroundBrightness(content)}
            ` : nothing}
          </div>
        </section>` : nothing}
      </div>
    `;
  }

  private renderPaletteEffectEditor() {
    if (customEffectEditorForKind(this.content.kind) !== "palette") {
      return nothing;
    }
    const content = this.content;
    return html`
      ${this.renderEditorHeading()}

      ${this.renderSingleEffectSelector()}

      <govee-custom-effect-editor
        .content=${content}
        .catalogue=${this.model.editorCatalogue}
        .carried=${this.editor.carried}
        .disabled=${this.editorDisabled}
        @content-changed=${(
          event: CustomEvent<{
            content:
              | import("./types").PaletteContent
              | import("./types").PaletteCombinedContent;
            interaction?: LivePreviewInteraction;
          }>,
        ) => {
          this.editor.customContentChanged(
            event.detail.content,
            event.detail.interaction,
          );
        }}
      ></govee-custom-effect-editor>
    `;
  }

  private renderSingleEffectSelector() {
    if (
      !this.model.showSingleEffectSelector ||
      (!isPaintedEffectContent(this.content) &&
        !isSinglePaletteEffectContent(this.content))
    ) {
      return nothing;
    }
    const family = this.selectedSingleEffectFamily;
    const effectFamilies =
      isPaintedEffectContent(this.currentItem?.content)
        ? []
        : this.model.editorCatalogue?.palette?.effects.filter(
            (effect) => effect.category === "single_layer",
          ) ?? [];
    const familyAvailable = effectFamilies.some(
      (effect) => effect.family === family?.family,
    );
    const selectedEffect =
      isPaintedEffectContent(this.content)
        ? "paint"
        : family && familyAvailable
          ? family.id
          : `unknown:${this.content.family}`;
    const includePaint =
      this.model.customEffectKindAvailable(PAINTED_EFFECT_KIND) &&
      !isSingleEffectKind(this.currentItem?.content.kind);
    return html`
      <section class="card single-effect-settings">
        <label class="field">
          <span>Effect</span>
          <select
            aria-label="Effect"
            .value=${selectedEffect}
            ?disabled=${this.editorDisabled}
            @change=${(event: Event) =>
              this.editor.selectSingleEffect(
                (event.target as HTMLSelectElement).value,
              )}
          >
            ${isSinglePaletteEffectContent(this.content) && !familyAvailable
              ? html`
                  <option value=${selectedEffect}>
                    Unknown effect ${this.content.family}
                  </option>
                `
              : nothing}
            ${includePaint
              ? html`
                  <option
                    value="paint"
                    ?selected=${selectedEffect === "paint"}
                  >
                    Paint
                  </option>
                `
              : nothing}
            ${effectFamilies.map(
              (effect) => html`
                <option
                  value=${effect.id}
                  ?selected=${selectedEffect === effect.id}
                >
                  ${effect.label}
                </option>
              `,
            )}
          </select>
        </label>
      </section>
    `;
  }

  private renderPaintedEffectField() {
    if (!isPaintedEffectContent(this.content)) {
      return nothing;
    }
    const content = this.content;
    const paintedEffects = this.model.editorCatalogue?.painted?.effects ?? [];
    const knownPaintedEffect = paintedEffects.some(
      (paintedEffect) => paintedEffect.id === content.effect,
    );
    if (knownPaintedEffect && paintedEffects.length <= 1) {
      return nothing;
    }
    return html`
      <label class="field">
        <span class="parameter-label">Painted effect</span>
        <select
          aria-label="Painted effect"
          .value=${content.effect}
          ?disabled=${this.editorDisabled}
          @change=${(event: Event) =>
            this.editor.updatePaintedContent(
              {
                effect: (event.target as HTMLSelectElement)
                  .value as PaintedContent["effect"],
              },
              "committed",
            )}
        >
          ${knownPaintedEffect
            ? nothing
            : html`
                <option value=${content.effect}>
                  Unknown painted effect ${content.effect}
                </option>
              `}
          ${paintedEffects.map(
            (paintedEffect) => html`
              <option
                value=${paintedEffect.id}
                ?selected=${paintedEffect.id === content.effect}
              >
                ${paintedEffect.label}
              </option>
            `,
          )}
        </select>
      </label>
    `;
  }

  private renderEffectName() {
    const origin = this.currentItem
      ? effectOriginDescription(this.currentItem.origin)
      : undefined;
    const marker =
      this.model.dirty && this.editorSource.kind !== "catalogue"
        ? html`<span class="dirty-marker" aria-label="Unsaved changes">*</span>`
        : nothing;
    if (
      this.editorSource.kind === "catalogue" ||
      (this.editorSource.kind === "scene" &&
        this.editorSource.itemId === undefined)
    ) {
      return html`
        <div class="editor-title mobile-redundant-heading">
          <h2>
            ${this.editorSource.kind === "catalogue"
              ? this.editorSource.label
              : this.model.name}
          </h2>
          ${origin ? html`<small class="origin-name">${origin}</small>` : nothing}
        </div>
      `;
    }
    return html`
      <div class="editor-title mobile-editable-heading">
        <span class="mobile-name-label">Name</span>
        <div class="editable-title">
          <input
            class="editor-name"
            aria-label="Effect name"
            maxlength="128"
            .value=${this.model.name}
            ?disabled=${this.editorDisabled}
            @input=${(event: Event) =>
              this.editor.renameDraft((event.target as HTMLInputElement).value, "changing")}
            @change=${(event: Event) =>
              this.editor.renameDraft((event.target as HTMLInputElement).value, "committed")}
          />
          ${marker}
        </div>
        ${origin ? html`<small class="origin-name">${origin}</small>` : nothing}
      </div>
    `;
  }

  private renderEditorHeading(
    options: { save?: boolean; title?: unknown } = {},
  ) {
    const id = this.currentItem?.id;
    const affected = id ? this.model.library.items.filter(item => item.design_ids?.includes(id)) : [];
    return html`
      <div class="editor-heading">
        <div class="editor-heading-title">
          ${options.title ?? this.renderEffectName()}
        </div>
        <div class="actions">
          ${this.model.content.kind !== "drawing"
            ? html`<button class="secondary" type="button" ?disabled=${this.editorDisabled || !this.editor.canUndo}
                @click=${() => this.editor.undo()}>${undoIcon}Undo</button>`
            : nothing}
          ${this.model.editorActions
            .filter(
              (action) =>
                action.visible &&
                (options.save !== false ||
                  (action.id !== "save" && action.id !== "saveAs")),
            )
            .map((action) => this.renderEditorAction(action))}
        </div>
      </div>
      ${affected.length ? html`<p>Also used in ${affected.map(item => item.name).join(", ")}.  Saving changes it there too.</p>` : nothing}
    `;
  }

  private renderEditorAction(action: EditorActionDescriptor) {
    switch (action.id) {
      case "apply":
        return html`
          <button
            class=${this.editorActionClass(action)}
            type="button"
            ?disabled=${!action.enabled}
            @click=${(event: Event) =>
              this.runWithLightPower(
                () => this.controller.applyCurrentDraft(),
                event.currentTarget as HTMLElement,
              )}
          >
            ${this.model.applying ? "Applying..." : action.label}
          </button>
        `;
      case "saveAs": {
        const sourceName =
          this.model.name.trim() || this.catalogueSourceLabel || "Effect";
        return html`
          <button
            class=${this.editorActionClass(action)}
            type="button"
            ?disabled=${!action.enabled}
            @click=${(event: Event) =>
              this.modal.requestSaveAs(
                event.currentTarget as HTMLElement,
                `${sourceName} copy`,
              )}
          >
            ${action.label}
          </button>
        `;
      }
      case "reset":
        return html`
          <button
            class=${this.editorActionClass(action)}
            type="button"
            ?disabled=${!action.enabled}
            @click=${() => this.editor.resetContent()}
          >
            ${action.label}
          </button>
        `;
      case "cancel":
        return html`
          <button
            class=${this.editorActionClass(action)}
            type="button"
            ?disabled=${!action.enabled}
            @click=${this.cancelSceneEdit}
          >
            ${action.label}
          </button>
        `;
      case "delete":
        return this.renderEditorDeleteButton(action);
      case "save":
        return html`
          <button
            class=${this.editorActionClass(action)}
            type="button"
            ?disabled=${!action.enabled}
            @click=${() =>
              this.modal.requestSave(
                () => void this.controller.save(),
              )}
          >
            ${this.model.saving ? "Saving..." : action.label}
          </button>
        `;
    }
  }

  private editorActionClass(action: EditorActionDescriptor): string {
    return action.style === "delete"
      ? "danger delete-action"
      : action.style;
  }

  private keyDown = (event: KeyboardEvent): void => {
    if (
      event.defaultPrevented ||
      event.repeat ||
      event.isComposing ||
      event.key.toLocaleLowerCase() !== "s" ||
      (!event.ctrlKey && !event.metaKey) ||
      this.modal.open
    ) {
      return;
    }
    if (event.shiftKey) {
      if (this.section === "scenes" && !this.model.sceneEditorOpen) {
        return;
      }
      if (
        !this.model.editorAction("saveAs")?.enabled
      ) {
        return;
      }
      event.preventDefault();
      const sourceName =
        this.model.name.trim() || this.catalogueSourceLabel || "Effect";
      this.modal.requestSaveAs(this, `${sourceName} copy`);
      return;
    }
    if (this.section === "scenes") {
      if (this.model.sceneEditorOpen) {
        if (
          !this.model.canSaveCurrentDraft ||
          this.model.saving ||
          this.model.deletingCurrentItem
        ) {
          return;
        }
        event.preventDefault();
        if (this.model.sceneContentsEdited) {
          this.modal.requestSaveAs(this, `${this.model.name.trim()} copy`);
          return;
        }
        this.modal.requestSave(() => void this.controller.save());
        return;
      }
      const sceneBrowser =
        this.shadowRoot?.querySelector<GoveeSceneBrowser>(
          "govee-scene-browser",
        );
      if (sceneBrowser?.invokeSaveShortcut?.()) {
        event.preventDefault();
      }
      return;
    }
    if (
      !this.model.editorAction("save")?.enabled
    ) {
      return;
    }
    event.preventDefault();
    this.modal.requestSave(() => void this.controller.save());
  };

  private get selectedSingleEffectFamily() {
    return this.model.selectedSingleEffectFamily;
  }

  private syncSingleEffectSelects(): void {
    if (
      !isPaintedEffectContent(this.content) &&
      !isSinglePaletteEffectContent(this.content)
    ) {
      return;
    }
    const effect = this.shadowRoot?.querySelector<HTMLSelectElement>(
      'select[aria-label="Effect"]',
    );
    if (effect) {
      effect.value =
        isPaintedEffectContent(this.content)
          ? "paint"
          : this.selectedSingleEffectFamily?.id ??
            `unknown:${this.content.family}`;
    }
    if (isPaintedEffectContent(this.content)) {
      const paintedEffect = this.shadowRoot?.querySelector<HTMLSelectElement>(
        'select[aria-label="Painted effect"]',
      );
      if (paintedEffect) {
        paintedEffect.value = this.content.effect;
      }
    }
  }

  private renderPaintedBackgroundBrightness(content: PaintedContent) {
    const level = paintedBackgroundBrightness(content, this.model.editorCatalogue);
    return level === undefined ? nothing : this.sliderField("Background brightness", "background_brightness", level);
  }

  private sliderField(
    label: string,
    key: "speed" | "brightness" | "background_brightness",
    value: number,
  ) {
    const painted = this.model.editorCatalogue?.painted;
    if (!painted) return nothing;
    return html`
      <govee-slider-control
        .label=${label}
        .value=${value}
        .minimum=${painted[`${key}_min`]!}
        .maximum=${painted[`${key}_max`]!}
        .disabled=${this.editorDisabled}
        @value-changed=${(event: CustomEvent<SliderControlChange>) =>
          this.editor.updatePaintedContent(
            { [key]: event.detail.value },
            event.detail.interaction,
          )}
      ></govee-slider-control>
    `;
  }

  private sceneInitialSelectionOpened = (): void => {
    this.controller.sceneInitialSelectionOpened();
  };

  private sceneInitialSelectionFailed = (): void => {
    this.controller.sceneInitialSelectionFailed();
  };

  private sceneLibraryItemSaved(
    event: CustomEvent<{
      item: LibraryItem;
      configEntryId: string;
      selectionIsCurrent: boolean;
      panelTransitionEpoch: number;
    }>,
  ): void {
    void this.controller.sceneItemSaved(
      event.detail.item,
      event.detail.configEntryId,
      event.detail.selectionIsCurrent,
      event.detail.panelTransitionEpoch,
    );
  }

  private sceneTemplateSelected(
    event: CustomEvent<SceneEditSelection>,
  ): void {
    void this.controller.openSceneEditor(
      event.detail,
      this.eventReturnFocus(event),
    );
  }

  private eventReturnFocus(event: Event): HTMLElement | undefined {
    return event
      .composedPath()
      .find((candidate): candidate is HTMLElement =>
        candidate instanceof HTMLElement &&
        (candidate.matches("button, select, input") || candidate === this),
      );
  }

  private navigationClick = (event: MouseEvent): void => {
    if (
      this.redispatchingNavigation ||
      !this.controller.unloadProtectionRequired ||
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    const anchor = event
      .composedPath()
      .find(
        (candidate): candidate is HTMLAnchorElement =>
          candidate instanceof HTMLAnchorElement &&
          candidate.href !== "" &&
          candidate.target !== "_blank" &&
          !candidate.hasAttribute("download"),
      );
    if (!anchor || anchor.href === window.location.href) {
      return;
    }
    event.preventDefault();
    event.stopImmediatePropagation();
    void this.controller.requestTransition(
      () => {
        this.redispatchingNavigation = true;
        try {
          anchor.click();
        } finally {
          this.redispatchingNavigation = false;
        }
      },
      anchor,
    );
  };

  private beforeUnload = (event: BeforeUnloadEvent): void => {
    event.preventDefault();
    event.returnValue = "";
  };

  private syncUnloadProtection(): void {
    this.setUnloadListener(
      this.isConnected && this.controller?.unloadProtectionRequired === true,
    );
  }

  private setUnloadListener(enabled: boolean): void {
    if (enabled === this.unloadListenerRegistered) {
      return;
    }
    this.unloadListenerRegistered = enabled;
    if (enabled) {
      window.addEventListener("beforeunload", this.beforeUnload);
    } else {
      window.removeEventListener("beforeunload", this.beforeUnload);
    }
  }

  private sceneLibraryItemDeleteRequested(
    event: CustomEvent<LibraryItemDeleteRequest>,
  ): void {
    const { returnFocus, ...candidate } = event.detail;
    this.requestDelete(candidate, returnFocus);
  }

  private cancelSceneEdit(): void {
    this.editor.cancelSceneEdit();
    void this.updateComplete.then(() =>
      this.shadowRoot
        ?.querySelector<GoveeSceneBrowser>("govee-scene-browser")
        ?.refreshSelectedDefault?.(),
    );
  }

  private renderEditorDeleteButton(action: EditorActionDescriptor) {
    if (
      !this.isAdmin ||
      !this.currentItem ||
      !this.model.editorAction("delete")?.visible
    ) {
      return nothing;
    }
    return html`
      <button
        class=${this.editorActionClass(action)}
        type="button"
        ?disabled=${!action.enabled}
        @click=${(event: Event) =>
          this.requestDelete(
            {
              id: this.currentItem!.id,
              version: this.currentItem!.version,
              updated_at: this.currentItem!.updated_at,
              name: this.currentItem!.name,
            },
            event.currentTarget as HTMLElement,
          )}
      >
        ${this.model.deletingCurrentItem ? "Deleting..." : "Delete"}
      </button>
    `;
  }

  private requestDelete(
    candidate: DeleteCandidate,
    returnFocus: HTMLElement,
  ): void {
    this.modal.requestDelete(candidate, returnFocus);
  }

  private cancelDelete(): void {
    this.modal.cancelDelete();
  }

  private deleteDialogKeyDown(event: KeyboardEvent): void {
    this.modal.dialogKeyDown(event, () => this.cancelDelete());
  }

  private cancelSaveName(): void {
    this.modal.cancelSaveName();
  }

  private saveNameDialogKeyDown(event: KeyboardEvent): void {
    this.modal.dialogKeyDown(event, () => this.cancelSaveName());
  }

  private currentScenePreviewRequest(): ScenePreviewRequest | undefined {
    return this.shadowRoot
      ?.querySelector<GoveeSceneBrowser>("govee-scene-browser")
      ?.currentPreviewRequest?.();
  }

  static override styles = effectStudioPanelStyles;
}

declare global {
  interface HTMLElementTagNameMap {
    "ha-govee-led-ble-editor": GoveeLedEffectStudio;
  }
}

if (!customElements.get("ha-govee-led-ble-editor")) {
  customElements.define("ha-govee-led-ble-editor", GoveeLedEffectStudio);
}
