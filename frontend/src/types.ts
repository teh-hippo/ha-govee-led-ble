import type { ProjectionContent } from "./projection-editor";
import type { DrawingContent, DrawingCatalogue } from "./drawing-model";

export type RGB = [number, number, number];
export type JsonValue = string | number | boolean | null | JsonValue[] | JsonObject;
export interface JsonObject { [key: string]: JsonValue }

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
  effect_categories: string[];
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
  scene_groups?: SceneGroupsCatalogue | null;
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
  accumulation?: { id: string; label: string }[];
  fades?: { id: string; label: string }[];
  dual_sections?: DualSectionPreset[];
  spatial?: SpatialContent[];
  spatial_controls?: Record<string, SpatialControls>;
  projection?: ProjectionContent[];
  drawing?: DrawingCatalogue;
  bulb_colours?: boolean;
  grouped_positions?: number;
  sized_palette?: SizedPaletteCatalogue;
  scene_groups?: SceneGroupsCatalogue;
  music: MusicCatalogue | null;
  video: VideoCatalogue | null;
}

export type ModelEffectCatalogue = DeviceCatalogue;
export type CustomEffectKind =
  "static_rgb" | "painted" | "palette" | "palette_combined" | "grouped" | "layered" | "native_diy" | "native_paint" | "accumulation" | "sized_palette" | "dual_section" | "spatial" | "projection" | "drawing" | "scene_groups" | FadeContent["kind"];

export interface SceneGroup {
  lights: number;
  reversed: boolean;
}

export interface SceneGroupsCatalogue {
  groups: SceneGroup[];
  scenes: (SceneRef & { name: string })[];
  layout: { max_groups: number; min_group_lights: number };
}

export const PALETTE_DIRECTIONS = ["up", "down"] as const;
type PaletteDirection = typeof PALETTE_DIRECTIONS[number];

export interface SizedPaletteVariant {
  family: number;
  variant: number;
  label: string;
  palette_min: number;
  directions: PaletteDirection[];
}

export interface SizedPaletteCatalogue {
  variants: SizedPaletteVariant[];
  palette_max: number;
  speed_min: number;
  speed_max: number;
  default_speed: number;
}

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
  section_effects?: DiyEffectFamily[];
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

/** Colours down one bulb: top, middle and bottom. */
export type BulbColours = [RGB, RGB, RGB];
export interface StaticRgbContent {
  kind: "static_rgb";
  segments: (RGB | BulbColours | null)[];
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
  enabled?: boolean;
  line_width?: number;
  kind: "palette";
  family: number;
  variant: number;
  speed: number;
  palette: RGB[];
  secondary?: RGB[];
}
export interface EffectPair { family: number; variant: number; speed?: number; palette?: RGB[]; secondary?: RGB[] }
export interface PaletteCombinedContent {
  kind: "palette_combined";
  effects: EffectPair[];
  speed: number;
  palette: RGB[];
}
export interface AccumulationContent {
  kind: "accumulation";
  family: number;
  speed: number;
  direction: number;
  return_flag: boolean;
  palette: RGB[];
  preset_id?: number;
}
export interface SizedPaletteContent {
  kind: "sized_palette";
  family: number;
  variant: number;
  speed: number;
  palette: RGB[];
  direction?: PaletteDirection;
}
export interface ColourSection {
  effect: number;
  speed: number;
  palette: RGB[];
  parameter: number;
  flag: number;
  kelvin: number;
  background: RGB | null;
}
export interface SpatialControls {
  speed_min: number;
  palette_min: number;
  advanced: boolean;
  options: Partial<Record<"direction" | "shape" | "count" | "width" | "cube", (string | number)[]>>;
}

export type SpatialContent = { kind: "spatial"; speed: number; palette: RGB[] } & (
  | { motion: "breathe" | "gradient" | "fire" | "rainbow" | "alternate_shape" }
  | { motion: "dream" | "smudge" | "flexing" | "alternate"; direction: string }
  | { motion: "hopping" | "fireworks" | "ripple"; background: RGB }
  | { motion: "flexing_shape"; shape: string }
  | { motion: "kaleidoscope" | "stacking_shape"; direction: string; shape: string; width: number }
  | { motion: "stacking" | "stripes"; direction: string; width: number }
  | { motion: "bouncing_ball"; background: RGB; count: number; trail: boolean }
  | { motion: "snake"; background: RGB; count: number }
  | { motion: "candy_crush"; cube: number }
  | { motion: "flow"; direction: "up" | "down" | "left" | "right" }
  | { motion: "flow"; direction: "line_2" | "line_3" | "line_4"; count: number; colourful: boolean; rebound: boolean }
  | { motion: "diffuse" | "gather"; count: number; rebound: boolean }
  | { motion: "scanning"; direction: "clockwise" | "anticlockwise"; angle: number; rebound: boolean }
  | { motion: "breathe"; count: number; synchronised: boolean }
  | { motion: "gradient_block"; block_min: number; count: number }
  | { motion: "fade" }
);

export interface DualSectionContent {
  kind: "dual_section";
  family: number;
  basic: boolean;
  first: ColourSection | null;
  second: ColourSection | null;
}
export interface DualSectionPreset { id: string; label: string; speed_min: number; content: DualSectionContent }
export type FadeContent = { speed: number; palette: RGB[] } & (
  { kind: "source_fade"; target: "whole" | "side" } | { kind: "section_fade"; target: "top" | "side" }
);

export interface GroupedContent {
  kind: "grouped";
  groups: {
    bulbs: number[]; child: PaletteContent | DrawingContent; name?: string;
    design_id?: string; design_version?: number; designDraft?: boolean;
  }[];
}
export interface SceneGroupsContent {
  kind: "scene_groups";
  assignments: (SceneRef | null)[];
}
export type CustomEffectContent = PaintedContent | PaletteContent | PaletteCombinedContent | GroupedContent | LayeredContent |
  AccumulationContent | SizedPaletteContent | DualSectionContent | FadeContent | SpatialContent | ProjectionContent | DrawingContent | SceneGroupsContent;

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
export interface GroupedTemplate {
  recipe: "grouped_meteors";
  lights: number;
  value: number;
  palettes: RGB[][];
}

export interface LayeredContent {
  grouped?: GroupedTemplate;
  editor?: { groups: [string, number][]; control: string; minimum: number };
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
  part_palettes?: Record<string, RGB[]>;
  colour_target?: string | null;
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
  colour_targets?: EffectStudioModeOption[];
  evidence: string | null;
  palette_size: number;
  palette_targets?: string[];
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
  timer_choices?: { low_brightness: number[]; same_tone: number[] };
  default_detection: number;
  default_low_brightness_seconds: number;
  default_same_tone_seconds: number;
  duration_min: number;
  duration_max: number;
}
export type VideoScalarControl =
  | { kind: "switch"; default: boolean }
  | { kind: "select"; default: boolean | string; options: { value: boolean | string; label: string }[] }
  | { kind: "number"; default: number | null; min: number; max: number; endpoints?: [string, string] };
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
  partial?: boolean;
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
  partial?: boolean;
}
export type VideoSettingDescriptor = VideoScalarSetting | VideoZonesSetting;
export interface VideoProfileContent {
  [key: string]: boolean | number | string | null | RelativeBrightness | undefined;
  kind: "video";
  mode: string;
  full_screen?: boolean | null;
  capture_mode?: string | null;
  saturation?: number | null;
  sound_effects?: boolean | null;
  sound_effects_softness?: number | null;
  white_balance_position?: number | null;
  relative_brightness?: RelativeBrightness | null;
  blank_screen?: boolean | null;
  hdr_contrast?: number | null;
  whole_relative_brightness?: number | null;
  black_border?: boolean | null;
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
  design_ids?: string[];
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
export const PREVIEW_PHASES = ["queued", "writing", "written", "confirmed", "unconfirmed", "failed", "stopped", "cancelled"] as const;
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
  can_cancel: boolean;
  scene_id: number | null;
  effect_id: number | null;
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
  speed: ({ option_count: number } | { minimum: number; maximum: number }) & { default_index: number } | null;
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
  rate_default?: number;
  grouped?: boolean;
  switch_label?: string;
  switch_default?: boolean;
  secondary?: [number, number];
  line_width?: boolean;
  secondary_default?: RGB;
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
  palette_min?: number;
  variations: { id: string; label: string; variant: number; palette_min?: number }[];
}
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
