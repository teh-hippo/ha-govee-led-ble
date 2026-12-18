import { blankDrawing } from "./drawing-model";
import {
  advancedLayerLabels,
  cloneLayer,
  cloneAdvancedContent,
  cloneLayeredSceneContent,
  installAdvancedLayerLabels,
} from "./advanced-effect-model";
import { cloneMusicProfileContent, cloneVideoProfileContent } from "./profile-model";
import { sceneGroupsCatalogue } from "./scene-groups-editor";
import type {
  CustomEffectContent,
  DeviceCatalogue,
  EffectContent,
  LayeredContent,
  LayeredSceneContent,
  LibraryItem,
  LibrarySnapshot,
  LibrarySummary,
  ModelEffectCatalogue,
  MusicProfileContent,
  PaintedContent,
  PaletteCatalogue,
  EffectPair,
  RGB,
  SizedPaletteContent,
  SizedPaletteVariant,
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
export const PAINTED_SEGMENT_COUNT = 15;
export const EDITOR_EXTENSION_KEY = "ha_govee_led_ble.editor";
export type PaintedSegmentDraft = PaintedContent["segments"][number];

export function reactiveParameterValueText(parameter: string, value: number): string | undefined {
  return ["point", "key_count", "segment_count"].includes(parameter) ? String(value) : undefined;
}

export function effectOriginDescription(origin: LibraryItem["origin"] | undefined, sourceName?: string): string | undefined {
  const source = sourceName?.trim();
  if (!origin) return source ? `Catalogue: ${source}` : undefined;
  if (origin.kind === "authored") return source ? `Based on ${source}` : undefined;
  if (origin.kind === "catalogue_template") return `Catalogue: ${source ?? origin.source_id ?? "template"}`;
  if (origin.kind === "imported") return `Imported${origin.source_id ? ` from ${origin.source_id}` : ""}`;
  return source ?? origin.kind;
}

export function blankPainted(segmentCount = PAINTED_SEGMENT_COUNT): PaintedContent {
  return {
    kind: "painted",
    effect: "clockwise",
    speed: 50,
    brightness: 100,
    segments: blankPaintedSegments(segmentCount),
  };
}

export function blankPaintedSegments(segmentCount = PAINTED_SEGMENT_COUNT): PaintedSegmentDraft[] {
  return Array.from({ length: segmentCount }, () => null);
}

export function blankCustomEffect(
  kind: CustomEffectContent["kind"],
  catalogue: DeviceCatalogue,
  familyOrSegmentCount?: number,
  variant?: number,
): CustomEffectContent {
  if (kind === "scene_groups") {
    const spec = sceneGroupsCatalogue(catalogue);
    if (!spec) throw new Error("This light has no scene groups.");
    return { kind, assignments: spec.groups.map(() => null) };
  }
  if (kind === "accumulation") throw new Error("Choose an accumulation template.");
  if (kind === "source_fade" || kind === "section_fade") throw new Error("Choose a fade template.");
  if (kind === "projection") throw new Error("Choose a projection template.");
  if (kind === "drawing") {
    if (!catalogue.drawing) throw new Error("This light has no drawing surface.");
    return blankDrawing(catalogue.drawing);
  }
  if (kind === "spatial") {
    const preset = catalogue.spatial?.[0];
    if (!preset) throw new Error("Choose a spatial motion.");
    return structuredClone(preset);
  }
  if (kind === "dual_section") {
    const preset = catalogue.dual_sections?.[0];
    if (!preset) throw new Error("Choose a two-section template.");
    return structuredClone(preset.content);
  }
  if (kind === "sized_palette") {
    const sized = catalogue.sized_palette;
    const selected = familyOrSegmentCount === undefined && variant === undefined ? sized?.variants[0] :
      sized?.variants.find(option => option.family === familyOrSegmentCount && option.variant === variant);
    if (!sized || !selected) throw new Error("The device catalogue has no sized palette variants.");
    return selectSizedPaletteVariant({
      kind, family: selected.family, variant: selected.variant, speed: sized.default_speed,
      palette: defaultPalette(catalogue),
    }, selected, sized.palette_max);
  }
  if (kind === "painted") {
    const segmentCount = familyOrSegmentCount ?? PAINTED_SEGMENT_COUNT;
    const painted = catalogue.painted;
    if (!painted) throw new Error("The device catalogue has no painted effect capability.");
    return {
      kind,
      effect: painted.defaults.effect,
      speed: painted.defaults.speed,
      brightness: painted.defaults.brightness,
      segments: blankPaintedSegments(segmentCount),
      background: cloneRgb(painted.background),
      addressing: painted.addressing,
    };
  }
  if (kind === "layered") {
    if (!catalogue.layered) throw new Error("The device catalogue has no layered effect capability.");
    return { kind, layers: [cloneLayer(catalogue.layered.default_layer)] };
  }
  const palette = catalogue.palette;
  if (!palette) throw new Error("The device catalogue has no palette effect capability.");
  if (kind === "grouped") {
    const child = blankCustomEffect("palette", catalogue);
    if (child.kind !== "palette") throw new Error("Expected a bulb palette.");
    return { kind, groups: [{ bulbs: [1], child }] };
  }
  if (kind === "palette_combined" && palette.section_effects?.length) {
    const first = palette.section_effects[0];
    const effects = Array.from({ length: palette.multi_max }, () => ({
      family: first.family, variant: first.variations[0].variant, speed: 50, palette: defaultPalette(catalogue),
    }));
    return { kind, effects, speed: 50, palette: defaultPalette(catalogue) };
  }
  const selected = palette.effects.find(effect => effect.family === familyOrSegmentCount) ?? palette.effects[0];
  if (!selected) throw new Error("The device catalogue has no palette effects.");
  const chosenVariant = variant === undefined
    ? selected.variations[0]
    : selected.variations.find(candidate => candidate.variant === variant);
  if (!chosenVariant) throw new Error("The device catalogue has no matching variation.");
  const pair = { family: selected.family, variant: chosenVariant.variant };
  const minRate = kind === "palette_combined" ? selected.multi_rate_min : selected.rate_min;
  const speed = Math.max(minRate, Math.min(selected.rate_default ?? 50, selected.rate_max));
  const bounds = paletteBounds(palette, [pair]);
  const colours = fitPalette(defaultPalette(catalogue), bounds, palette.default_palette);
  return kind === "palette_combined"
    ? { kind, effects: [pair], speed, palette: colours }
    : { kind, ...pair, speed, palette: colours, ...secondaryPalette(selected.secondary, colours, selected.secondary_default) };
}

export function secondaryPalette(bounds: [number, number] | undefined, palette: RGB[], initial?: RGB): { secondary?: RGB[] } {
  if (!bounds) return {};
  return { secondary: bounds[1] === 1 ? [cloneRgb(initial ?? [1, 1, 1])] : clonePalette(palette.slice(0, bounds[1])) };
}

export function paletteBounds(catalogue: PaletteCatalogue, pairs: EffectPair[]) {
  const families = pairs.map(pair => catalogue.effects.find(effect => effect.family === pair.family));
  return {
    min: Math.max(catalogue.palette_min, ...families.map((family, index) => Math.max(
      family?.palette_min ?? catalogue.palette_min,
      family?.variations.find(style => style.variant === pairs[index].variant)?.palette_min ?? catalogue.palette_min,
    ))),
    max: Math.min(catalogue.palette_max, ...families.map(family => family?.palette_max ?? catalogue.palette_max)),
  };
}

export function fitPalette(colours: RGB[], bounds: { min: number; max: number }, defaults: RGB[]): RGB[] {
  const palette = clonePalette(colours.slice(0, bounds.max));
  while (palette.length < bounds.min) palette.push(cloneRgb(defaults[palette.length % defaults.length]));
  return palette;
}

export function selectSizedPaletteVariant(
  content: SizedPaletteContent, variant: SizedPaletteVariant, paletteMax: number,
): SizedPaletteContent {
  const palette = fitPalette(content.palette, { min: variant.palette_min, max: paletteMax }, defaultPalette());
  const { direction, ...body } = content;
  const nextDirection = direction !== undefined && variant.directions.includes(direction) ? direction : variant.directions[0];
  return {
    ...body, family: variant.family, variant: variant.variant, palette,
    ...(nextDirection === undefined ? {} : { direction: nextDirection }),
  };
}

export function defaultPalette(catalogue?: ModelEffectCatalogue): RGB[] {
  if (catalogue?.palette) {
    const palette = catalogue.palette;
    const count = Math.max(palette.palette_min, Math.min(
      palette.default_palette.length,
      palette.palette_max,
    ));
    return Array.from({ length: count }, (_, index) =>
      cloneRgb(palette.default_palette[index % palette.default_palette.length]));
  }
  const colours: RGB[] = [
    [255, 0, 0],
    [255, 127, 0],
    [255, 255, 0],
    [0, 255, 0],
    [0, 0, 255],
    [0, 255, 255],
    [139, 0, 255],
  ];
  const count = colours.length;
  return Array.from({ length: count }, (_, index) => cloneRgb(colours[index % colours.length]));
}

export function uniquePaintedPalette(content: PaintedContent): RGB[] {
  const palette: RGB[] = [];
  for (const colour of content.segments) {
    if (colour && !palette.some(existing => sameRgb(existing, colour))) palette.push(cloneRgb(colour));
    if (palette.length === 8) break;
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
      content.kind === "spatial" || content.kind === "projection" || content.kind === "drawing") return structuredClone(content);
  if (content.kind === "accumulation" || content.kind === "sized_palette" || content.kind === "source_fade" || content.kind === "section_fade") {
    return { ...content, palette: clonePalette(content.palette) };
  }
  return cloneAdvancedContent(content);
}

export function cloneEditableEffect(content: EditableEffectContent): EditableEffectContent {
  if (content.kind === "static_rgb") return { ...content, segments: content.segments.map(colour => colour ? cloneRgb(colour) : null) };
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

const singleLayerKinds = ["painted", "palette", "accumulation", "sized_palette", "dual_section", "source_fade", "section_fade", "spatial"];
const customKinds = [...singleLayerKinds, "palette_combined", "grouped", "scene_groups", "layered", "projection", "drawing"];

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
  if (content.kind === "layered" && content.grouped) return undefined;
  return isAdvancedEditableContent(content) ? advancedLayerLabels(advancedEditorContent(content)) : undefined;
}

export function installLibraryItemEditorMetadata(item: LibraryItem): LibraryItem {
  if (!isAdvancedEditableContent(item.content)) return item;
  const extension = item.extensions[EDITOR_EXTENSION_KEY];
  const labels = typeof extension === "object" && extension !== null && !Array.isArray(extension)
    ? (extension as Record<string, unknown>).layer_labels
    : undefined;
  installAdvancedLayerLabels(advancedEditorContent(item.content), labels);
  return item;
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
    grouped: "Bulb groups",
    scene_groups: "Scene groups",
    layered: "Advanced",
    accumulation: "Accumulation",
    sized_palette: "Palette",
    dual_section: "Two sections",
    spatial: "Spatial",
    projection: "Projection",
    drawing: "Canvas",
    source_fade: "Source fade",
    section_fade: "Section fade",
    scene_layered: "Scene",
    music: "Music",
    video: "Video",
  } as Record<string, string>)[String(kind)] ?? "Custom";
}

export function customEffectCategoryForKind(kind: unknown): CustomEffectCategory {
  if (kind === "static_rgb" || kind === "drawing") return "static";
  if (singleLayerKinds.includes(String(kind))) return "single-layer";
  if (kind === "palette_combined" || kind === "grouped" || kind === "scene_groups") return "multi-layer";
  if (kind === "music") return "music";
  if (kind === "layered" || kind === "scene_layered" || kind === "projection") return "advanced";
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
      content_hash: item.content_hash,
      origin: item.origin,
      ...(template ? { template } : {}),
    },
  ].sort((left, right) => left.name.localeCompare(right.name));
}
