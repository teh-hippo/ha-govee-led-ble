import {
  customEffectCategoryForItem,
  isMyEffectKind,
  type CustomEffectCategory,
  type NewEffectKind,
} from "./effect-editor-model";
import type { CustomEffectKind, DeviceCapabilities, LibrarySummary, ModelEffectCatalogue } from "./types";
import { compareLabels } from "./ui-utils";

export interface CustomEffectListContext {
  compatibilities?: DeviceCapabilities["effect_compatibilities"];
  catalogue?: ModelEffectCatalogue;
  libraryItems: LibrarySummary[];
}
export type CustomEffectListEntry =
  | { kind: "paint"; key: string; label: string; category: "single-layer" }
  | { kind: "saved"; key: string; label: string; category: Exclude<CustomEffectCategory, "all">; item: LibrarySummary }
  | { kind: "preset"; key: string; label: string; category: "single-layer" | "multi-layer" | "advanced" }
  | { kind: "single"; key: string; label: string; category: "single-layer"; family: number; variant: number }
  | { kind: "music"; key: string; label: string; category: "music"; mode: string };

export function buildCustomEffectEntries(context: CustomEffectListContext, category: CustomEffectCategory): CustomEffectListEntry[] {
  const catalogue = context.catalogue;
  const entries: CustomEffectListEntry[] = [
    ...(catalogue?.layered?.templates.map(template => ({
      kind: "preset" as const,
      key: template.id,
      label: template.label,
      category: template.category === "multi-layer" ? "multi-layer" as const :
        template.category === "advanced" ? "advanced" as const : "single-layer" as const,
    })).filter(entry => entry.category === "advanced" || entry.category === "single-layer" || entry.category === "multi-layer") ?? []),
    ...(catalogue?.painted?.effects.length ? [{ kind: "paint" as const, key: "template:paint", label: "Paint", category: "single-layer" as const }] : []),
    ...(catalogue?.palette?.effects.map(effect => ({
      kind: "single" as const,
      key: `template:single:${effect.family}:${effect.variations[0].variant}`,
      label: effect.label,
      category: "single-layer" as const,
      family: effect.family,
      variant: effect.variations[0].variant,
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

export function libraryItemAvailable(context: CustomEffectListContext, item: LibrarySummary): boolean {
  const compatibility = context.compatibilities?.[item.id];
  return compatibility?.version === item.version && compatibility.state === "compatible";
}

export function customEffectCategoryAvailable(context: CustomEffectListContext, category: CustomEffectCategory): boolean {
  if (category === "static") return context.catalogue?.custom_kinds.includes("static_rgb") === true;
  if (category === "music") return Boolean(context.catalogue?.music?.modes.length);
  if (category === "all") return Boolean(context.catalogue &&
    (context.catalogue.painted?.effects.length || context.catalogue.palette?.effects.length ||
      context.catalogue.music?.modes.length || context.catalogue.layered?.templates.length ||
      context.catalogue.custom_kinds.includes("layered")));
  if (category === "single-layer") {
    return Boolean(context.catalogue?.painted?.effects.length || context.catalogue?.palette?.effects.length);
  }
  if (category === "multi-layer") return context.catalogue?.custom_kinds.includes("palette_combined") === true;
  if (category === "advanced") return context.catalogue?.custom_kinds.includes("layered") === true;
  return false;
}

export function customEffectKindAvailable(context: CustomEffectListContext, kind: string): boolean {
  const catalogue = context.catalogue;
  if (!catalogue) return false;
  if (kind === "music") return Boolean(catalogue.music?.modes.length);
  if (kind === "video") return Boolean(catalogue.video?.modes.length);
  return catalogue.custom_kinds.includes(kind as CustomEffectKind);
}

export function newEffectKindForCategory(
  context: CustomEffectListContext,
  category: CustomEffectCategory,
): NewEffectKind | undefined {
  if (category === "static") return customEffectKindAvailable(context, "static_rgb") ? "static_rgb" : undefined;
  if (category === "single-layer") {
    if (customEffectKindAvailable(context, "palette")) return "palette";
    return customEffectKindAvailable(context, "painted") ? "painted" : undefined;
  }
  if (category === "multi-layer") return customEffectKindAvailable(context, "palette_combined") ? "palette_combined" : undefined;
  if (category === "advanced") return customEffectKindAvailable(context, "layered") ? "layered" : undefined;
  return undefined;
}

function customEffectEntryAvailable(context: CustomEffectListContext, entry: CustomEffectListEntry): boolean {
  if (entry.kind === "saved") return libraryItemAvailable(context, entry.item);
  if (entry.kind === "music") return customEffectKindAvailable(context, "music");
  if (entry.kind === "paint") return customEffectKindAvailable(context, "painted");
  if (entry.kind === "single") return customEffectKindAvailable(context, "palette");
  return customEffectCategoryAvailable(context, entry.category);
}
