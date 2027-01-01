import type { ProjectionContent, ProjectionControls } from "./projection-editor";
import type { DrawingContent, DrawingCatalogue } from "./drawing-model";
import type { GifCatalogue, GifContent } from "./gif-model";

export type RGB = [number, number, number];
export type JsonValue = string | number | boolean | null | JsonValue[] | JsonObject;
export interface JsonObject { [key: string]: JsonValue }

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
  active_state: ObservedEffectState | null;
  retained_music_edit: RetainedMusicEdit | null;
  effect_compatibilities: Record<string, EffectCompatibility>;
  catalogue: DeviceCatalogue;
}

export interface DeviceLiveState {
  capabilities_changed?: boolean;
  config_entry_id: string;
  can_control: boolean;
  segment_count?: number;
  light_count?: number | null;
  scene_groups?: SceneGroupsCatalogue | null;
  active_state: ObservedEffectState | null;
  effect_compatibilities: Record<string, EffectCompatibility>;
  retained_music_edit: RetainedMusicEdit | null;
}

export interface DeviceCatalogue {
  custom_kinds: CustomEffectKind[];
  painted: PaintedCatalogue | null;
  palette: PaletteCatalogue | null;
  layered: LayeredCatalogue | null;
  layer_limits: LayerLimits | null;
  accumulations?: AccumulationTemplate[];
  fades?: FadeTemplate[];
  dual_sections?: DualSectionPreset[];
  dual_section_names?: DualSectionNames;
  spatial?: SpatialContent[];
  /** Where a new design of each kind starts: a template ID, or the motion for `spatial`. */
  accumulation_start?: string;
  fade_start?: string;
  dual_section_start?: string;
  dual_section_first?: string;
  dual_section_second?: string;
  spatial_start?: string;
  spatial_controls?: Record<string, SpatialControls>;
  projection?: ProjectionContent[];
  projection_controls?: ProjectionControls;
  drawing?: DrawingCatalogue;
  gif?: GifCatalogue;
  bulbs?: BulbChoices;
  brush_colour?: RGB;
  grouped_positions?: number;
  grouped_canvas?: boolean;  // the Canvas edits groups of bulbs, not the whole string
  /** Where a drawn bulb look starts: one colour, or one for each part of a bulb, top first, and what lies behind them. */
  grouped_starts?: { colours: RGB[]; background: RGB; still: { speed: number; action: number } };
  scene_groups?: SceneGroupsCatalogue;
  music: MusicCatalogue | null;
  video: VideoCatalogue | null;
}

export type ModelEffectCatalogue = DeviceCatalogue;
export type CustomEffectKind =
  "static_rgb" | "painted" | "palette" | "palette_combined" | "grouped" | "layered" | "native_diy" | "native_paint" | "accumulation" | "dual_section" | "spatial" | "projection" | "drawing" | "gif" | "scene_groups" | FadeContent["kind"];

export interface SceneGroup {
  lights: number;
  reversed: boolean;
}

export interface SceneGroupsCatalogue {
  groups: SceneGroup[];
  scenes: (SceneRef & { name: string })[];
  directions: [string, string];
  layout: { max_groups: number; min_group_lights: number; min_lights_to_split: number };
}

export interface PaintedCatalogue {
  count: number;
  background: RGB;
  effects: PaintedEffectTemplate[];
  defaults: { effect: string; speed: number; brightness: number; background_brightness?: number };
  speed_min: number;
  speed_max: number;
  brightness_min: number;
  brightness_max: number;
  background_brightness_min?: number;
  background_brightness_max?: number;
}

export interface PaletteCatalogue {
  effects: DiyEffectFamily[];
  sections?: { names: string[]; effects: DiyEffectFamily[]; start_effect: number };
  default_palette: RGB[];
  start_effect: number;
  palette_min: number;
  palette_max: number;
  multi_max: number;
  speed_min: number;
  speed_max: number;
}

export interface FillParameter {
  /** "quantity" spans both selection bytes. */
  key: "quantity" | "param_1" | "param_2" | "distance";
  label: string;
  minimum: number;
  /** At most the applied area's ICs over this, less `less`; null: the ICs do not limit it. */
  share: number | null;
  less: number;
  at_most: number;
  /** null: the most it may be. */
  start: number | null;
  /** The key whose value it may not pass, or may not fall below. */
  not_above: string | null;
  not_below: string | null;
}

export interface FillPattern {
  type: number;
  label: string;
  parameters: FillParameter[];
}

export interface LayerCounts {
  layers: number;
  colours: number;
  brightness_patterns: number;
}

export interface LayerLimits {
  /** For the user's own layered effects; null when the light has no editor for them. */
  effects: LayerCounts | null;
  /** For edited scenes; null when none of the light's scenes is layered. */
  scenes: LayerCounts | null;
  fewest_colours: number;
  brightness_orders: string[];
  movement_directions: string[];
  brightness_types: string[];
  distributions: { label: string; directions: string[] }[];  // none, or forward then backward
  /** The layer a new layer starts as. */
  blank_layer: EffectLayer;
  move_distance: FillParameter;
  fill_patterns: FillPattern[];
  editor_lights: number | null;
}

export interface LayeredCatalogue {
  default_layer: EffectLayer;
  templates: LayerTemplate[];
}

export interface MusicCatalogue {
  modes: EffectStudioModeOption[];
  start_mode: string;
  settings: Record<string, MusicSettings>;
  sensitivity_min: number;
  sensitivity_max: number;
  sensitivity_start: number;
  /** What picking another effect keeps; each list names the effects a value passes between. */
  carry: { style: string[]; colour_mode: string[]; colour: string[] };
}

export interface VideoCatalogue {
  modes: EffectStudioModeOption[];
  settings: VideoSettingDescriptor[];
}

/** Colours down one bulb, one for each part, top first. */
export type BulbColours = RGB[];

export type BulbLook = "off" | "one" | "three" | "moving" | "drawing";

export interface BulbChoices {
  brush: BulbColours;
  zones: string[];
  looks: Record<BulbLook, string>;
}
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
  background_brightness?: number;
}
export interface PaletteContent {
  enabled?: boolean;
  line_width?: number;
  kind: "palette";
  family: number;
  style: number;
  speed: number;
  palette: RGB[];
  secondary?: RGB[];
}
export interface EffectPair { family: number; style: number; speed?: number; palette?: RGB[]; secondary?: RGB[] }
export interface PaletteCombinedContent {
  kind: "palette_combined";
  effects: EffectPair[];
  speed: number;
  palette: RGB[];
}
/** The lowest and highest value a lamp takes. */
export type Limits = [number, number];
export interface AccumulationTemplate {
  id: string; label: string; palette: Limits; speed: Limits; directions: { value: number; label: string }[];
  content: Pick<AccumulationContent, "family" | "return_flag">;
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
  label: string;
  speed: Limits;
  palette: Limits;
  advanced: boolean;
  options: Record<string, (string | number)[]>;
  /** A limit naming another field keeps `gap` away from it. */
  ranges: Record<string, { min: number | string; max: number | string; step: number; gap: number }>;
  labels: Record<string, string>;
}

export interface SpatialContent {
  kind: "spatial";
  motion: string;
  speed: number;
  palette: RGB[];
  [field: string]: string | number | boolean | RGB | RGB[];
}

export interface DualSectionContent {
  kind: "dual_section";
  family: number;
  basic: boolean;
  first: ColourSection | null;
  second: ColourSection | null;
}
export interface DualSectionNames { first: string; second: string; basic: string; advanced: string; none: string }
export interface DualSectionPreset {
  id: string; label: string; speed: Limits; speed_label: string; kelvin: Limits; palette: Limits;
  brightness: Limits; brightness_label: string; content: DualSectionContent;
}
export type FadeTemplate = {
  id: string; label: string; target: string; palette: Limits; speed: Limits; speed_start: number; flow_rate: Limits; flow_rate_label: string;
  directions?: FadeDirection[]; direction_start?: FadeDirection; direction_labels?: Partial<Record<FadeDirection, string>>; background?: RGB; colourful?: boolean; colourful_label?: string; companions?: string[];
};
export const fadeDirections = ["clockwise", "anticlockwise", "turn_back"] as const;
export type FadeDirection = typeof fadeDirections[number];
export type FadePart = { speed: number; palette: RGB[]; target: string; direction?: FadeDirection; background?: RGB; flow_rate?: number; colourful?: boolean };
export type FadeContent = FadePart & { side?: FadePart } & ({ kind: "source_fade" } | { kind: "section_fade" });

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
  AccumulationContent | DualSectionContent | FadeContent | SpatialContent | ProjectionContent | DrawingContent | GifContent | SceneGroupsContent;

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
export type TemplateSetting =
  | { type: "colours" | "level" | "interval"; key: string; label: string; minimum: number; maximum: number }
  | { type: "choice"; key: string; label: string; options: { value: string; label: string }[] };
export type TemplateSettingValue = RGB[] | number | [number, number] | string;
export interface LayerTemplate extends CatalogueTemplate { settings: TemplateSetting[] }

export interface LayeredContent {
  /** A lamp's template, saved as its settings; the layers stay empty. */
  template?: { name: string; settings: Record<string, TemplateSettingValue> };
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
export type NativeSceneContent = NativeEffectContent & { template: SceneRef; colour_offset?: number };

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
  | { kind: "number"; label: string; default: number; min: number; max: number; options: []; counted: boolean }
  | { kind: "switch"; label: string; default: boolean; options: [] }
  | { kind: "select"; label: string; default: string; options: string[]; option_labels: string[] }
  | { kind: "colour"; label: string; default: RGB | null; allow_none?: boolean };
export interface MusicPalette {
  min: number;
  max: number;
  default: RGB[];
}
export interface MusicSettings {
  available: boolean;
  style_labels?: [string, string];
  calm_default: boolean;
  colour: boolean;
  colour_default?: RGB;
  starts_fixed: boolean;
  colour_fixed?: boolean;
  colour_targets?: EffectStudioModeOption[];
  palette_size: number;
  part_palettes?: Record<string, Record<string, MusicPalette>>;
  palette?: MusicPalette;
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
  detections: {
    value: number;
    label: string;
    delay: {
      key: "blank_screen_low_brightness_duration_seconds" | "blank_screen_same_tone_duration_seconds";
      label: string;
      choices: number[];
      default: number;
    };
  }[];
  default_detection: number;
}
export type VideoScalarControl =
  | { kind: "switch"; default: boolean }
  | { kind: "select"; default: boolean | number | string; options: { value: boolean | number | string; label: string }[] }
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
  off_while?: string;
  off_reason?: string;
}
export interface VideoZonesSetting {
  id: string;
  label: string;
  kind: "zones";
  key: string;
  zones: VideoRelativeBrightnessEdge[];
  zone_labels: Partial<Record<VideoRelativeBrightnessEdge, string>>;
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

export interface BuiltinSceneContent { kind: "scene_builtin"; template: SceneRef; speed_index: number | null; direction?: number; colour_offset?: number }
export interface SceneStepContent {
  colour: RGB;
  value: number;
  inline_colour: RGB | null;
  unknown_stride_tail: number | null;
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
  colour_offset?: number;
  padding_len: number;
}
export interface LayeredSceneContent {
  kind: "scene_layered";
  template: SceneRef;
  layers: EffectLayer[];
  speed_index: number | null;
  colour_offset?: number;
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
  speed: ({ option_count: number; option_labels: string[] } | { minimum: number; maximum: number }) & { default_index: number } | null;
  directions: { value: number; label: string }[];
  recolouring?: SceneColours | null;
  /** How many colours the scene may be edited to hold; absent when they cannot be edited. */
  palette?: { fewest: number; most: number } | null;
}
export interface SceneColours { start: number; options: { offset: number; colours: RGB[] }[] }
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
export interface DiyEffectCondition { setting: string; value: number }
export interface DiyEffectSetting {
  name: string;
  label: string;
  min: number;
  max: number;
  default: number;
  options?: string[];
  styles?: number[];
  when?: DiyEffectCondition;
  /** Fewer colours keep this setting at its default. */
  palette_min?: number;
}
export interface DiyEffectFamily {
  settings?: DiyEffectSetting[];
  rate_default: number;
  palette_default?: RGB[];
  grouped?: boolean;
  switch_label?: string;
  switch_default?: boolean;
  secondary?: [number, number];
  line_width?: { label: string; options: { value: number; label: string }[]; default: number };
  style_label: string;
  secondary_default?: RGB | "palette";
  secondary_label?: string;
  secondary_styles?: number[];
  secondary_when?: DiyEffectCondition;
  id: string;
  label: string;
  family: number;
  start_style: number;
  category: "single_layer" | "native";
  rate: "speed" | "sensitivity" | "none";
  rate_min: number;
  rate_max: number;
  multi_rate_min: number;
  supports_multi: boolean;
  palette_max?: number;
  palette_min?: number;
  styles: { id: string; label: string; style: number; palette_min?: number; motion?: "up" | "down" | "both" }[];
}
export interface EffectStudioModeOption { id: string; label: string }
export interface CatalogueTemplate {
  id: string;
  label: string;
  category: "effects" | "advanced";
}
export type CatalogueTemplateContent = EffectContent;
export interface CatalogueTemplateDefaultDetail {
  template_id: string;
  content: EffectContent;
  catalogue_content: EffectContent;
  has_default: boolean;
}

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
