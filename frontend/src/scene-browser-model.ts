import { cloneLayeredSceneContent } from "./advanced-effect-model";
import type { SegmentedControlOption } from "./segmented-control";
import type {
  BuiltinSceneContent,
  DeviceCapabilities,
  LayeredSceneContent,
  NativeSceneContent,
  LibraryItem,
  LibrarySummary,
  PaletteSceneContent,
  RGB,
  SceneCatalogue,
  SceneSummary,
} from "./types";
import { clonePalette, compareLabels } from "./ui-utils";

export type CategorySelection = "all" | "custom" | number;
export type SceneContent = BuiltinSceneContent | PaletteSceneContent | LayeredSceneContent | NativeSceneContent;
export type SceneListEntry =
  | { kind: "custom"; item: LibrarySummary; label: string }
  | { kind: "builtin"; scene: SceneSummary; label: string };
export type SceneInitialSelection =
  | { kind: "none" }
  | { kind: "saved"; itemId: string };
export type ScenePreviewRequest =
  | {
      kind: "scene";
      scene: SceneSummary;
      speedIndex: number | null;
      direction?: number;
      colourOffset?: number;
    }
  | {
      kind: "snapshot";
      name: string;
      content: SceneContent;
    };

export type NativeSceneActionId =
  | "apply"
  | "save-as"
  | "reset-default"
  | "edit"
  | "save-default";

export interface NativeSceneAction {
  id: NativeSceneActionId;
  label: string;
  style: "primary" | "secondary";
  disabled?: boolean;
}

export interface SceneBrowserViewState {
  sceneReferences?: {source: SceneContent["template"]; target: SceneContent["template"]};
  catalogue?: SceneCatalogue;
  category: CategorySelection;
  selectedScene?: SceneSummary;
  selectedItem?: LibraryItem;
  content?: SceneContent;
  catalogueContent?: SceneContent;
  name: string;
  speedIndex: number | null;
  hasDefault: boolean;
  loading: boolean;
  saving: boolean;
  applying: boolean;
  editingCopy: boolean;
  notice?: string;
  error?: string;
}

export function initialSceneBrowserState(): SceneBrowserViewState {
  return {
    category: "all",
    name: "",
    speedIndex: null,
    hasDefault: false,
    loading: false,
    saving: false,
    applying: false,
    editingCopy: false,
  };
}

export function sceneKey(scene: SceneSummary): string {
  return `builtin:${scene.scene_id}:${scene.effect_id}`;
}

export function sceneSelectionKey(state: SceneBrowserViewState): string | undefined {
  if (state.selectedItem) {
    return `custom:${state.selectedItem.id}`;
  }
  return state.selectedScene ? sceneKey(state.selectedScene) : undefined;
}

export function compatibleCustomScenes(
  items: LibrarySummary[], catalogue: SceneCatalogue | undefined, device?: DeviceCapabilities,
): LibrarySummary[] {
  if (!catalogue) return [];
  return items.filter(item => {
    if (!isSceneKind(item.kind)) return false;
    const result = device?.effect_compatibilities?.[item.id];
    return result?.version === item.version && result.state === "compatible";
  });
}

export function sceneBrowserCategories(
  catalogue: SceneCatalogue | undefined,
  customScenes: LibrarySummary[],
): { id: CategorySelection; label: string }[] {
  const categories: { id: CategorySelection; label: string }[] = [];
  if (catalogue?.scenes.length) {
    categories.push({ id: "all", label: "All" });
  }
  if (customScenes.length) {
    categories.push({ id: "custom", label: "My Effects" });
  }
  const nativeCategories =
    catalogue?.categories
      .filter((category) => catalogue.scenes.some((scene) => scene.category_id === category.id))
      .map((category) => ({ id: category.id, label: category.name }))
      .sort((left, right) => compareLabels(left.label, right.label)) ?? [];
  return [...categories, ...nativeCategories];
}

export function sceneBrowserEntries(
  state: SceneBrowserViewState,
  customScenes: LibrarySummary[],
): SceneListEntry[] {
  const custom = state.category === "all" || state.category === "custom" ? customScenes : [];
  const builtin =
    !state.catalogue || state.category === "custom"
      ? []
      : state.category === "all"
        ? state.catalogue.scenes
        : state.catalogue.scenes.filter((scene) => scene.category_id === state.category);
  return [
    ...custom.map((item): SceneListEntry => ({ kind: "custom", item, label: item.name })),
    ...builtin.map((scene): SceneListEntry => ({ kind: "builtin", scene, label: scene.display_name })),
  ].sort((left, right) => compareLabels(left.label, right.label));
}

export function visibleCategoryForBuiltin(
  category: CategorySelection,
  scene: SceneSummary,
): CategorySelection {
  return category === "all" || category === scene.category_id
    ? category
    : scene.category_id;
}

export function visibleCategoryForCustom(
  category: CategorySelection,
): CategorySelection {
  return category === "all" || category === "custom" ? category : "custom";
}

export function findCatalogueScene(
  catalogue: SceneCatalogue, content: SceneContent, reference = content.template,
): SceneSummary | undefined {
  return catalogue.scenes.find(
    (scene) =>
      scene.scene_id === reference.scene_id &&
      scene.effect_id === reference.effect_id,
  );
}

export function isSceneContent(content: LibraryItem["content"]): content is SceneContent {
  return isSceneKind(content.kind) && ("template" in content && content.template !== null);
}

function isSceneKind(kind: string): boolean {
  return kind === "scene_builtin" || kind === "scene_palette" || kind === "scene_layered" ||
    kind === "native_diy" || kind === "native_paint";
}

export function sceneSpeedOptions(optionLabels: string[], defaultIndex: number): SegmentedControlOption<number>[] {
  return optionLabels.map((name, index) => ({
    value: index,
    label: "▸".repeat(index + 1),
    ariaLabel: index === defaultIndex ? `${name}, catalogue default` : name,
  }));
}

export function nativeSceneActions(
  catalogueDirty: boolean,
  defaultDirty: boolean,
  defaultWritePending = false,
  readOnly = false,
  canEdit = true,
): NativeSceneAction[] {
  if (readOnly) {
    return [];
  }
  const actions: NativeSceneAction[] = [];
  actions.push({ id: "save-as", label: "Save As", style: "secondary" });
  if (catalogueDirty) {
    actions.push({
      id: "reset-default",
      label: "Reset",
      style: "secondary",
      ...(defaultWritePending ? { disabled: true } : {}),
    });
  }
  if (canEdit) {
    actions.push({ id: "edit", label: "Edit", style: "secondary" });
  }
  if (!defaultWritePending && defaultDirty) {
    actions.push({
      id: "save-default",
      label: "Save",
      style: "primary",
    });
  }
  return actions;
}

/** Whether more than the settings the scene offers was changed. */
export function sceneContentsEdited(content: SceneContent, catalogue: SceneContent): boolean {
  return JSON.stringify(withoutSettings(content)) !== JSON.stringify(withoutSettings(catalogue));
}

function withoutSettings(content: SceneContent) {
  const { speed_index: _speed, colour_offset: _colour, direction: _direction, ...contents } =
    { colour_offset: undefined, direction: undefined, ...content };
  return contents;
}

/** The colours the user may edit; undefined when the scene offers none. */
export function sceneColours(scene: SceneSummary, content: SceneContent | undefined): RGB[] | undefined {
  if (!scene.palette || content?.kind !== "scene_palette") return undefined;
  return content.palette.length ? content.palette : content.steps.flatMap(step => step.inline_colour ? [step.inline_colour] : []);
}

export function sceneContentWithColours(content: PaletteSceneContent, colours: RGB[]): PaletteSceneContent {
  const copy = clonePaletteSceneContent(content);
  if (copy.palette.length) return { ...copy, palette: clonePalette(colours) };
  return { ...copy, steps: copy.steps.map((step, index) => ({ ...step, inline_colour: [...colours[index]] })) };
}

/** Why the scene's contents cannot be edited; undefined when they can. */
export function sceneContentsNote(scene: SceneSummary, content: SceneContent): string | undefined {
  if (content.kind === "scene_layered" || sceneColours(scene, content)) return undefined;
  return scene.selector_only
    ? "This scene is stored in the light, so its contents can't be edited."
    : "Home Assistant sends this scene to the light. Its contents can't be edited yet.";
}

export function sceneHasParameterSurface(scene: SceneSummary): boolean {
  return scene.speed !== null || scene.directions.length > 0 || Boolean(scene.recolouring || scene.palette);
}

export function clonePaletteSceneContent(content: PaletteSceneContent): PaletteSceneContent {
  return {
    ...content,
    template: { ...content.template },
    steps: content.steps.map((step) => ({
      ...step,
      colour: [...step.colour],
      inline_colour: step.inline_colour === null ? null : [...step.inline_colour],
    })),
    palette: content.palette.map((colour) => [...colour]),
  };
}

export function cloneSceneContent(content: SceneContent): SceneContent {
  if (content.kind === "native_diy" || content.kind === "native_paint") return structuredClone(content);
  if (content.kind === "scene_palette") {
    return clonePaletteSceneContent(content);
  }
  if (content.kind === "scene_layered") {
    return cloneLayeredSceneContent(content);
  }
  return { ...content, template: { ...content.template } };
}

// The lamp's start is left unnamed, as the server leaves it.
export function sceneContentAtColour(content: SceneContent, offset: number, start: number): SceneContent {
  const { colour_offset: _previous, ...copy } = cloneSceneContent(content);
  return (offset === start ? copy : { ...copy, colour_offset: offset }) as SceneContent;
}

export function sceneContentAtSpeed(content: SceneContent, speedIndex: number | null): SceneContent {
  const copy = cloneSceneContent(content);
  return { ...copy, speed_index: speedIndex };
}

export function hasCurrentSceneContent(state: SceneBrowserViewState, activeSelectionIdentity: string | undefined): boolean {
  const { catalogue, selectedScene, content } = state;
  const reference = state.sceneReferences?.target ?? content?.template;
  const source = state.sceneReferences?.source ?? content?.template;
  return Boolean(
    catalogue &&
      selectedScene &&
      content &&
      content.template?.scene_id === source?.scene_id &&
      content.template?.effect_id === source?.effect_id &&
      reference?.scene_id === selectedScene.scene_id &&
      reference?.effect_id === selectedScene.effect_id &&
      activeSelectionIdentity === sceneSelectionKey(state),
  );
}

export function sceneIsDirty(state: SceneBrowserViewState): boolean {
  if (!state.selectedItem || !state.content) {
    return true;
  }
  return (
    state.name.trim() !== state.selectedItem.name ||
    JSON.stringify(sceneContentAtSpeed(state.content, state.speedIndex)) !== JSON.stringify(state.selectedItem.content)
  );
}

export function buildScenePreviewRequest(
  state: SceneBrowserViewState,
  activeSelectionIdentity: string | undefined,
  available: boolean,
  canControl: boolean,
): ScenePreviewRequest | undefined {
  if (
    !available ||
    !state.selectedScene ||
    !state.content ||
    !hasCurrentSceneContent(state, activeSelectionIdentity) ||
    !canControl
  ) {
    return undefined;
  }
  const content = sceneContentAtSpeed(state.content, state.speedIndex);
  const preserveLayers = state.selectedItem && state.speedIndex === null &&
    state.selectedScene.speed && "minimum" in state.selectedScene.speed;
  return content.kind === "scene_builtin" && !preserveLayers
    ? {
        kind: "scene",
        scene: state.selectedScene,
        speedIndex: state.speedIndex,
        ...(content.direction === undefined ? {} : { direction: content.direction }),
        ...(state.selectedScene.recolouring
          ? { colourOffset: content.colour_offset ?? state.selectedScene.recolouring.start }
          : {}),
      }
    : {
        kind: "snapshot",
        name: state.name.trim() || state.selectedScene.display_name,
        content: preserveLayers && state.sceneReferences ? { ...content, template: state.sceneReferences.target } : content,
      };
}
