import {
  advancedLayerLabels,
  clampDistance,
  clampFillPattern,
  cloneLayer,
  nextAdvancedLayerLabel,
  setAdvancedLayerLabel,
  installAdvancedLayerLabels,
} from "./advanced-effect-model";
import type { AdvancedContent, BrightnessPattern, EffectLayer, LayerCounts, LayerLimits, RGB } from "./types";
import { clampInteger, clonePalette, relocatedIndex } from "./ui-utils";

export type MovementKey = "selected_movement" | "overall_movement";

type NestedLayerKey = "area" | "distribution" | "selection" | MovementKey;

export class AdvancedEffectEditorController {
  public activeLayerIndex = 0;
  public activePatternIndex = 0;

  private content?: AdvancedContent;
  private disabled = false;
  private limits?: LayerLimits;
  private scene = false;

  public sync(content: AdvancedContent | undefined, disabled: boolean, limits: LayerLimits | undefined, scene = false): void {
    this.content = content;
    this.disabled = disabled;
    this.limits = limits;
    this.scene = scene;
    if (!content?.layers.length) {
      this.activateLayer(0);
      return;
    }
    installAdvancedLayerLabels(content, advancedLayerLabels(content));
    // A user's own layers are cut to the lights installed on upload; a scene and a template are sent as stored.
    if (limits && !scene && !content.template) {
      for (const layer of content.layers) {
        layer.selection = clampFillPattern(layer, limits.fill_patterns, limits.editor_lights);
        layer.selected_movement = clampDistance(layer, limits.move_distance, limits.editor_lights);
      }
    }
    this.activeLayerIndex = clampInteger(this.activeLayerIndex, 0, content.layers.length - 1);
    const patternCount = this.activeLayer.brightness_patterns.length;
    this.activePatternIndex = patternCount ? clampInteger(this.activePatternIndex, 0, patternCount - 1) : 0;
  }

  public get activeLayer(): EffectLayer {
    return this.content!.layers[this.activeLayerIndex];
  }

  public get layerLabels(): number[] {
    return this.content ? advancedLayerLabels(this.content) : [];
  }

  public isCurrentContent(content: AdvancedContent): boolean {
    return this.content === content;
  }

  /** An edited scene and the user's own effect are each held to their own counts. */
  public get counts(): LayerCounts | undefined {
    return (this.scene ? this.limits?.scenes : this.limits?.effects) ?? undefined;
  }

  public get canAddLayer(): boolean {
    return !!this.content && !!this.counts && this.content.layers.length < this.counts.layers;
  }

  public get fewestColours(): number {
    return this.limits?.fewest_colours ?? 0;
  }

  public get colourLimit(): number {
    return this.counts?.colours ?? 0;
  }

  public get canAddBrightnessPattern(): boolean {
    return !!this.counts && this.activeLayer.brightness_patterns.length < this.counts.brightness_patterns;
  }

  public updateLayer(update: Partial<EffectLayer>): AdvancedContent | undefined {
    if (!this.canEditLayer()) {
      return undefined;
    }
    const replacement = cloneLayer(this.activeLayer);
    Object.assign(replacement, update);
    return this.replaceActive(replacement);
  }

  public replaceActiveLayer(replacement: EffectLayer): AdvancedContent | undefined {
    if (!this.canEditLayer()) {
      return undefined;
    }
    setAdvancedLayerLabel(
      replacement,
      this.layerLabels[this.activeLayerIndex],
    );
    if (this.limits && replacement.area.width_tenths !== this.activeLayer.area.width_tenths) {
      replacement.selection = clampFillPattern(replacement, this.limits.fill_patterns, this.limits.editor_lights);
      replacement.selected_movement = clampDistance(replacement, this.limits.move_distance, this.limits.editor_lights);
    }
    return this.replaceActive(replacement);
  }

  public updateBrightnessPattern(update: Partial<BrightnessPattern>): AdvancedContent | undefined {
    if (!this.canEditLayer()) {
      return undefined;
    }
    const brightnessPatterns = this.activeLayer.brightness_patterns.map((pattern, index) =>
      index === this.activePatternIndex ? { ...pattern, ...update } : { ...pattern },
    );
    return this.updateLayer({ brightness_patterns: brightnessPatterns });
  }

  public updatePalette(palette: RGB[]): AdvancedContent | undefined {
    return this.updateLayer({ palette: clonePalette(palette) });
  }

  public updateNested<K extends NestedLayerKey>(key: K, update: Partial<EffectLayer[K]>): AdvancedContent | undefined {
    if (!this.canEditLayer()) {
      return undefined;
    }
    if (key === "distribution") {
      const distribution = this.activeLayer.distribution;
      return this.updateLayer({ distribution: {
        ...distribution,
        ...update,
      } });
    }
    return this.updateLayer({ [key]: { ...this.activeLayer[key], ...update } } as Partial<EffectLayer>);
  }

  /** Starts as a copy of the lamp's blank layer. */
  public addLayer(): AdvancedContent | undefined {
    if (!this.content || this.disabled || !this.canAddLayer) {
      return undefined;
    }
    const layer = cloneLayer(this.limits!.blank_layer);
    setAdvancedLayerLabel(layer, nextAdvancedLayerLabel(this.content));
    const layers = [...this.content.layers.map(cloneLayer), layer];
    this.activateLayer(layers.length - 1);
    return this.contentChange(layers, true);
  }

  public copyLayer(): AdvancedContent | undefined {
    if (!this.canEditLayer() || !this.canAddLayer) {
      return undefined;
    }
    const layers = this.content!.layers.map(cloneLayer);
    const copyIndex = this.activeLayerIndex + 1;
    const copy = cloneLayer(this.activeLayer);
    setAdvancedLayerLabel(copy, nextAdvancedLayerLabel(this.content!));
    layers.splice(copyIndex, 0, copy);
    this.activateLayer(copyIndex);
    return this.contentChange(layers, true);
  }

  public deleteLayer(): AdvancedContent | undefined {
    if (!this.canEditLayer() || this.content!.layers.length === 1) {
      return undefined;
    }
    const layers = this.content!.layers.filter((_layer, index) => index !== this.activeLayerIndex).map(cloneLayer);
    this.activateLayer(Math.min(this.activeLayerIndex, layers.length - 1));
    return this.contentChange(layers);
  }

  public reorderLayer(from: number, to: number): AdvancedContent | undefined {
    if (!this.canEditLayer() || from < 0 || from >= this.content!.layers.length || to < 0 || to >= this.content!.layers.length || from === to) {
      return undefined;
    }
    const layers = this.content!.layers.map(cloneLayer);
    const [moving] = layers.splice(from, 1);
    layers.splice(to, 0, moving);
    this.activeLayerIndex = relocatedIndex(this.activeLayerIndex, from, to);
    return this.contentChange(layers);
  }

  public renumberLayers(): AdvancedContent | undefined {
    if (!this.canEditLayer()) {
      return undefined;
    }
    const layers = this.content!.layers.map((layer, index) => {
      const clone = cloneLayer(layer);
      setAdvancedLayerLabel(clone, index + 1);
      return clone;
    });
    return this.contentChange(layers);
  }

  public addBrightnessPattern(): AdvancedContent | undefined {
    if (!this.canEditLayer() || !this.canAddBrightnessPattern) {
      return undefined;
    }
    const patterns = [...this.activeLayer.brightness_patterns.map((pattern) => ({ ...pattern })), { ...this.limits!.blank_layer.brightness_patterns[0] }];
    this.activePatternIndex = patterns.length - 1;
    return this.updateLayer({ brightness_patterns: patterns });
  }

  public deleteBrightnessPattern(): AdvancedContent | undefined {
    if (!this.canEditLayer() || this.activeLayer.brightness_patterns.length === 1) {
      return undefined;
    }
    const patterns = this.activeLayer.brightness_patterns.filter((_pattern, index) => index !== this.activePatternIndex).map((pattern) => ({ ...pattern }));
    this.activePatternIndex = Math.min(this.activePatternIndex, patterns.length - 1);
    return this.updateLayer({ brightness_patterns: patterns });
  }

  public selectLayer(index: number): boolean {
    if (index === this.activeLayerIndex) {
      return false;
    }
    this.activateLayer(index);
    return true;
  }

  public selectPattern(index: number): boolean {
    if (index === this.activePatternIndex) {
      return false;
    }
    this.activePatternIndex = index;
    return true;
  }

  public visiblePatternIndex(patternCount: number): number {
    return clampInteger(this.activePatternIndex, 0, Math.max(0, patternCount - 1));
  }

  private canEditLayer(): boolean {
    return Boolean(this.content?.layers.length && !this.disabled);
  }

  private activateLayer(index: number): void {
    this.activeLayerIndex = index;
    this.activePatternIndex = 0;
  }

  private replaceActive(replacement: EffectLayer): AdvancedContent {
    return this.contentChange(
      this.content!.layers.map((layer, index) => index === this.activeLayerIndex ? cloneLayer(replacement) : cloneLayer(layer)),
    );
  }

  private contentChange(layers: EffectLayer[], install = false): AdvancedContent {
    const content: AdvancedContent = { ...this.content!, kind: "layered", layers };
    if (install) {
      this.content = content;
    }
    return content;
  }
}
