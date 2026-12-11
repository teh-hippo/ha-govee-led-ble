export type RGB = [number, number, number];
export type JsonValue = string | number | boolean | null | JsonValue[] | JsonObject;
export interface JsonObject { [key: string]: JsonValue }

export type CapabilityState = "supported" | "unsupported" | "evidence_gap";
export type SupportQuality = "experimental" | "supported";
export type ModelSku = string;
export type ObservationConfidence =
  | "exact_session"
  | "activation_match"
  | "settings_match"
  | "mode_match"
  | "write_completed"
  | "unknown";

export interface DeviceCapabilities {
  config_entry_id: string;
  display_name: string;
  model: string;
  segment_count: number;
  light_count?: number | null;
  light_entity_id: string | null;
  confirmation_issue: number | null;
  support_quality: SupportQuality;
  effect_categories: string[];
  show_experimental_feedback: boolean;
  hw_version: string | null;
  fw_version: string | null;
  wifi_fw_version: string | null;
  wifi_hw_version: string | null;
  can_control: boolean;
  live_restore: boolean;
  active_state: ObservedEffectState | null;
  retained_music_edit: RetainedMusicEdit | null;
  effect_compatibilities: Record<string, EffectCompatibility>;
  catalogue: DeviceCatalogue;
}

export interface DeviceLiveState {
  config_entry_id: string;
  can_control: boolean;
  segment_count?: number;
  light_count?: number | null;
  active_state: ObservedEffectState | null;
  effect_compatibilities: Record<string, EffectCompatibility>;
  retained_music_edit: RetainedMusicEdit | null;
}

export interface DiyDestination {
  min: number;
  max: number;
}

export interface DeviceCatalogue {
  custom_kinds: CustomEffectKind[];
  destinations: Partial<Record<CustomEffectKind, DiyDestination>>;
  painted: PaintedCatalogue | null;
  palette: PaletteCatalogue | null;
  layered: LayeredCatalogue | null;
  music: MusicCatalogue | null;
  video: VideoCatalogue | null;
}

export type ModelEffectCatalogue = DeviceCatalogue;
export type CustomEffectKind =
  "static_rgb" | "painted" | "palette" | "palette_combined" | "layered" | "native_diy" | "native_paint";

export interface PaintedCatalogue {
  count: number;
  addressing: "segments" | "lights";
  background: RGB;
  effects: PaintedEffectTemplate[];
  defaults: { effect: string; speed: number; brightness: number };
  speed_min: number;
  speed_max: number;
  brightness_min: number;
  brightness_max: number;
}

export interface PaletteCatalogue {
  effects: DiyEffectFamily[];
  default_palette: RGB[];
  palette_min: number;
  palette_max: number;
  multi_max: number;
  speed_min: number;
  speed_max: number;
}

export interface LayeredCatalogue {
  default_layer: EffectLayer;
  templates: CatalogueTemplate[];
}

export interface MusicCatalogue {
  modes: EffectStudioModeOption[];
  settings: Record<string, MusicSettings>;
  sensitivity_min: number;
  sensitivity_max: number;
}

export interface VideoCatalogue {
  modes: EffectStudioModeOption[];
  settings: VideoSettingDescriptor[];
}

export interface DiyDestinationConsent {
  config_entry_id: string;
  destination: number;
  minimum: number;
  maximum: number;
  overwrite_confirmed: true;
}

export interface StaticRgbContent {
  kind: "static_rgb";
  segments: (RGB | null)[];
  rgb_scale: number;
}
export interface PaintedContent {
  kind: "painted";
  effect: string;
  speed: number;
  brightness: number;
  segments: (RGB | null)[];
  background?: RGB;
  addressing?: "segments" | "lights";
}
export interface PaletteContent {
  kind: "palette";
  family: number;
  variant: number;
  speed: number;
  palette: RGB[];
}
export interface EffectPair { family: number; variant: number }
export interface PaletteCombinedContent {
  kind: "palette_combined";
  effects: EffectPair[];
  speed: number;
  palette: RGB[];
}
export type CustomEffectContent = PaintedContent | PaletteContent | PaletteCombinedContent | LayeredContent;

export interface Area { start_tenths: number; width_tenths: number }
export interface Selection { type: number; param_1: number; param_2: number }
export interface BrightnessPattern {
  scope_high: number;
  scope_low: number;
  order: number;
  change_speed: number;
  brightest_retention: number;
  darkest_retention: number;
}
export interface Distribution { method: number; backwards: boolean; unknown_extensions: number }
export interface Movement {
  enabled: boolean;
  enter_exit: boolean;
  direction: number;
  distance: number;
  speed: number;
  unknown_high: number;
  unknown_middle: number;
}
export interface EffectLayer {
  area: Area;
  selection: Selection;
  brightness_algorithm: number;
  brightness_gradient: boolean;
  unknown_type_high: number;
  unknown_type_low: number;
  brightness_patterns: BrightnessPattern[];
  distribution: Distribution;
  colour_speed: number;
  colour_retention: number;
  palette: RGB[];
  selected_movement: Movement;
  overall_movement: Movement;
  priority: number;
  excess: string;
}
export interface LayeredContent {
  kind: "layered";
  preset_id?: number;
  layers: EffectLayer[];
}
export type AdvancedContent = LayeredContent;

export interface SceneRef { scene_id: number; effect_id: number }
export interface NativeDiyLayer {
  [key: string]: JsonValue | RGB[] | number[] | undefined;
  type: "diy";
  kind: number;
  speed: number;
  palette: RGB[];
  opaque: string;
}
export interface NativePaintGroup { colour: RGB; indices: number[] }
export interface NativePaintLayer {
  [key: string]: JsonValue | NativePaintGroup[] | undefined;
  type: "paint";
  groups: NativePaintGroup[];
  action: number;
  speed: number;
  brightness: number;
  priority: number;
  duration: number;
  opaque: string;
  data_opaque: string;
  trailing: string;
}
export interface NativeOpaqueLayer { type: "opaque"; kind: number; data: string }
interface NativeContentFields {
  family: number;
  layers: (NativeDiyLayer | NativePaintLayer | NativeOpaqueLayer)[];
  background_brightness: number;
  opaque: string;
  preset_id?: number;
  template?: SceneRef | null;
  speed_index?: number | null;
}
export interface NativeDiyContent extends NativeContentFields {
  kind: "native_diy";
  backgrounds: RGB[];
}
export interface NativePaintContent extends NativeContentFields {
  kind: "native_paint";
  background: RGB;
  show_type: number;
}
export type NativeEffectContent = NativeDiyContent | NativePaintContent;
export type NativeSceneContent = NativeEffectContent & { template: SceneRef };

export type MusicParameterValue = number | boolean | string | RGB | null;
export interface MusicProfileContent {
  kind: "music";
  mode: string;
  sensitivity: number;
  colour: RGB | null;
  calm: boolean | null;
  parameters: Record<string, MusicParameterValue>;
  palette?: RGB[];
}
export type MusicParameterSpec =
  | { kind: "number"; default: number; min: number; max: number; options: [] }
  | { kind: "switch"; default: boolean; min: 0; max: 0; options: [] }
  | { kind: "select"; default: string; min: 0; max: 0; options: string[] }
  | { kind: "colour"; default: RGB | null; allow_none?: boolean };
export interface MusicSettings {
  available: boolean;
  style: boolean;
  calm_default: boolean;
  colour: boolean;
  colour_default?: RGB;
  evidence: string | null;
  palette_size: number;
  palette?: { min: number; max: number; default: RGB[] };
  parameters: Record<string, MusicParameterSpec>;
}
export interface RetainedMusicEdit {
  mode: string;
  revision: number;
  parameters: Record<string, MusicParameterValue>;
  calm: boolean | null;
}

export type RelativeBrightness = Record<string, number>;
export type VideoRelativeBrightnessEdge = "left" | "top" | "right" | "bottom";
export interface VideoBlankScreenPolicySpec {
  default_detection: number;
  default_low_brightness_seconds: number;
  default_same_tone_seconds: number;
  duration_min: number;
  duration_max: number;
}
export type VideoScalarControl =
  | { kind: "switch"; default: boolean }
  | { kind: "select"; default: boolean | string; options: { value: boolean | string; label: string }[] }
  | { kind: "number"; default: number; min: number; max: number; endpoints?: [string, string] };
export interface VideoScalarField {
  key: string;
  label: string;
  section: "general" | "image";
  when_true?: string;
  control: VideoScalarControl;
}
export interface VideoScalarSetting {
  id: string;
  label: string;
  kind: "scalar";
  fields: VideoScalarField[];
  blank_screen_policy: VideoBlankScreenPolicySpec | null;
}
export interface VideoZonesSetting {
  id: string;
  label: string;
  kind: "zones";
  key: string;
  zones: VideoRelativeBrightnessEdge[];
  min: number;
  max: number;
  default: number;
}
export type VideoSettingDescriptor = VideoScalarSetting | VideoZonesSetting;
export interface VideoProfileContent {
  [key: string]: boolean | number | string | null | RelativeBrightness | undefined;
  kind: "video";
  mode: string;
  full_screen?: boolean | null;
  saturation?: number | null;
  sound_effects?: boolean | null;
  sound_effects_softness?: number | null;
  white_balance_position?: number | null;
  relative_brightness?: RelativeBrightness | null;
  blank_screen?: boolean | null;
  blank_screen_detection?: number;
  blank_screen_low_brightness_duration_seconds?: number;
  blank_screen_same_tone_duration_seconds?: number;
}

export interface BuiltinSceneContent { kind: "scene_builtin"; template: SceneRef; speed_index: number | null }
export interface SceneStepContent {
  colour: RGB;
  value: number;
  inline_colour: RGB | null;
  unknown_extra: number | null;
}
export interface PaletteSceneContent {
  kind: "scene_palette";
  template: SceneRef;
  layout: number;
  colour_stride: number;
  brightness_flag: boolean;
  unknown_flag: boolean;
  steps: SceneStepContent[];
  palette: RGB[];
  speed_index: number | null;
  padding_len: number;
}
export interface LayeredSceneContent {
  kind: "scene_layered";
  template: SceneRef;
  layers: EffectLayer[];
  speed_index: number | null;
  padding_len: number;
}
export type SceneContent = BuiltinSceneContent | PaletteSceneContent | LayeredSceneContent | NativeSceneContent;
export type KnownEffectContent = StaticRgbContent | CustomEffectContent | NativeEffectContent | MusicProfileContent |
  VideoProfileContent | SceneContent;
export interface OpaqueContent {
  kind: "opaque";
  source_kind: string;
  body: Record<string, unknown>;
}
export type EffectContent = KnownEffectContent | OpaqueContent;

export interface LibraryOrigin { kind: string; source_id: string | null }
export interface LibrarySummary {
  id: string;
  version: number;
  updated_at: string;
  name: string;
  kind: string;
  content_hash: string;
  origin: LibraryOrigin;
  template?: SceneRef;
}
export interface LibraryItem {
  schema_version: number;
  id: string;
  version: number;
  updated_at: string;
  name: string;
  content: EffectContent;
  content_hash: string;
  origin: LibraryOrigin;
  extensions: Record<string, unknown>;
}
export interface LibrarySnapshot { items: LibrarySummary[]; generation?: number }
export interface LibraryMutationResult { item: LibraryItem; library: LibrarySnapshot }
export type LibraryNameStatus =
  | { kind: "available" | "reserved" | "same_item" }
  | { kind: "saved"; item: LibrarySummary };
export interface EffectCompatibility {
  state: "compatible" | "incompatible";
  reasons: string[];
  version: number;
  template?: SceneRef;
}

export interface EffectUserState {
  owner_id: string;
  recent_colours: RGB[];
  selected_config_entry_id: string | null;
  navigation: JsonObject;
}
export interface ActiveEffectHint {
  source_kind: "saved_effect" | "snapshot" | "deleted_effect";
  content_hash: string;
  observable_signature: string;
  confidence: ObservationConfidence;
  item_id: string | null;
  item_version: number | null;
}
export interface ObservedEffectState {
  mode?: string;
  diy_code?: number | null;
  active_effect: ActiveEffectHint | null;
}
export const PREVIEW_PHASES = ["queued", "writing", "written", "confirmed", "unconfirmed", "failed", "cancelled"] as const;
export interface PreviewStatus {
  session_id: string;
  revision: number;
  sequence: number;
  config_entry_id: string;
  phase: (typeof PREVIEW_PHASES)[number];
  content_kind: string;
  confidence: ObservationConfidence;
  error_code: string | null;
  error_message: string | null;
  write_disposition: "not_started" | "may_have_started" | "completed" | "unknown";
  persist_default: boolean;
  scene_id: number | null;
  effect_id: number | null;
  default_action: "set" | "reset" | null;
  storage_only?: boolean;
}
export interface PreviewSnapshotProvenance { origin_kind: "catalogue_template"; origin_id: string }

export interface SceneCategory { id: number; name: string }
export type SceneParameterKind = "none" | "palette" | "layers" | "opaque";
export interface SceneSummary {
  scene_id: number;
  effect_id: number;
  category_id: number;
  category: string;
  display_name: string;
  selector_only: boolean;
  parameter_kind: SceneParameterKind;
  speed: { option_count: number; default_index: number } | null;
}
export interface SceneCatalogue {
  enabled: boolean;
  categories: SceneCategory[];
  scenes: SceneSummary[];
}
export interface SceneDetail {
  scene: SceneSummary;
  content: SceneContent;
  catalogue_content: SceneContent;
  has_default: boolean;
}

export interface PaintedEffectTemplate { id: string; label: string }
export interface DiyEffectFamily {
  id: string;
  label: string;
  family: number;
  category: "single_layer" | "native";
  rate: "speed" | "sensitivity" | "none";
  rate_min: number;
  rate_max: number;
  multi_rate_min: number;
  supports_multi: boolean;
  palette_max?: number;
  variations: { id: string; label: string; variant: number }[];
}
export type PaletteDiyFamily = DiyEffectFamily;
export interface EffectStudioModeOption { id: string; label: string }
export interface CatalogueTemplate {
  id: string;
  label: string;
  category: "single-layer" | "multi-layer" | "music" | "video" | "advanced";
}
export type CatalogueTemplateContent = EffectContent;
export interface CatalogueTemplateDefaultDetail {
  template_id: string;
  content: EffectContent;
  catalogue_content: EffectContent;
  has_default: boolean;
}
export type ReleaseWorkflowId = "scene_builtin" | "scene_palette" | "scene_layered" | "painted" |
  "palette" | "palette_combined" | "layered" | "native_diy" | "native_paint" | "music" | "video";
export interface ReleaseWorkflowCapability {
  id: ReleaseWorkflowId | string;
  label: string;
  content_kind: string;
  application: "studio" | "home_assistant" | "planned";
}
export type BrightnessOrder = 0 | 1 | 2 | 3;
export type SelectionType = 0 | 1 | 2 | 3;

export interface HomeAssistantEntityState { state: string; attributes?: Record<string, unknown> }
export interface HomeAssistant {
  callWS<T>(message: Record<string, unknown>): Promise<T>;
  callService(domain: string, service: string, data?: Record<string, unknown>): Promise<unknown>;
  connection: {
    subscribeMessage<T>(callback: (event: T) => void, message: Record<string, unknown>): Promise<() => void>;
    addEventListener?(event: "ready", callback: () => void): void;
    removeEventListener?(event: "ready", callback: () => void): void;
  };
  user?: { is_admin: boolean };
  states?: Record<string, HomeAssistantEntityState>;
  dockedSidebar?: "auto" | "docked" | "always_hidden";
  kioskMode?: boolean;
}
export interface PanelConfig { config?: { configuration_path?: string } }
