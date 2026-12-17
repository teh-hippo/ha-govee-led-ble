import type {
  DeviceCapabilities,
  EffectUserState,
  LibrarySummary,
  ModelEffectCatalogue,
} from "./types";
import type { CustomEffectCategory } from "./effect-editor-model";

const PANEL_PATH = "/ha-govee-led-ble";
const DEVICE_ROUTE = `${PANEL_PATH}/editor`;
const CATEGORY_LABELS: Readonly<Record<CustomEffectCategory, string>> = {
  static: "Canvas",
  all: "All",
  "my-effects": "My Effects",
  "multi-layer": "Multi-Layered",
  music: "Reactive",
  "single-layer": "Effects",
  advanced: "Advanced",
};
const CATEGORY_DISPLAY_ORDER: readonly CustomEffectCategory[] = [
  "single-layer", "static", "multi-layer", "music", "advanced",
];

export function customEffectCategoryLabel(category: CustomEffectCategory): string {
  return CATEGORY_LABELS[category];
}

export function customEffectCategories(available: (category: CustomEffectCategory) => boolean) {
  return CATEGORY_DISPLAY_ORDER.filter(available).map(category => ({ category, label: customEffectCategoryLabel(category) }));
}

export type StudioSection = "video" | "scenes" | "custom";
export interface StudioNavigationItem {
  section: StudioSection;
  label: string;
  category?: CustomEffectCategory;
}
export type ActiveStudioContext =
  | { kind: "saved"; item: LibrarySummary }
  | { kind: "root" };

export interface VideoCatalogueTemplate {
  id: string;
  label: string;
  category: "video";
  mode: string;
}

export function videoCatalogueTemplates(
  catalogue: ModelEffectCatalogue | undefined,
): VideoCatalogueTemplate[] {
  if (!catalogue?.video) return [];
  return catalogue.video.modes.map(mode => ({
    id: `template:video:${mode.id}`,
    label: mode.label,
    category: "video",
    mode: mode.id,
  }));
}

export function videoCatalogueTemplate(
  catalogue: ModelEffectCatalogue | undefined,
  mode: string,
): VideoCatalogueTemplate | undefined {
  return videoCatalogueTemplates(catalogue).find(template => template.mode === mode);
}

export function deviceIdFromEditorPath(pathname: string): string | undefined {
  const match = pathname.match(/^\/ha-govee-led-ble\/editor\/([^/]+)\/?$/);
  if (!match?.[1]) {
    return undefined;
  }
  try {
    return decodeURIComponent(match[1]);
  } catch {
    return undefined;
  }
}

export function editorDevicePath(deviceId: string): string {
  return `${DEVICE_ROUTE}/${encodeURIComponent(deviceId)}`;
}

export function synchroniseDeviceSelect(
  select: Pick<HTMLSelectElement, "value">,
  selectedDeviceId: string | undefined,
): void {
  select.value = selectedDeviceId ?? "";
}

export function studioNavigationItems(
  scenesAvailable: boolean,
  videoAvailable: boolean,
  customCategories: readonly {
    category: CustomEffectCategory;
    label: string;
  }[],
): StudioNavigationItem[] {
  return [
    ...(videoAvailable
      ? [{ section: "video" as const, label: "Video" }]
      : []),
    ...(scenesAvailable
      ? [{ section: "scenes" as const, label: "Scenes" }]
      : []),
    ...customCategories.map(({ category, label }) => ({
      section: "custom" as const,
      category,
      label,
    })),
  ];
}

export function initialDeviceId(
  pathname: string,
  devices: readonly DeviceCapabilities[],
  rememberedDeviceId?: string | null,
): string | undefined {
  const linkedDeviceId = deviceIdFromEditorPath(pathname);
  if (linkedDeviceId !== undefined) {
    return linkedDeviceId;
  }
  if (
    rememberedDeviceId &&
    devices.some((device) => device.config_entry_id === rememberedDeviceId)
  ) {
    return rememberedDeviceId;
  }
  return devices[0]?.config_entry_id;
}

export function rememberedStudioSection(
  navigation: EffectUserState["navigation"],
  available: {
    scenes: boolean;
    custom: boolean;
    video: boolean;
  },
): StudioSection {
  const section = navigation.section;
  if (section === "video" && available.video) {
    return section;
  }
  if (section === "scenes" && available.scenes) {
    return section;
  }
  if (section === "custom" && available.custom) {
    return section;
  }
  return available.custom ? "custom" : available.video ? "video" : "scenes";
}

export function activeStudioContext(
  device: DeviceCapabilities | undefined,
  items: readonly LibrarySummary[],
  itemAvailable: (item: LibrarySummary) => boolean,
): ActiveStudioContext {
  const hint = device?.active_state?.active_effect;
  if (
    hint?.source_kind === "saved_effect" &&
    hint.item_id &&
    hint.confidence === "activation_match"
  ) {
    const item = items.find(
      (candidate) =>
        candidate.id === hint.item_id &&
        candidate.version === hint.item_version &&
        candidate.content_hash === hint.content_hash &&
        itemAvailable(candidate),
    );
    if (item) {
      return { kind: "saved", item };
    }
  }
  return { kind: "root" };
}
