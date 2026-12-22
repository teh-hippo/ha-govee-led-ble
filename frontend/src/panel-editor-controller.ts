import { blankAdvancedContent } from "./advanced-effect-model";
import { cloneBuiltInDefaultBaselines } from "./built-in-default-state";
import { newEffectKindForCategory, singleTemplateId, type CustomEffectListEntry } from "./custom-effect-list";
import { serialiseEditableContent, type EditorOwner } from "./editor-state";
import {
  blankCustomEffect,
  blankPainted,
  cloneCustomEffect,
  cloneEditableEffect,
  customEffectCategoryForItem,
  customKindLabel,
  fitPalette,
  isAdvancedEditableContent,
  isCustomEffectContent,
  isEditableEffectContent,
  paletteBounds,
  secondaryPalette,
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

  public beginTransition(cancelPreview = true): number {
    this.clearUndo();
    this.modal.closeForEditorTransition();
    this.model.diyDestination = undefined;
    this.model.diyDestinationApproval = undefined;
    return this.preview.beginEditorTransition(cancelPreview);
  }
  public beginSelectionTransition(): number { return this.beginTransition(false); }
  public reset(cancelPreview = true): void {
    this.beginTransition(cancelPreview);
    this.model.patch({
      sceneEditorOpen: false,
      sceneInitialSelection: undefined,
      currentItem: undefined,
      savedSceneSelection: undefined,
      editorSource: { kind: "none" },
      name: "",
      content: blankPainted(this.model.selectedDevice?.segment_count),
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
    if (entry.kind === "sized_palette") {
      if (!this.model.customEffectKindAvailable("sized_palette") || !catalogue.sized_palette?.variants.some(
        option => option.family === entry.family && option.variant === entry.variant,
      )) return;
      this.openEditableDraft(entry.label,
        blankCustomEffect("sized_palette", catalogue, entry.family, entry.variant),
        entry.key, { section: "custom", category: "single-layer" });
      return;
    }
    if (entry.kind === "paint") {
      this.openEditableDraft("Paint", blankCustomEffect(
        "painted", catalogue, this.model.paintedSegmentCount), entry.key,
        { section: "custom", category: "single-layer" });
      return;
    }
    if (entry.kind === "single") {
      this.openEditableDraft(entry.label,
        blankCustomEffect("palette", catalogue, entry.family, entry.variant),
        entry.key, { section: "custom", category: "single-layer" });
      return;
    }
    if (entry.kind === "music") this.openMusicTemplate(entry.mode, entry.label, true);
  }

  public newCustomEffect(category: CustomEffectCategory): void {
    const kind = newEffectKindForCategory(this.model.customEffectListContext, category);
    if (kind) this.newEffect(kind);
    else if (category === "music") {
      const mode = this.model.modelCatalogue?.music?.modes[0];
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
    const installed = cloneEditableEffect(content);
    if (installed.kind === "painted" && installed.addressing === "lights") {
      this.model.paintColour = [255, 0, 0];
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

  public openDefaultAvailableTemplate(category: CustomEffectCategory, epoch: number): void {
    const catalogue = this.model.modelCatalogue;
    if (!catalogue || category !== "single-layer") {
      this.clearSelection(epoch);
      return;
    }
    if (this.model.customEffectKindAvailable("painted")) {
      this.openEditableDraft("Paint", blankCustomEffect("painted", catalogue, this.model.paintedSegmentCount),
        "template:paint", { section: "custom", category }, false, epoch);
      return;
    }
    const family = catalogue.palette?.effects[0];
    if (family && this.model.customEffectKindAvailable("palette")) {
      const variant = family.variations[0];
      this.openEditableDraft(family.label, blankCustomEffect("palette", catalogue, family.family, variant.variant),
        singleTemplateId(family.family, variant.variant), { section: "custom", category }, false, epoch);
      return;
    }
    this.clearSelection(epoch);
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
      } : kind === "layered" ? catalogue ? blankCustomEffect("layered", catalogue) : blankAdvancedContent() :
        kind === "music" ? this.musicTemplateContent(catalogue?.music?.modes[0]?.id ?? "") :
        kind === "video" || kind === "scene_layered" ? undefined :
        catalogue ? blankCustomEffect(kind as CustomEffectContent["kind"], catalogue,
          kind === "painted" ? this.model.paintedSegmentCount : undefined) : undefined
    );
    if (!content) return;
    const name = initial?.name ?? (kind === "static_rgb" ? "New Canvas" : `New ${customKindLabel(kind)} effect`);
    this.model.patch({
      currentItem: undefined,
      editorSource: { kind: "new", owner: {
        section: "custom",
        category: kind === "static_rgb" ? "static" :
          kind === "music" ? "music" : kind === "palette_combined" || kind === "grouped" || kind === "scene_groups" ? "multi-layer" :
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
    if (content) {
      this.installEditedContent({ ...content, sensitivity: current.sensitivity,
        colour: current.colour ? [...current.colour] : null });
    }
  }
  public paintColourChanged(colour: RGB): void {
    if (this.model.paintBlendActive) {
      const colours = structuredClone(this.model.paintBlendColours);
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
    const next = this.model.content.kind === "painted" ? this.switchedCustomMode("palette") : this.model.content;
    if (next?.kind === "palette") {
      const { secondary, line_width, enabled, ...current } = next;
      const pair = { family: family.family, variant: family.variations[0].variant };
      const palette = fitPalette(current.palette, paletteBounds(catalogue.palette!, [pair]), catalogue.palette!.default_palette);
      this.installEditedContent({
        ...current,
        ...pair,
        palette,
        ...secondaryPalette(family.secondary, palette, family.secondary_default),
        speed: Math.max(family.rate_min, Math.min(next.speed, family.rate_max)),
      });
    }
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
    this.model.patch({
      currentItem: undefined, editorSource: { kind: "none" }, name: "",
      content: blankPainted(this.model.selectedDevice?.segment_count), savedBaseline: undefined,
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
      return {
        ...(blankCustomEffect("painted", catalogue, this.model.paintedSegmentCount) as PaintedContent),
        speed: Math.max(painted.speed_min, Math.min(current.speed, painted.speed_max)),
      };
    } else if (current.kind === "painted") {
      const blank = blankCustomEffect(kind, catalogue) as import("./types").PaletteContent |
        import("./types").PaletteCombinedContent;
      return {
        ...blank,
        palette: uniquePaintedPalette(current).length ? uniquePaintedPalette(current) : blank.palette,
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
    this.preview.discardDraftPreview();
    this.model.patch(draft);
  }

  private clearUndo(): void {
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
      sensitivity: catalogue.music.sensitivity_max,
      colour: settings.colour_default ?? null,
      calm: settings.style ? settings.calm_default : null,
      parameters: Object.fromEntries(Object.entries(settings.parameters).map(([key, spec]) => [key, spec.default])),
      ...(settings.palette ? { palette: settings.palette.default.map(colour => [...colour] as RGB) } : {}),
    };
  }
}
