import { cloneBuiltInDefaultBaselines } from "./built-in-default-state";
import { newEffectKindForCategory, type CustomEffectListEntry } from "./custom-effect-list";
import { serialiseEditableContent, type EditorOwner } from "./editor-state";
import {
  blankCustomEffect,
  blankPainted,
  captureChoices,
  carryChoices,
  type CarriedChoices,
  cloneCustomEffect,
  cloneEditableEffect,
  customEffectCategoryForItem,
  customKindLabel,
  fitPalette,
  isAdvancedEditableContent,
  isCustomEffectContent,
  isEditableEffectContent,
  normalisePaletteContent,
  paletteBounds,
  serialiseEditable,
  uniquePaintedPalette,
  updateAdvancedEditorContent,
  type CustomEffectCategory,
  type EditableEffectContent,
  type NewEffectKind,
  type StaticSegmentDraft,
} from "./effect-editor-model";
import type { LivePreviewInteraction } from "./live-preview-controller";
import { PanelModalController } from "./panel-modal-controller";
import { PanelModel } from "./panel-model";
import { PanelPreviewController } from "./panel-preview-controller";
import { cloneMusicProfileContent, cloneVideoProfileContent } from "./profile-model";
import type { ScenePreviewRequest } from "./scene-browser";
import type {
  AdvancedContent,
  CustomEffectContent,
  LayeredSceneContent,
  LibraryItem,
  MusicProfileContent,
  PaintedContent,
  PaletteContent,
  RGB,
  VideoProfileContent,
} from "./types";

interface PanelEditorOptions {
  apiReady(): boolean;
  selectItem(itemId: string): void;
  selectCatalogueTemplate?(templateId: string, label: string, owner: EditorOwner): void;
}
interface InitialEffect { name: string; content: EditableEffectContent }
type Draft = InitialEffect;

export class PanelEditorController {
  private previousDraft?: Draft;
  private changingDraft?: Draft;
  private historySource?: PanelModel["editorSource"];

  public constructor(
    private readonly model: PanelModel,
    private readonly preview: PanelPreviewController,
    private readonly modal: PanelModalController,
    private readonly options: PanelEditorOptions,
  ) {}

  /** What the user changed, until the editor opens something that was not reached by switching effect. */
  public carried: CarriedChoices = {};

  public beginTransition(releaseSession = true): number {
    this.clearUndo();
    this.modal.closeForEditorTransition();
    return this.preview.beginEditorTransition(releaseSession);
  }
  public beginSelectionTransition(): number { return this.beginTransition(false); }
  public reset(releaseSession = true): void {
    this.beginTransition(releaseSession);
    this.carried = {};
    this.model.patch({
      sceneEditorOpen: false,
      sceneInitialSelection: undefined,
      currentItem: undefined,
      savedSceneSelection: undefined,
      editorSource: { kind: "none" },
      name: "",
      content: blankPainted(),
      savedBaseline: undefined,
      resetBaseline: undefined,
      resetNameBaseline: undefined,
      builtInBaselines: undefined,
    });
  }

  public selectCustomEffectEntry(entry: CustomEffectListEntry): void {
    if (entry.kind === "saved" && entry.item) {
      this.options.selectItem(entry.item.id);
      return;
    }
    if (entry.kind === "preset") {
      this.options.selectCatalogueTemplate?.(
        entry.key,
        entry.label,
        { section: "custom", category: entry.category },
      );
      return;
    }
    const catalogue = this.model.modelCatalogue;
    if (!catalogue) return;
    if (entry.kind === "drawing") {
      if (catalogue.drawing && this.model.customEffectKindAvailable("drawing")) {
        this.openEditableDraft(entry.label, blankCustomEffect("drawing", catalogue), entry.key, { section: "custom", category: entry.category });
      }
      return;
    }
    if (entry.kind === "gif") {
      if (this.model.customEffectKindAvailable("gif")) {
        this.openEditableDraft(entry.label, blankCustomEffect("gif", catalogue), entry.key, { section: "custom", category: entry.category });
      }
      return;
    }
    if (entry.kind === "projection") {
      if (this.model.customEffectKindAvailable("projection")) {
        this.openEditableDraft(entry.label, structuredClone(entry.preset), entry.key, { section: "custom", category: entry.category });
      }
      return;
    }
    if (entry.kind === "spatial") {
      const preset = catalogue.spatial?.find(option => option.motion === entry.motion);
      if (preset && this.model.customEffectKindAvailable("spatial")) {
        this.openEditableDraft(entry.label, preset, entry.key, { section: "custom", category: entry.category });
      }
      return;
    }
    if (entry.kind === "paint") {
      captureChoices(this.carried, catalogue, this.model.editorSource.kind === "none" ? undefined : this.model.content);
      this.openEditableDraft("Paint", blankCustomEffect(
        "painted", catalogue, this.model.paintedSegmentCount), entry.key,
        { section: "custom", category: "single-layer" });
      return;
    }
    if (entry.kind === "single") {
      this.openEditableDraft(entry.label,
        carryChoices(this.carried, catalogue, this.model.editorSource.kind === "none" ? undefined : this.model.content,
          blankCustomEffect("palette", catalogue, entry.family, entry.style) as PaletteContent),
        entry.key, { section: "custom", category: "single-layer" });
      return;
    }
    if (entry.kind === "music") this.openMusicTemplate(entry.mode, entry.label, true);
  }

  public newCustomEffect(category: CustomEffectCategory): void {
    const kind = newEffectKindForCategory(this.model.customEffectListContext, category);
    if (kind) this.newEffect(kind);
    else if (category === "music") {
      const music = this.model.modelCatalogue?.music;
      const mode = music?.modes.find(candidate => candidate.id === music.start_mode);
      if (mode) this.openMusicTemplate(mode.id, mode.label, true);
    }
  }

  public openEditableTemplate(
    label: string,
    content: EditableEffectContent,
    selectionIdentity: string,
    owner: EditorOwner,
    explicit = true,
    existingTransitionEpoch?: number,
    catalogueContent: EditableEffectContent = content,
    hasDefault = false,
  ): void {
    if (existingTransitionEpoch !== undefined && existingTransitionEpoch !== this.model.editorTransitionEpoch) return;
    if (existingTransitionEpoch === undefined) this.beginSelectionTransition();
    this.carried = {};
    const installed = cloneEditableEffect(content);
    if (installed.kind === "painted") {
      this.model.paintColour = undefined;
      this.model.paintBrushOff = false;
    }
    this.model.patch({
      currentItem: undefined,
      editorSource: { kind: "catalogue", owner, selectionIdentity, label },
      name: label,
      content: installed,
      savedBaseline: undefined,
      resetBaseline: cloneEditableEffect(catalogueContent),
      resetNameBaseline: undefined,
      builtInBaselines: cloneBuiltInDefaultBaselines(catalogueContent, content, hasDefault),
      notice: undefined,
    });
    if (explicit) this.preview.scheduleTemplateSelection();
  }

  public openEditableDraft(
    label: string,
    content: EditableEffectContent,
    _selectionIdentity: string,
    owner: EditorOwner,
    explicit = true,
    existingTransitionEpoch?: number,
  ): void {
    if (existingTransitionEpoch !== undefined && existingTransitionEpoch !== this.model.editorTransitionEpoch) return;
    if (existingTransitionEpoch === undefined) this.beginSelectionTransition();
    if (content.kind !== "palette" && content.kind !== "painted") this.carried = {};
    const installed = cloneEditableEffect(content);
    this.model.patch({
      currentItem: undefined,
      editorSource: { kind: "new", owner },
      name: label,
      content: installed,
      savedBaseline: serialiseEditable(label, installed),
      resetBaseline: cloneEditableEffect(content),
      resetNameBaseline: label,
      builtInBaselines: undefined,
      notice: undefined,
    });
    if (explicit) this.preview.scheduleTemplateSelection();
  }

  public openMusicTemplate(mode: string, label: string, explicit = true, epoch?: number): void {
    const content = this.musicTemplateContent(mode);
    if (!content) return;
    this.openEditableTemplate(label, content, `template:music:${mode}`,
      { section: "custom", category: "music" }, explicit, epoch);
  }

  public newEffect(kind: NewEffectKind, epoch?: number, initial?: InitialEffect): void {
    if (epoch !== undefined && epoch !== this.model.editorTransitionEpoch) return;
    if (epoch === undefined) this.beginTransition();
    if (!this.options.apiReady() || !this.model.canControlSelectedDevice) return;
    if (kind === "scene_groups" && !this.model.customEffectKindAvailable(kind)) return;
    const catalogue = this.model.modelCatalogue;
    const content = initial?.content ?? (
      kind === "static_rgb" ? {
        kind,
        segments: Array.from({ length: this.model.selectedDevice!.segment_count }, (): RGB => [0, 0, 0]),
        rgb_scale: 100,
      } :
        kind === "music" ? this.musicTemplateContent(catalogue?.music?.start_mode ?? "") :
        kind === "video" || kind === "scene_layered" ? undefined :
        catalogue ? blankCustomEffect(kind as CustomEffectContent["kind"], catalogue,
          kind === "painted" ? this.model.paintedSegmentCount : undefined) : undefined
    );
    if (!content) return;
    this.carried = {};
    const name = initial?.name ?? (kind === "static_rgb" || kind === "grouped" ? "New Canvas" : `New ${customKindLabel(kind)} effect`);
    this.model.patch({
      currentItem: undefined,
      editorSource: { kind: "new", owner: {
        section: "custom",
        category: kind === "static_rgb" || kind === "grouped" ? "static" :
          kind === "music" ? "music" : kind === "palette_combined" || kind === "scene_groups" ? "multi-layer" :
            kind === "layered" ? "advanced" : "single-layer",
      } },
      name,
      content: cloneEditableEffect(content),
      paintBrushOff: kind === "painted" || kind === "static_rgb" ? false : this.model.paintBrushOff,
      savedBaseline: serialiseEditable(name, content),
      resetBaseline: cloneEditableEffect(content),
      resetNameBaseline: name,
      builtInBaselines: undefined,
      notice: undefined,
    });
  }

  public applyLibraryItem(item: LibraryItem): boolean {
    this.carried = {};
    const owner: EditorOwner = item.content.kind === "video" ? { section: "video" } :
      { section: "custom", category: customEffectCategoryForItem(item) };
    if (item.content.kind === "opaque") {
      this.model.patch({
        currentItem: item, sceneEditorOpen: false, editorSource: { kind: "saved", owner, itemId: item.id },
        name: item.name, content: structuredClone(item.content), savedBaseline: undefined,
        resetBaseline: undefined, resetNameBaseline: undefined, builtInBaselines: undefined, notice: undefined,
      });
      return true;
    }
    if (!isEditableEffectContent(item.content)) {
      this.model.patch({ notice: "This item cannot be edited here." });
      return false;
    }
    this.model.patch({
      currentItem: item, sceneEditorOpen: false, editorSource: { kind: "saved", owner, itemId: item.id },
      name: item.name, content: cloneEditableEffect(item.content),
      savedBaseline: serialiseEditable(item.name, item.content), resetBaseline: cloneEditableEffect(item.content),
      resetNameBaseline: undefined, builtInBaselines: undefined,
      paintBrushOff: item.content.kind === "painted" ? false : this.model.paintBrushOff, notice: undefined,
    });
    return true;
  }

  public clearCurrentAfterDelete(): void {
    this.beginTransition();
    this.clearSelection(this.model.editorTransitionEpoch);
  }
  public clearRetainedSelection(): void { this.clearSelection(this.model.editorTransitionEpoch, false); }

  public openSceneEditor(detail: {
    content: LayeredSceneContent;
    config_entry_id: string;
    item?: LibraryItem;
    name: string;
    catalogue_content?: LayeredSceneContent;
    has_default?: boolean;
  }): void {
    const content = detail.content;
    const catalogueContent = detail.catalogue_content ?? content;
    if (!this.model.canControlSelectedDevice || detail.config_entry_id !== this.model.selectedDeviceId) return;
    this.beginTransition();
    this.carried = {};
    this.model.patch({
      currentItem: detail.item,
      editorSource: { kind: "scene", owner: { section: "scenes" }, ...(detail.item ? { itemId: detail.item.id } : {}) },
      name: detail.name.trim() || "Layered scene template",
      content: cloneEditableEffect(content),
      savedBaseline: detail.item && isEditableEffectContent(detail.item.content)
        ? serialiseEditable(detail.item.name, detail.item.content) : undefined,
      resetBaseline: cloneEditableEffect(catalogueContent),
      builtInBaselines: detail.item ? undefined :
        cloneBuiltInDefaultBaselines(catalogueContent, content, detail.has_default === true),
      sceneEditorOpen: true,
      notice: undefined,
    });
  }
  public cancelSceneEdit(): void {
    this.beginTransition();
    this.model.patch({ sceneEditorOpen: false, notice: undefined });
  }
  public advancedContentChanged(content: AdvancedContent, interaction?: LivePreviewInteraction, scene?: ScenePreviewRequest): void {
    if (isAdvancedEditableContent(this.model.content)) {
      this.installEditedContent(updateAdvancedEditorContent(this.model.content, content), interaction, scene);
    }
  }
  public customContentChanged(content: CustomEffectContent, interaction?: LivePreviewInteraction): void {
    this.installEditedContent(cloneCustomEffect(content), interaction);
  }
  public musicContentChanged(content: MusicProfileContent, interaction?: LivePreviewInteraction): void {
    this.installEditedContent(cloneMusicProfileContent(content), interaction);
  }
  public videoContentChanged(content: VideoProfileContent, interaction?: LivePreviewInteraction): void {
    this.installEditedContent(cloneVideoProfileContent(content), interaction);
  }

  public musicModeChanged(mode: string): void {
    const current = this.model.content;
    if (current.kind !== "music" || current.mode === mode) return;
    const content = this.musicTemplateContent(mode);
    if (content) this.installEditedContent(this.carriedMusicContent(current, content));
  }

  private carriedMusicContent(current: MusicProfileContent, content: MusicProfileContent): MusicProfileContent {
    const music = this.model.modelCatalogue!.music!;
    const kept = this.keptMusicChoices(current);
    const settings = music.settings[content.mode];
    const passes = (modes: string[]) => modes.includes(content.mode);
    const carried = { ...content, sensitivity: current.sensitivity };
    if (passes(music.carry.style) && kept.calm !== undefined && content.calm != null) carried.calm = kept.calm;
    if (!settings.colour) return carried;
    if (kept.automatic && passes(music.carry.colour_mode)) {
      if (!settings.colour_fixed) carried.colour = null;
    } else if (kept.colour && passes(music.carry.colour)) {
      carried.colour = [...kept.colour];
      if (settings.colour_targets?.some(target => target.id === kept.target)) carried.colour_target = kept.target;
    }
    return carried;
  }

  /** An effect without a control leaves what the draft last held for it. */
  private keptMusicChoices(current: MusicProfileContent): NonNullable<CarriedChoices["music"]> {
    const music = this.model.modelCatalogue!.music!;
    const settings = music.settings[current.mode];
    const passes = (modes: string[]) => modes.includes(current.mode);
    const kept = this.carried.music ??= {};
    if (passes(music.carry.style) && settings.style_labels && current.calm != null) kept.calm = current.calm;
    if (!settings.colour) return kept;
    if (passes(music.carry.colour_mode)) kept.automatic = current.colour === null;
    if (passes(music.carry.colour) && current.colour) {
      kept.colour = [...current.colour];
      kept.target = current.colour_target ?? undefined;
    }
    return kept;
  }
  public paintColourChanged(colour: RGB): void {
    if (this.model.paintBlendActive) {
      const colours = structuredClone(this.model.brushBlend);
      colours[this.model.paintZone] = [...colour];
      this.model.patch({ paintBlendColours: colours, paintBrushOff: false });
    } else this.model.patch({ paintColour: [...colour], paintBrushOff: false });
  }
  public selectPaintOff(): void { this.model.patch({ paintBrushOff: true }); }
  public selectSingleEffect(selected: string): void {
    const catalogue = this.model.modelCatalogue;
    if (!catalogue || !isCustomEffectContent(this.model.content)) return;
    const family = catalogue.palette?.effects.find(candidate => candidate.id === selected);
    if (selected === "paint" && this.model.content.kind !== "painted") {
      this.switchCustomMode("painted");
      return;
    }
    if (!family || this.model.content.kind === "palette_combined" || this.model.content.kind === "layered") return;
    const current = this.model.content;
    if (current.kind !== "palette" && current.kind !== "painted") return;
    let next = carryChoices(this.carried, catalogue, current, blankCustomEffect("palette", catalogue, family.family) as PaletteContent);
    if (current.kind === "painted") {
      const painted = uniquePaintedPalette(current, catalogue.palette!.palette_max);
      if (painted.length) {
        const palette = fitPalette(painted, paletteBounds(catalogue.palette!, [next]), catalogue.palette!.default_palette);
        next = normalisePaletteContent(family, { ...next, palette });
      }
    }
    this.installEditedContent(next);
  }
  public setSegmentColour(index: number, interaction: LivePreviewInteraction): boolean {
    const content = this.model.content;
    if (content.kind !== "painted" && content.kind !== "static_rgb") return false;
    if (!Number.isInteger(index) || index < 0 || index >= content.segments.length) return false;
    const next = structuredClone(content);
    const brush = this.model.activePaintBrush;
    if (JSON.stringify(next.segments[index]) === JSON.stringify(brush)) {
      if (interaction === "committed") this.installEditedContent(next, interaction);
      return false;
    }
    next.segments[index] = brush as RGB | null;
    this.installEditedContent(next, interaction);
    return true;
  }
  public resetContent(): void {
    if (!this.model.resetBaseline || !this.model.resetDirty) return;
    const name = this.model.editorSource.kind === "new" ? this.model.resetNameBaseline ?? this.model.name : this.model.name;
    const contentChanged = this.model.resetContentDirty;
    if (this.model.resetBaseline.kind === "painted") this.model.patch({ paintBrushOff: false });
    this.carried = {};
    this.installDraft(cloneEditableEffect(this.model.resetBaseline), name, "committed");
    if (contentChanged) this.preview.scheduleEdited("committed", undefined);
  }
  public updatePaintedContent(update: Partial<PaintedContent>, interaction: LivePreviewInteraction = "changing"): void {
    if (this.model.content.kind === "painted") this.installEditedContent({ ...this.model.content, ...update }, interaction);
  }
  public fillStaticSegments(colour: StaticSegmentDraft): void {
    if (this.model.content.kind === "static_rgb") {
      this.installEditedContent({ ...this.model.content,
        segments: this.model.content.segments.map(() => structuredClone(colour)) });
    }
  }

  public clearSelection(epoch?: number, transition = true): void {
    if (epoch !== undefined && epoch !== this.model.editorTransitionEpoch) return;
    if (epoch === undefined && transition) this.beginTransition();
    this.carried = {};
    this.model.patch({
      currentItem: undefined, editorSource: { kind: "none" }, name: "",
      content: blankPainted(), savedBaseline: undefined,
      resetBaseline: undefined, resetNameBaseline: undefined, builtInBaselines: undefined, notice: undefined,
    });
  }

  private switchCustomMode(kind: "painted" | "palette" | "palette_combined"): void {
    const content = this.switchedCustomMode(kind);
    if (content) this.installEditedContent(content);
  }

  private switchedCustomMode(kind: "painted" | "palette" | "palette_combined"): EditableEffectContent | undefined {
    const catalogue = this.model.modelCatalogue;
    const current = this.model.content;
    if (!catalogue || !isCustomEffectContent(current) || !("speed" in current)) return;
    if (kind === "painted") {
      const painted = catalogue.painted;
      if (!painted) return;
      captureChoices(this.carried, catalogue, current);
      return {
        ...(blankCustomEffect("painted", catalogue, this.model.paintedSegmentCount) as PaintedContent),
        speed: Math.max(painted.speed_min, Math.min(current.speed, painted.speed_max)),
      };
    } else if (current.kind === "painted" && catalogue.palette) {
      const painted = uniquePaintedPalette(current, catalogue.palette.palette_max);
      let blank = blankCustomEffect(kind, catalogue) as import("./types").PaletteContent |
        import("./types").PaletteCombinedContent;
      if (blank.kind === "palette") blank = carryChoices(this.carried, catalogue, current, blank);
      return {
        ...blank,
        palette: painted.length ? painted : blank.palette,
      };
    }
    return undefined;
  }
  private installEditedContent(
    content: EditableEffectContent,
    interaction: LivePreviewInteraction = "committed",
    scene?: ScenePreviewRequest,
  ): void {
    this.installDraft(content, this.model.name, interaction);
    this.preview.scheduleEdited(interaction, scene);
  }

  public renameDraft(name: string, interaction: LivePreviewInteraction): void {
    if (isEditableEffectContent(this.model.content)) this.installDraft(this.model.content, name, interaction);
    else this.model.patch({ name });
  }

  public get canUndo(): boolean {
    return this.historySource === this.model.editorSource && this.previousDraft !== undefined &&
      this.model.content.kind !== "drawing";
  }

  public undo(): void {
    if (!this.canUndo || !this.previousDraft) return;
    const draft = this.previousDraft;
    this.clearUndo();
    this.carried = {};
    this.preview.discardDraftPreview();
    this.model.patch(draft);
  }

  public clearUndo(): void {
    this.previousDraft = this.changingDraft = undefined;
    this.historySource = undefined;
  }

  private installDraft(content: EditableEffectContent, name: string, interaction: LivePreviewInteraction): void {
    const current = this.model.content;
    if (this.historySource !== this.model.editorSource) {
      this.clearUndo();
      this.historySource = this.model.editorSource;
    }
    if (this.model.editorSource.kind !== "none" && isEditableEffectContent(current) &&
        current.kind !== "drawing" && content.kind !== "drawing") {
      const before = this.changingDraft ?? { content: current, name: this.model.name };
      const changed = before.name !== name || serialiseEditableContent(before.content) !== serialiseEditableContent(content);
      if (interaction === "changing") {
        if (changed && !this.changingDraft) this.changingDraft = { ...before, content: cloneEditableEffect(before.content) };
      } else {
        if (changed) this.previousDraft = { ...before, content: cloneEditableEffect(before.content) };
        this.changingDraft = undefined;
      }
    } else {
      this.clearUndo();
    }
    this.model.patch({ content, name });
  }
  private musicTemplateContent(mode: string): MusicProfileContent | undefined {
    const catalogue = this.model.modelCatalogue;
    const settings = catalogue?.music?.settings[mode];
    if (!catalogue?.music?.modes.some(candidate => candidate.id === mode) || !settings) return undefined;
    return {
      kind: "music",
      mode,
      sensitivity: catalogue.music.sensitivity_start,
      colour: settings.starts_fixed ? settings.colour_default ?? null : null,
      calm: settings.style_labels ? settings.calm_default : null,
      parameters: Object.fromEntries(Object.entries(settings.parameters).map(([key, spec]) => [key, spec.default])),
      ...(settings.palette ? { palette: settings.palette.default.map(colour => [...colour] as RGB) } : {}),
    };
  }
}
