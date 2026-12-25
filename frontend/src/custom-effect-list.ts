import {
  customEffectCategoryForItem,
  isMyEffectKind,
  type CustomEffectCategory,
  type NewEffectKind,
} from "./effect-editor-model";
import type { CustomEffectKind, DeviceCapabilities, LibrarySummary, ModelEffectCatalogue, SpatialContent } from "./types";
import { compareLabels } from "./ui-utils";
import { projectionLabel, type ProjectionContent } from "./projection-editor";
import { sceneGroupsCatalogue } from "./scene-groups-editor";

export const SINGLE_TEMPLATE_PREFIX = "template:single:";
export const SCENE_GROUPS_ENTRY = "draft:scene-groups";

export function singleTemplateId(family: number, variant: number): string {
  return `${SINGLE_TEMPLATE_PREFIX}${family}:${variant}`;
}

export interface CustomEffectListContext {
  compatibilities?: DeviceCapabilities["effect_compatibilities"];
  catalogue?: ModelEffectCatalogue;
  libraryItems: LibrarySummary[];
}
export type CustomEffectListEntry =
  | { kind: "drawing"; key: string; label: string; category: "static" | "advanced" }
  | { kind: "grouped"; key: string; label: string; category: "static" }
  | { kind: "scene_groups"; key: string; label: string; category: "multi-layer" }
  | { kind: "projection"; key: string; label: string; category: "single-layer" | "advanced"; preset: ProjectionContent }
  | { kind: "paint"; key: string; label: string; category: "single-layer" }
  | { kind: "spatial"; key: string; label: string; category: "single-layer" | "advanced"; motion: SpatialContent["motion"] }
  | { kind: "saved"; key: string; label: string; category: Exclude<CustomEffectCategory, "all">; item: LibrarySummary }
  | { kind: "preset"; key: string; label: string; category: "single-layer" | "multi-layer" | "advanced" }
  | { kind: "single"; key: string; label: string; category: "single-layer"; family: number; variant: number }
  | { kind: "sized_palette"; key: string; label: string; category: "single-layer"; family: number; variant: number }
  | { kind: "music"; key: string; label: string; category: "music"; mode: string };

function spatialCategory(context: CustomEffectListContext, motion: string) {
  return context.catalogue?.spatial_controls?.[motion]?.advanced ? "advanced" as const : "single-layer" as const;
}

export function buildCustomEffectEntries(context: CustomEffectListContext, category: CustomEffectCategory): CustomEffectListEntry[] {
  const catalogue = context.catalogue;
  const entries: CustomEffectListEntry[] = [
    { kind: "drawing", key: "draft:drawing:static", label: "Draw on grid", category: "static" },
    { kind: "drawing", key: "draft:drawing:advanced", label: "Canvas layers and frames", category: "advanced" },
    { kind: "grouped", key: "draft:grouped", label: "Effect per bulb", category: "static" },
    { kind: "scene_groups", key: SCENE_GROUPS_ENTRY, label: "New scene composition", category: "multi-layer" },
    ...catalogue?.projection?.map(preset => ({
      kind: "projection" as const, preset, label: projectionLabel(preset),
      key: preset.mode === "advanced" ? "draft:projection:advanced" : `draft:projection:${preset.motion}:${preset.variant}`,
      category: preset.mode === "advanced" ? "advanced" as const : "single-layer" as const,
    })) ?? [],
    ...Array.from(new Set(catalogue?.spatial?.map(option => option.motion)), motion => ({
      kind: "spatial" as const, key: `draft:spatial:${motion}`, category: spatialCategory(context, motion), motion,
      label: motion[0].toUpperCase() + motion.slice(1).replace("_", " "),
    })),
    ...[...catalogue?.accumulation ?? [], ...catalogue?.dual_sections ?? [], ...catalogue?.fades ?? []].map(template => ({
      kind: "preset" as const, key: template.id, label: template.label, category: "single-layer" as const,
    })),
    ...(catalogue?.layered?.templates.map(template => ({
      kind: "preset" as const,
      key: template.id,
      label: template.label,
      category: template.category === "multi-layer" ? "multi-layer" as const :
        template.category === "advanced" ? "advanced" as const : "single-layer" as const,
    })) ?? []),
    ...(catalogue?.painted?.effects.length ? [{ kind: "paint" as const, key: "template:paint", label: "Paint", category: "single-layer" as const }] : []),
    ...(catalogue?.palette?.effects.map(effect => ({
      kind: "single" as const,
      key: singleTemplateId(effect.family, effect.variations[0].variant),
      label: effect.label,
      category: "single-layer" as const,
      family: effect.family,
      variant: effect.variations[0].variant,
    })) ?? []),
    ...(catalogue?.sized_palette?.variants.map(variant => ({
      kind: "sized_palette" as const,
      key: `draft:sized-palette:${variant.family}:${variant.variant}`,
      label: variant.label,
      category: "single-layer" as const,
      family: variant.family,
      variant: variant.variant,
    })) ?? []),
    ...(catalogue?.music?.modes.map(mode => ({
      kind: "music" as const,
      key: `template:music:${mode.id}`,
      label: mode.label,
      category: "music" as const,
      mode: mode.id,
    })) ?? []),
    ...context.libraryItems.filter(item => isMyEffectKind(item.kind)).map(item => ({
      kind: "saved" as const,
      key: `saved:${item.id}`,
      label: item.name,
      category: customEffectCategoryForItem(item),
      item,
    })),
  ];
  return entries.filter(entry => customEffectEntryAvailable(context, entry) &&
    (category === "all" || (category === "my-effects" && entry.kind === "saved") || entry.category === category))
    .sort((left, right) => compareLabels(left.label, right.label));
}

export function libraryItemAvailable(context: CustomEffectListContext, item: Pick<LibrarySummary, "id" | "version" | "kind">): boolean {
  if (item.kind === "scene_groups" && !sceneGroupsCatalogue(context.catalogue)) return false;
  const compatibility = context.compatibilities?.[item.id];
  return compatibility?.version === item.version && compatibility.state === "compatible";
}

export function customEffectCategoryAvailable(context: CustomEffectListContext, category: CustomEffectCategory): boolean {
  if ((category === "static" || category === "advanced" || category === "all") && customEffectKindAvailable(context, "drawing")) return true;
  if (customEffectKindAvailable(context, "projection") && context.catalogue?.projection?.some(preset =>
    category === "all" || category === (preset.mode === "advanced" ? "advanced" : "single-layer"))) return true;
  if (customEffectKindAvailable(context, "spatial") && context.catalogue?.spatial?.some(preset =>
    category === "all" || category === spatialCategory(context, preset.motion))) return true;
  if (category === "static") return context.catalogue?.custom_kinds.includes("static_rgb") === true;
  if (category === "music") return Boolean(context.catalogue?.music?.modes.length);
  if (category === "all") return customEffectKindAvailable(context, "scene_groups") || Boolean(context.catalogue &&
    (context.catalogue.painted?.effects.length || context.catalogue.palette?.effects.length ||
      context.catalogue.music?.modes.length || context.catalogue.layered?.templates.length || context.catalogue.accumulation?.length ||
      context.catalogue.sized_palette?.variants.length || context.catalogue.dual_sections?.length || context.catalogue.fades?.length ||
      context.catalogue.custom_kinds.includes("layered")));
  if (category === "single-layer") {
    return Boolean(context.catalogue?.painted?.effects.length || context.catalogue?.palette?.effects.length ||
      context.catalogue?.accumulation?.length || context.catalogue?.sized_palette?.variants.length || context.catalogue?.dual_sections?.length || context.catalogue?.fades?.length);
  }
  if (category === "multi-layer") {
    return ["palette_combined", "scene_groups"].some(kind => customEffectKindAvailable(context, kind));
  }
  if (category === "advanced") return context.catalogue?.custom_kinds.includes("layered") === true;
  return false;
}

export function customEffectKindAvailable(context: CustomEffectListContext, kind: string): boolean {
  const catalogue = context.catalogue;
  if (!catalogue) return false;
  if (kind === "scene_groups") return sceneGroupsCatalogue(catalogue) !== undefined;
  if (kind === "drawing" && !catalogue.drawing) return false;
  if (kind === "projection" && !catalogue.projection?.length) return false;
  if (kind === "spatial" && !catalogue.spatial?.length) return false;
  if (kind === "music") return Boolean(catalogue.music?.modes.length);
  if (kind === "video") return Boolean(catalogue.video?.modes.length);
  return catalogue.custom_kinds.includes(kind as CustomEffectKind);
}

/** A light that draws inside each bulb sets its still colours there too, so its Canvas edits bulbs rather than the whole string. */
function drawsBulbs(context: CustomEffectListContext): boolean {
  return typeof context.catalogue?.drawing?.cells === "number";
}

export function newEffectKindForCategory(
  context: CustomEffectListContext,
  category: CustomEffectCategory,
): NewEffectKind | undefined {
  if (category === "static" && drawsBulbs(context) && customEffectKindAvailable(context, "grouped")) return "grouped";
  if (category === "static") return customEffectKindAvailable(context, "static_rgb") ? "static_rgb" : undefined;
  if (category === "single-layer") {
    if (customEffectKindAvailable(context, "palette")) return "palette";
    if (customEffectKindAvailable(context, "sized_palette")) return "sized_palette";
    if (customEffectKindAvailable(context, "dual_section")) return "dual_section";
    if (customEffectKindAvailable(context, "spatial")) return "spatial";
    return customEffectKindAvailable(context, "painted") ? "painted" : undefined;
  }
  if (category === "multi-layer") return customEffectKindAvailable(context, "palette_combined") ? "palette_combined" : undefined;
  if (category === "advanced") return customEffectKindAvailable(context, "layered") ? "layered" : undefined;
  return undefined;
}

function customEffectEntryAvailable(context: CustomEffectListContext, entry: CustomEffectListEntry): boolean {
  if (entry.kind === "saved") return !(entry.item.kind === "drawing" && drawsBulbs(context)) && libraryItemAvailable(context, entry.item);
  if (entry.kind === "drawing") return !drawsBulbs(context) && customEffectKindAvailable(context, "drawing");
  if (entry.kind === "grouped") return !drawsBulbs(context) && customEffectKindAvailable(context, "grouped");
  if (entry.kind === "scene_groups") return customEffectKindAvailable(context, "scene_groups");
  if (entry.kind === "projection") return customEffectKindAvailable(context, "projection");
  if (entry.kind === "spatial") return customEffectKindAvailable(context, "spatial");
  if (entry.kind === "music") return customEffectKindAvailable(context, "music");
  if (entry.kind === "paint") return customEffectKindAvailable(context, "painted");
  if (entry.kind === "single") return customEffectKindAvailable(context, "palette");
  if (entry.kind === "sized_palette") return customEffectKindAvailable(context, "sized_palette");
  return customEffectCategoryAvailable(context, entry.category);
}
