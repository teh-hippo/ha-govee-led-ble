import { blankDrawing } from "./drawing-model";
import {
  advancedLayerLabels,
  cloneLayer,
  cloneAdvancedContent,
  cloneLayeredSceneContent,
} from "./advanced-effect-model";
import { cloneMusicProfileContent, cloneVideoProfileContent } from "./profile-model";
import { sceneGroupsCatalogue } from "./scene-groups-editor";
import type {
  CustomEffectContent,
  DeviceCatalogue,
  DiyEffectCondition,
  DiyEffectFamily,
  DiyEffectSetting,
  EffectContent,
  LayeredContent,
  LayeredSceneContent,
  LibraryItem,
  LibrarySnapshot,
  LibrarySummary,
  MusicProfileContent,
  PaintedContent,
  PaletteCatalogue,
  PaletteContent,
  EffectPair,
  RGB,
  StaticRgbContent,
  VideoProfileContent,
} from "./types";
import { clonePalette, cloneRgb, sameRgb } from "./ui-utils";

export type CustomEffectCategory = "static" | "single-layer" | "multi-layer" | "music" | "advanced" | "my-effects" | "all";
export type EditableEffectContent = StaticRgbContent | CustomEffectContent | MusicProfileContent |
  VideoProfileContent | LayeredSceneContent;
export type NewEffectKind = EditableEffectContent["kind"];
export type LibraryItemSyncResult =
  | { action: "none" }
  | { action: "removed" }
  | { action: "conflict"; summary: LibrarySummary }
  | { action: "reload"; summary: LibrarySummary };
export type PaintedSegmentDraft = PaintedContent["segments"][number];
export type StaticSegmentDraft = StaticRgbContent["segments"][number];

export function effectOriginDescription(origin: LibraryItem["origin"] | undefined, sourceName?: string): string | undefined {
  const source = sourceName?.trim();
  if (!origin) return source ? `Catalogue: ${source}` : undefined;
  if (origin.kind === "authored") return source ? `Based on ${source}` : undefined;
  if (origin.kind === "catalogue_template") return `Catalogue: ${source ?? origin.source_id ?? "template"}`;
  if (origin.kind === "imported") return `Imported${origin.source_id ? ` from ${origin.source_id}` : ""}`;
  return source ?? origin.kind;
}

/** Held while nothing is selected; never shown, saved or applied. */
export function blankPainted(): PaintedContent {
  return { kind: "painted", effect: "", speed: 0, brightness: 0, segments: [] };
}

export function paintedBackgroundBrightness(content: PaintedContent, catalogue: DeviceCatalogue | undefined): number | undefined {
  const painted = catalogue?.painted;
  if (painted?.background_brightness_min === undefined) return undefined;
  return content.background_brightness ?? painted.defaults.background_brightness;
}

function blankPaintedSegments(segmentCount: number): PaintedSegmentDraft[] {
  return Array.from({ length: segmentCount }, () => null);
}

export function blankCustomEffect(
  kind: CustomEffectContent["kind"],
  catalogue: DeviceCatalogue,
  familyOrSegmentCount?: number,
  style?: number,
): CustomEffectContent {
  if (kind === "scene_groups") {
    const spec = sceneGroupsCatalogue(catalogue);
    if (!spec) throw new Error("This light has no scene groups.");
    return { kind, assignments: spec.groups.map(() => null) };
  }
  if (kind === "accumulation") throw new Error("Choose an accumulation template.");
  if (kind === "source_fade" || kind === "section_fade") throw new Error("Choose a fade template.");
  if (kind === "projection") throw new Error("Choose a projection template.");
  if (kind === "gif") {
    if (!catalogue.gif) throw new Error("This light cannot import GIFs.");
    return { kind, frames: [] };
  }
  if (kind === "drawing") {
    if (!catalogue.drawing) throw new Error("This light has no drawing surface.");
    return blankDrawing(catalogue.drawing);
  }
  if (kind === "spatial") {
    const preset = catalogue.spatial?.find(candidate => candidate.motion === catalogue.spatial_start);
    if (!preset) throw new Error("Choose a spatial motion.");
    return structuredClone(preset);
  }
  if (kind === "dual_section") {
    const preset = catalogue.dual_sections?.find(candidate => candidate.id === catalogue.dual_section_start);
    if (!preset) throw new Error("Choose a two-section template.");
    return structuredClone(preset.content);
  }
  if (kind === "painted") {
    const painted = catalogue.painted;
    if (!painted) throw new Error("The device catalogue has no painted effect capability.");
    const segmentCount = familyOrSegmentCount ?? painted.count;
    return {
      kind,
      effect: painted.defaults.effect,
      speed: painted.defaults.speed,
      brightness: painted.defaults.brightness,
      segments: blankPaintedSegments(segmentCount),
      background: cloneRgb(painted.background),
      ...(painted.defaults.background_brightness === undefined ? {} : { background_brightness: painted.defaults.background_brightness }),
    };
  }
  if (kind === "layered") {
    if (!catalogue.layered) throw new Error("The device catalogue has no layered effect capability.");
    return { kind, layers: [cloneLayer(catalogue.layered.default_layer)] };
  }
  if (kind === "grouped") {
    const first = catalogue.palette?.effects.find(effect => effect.family === catalogue.palette!.start_effect && effect.grouped !== false);
    const child = first ? blankCustomEffect("palette", catalogue, first.family) : blankCustomEffect("drawing", catalogue);
    if (child.kind !== "palette" && child.kind !== "drawing") throw new Error("Expected a bulb design.");
    return { kind, groups: [{ bulbs: [], child }] };
  }
  const palette = catalogue.palette;
  if (!palette) throw new Error("The device catalogue has no palette effect capability.");
  if (kind === "palette_combined" && palette.sections?.effects.length) {
    const sections = palette.sections;
    const first = sections.effects.find(effect => effect.family === sections.start_effect)!;
    const speed = first.rate_default;
    const effects = Array.from({ length: palette.multi_max }, () => ({
      family: first.family, style: first.start_style, speed, palette: defaultPalette(palette),
    }));
    return { kind, effects, speed, palette: defaultPalette(palette) };
  }
  const selected = palette.effects.find(effect => effect.family === familyOrSegmentCount)
    ?? palette.effects.find(effect => effect.family === palette.start_effect);
  if (!selected) throw new Error("The device catalogue has no palette effects.");
  const chosenStyle = selected.styles.find(candidate => candidate.style === (style ?? selected.start_style));
  if (!chosenStyle) throw new Error("The device catalogue has no matching style.");
  const pair = { family: selected.family, style: chosenStyle.style };
  const minRate = kind === "palette_combined" ? selected.multi_rate_min : selected.rate_min;
  const speed = Math.max(minRate, Math.min(selected.rate_default, selected.rate_max));
  const bounds = paletteBounds(palette, [pair]);
  const colours = fitPalette(selected.palette_default ?? defaultPalette(palette), bounds, palette.default_palette);
  return kind === "palette_combined"
    ? { kind, effects: [pair], speed, palette: colours }
    : normalisePaletteContent(selected, { kind: "palette", ...pair, speed, palette: colours });
}

type Range = [number, number];
/** What the user changed in one editor session; each section and bulb group keeps its own. */
export interface CarriedChoices {
  speed?: { value: number; range: Range }; palette?: RGB[]; secondary?: RGB[]; parts?: CarriedChoices[];
  music?: { calm?: boolean; automatic?: boolean; colour?: RGB; target?: string };
}

export function carrySpeed(value: number, [min, max]: Range, [low, high]: Range): number {
  const scaled = max > min ? Math.round(low + (value - min) / (max - min) * (high - low)) : value;
  return Math.max(low, Math.min(scaled, high));
}

export function carryColours(colours: RGB[], [min, max]: Range): RGB[] {
  const palette = clonePalette(colours.slice(0, max));
  while (palette.length && palette.length < min) palette.push(cloneRgb(palette[palette.length - 1]));
  return palette;
}

/** Records what differs from the draft's own start; once changed, a value stays carried. */
export function captureChoices(record: CarriedChoices, catalogue: DeviceCatalogue, from: EffectContent | undefined): void {
  const palette = catalogue.palette;
  if (!palette) return;
  if (from?.kind === "painted") {
    const painted = catalogue.painted;
    if (painted && from.speed !== painted.defaults.speed) {
      record.speed = { value: from.speed, range: [painted.speed_min, painted.speed_max] };
    }
    return;
  }
  if (from?.kind !== "palette") return;
  const family = palette.effects.find(effect => effect.family === from.family);
  if (!family?.styles.some(option => option.style === from.style)) return;
  const start = blankCustomEffect("palette", catalogue, from.family, from.style) as PaletteContent;
  // A fixed speed is not the user's choice.
  if (family.rate_min < family.rate_max && (record.speed || from.speed !== start.speed)) {
    record.speed = { value: from.speed, range: [family.rate_min, family.rate_max] };
  }
  if (record.palette || !samePalette(from.palette, start.palette)) record.palette = clonePalette(from.palette);
  if (from.secondary && start.secondary && (record.secondary || !samePalette(from.secondary, start.secondary))) {
    record.secondary = clonePalette(from.secondary);
  }
}

/** The new effect's draft, taking what the user changed on the way there. */
export function carryChoices(
  record: CarriedChoices, catalogue: DeviceCatalogue, from: EffectContent | undefined, to: PaletteContent,
): PaletteContent {
  captureChoices(record, catalogue, from);
  const palette = catalogue.palette!;
  const family = palette.effects.find(effect => effect.family === to.family)!;
  const next = { ...to };
  if (record.speed && family.rate_min < family.rate_max) {
    next.speed = carrySpeed(record.speed.value, record.speed.range, [family.rate_min, family.rate_max]);
  }
  if (record.palette) {
    const bounds = paletteBounds(palette, [to]);
    next.palette = carryColours(record.palette, [bounds.min, bounds.max]);
  }
  const secondary = secondaryBounds(family, next);
  if (record.secondary && secondary) next.secondary = carryColours(record.secondary, secondary);
  return normalisePaletteContent(family, next);
}

function samePalette(left: RGB[], right: RGB[]): boolean {
  return left.length === right.length && left.every((colour, index) => sameRgb(colour, right[index]));
}

function settingHolds(family: DiyEffectFamily, content: PaletteContent, condition?: DiyEffectCondition): boolean {
  if (!condition) return true;
  const value = (content as unknown as Record<string, unknown>)[condition.setting];
  const current = typeof value === "number" ? value : family.settings?.find(setting => setting.name === condition.setting)?.default;
  return current === condition.value;
}

export function visibleSettings(family: DiyEffectFamily | undefined, content: PaletteContent): DiyEffectSetting[] {
  if (!family) return [];
  return (family.settings ?? []).filter(setting =>
    (setting.styles?.includes(content.style) ?? true) && settingHolds(family, content, setting.when)
    && (setting.palette_min === undefined || content.palette.length >= setting.palette_min));
}

export function secondaryBounds(family: DiyEffectFamily | undefined, content: PaletteContent): [number, number] | undefined {
  if (!family?.secondary || !(family.secondary_styles?.includes(content.style) ?? true)) return undefined;
  return settingHolds(family, content, family.secondary_when) ? family.secondary : undefined;
}

export function normalisePaletteContent(family: DiyEffectFamily | undefined, content: PaletteContent): PaletteContent {
  if (!family) return content;
  const next = { ...content } as Record<string, unknown>;
  const shown = new Set(visibleSettings(family, content).map(setting => setting.name));
  for (const setting of family.settings ?? []) if (!shown.has(setting.name)) delete next[setting.name];
  const bounds = secondaryBounds(family, content);
  if (!bounds) delete next.secondary;
  else {
    const defaults = family.secondary_default === "palette" ? content.palette : [family.secondary_default!];
    next.secondary = fitPalette(content.secondary ?? defaults, { min: bounds[0], max: bounds[1] }, defaults);
  }
  return next as unknown as PaletteContent;
}

export function paletteBounds(catalogue: PaletteCatalogue, pairs: EffectPair[]) {
  const families = pairs.map(pair => catalogue.effects.find(effect => effect.family === pair.family));
  return {
    min: Math.max(catalogue.palette_min, ...families.map((family, index) => Math.max(
      family?.palette_min ?? catalogue.palette_min,
      family?.styles.find(option => option.style === pairs[index].style)?.palette_min ?? catalogue.palette_min,
    ))),
    max: Math.min(catalogue.palette_max, ...families.map(family => family?.palette_max ?? catalogue.palette_max)),
  };
}

export function fitPalette(colours: RGB[], bounds: { min: number; max: number }, defaults: RGB[]): RGB[] {
  const palette = clonePalette(colours.slice(0, bounds.max));
  while (palette.length < bounds.min) palette.push(cloneRgb(defaults[palette.length % defaults.length]));
  return palette;
}

function defaultPalette({ default_palette, palette_min, palette_max }: PaletteCatalogue): RGB[] {
  const count = Math.max(palette_min, Math.min(default_palette.length, palette_max));
  return Array.from({ length: count }, (_, index) => cloneRgb(default_palette[index % default_palette.length]));
}

export function uniquePaintedPalette(content: PaintedContent, maximum: number): RGB[] {
  const palette: RGB[] = [];
  for (const colour of content.segments) {
    if (colour && !palette.some(existing => sameRgb(existing, colour))) palette.push(cloneRgb(colour));
    if (palette.length === maximum) break;
  }
  return palette;
}

export function cloneCustomEffect(content: CustomEffectContent): CustomEffectContent {
  if (content.kind === "painted") {
    return {
      ...content,
      ...(content.background ? { background: cloneRgb(content.background) } : {}),
      segments: content.segments.map(colour => colour ? cloneRgb(colour) : null),
    };
  }
  if (content.kind === "scene_groups" || content.kind === "grouped" || content.kind === "palette" || content.kind === "palette_combined" || content.kind === "dual_section" ||
      content.kind === "spatial" || content.kind === "projection" || content.kind === "drawing" || content.kind === "gif") return structuredClone(content);
  if (content.kind === "accumulation" || content.kind === "source_fade" || content.kind === "section_fade") {
    return { ...content, palette: clonePalette(content.palette) };
  }
  return cloneAdvancedContent(content);
}

export function cloneEditableEffect(content: EditableEffectContent): EditableEffectContent {
  if (content.kind === "static_rgb") return structuredClone(content);
  if (isCustomEffectContent(content)) {
    return cloneCustomEffect(content);
  }
  if (content.kind === "scene_layered") return cloneLayeredSceneContent(content);
  if (content.kind === "music") return cloneMusicProfileContent(content);
  return cloneVideoProfileContent(content);
}

export function advancedEditorContent(content: LayeredContent | LayeredSceneContent): LayeredContent {
  return content.kind === "layered" ? content : { kind: "layered", preset_id: undefined, layers: content.layers };
}

export function updateAdvancedEditorContent(
  current: LayeredContent | LayeredSceneContent,
  edited: LayeredContent,
): LayeredContent | LayeredSceneContent {
  return current.kind === "layered"
    ? cloneAdvancedContent(edited)
    : { ...cloneLayeredSceneContent(current), layers: cloneAdvancedContent(edited).layers, speed_index: null };
}

const singleLayerKinds = ["painted", "palette", "accumulation", "dual_section", "source_fade", "section_fade", "spatial"];
const customKinds = [...singleLayerKinds, "palette_combined", "grouped", "scene_groups", "layered", "projection", "drawing", "gif"];

export function isCustomEffectContent(content: unknown): content is CustomEffectContent {
  return typeof content === "object" && content !== null && "kind" in content &&
    customKinds.includes(String(content.kind));
}

export function isEditableEffectContent(content: unknown): content is EditableEffectContent {
  return isCustomEffectContent(content) || (typeof content === "object" && content !== null && "kind" in content &&
    ["static_rgb", "music", "video", "scene_layered"].includes(String(content.kind)));
}

export function isAdvancedEditableContent(content: EffectContent): content is LayeredContent | LayeredSceneContent {
  return content.kind === "layered" || content.kind === "scene_layered";
}

export function editableLayerLabels(content: EffectContent): number[] | undefined {
  if (content.kind === "layered" && content.template) return undefined;
  return isAdvancedEditableContent(content) ? advancedLayerLabels(advancedEditorContent(content)) : undefined;
}

export function serialiseEditable(name: string, content: EditableEffectContent): string {
  return JSON.stringify({ name: name.trim(), content, layer_labels: editableLayerLabels(content) });
}

export function customKindLabel(kind: unknown): string {
  return ({
    static_rgb: "Canvas",
    painted: "Paint",
    palette: "Single",
    palette_combined: "Multi",
    grouped: "Canvas",
    scene_groups: "Scene groups",
    layered: "Advanced",
    accumulation: "Accumulation",
    dual_section: "Two sections",
    spatial: "Spatial",
    projection: "Projection",
    drawing: "Canvas",
    gif: "GIF",
    source_fade: "Source fade",
    section_fade: "Section fade",
    scene_layered: "Scene",
    music: "Music",
    video: "Video",
  } as Record<string, string>)[String(kind)] ?? "Custom";
}

function customEffectCategoryForKind(kind: unknown): CustomEffectCategory {
  if (kind === "static_rgb" || kind === "drawing" || kind === "grouped") return "static";
  if (singleLayerKinds.includes(String(kind))) return "single-layer";
  if (kind === "palette_combined" || kind === "scene_groups") return "multi-layer";
  if (kind === "music") return "music";
  if (kind === "layered" || kind === "scene_layered" || kind === "projection" || kind === "gif") return "advanced";
  return "my-effects";
}

export function isMyEffectKind(kind: string): boolean {
  return kind === "static_rgb" || kind === "music" || customKinds.includes(kind);
}

export function customEffectCategoryForItem(
  item: LibraryItem | LibrarySummary,
): Exclude<CustomEffectCategory, "all" | "my-effects"> {
  if ("content" in item && item.content.kind === "projection") return item.content.mode === "advanced" ? "advanced" : "single-layer";
  return customEffectCategoryForKind("content" in item ? item.content.kind : item.kind) as Exclude<
    CustomEffectCategory, "all" | "my-effects"
  >;
}

export function sameLibraryItemVersion(left: LibraryItem | undefined, right: LibraryItem | undefined): boolean {
  return left?.id === right?.id && left?.version === right?.version;
}

export function libraryItemSyncResult(
  current: Pick<LibraryItem, "id" | "version"> | undefined,
  summaries: readonly LibrarySummary[],
  dirty: boolean,
  deletingItemId?: string,
): LibraryItemSyncResult {
  if (!current) return { action: "none" };
  const summary = summaries.find(item => item.id === current.id);
  if (!summary) return { action: deletingItemId === current.id ? "none" : "removed" };
  if (summary.version === current.version) return { action: "none" };
  return dirty ? { action: "conflict", summary } : { action: "reload", summary };
}

export function upsertSummary(summaries: LibrarySnapshot["items"], item: LibraryItem): LibrarySnapshot["items"] {
  const template = (item.content as { template?: import("./types").SceneRef }).template;
  return [
    ...summaries.filter(summary => summary.id !== item.id),
    {
      id: item.id,
      version: item.version,
      updated_at: item.updated_at,
      name: item.name,
      kind: item.content.kind,
      ...(item.content.kind === "grouped" ? { design_ids: item.content.groups.flatMap(group => group.design_id ?? []) } : {}),
      content_hash: item.content_hash,
      origin: item.origin,
      ...(template ? { template } : {}),
    },
  ].sort((left, right) => left.name.localeCompare(right.name));
}
