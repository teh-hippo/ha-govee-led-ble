import integrationManifest from "../../custom_components/ha_govee_led_ble/manifest.json";
import { decodeProjection, decodeProjectionControls } from "./projection-editor";
import { decodeDrawing, decodeDrawingCatalogue } from "./drawing-model";
import { decodeGifCatalogue, decodeGifContent } from "./gif-model";
import type {
  FillParameter,
  AccumulationTemplate,
  CatalogueTemplateDefaultDetail,
  DeviceCapabilities,
  DeviceCatalogue,
  DeviceLiveState,
  DualSectionContent,
  DualSectionNames,
  SpatialContent,
  SpatialControls,
  EffectCompatibility,
  EffectContent,
  EffectStudioModeOption,
  EffectUserState,
  FadePart,
  LayerCounts,
  LibraryItem,
  LibrarySnapshot,
  Limits,
  PreviewStatus,
  SceneCatalogue,
  SceneColours,
  SceneDetail,
  SceneGroupsCatalogue,
  SceneSummary,
  VideoProfileContent,
  VideoSettingDescriptor, BulbLook } from "./types";
import { PREVIEW_PHASES, fadeDirections } from "./types";
import { cloneRgb } from "./ui-utils";

type JsonRecord = Record<string, unknown>;

const INTEGRATION_VERSION = integrationManifest.version;

export function isCompatibleIntegrationVersion(version: string | null): boolean {
  return version === INTEGRATION_VERSION;
}

export function decodeDevicesResponse(value: unknown): { integration_version: string | null; devices: DeviceCapabilities[] } {
  const response = record(value, "devices response");
  return {
    integration_version: optionalString(response.integration_version, "integration version"),
    devices: decodeDevices(response.devices),
  };
}

export function decodeDevices(value: unknown): DeviceCapabilities[] {
  return array(value, "devices").map((item, index) => decodeDevice(item, `devices[${index}]`));
}

function decodeDevice(value: unknown, name = "device"): DeviceCapabilities {
  const device = record(value, name);
  for (const key of ["config_entry_id", "display_name", "model"]) string(device[key], `${name}.${key}`);
  number(device.segment_count, `${name}.segment_count`);
  boolean(device.can_control, `${name}.can_control`);
  nullableString(device.light_entity_id, `${name}.light_entity_id`);
  strings(device.effect_categories, `${name}.effect_categories`);
  nullableString(device.hw_version, `${name}.hw_version`);
  nullableString(device.fw_version, `${name}.fw_version`);
  nullableString(device.wifi_fw_version, `${name}.wifi_fw_version`);
  nullableString(device.wifi_hw_version, `${name}.wifi_hw_version`);
  const liveState = decodeDeviceLiveState(device);
  device.active_state = liveState.active_state;
  device.effect_compatibilities = liveState.effect_compatibilities;
  device.retained_music_edit = liveState.retained_music_edit;
  device.catalogue = decodeModelEffectCatalogue(device.catalogue, `${name}.catalogue`);
  return device as unknown as DeviceCapabilities;
}

export function decodeModelEffectCatalogue(value: unknown, name = "model catalogue"): DeviceCatalogue {
  const catalogue = record(value, name);
  const kindChoices = ["static_rgb", "painted", "palette", "palette_combined", "grouped", "layered", "native_diy", "native_paint", "accumulation",
    "dual_section", "source_fade", "section_fade", "spatial", "projection", "drawing", "gif", "scene_groups"] as const;
  return {
    custom_kinds: array(catalogue.custom_kinds, `${name}.custom_kinds`).map((kind, index) =>
      choice(kind, kindChoices, `${name}.custom_kinds[${index}]`)),
    painted: catalogue.painted === null ? null : decodePaintedCatalogue(catalogue.painted, `${name}.painted`),
    palette: catalogue.palette === null ? null : decodePaletteCatalogue(catalogue.palette, `${name}.palette`),
    layered: catalogue.layered === null ? null : decodeLayeredCatalogue(catalogue.layered, `${name}.layered`),
    layer_limits: catalogue.layer_limits === null ? null : decodeLayerLimits(catalogue.layer_limits, `${name}.layer_limits`),
    ...(catalogue.accumulations === undefined ? {} : {
      accumulations: decodeAccumulations(catalogue.accumulations),
      accumulation_start: string(catalogue.accumulation_start, `${name}.accumulation_start`),
    }),
    ...(catalogue.fades === undefined ? {} : {
      fades: decodeFades(catalogue.fades, `${name}.fades`), fade_start: string(catalogue.fade_start, `${name}.fade_start`),
    }),
    ...(catalogue.drawing === undefined ? {} : { drawing: decodeDrawingCatalogue(catalogue.drawing) }),
    ...(catalogue.gif === undefined ? {} : { gif: decodeGifCatalogue(catalogue.gif) }),
    ...(catalogue.bulbs === undefined && catalogue.grouped_positions === undefined ? {} : {
      bulbs: decodeBulbs(catalogue.bulbs, `${name}.bulbs`),
    }),
    ...(catalogue.brush_colour === undefined && catalogue.painted === null
      && !array(catalogue.custom_kinds, `${name}.custom_kinds`).includes("static_rgb") ? {} : {
      brush_colour: rgb(catalogue.brush_colour, `${name}.brush_colour`),
    }),
    ...(catalogue.grouped_positions === undefined ? {} : {
      grouped_positions: number(catalogue.grouped_positions, `${name}.grouped_positions`),
    }),
    ...(catalogue.grouped_canvas === undefined ? {} : { grouped_canvas: boolean(catalogue.grouped_canvas, `${name}.grouped_canvas`) }),
    ...(catalogue.grouped_starts === undefined ? {} : {
      grouped_starts: decodeGroupedStarts(catalogue.grouped_starts, `${name}.grouped_starts`),
    }),
    ...(catalogue.projection === undefined ? {} : {
      projection: array(catalogue.projection, "projection").map(decodeProjection),
      projection_controls: decodeProjectionControls(catalogue.projection_controls),
    }),
    ...decodeSpatialCatalogue(catalogue),
    ...(catalogue.dual_sections === undefined ? {} : {
      dual_section_start: string(catalogue.dual_section_start, `${name}.dual_section_start`),
      dual_section_first: string(catalogue.dual_section_first, `${name}.dual_section_first`),
      dual_section_second: string(catalogue.dual_section_second, `${name}.dual_section_second`),
      dual_section_names: decodeDualSectionNames(catalogue.dual_section_names),
      dual_sections: array(catalogue.dual_sections, "dual sections").map(value => {
        const item = record(value, "section preset");
        return { id: string(item.id, "template ID"), label: string(item.label, "template label"),
          speed: limits(item.speed, "speed"), speed_label: string(item.speed_label, "speed label"), kelvin: limits(item.kelvin, "kelvin"),
          palette: limits(item.palette, "colours"), brightness: limits(item.brightness, "brightness"),
          brightness_label: string(item.brightness_label, "brightness label"),
          content: decodeDualSection(record(item.content, "section template")) };
      }),
    }),
    ...(catalogue.scene_groups === undefined ? {} : { scene_groups: decodeSceneGroupsCatalogue(catalogue.scene_groups) }),
    music: catalogue.music === null ? null : decodeMusicCatalogue(catalogue.music, `${name}.music`),
    video: catalogue.video === null ? null : decodeVideoCatalogue(catalogue.video, `${name}.video`),
  };
}

function decodeDualSectionNames(value: unknown): DualSectionNames {
  const names = record(value, "section names");
  return {
    first: string(names.first, "first section name"), second: string(names.second, "second section name"),
    basic: string(names.basic, "basic layout name"), advanced: string(names.advanced, "advanced layout name"),
    none: string(names.none, "unused section name"),
  };
}

function limits(value: unknown, name: string): Limits {
  const [low, high] = array(value, name);
  return [number(low, `lowest ${name}`), number(high, `highest ${name}`)];
}

function decodeAccumulations(value: unknown): AccumulationTemplate[] {
  return array(value, "accumulations").map(each => {
    const item = record(each, "accumulation");
    return {
      id: string(item.id, "template ID"), label: string(item.label, "template label"),
      palette: limits(item.palette, "colours"), speed: limits(item.speed, "speed"),
      directions: array(item.directions, "directions").map(each => {
        const direction = record(each, "direction");
        return { value: number(direction.value, "direction"), label: string(direction.label, "direction label") };
      }),
      content: {
        family: number(record(item.content, "template content").family, "template family"),
        return_flag: boolean(record(item.content, "template content").return_flag, "template return flag"),
      },
    };
  });
}

export function decodeSceneGroupsCatalogue(value: unknown): SceneGroupsCatalogue {
  const catalogue = record(value, "scene group catalogue");
  const layout = record(catalogue.layout, "scene group layout limits");
  const directions = array(catalogue.directions, "scene group directions");
  return {
    directions: [string(directions[0], "forward direction"), string(directions[1], "reversed direction")],
    layout: {
      max_groups: number(layout.max_groups, "maximum scene groups"),
      min_group_lights: number(layout.min_group_lights, "minimum scene group lights"),
      min_lights_to_split: number(layout.min_lights_to_split, "minimum lights to split"),
    },
    groups: array(catalogue.groups, "scene groups").map(value => {
      const group = record(value, "scene group");
      return { lights: number(group.lights, "scene group light count"), reversed: boolean(group.reversed, "scene group direction") };
    }),
    scenes: array(catalogue.scenes, "eligible scenes").map(value => ({
      ...sceneRef(value), name: string(record(value, "eligible scene").name, "scene name"),
    })),
  };
}

function fadePart(content: Record<string, unknown>): FadePart {
  return {
    speed: number(content.speed, "fade speed"),
    palette: array(content.palette, "fade palette").map(colour => rgb(colour, "fade colour")),
    target: string(content.target, "fade target"),
    ...(content.direction === undefined ? {} : { direction: choice(content.direction, fadeDirections, "fade direction") }),
    ...(content.background === undefined ? {} : { background: rgb(content.background, "fade background") }),
    ...(content.flow_rate === undefined ? {} : { flow_rate: number(content.flow_rate, "fade flow rate") }),
    ...(content.colourful === undefined ? {} : { colourful: boolean(content.colourful, "fade colourful") }),
  };
}

function decodeFades(value: unknown, name: string) {
  return array(value, name).map((entry, index) => {
    const item = record(entry, `${name}[${index}]`);
    return {
      id: string(item.id, "template ID"), label: string(item.label, "template label"),
      target: string(item.target, "fade target"), palette: limits(item.palette, "fade colours"),
      speed: limits(item.speed, "fade speed"), speed_start: number(item.speed_start, "starting fade speed"), flow_rate: limits(item.flow_rate, "fade flow rate"), flow_rate_label: string(item.flow_rate_label, "fade flow rate label"),
      ...(item.directions === undefined ? {} : decodeFadeDirections(item)),
      ...(item.background === undefined ? {} : { background: rgb(item.background, "fade background") }),
      ...(item.colourful === undefined ? {} : { colourful: boolean(item.colourful, "fade colourful"), colourful_label: string(item.colourful_label, "fade colourful label") }),
      ...(item.companions === undefined ? {} : {
        companions: array(item.companions, "fade companions").map(target => string(target, "fade companion")),
      }),
    };
  });
}

function decodePaintedCatalogue(value: unknown, name: string): NonNullable<DeviceCatalogue["painted"]> {
  const painted = record(value, name);
  const defaults = record(painted.defaults, `${name}.defaults`);
  const backgroundBrightness = painted.background_brightness_min === undefined ? {} : {
    background_brightness_min: number(painted.background_brightness_min, `${name}.background_brightness_min`),
    background_brightness_max: number(painted.background_brightness_max, `${name}.background_brightness_max`),
  };
  return {
    count: number(painted.count, `${name}.count`),
    background: rgb(painted.background, `${name}.background`),
    effects: array(painted.effects, `${name}.effects`).map((item, index) => {
      const effect = record(item, `${name}.effects[${index}]`);
      return { id: string(effect.id, `${name}.effects[${index}].id`), label: string(effect.label, `${name}.effects[${index}].label`) };
    }),
    defaults: {
      effect: string(defaults.effect, `${name}.defaults.effect`),
      speed: number(defaults.speed, `${name}.defaults.speed`),
      brightness: number(defaults.brightness, `${name}.defaults.brightness`),
      ...(painted.background_brightness_min === undefined ? {} :
        { background_brightness: number(defaults.background_brightness, `${name}.defaults.background_brightness`) }),
    },
    speed_min: number(painted.speed_min, `${name}.speed_min`),
    speed_max: number(painted.speed_max, `${name}.speed_max`),
    brightness_min: number(painted.brightness_min, `${name}.brightness_min`),
    brightness_max: number(painted.brightness_max, `${name}.brightness_max`),
    ...backgroundBrightness,
  };
}

function decodeFadeDirections(item: JsonRecord) {
  const directions = array(item.directions, "fade directions").map(direction => choice(direction, fadeDirections, "fade direction"));
  const labels = record(item.direction_labels, "fade direction labels");
  return {
    directions,
    direction_start: choice(item.direction_start, fadeDirections, "starting fade direction"),
    direction_labels: Object.fromEntries(directions.map(direction => [direction, string(labels[direction], "fade direction label")])),
  };
}

function decodePaletteSections(value: unknown, name: string): NonNullable<NonNullable<DeviceCatalogue["palette"]>["sections"]> {
  const sections = record(value, name);
  return {
    names: array(sections.names, `${name}.names`).map((item, index) => string(item, `${name}.names[${index}]`)),
    start_effect: number(sections.start_effect, `${name}.start_effect`),
    effects: array(sections.effects, `${name}.effects`).map((item, index) => decodeDiyEffectFamily(item, `${name}.effects[${index}]`)),
  };
}

function decodePaletteCatalogue(value: unknown, name: string): NonNullable<DeviceCatalogue["palette"]> {
  const palette = record(value, name);
  return {
    effects: array(palette.effects, `${name}.effects`).map((item, index) => decodeDiyEffectFamily(item, `${name}.effects[${index}]`)),
    ...(palette.sections === undefined ? {} : { sections: decodePaletteSections(palette.sections, `${name}.sections`) }),
    default_palette: array(palette.default_palette, `${name}.default_palette`).map((colour, index) =>
      rgb(colour, `${name}.default_palette[${index}]`)),
    start_effect: number(palette.start_effect, `${name}.start_effect`),
    palette_min: number(palette.palette_min, `${name}.palette_min`),
    palette_max: number(palette.palette_max, `${name}.palette_max`),
    multi_max: number(palette.multi_max, `${name}.multi_max`),
    speed_min: number(palette.speed_min, `${name}.speed_min`),
    speed_max: number(palette.speed_max, `${name}.speed_max`),
  };
}

function decodeFillParameter(value: unknown, at: string): FillParameter {
  const parameter = record(value, at);
  return {
    key: choice(parameter.key, ["quantity", "param_1", "param_2", "distance"], `${at}.key`),
    label: string(parameter.label, `${at}.label`),
    minimum: number(parameter.minimum, `${at}.minimum`),
    share: parameter.share === null ? null : number(parameter.share, `${at}.share`),
    less: number(parameter.less, `${at}.less`),
    at_most: number(parameter.at_most, `${at}.at_most`),
    start: parameter.start === null ? null : number(parameter.start, `${at}.start`),
    not_above: parameter.not_above === null ? null : string(parameter.not_above, `${at}.not_above`),
    not_below: parameter.not_below === null ? null : string(parameter.not_below, `${at}.not_below`),
  };
}

function decodeLayerCounts(value: unknown, name: string): LayerCounts | null {
  if (value === null) return null;
  const counts = record(value, name);
  return {
    layers: number(counts.layers, `${name}.layers`),
    colours: number(counts.colours, `${name}.colours`),
    brightness_patterns: number(counts.brightness_patterns, `${name}.brightness_patterns`),
  };
}

function decodeLayerLimits(value: unknown, name: string): NonNullable<DeviceCatalogue["layer_limits"]> {
  const limits = record(value, name);
  const blankLayer = decodeEffectLayer(limits.blank_layer, `${name}.blank_layer`);
  if (!blankLayer.brightness_patterns.length) {
    throw new Error(`Malformed Effect Studio server payload: ${name}.blank_layer needs a brightness pattern.`);
  }
  return {
    blank_layer: blankLayer,
    editor_lights: limits.editor_lights === null ? null : number(limits.editor_lights, `${name}.editor_lights`),
    move_distance: decodeFillParameter(limits.move_distance, `${name}.move_distance`),
    fill_patterns: array(limits.fill_patterns, `${name}.fill_patterns`).map((each, index) => {
      const at = `${name}.fill_patterns[${index}]`;
      const pattern = record(each, at);
      return {
        type: number(pattern.type, `${at}.type`),
        label: string(pattern.label, `${at}.label`),
        parameters: array(pattern.parameters, `${at}.parameters`).map((item) => decodeFillParameter(item, `${at}.parameters`)),
      };
    }),
    effects: decodeLayerCounts(limits.effects, `${name}.effects`),
    scenes: decodeLayerCounts(limits.scenes, `${name}.scenes`),
    fewest_colours: number(limits.fewest_colours, `${name}.fewest_colours`),
    brightness_orders: strings(limits.brightness_orders, `${name}.brightness_orders`),
    movement_directions: strings(limits.movement_directions, `${name}.movement_directions`),
    brightness_types: strings(limits.brightness_types, `${name}.brightness_types`),
    distributions: array(limits.distributions, `${name}.distributions`).map((each, index) => {
      const method = record(each, `${name}.distributions[${index}]`);
      const directions = strings(method.directions, `${name}.distributions[${index}].directions`);
      if (directions.length !== 0 && directions.length !== 2) throw new Error(`Malformed Effect Studio server payload: ${name}.distributions[${index}] needs no direction or two.`);
      return { label: string(method.label, `${name}.distributions[${index}].label`), directions };
    }),
  };
}

function decodeTemplateSetting(value: unknown): import("./types").TemplateSetting {
  const setting = record(value, "template setting");
  const key = string(setting.key, "template setting key");
  const label = string(setting.label, "template setting label");
  const type = choice(setting.type, ["colours", "level", "interval", "choice"], "template setting type");
  if (type === "choice") return { type, key, label, options: array(setting.options, "template setting options").map(entry => {
    const option = record(entry, "template setting option");
    return { value: string(option.value, "template setting value"), label: string(option.label, "template setting name") };
  }) };
  return { type, key, label, minimum: number(setting.minimum, "template setting minimum"), maximum: number(setting.maximum, "template setting maximum") };
}

function decodeLayeredCatalogue(value: unknown, name: string): NonNullable<DeviceCatalogue["layered"]> {
  const layered = record(value, name);
  return {
    default_layer: decodeEffectLayer(layered.default_layer, `${name}.default_layer`),
    templates: array(layered.templates, `${name}.templates`).map((item, index) => {
      const template = record(item, `${name}.templates[${index}]`);
      return {
        id: string(template.id, `${name}.templates[${index}].id`),
        label: string(template.label, `${name}.templates[${index}].label`),
        category: choice(template.category, ["effects", "advanced"], `${name}.templates[${index}].category`),
        settings: array(template.settings, `${name}.templates[${index}].settings`).map(decodeTemplateSetting),
      };
    }),
  };
}

function decodeEffectLayer(value: unknown, name: string): import("./types").EffectLayer {
  const layer = record(value, name);
  const area = record(layer.area, `${name}.area`);
  const selection = record(layer.selection, `${name}.selection`);
  const movement = (field: unknown, fieldName: string) => {
    const item = record(field, `${name}.${fieldName}`);
    return {
      enabled: boolean(item.enabled, `${name}.${fieldName}.enabled`),
      enter_exit: boolean(item.enter_exit, `${name}.${fieldName}.enter_exit`),
      direction: number(item.direction, `${name}.${fieldName}.direction`),
      distance: number(item.distance, `${name}.${fieldName}.distance`),
      speed: number(item.speed, `${name}.${fieldName}.speed`),
      unknown_high: number(item.unknown_high, `${name}.${fieldName}.unknown_high`),
      unknown_middle: number(item.unknown_middle, `${name}.${fieldName}.unknown_middle`),
    };
  };
  const distribution = record(layer.distribution, `${name}.distribution`);
  return {
    area: {
      start_tenths: number(area.start_tenths, `${name}.area.start_tenths`),
      width_tenths: number(area.width_tenths, `${name}.area.width_tenths`),
    },
    selection: {
      type: number(selection.type, `${name}.selection.type`),
      param_1: number(selection.param_1, `${name}.selection.param_1`),
      param_2: number(selection.param_2, `${name}.selection.param_2`),
    },
    brightness_algorithm: number(layer.brightness_algorithm, `${name}.brightness_algorithm`),
    brightness_gradient: boolean(layer.brightness_gradient, `${name}.brightness_gradient`),
    unknown_type_high: number(layer.unknown_type_high, `${name}.unknown_type_high`),
    unknown_type_low: number(layer.unknown_type_low, `${name}.unknown_type_low`),
    brightness_patterns: array(layer.brightness_patterns, `${name}.brightness_patterns`).map((item, index) => {
      const pattern = record(item, `${name}.brightness_patterns[${index}]`);
      return {
        scope_high: number(pattern.scope_high, `${name}.brightness_patterns[${index}].scope_high`),
        scope_low: number(pattern.scope_low, `${name}.brightness_patterns[${index}].scope_low`),
        order: number(pattern.order, `${name}.brightness_patterns[${index}].order`),
        change_speed: number(pattern.change_speed, `${name}.brightness_patterns[${index}].change_speed`),
        brightest_retention: number(pattern.brightest_retention, `${name}.brightness_patterns[${index}].brightest_retention`),
        darkest_retention: number(pattern.darkest_retention, `${name}.brightness_patterns[${index}].darkest_retention`),
      };
    }),
    distribution: {
      method: number(distribution.method, `${name}.distribution.method`),
      backwards: boolean(distribution.backwards, `${name}.distribution.backwards`),
      unknown_extensions: number(distribution.unknown_extensions, `${name}.distribution.unknown_extensions`),
    },
    colour_speed: number(layer.colour_speed, `${name}.colour_speed`),
    colour_retention: number(layer.colour_retention, `${name}.colour_retention`),
    palette: array(layer.palette, `${name}.palette`).map((colour, index) => rgb(colour, `${name}.palette[${index}]`)),
    selected_movement: movement(layer.selected_movement, "selected_movement"),
    overall_movement: movement(layer.overall_movement, "overall_movement"),
    priority: number(layer.priority, `${name}.priority`),
    excess: string(layer.excess, `${name}.excess`),
  };
}

function decodeMusicCatalogue(value: unknown, name: string): NonNullable<DeviceCatalogue["music"]> {
  const music = record(value, name);
  const settings = record(music.settings, `${name}.settings`);
  for (const [mode, value] of Object.entries(settings)) decodeMusicSettings(value, `${name}.settings.${mode}`);
  const carry = record(music.carry, `${name}.carry`);
  for (const key of ["style", "colour_mode", "colour"]) {
    array(carry[key], `${name}.carry.${key}`).forEach(mode => string(mode, `${name}.carry.${key}`));
  }
  return {
    carry: carry as NonNullable<DeviceCatalogue["music"]>["carry"],
    modes: decodeModeOptions(music.modes, `${name}.modes`),
    start_mode: string(music.start_mode, `${name}.start_mode`),
    settings: settings as NonNullable<DeviceCatalogue["music"]>["settings"],
    sensitivity_min: number(music.sensitivity_min, `${name}.sensitivity_min`),
    sensitivity_max: number(music.sensitivity_max, `${name}.sensitivity_max`),
    sensitivity_start: number(music.sensitivity_start, `${name}.sensitivity_start`),
  };
}

function decodeMusicPalette(value: unknown, name: string): void {
  const palette = record(value, name);
  number(palette.min, `${name}.min`);
  number(palette.max, `${name}.max`);
  array(palette.default, `${name}.default`).forEach((colour, index) => rgb(colour, `${name}.default[${index}]`));
}

function decodeMusicSettings(value: unknown, name: string): void {
  const settings = record(value, name);
  for (const key of ["available", "calm_default", "colour", "starts_fixed"]) boolean(settings[key], `${name}.${key}`);
  if (settings.style_labels !== undefined) array(settings.style_labels, `${name}.style_labels`).forEach(label => string(label, `${name}.style_labels`));
  number(settings.palette_size, `${name}.palette_size`);
  if (settings.part_palettes !== undefined) {
    for (const [part, choices] of Object.entries(record(settings.part_palettes, `${name}.part_palettes`))) {
      for (const [mode, palette] of Object.entries(record(choices, `${name}.part_palettes.${part}`))) {
        decodeMusicPalette(palette, `${name}.part_palettes.${part}.${mode}`);
      }
    }
  }
  if (settings.colour || settings.colour_default !== undefined) rgb(settings.colour_default, `${name}.colour_default`);
  if (settings.colour_fixed !== undefined) boolean(settings.colour_fixed, `${name}.colour_fixed`);
  if (settings.colour_targets !== undefined) decodeModeOptions(settings.colour_targets, `${name}.colour_targets`);
  if (settings.palette !== undefined) decodeMusicPalette(settings.palette, `${name}.palette`);
  const parameters = record(settings.parameters, `${name}.parameters`);
  for (const [key, item] of Object.entries(parameters)) {
    const parameter = record(item, `${name}.parameters.${key}`);
    const kind = choice(parameter.kind, ["number", "switch", "select", "colour"], `${name}.parameters.${key}.kind`);
    string(parameter.label, `${name}.parameters.${key}.label`);
    if (kind === "colour") {
      if (parameter.default !== null) rgb(parameter.default, `${name}.parameters.${key}.default`);
      if (parameter.allow_none !== undefined) boolean(parameter.allow_none, `${name}.parameters.${key}.allow_none`);
      continue;
    }
    if (kind === "number") {
      number(parameter.default, `${name}.parameters.${key}.default`);
      number(parameter.min, `${name}.parameters.${key}.min`);
      number(parameter.max, `${name}.parameters.${key}.max`);
      boolean(parameter.counted, `${name}.parameters.${key}.counted`);
    } else if (kind === "switch") boolean(parameter.default, `${name}.parameters.${key}.default`);
    else string(parameter.default, `${name}.parameters.${key}.default`);
    strings(parameter.options, `${name}.parameters.${key}.options`);
    if (kind === "select") strings(parameter.option_labels, `${name}.parameters.${key}.option_labels`);
  }
}

function decodeVideoCatalogue(value: unknown, name: string): NonNullable<DeviceCatalogue["video"]> {
  const video = record(value, name);
  return {
    modes: decodeModeOptions(video.modes, `${name}.modes`),
    settings: array(video.settings, `${name}.settings`).map((setting, index) =>
      decodeVideoSettingDescriptor(setting, `${name}.settings[${index}]`)),
  };
}

function decodeBulbs(value: unknown, name: string): NonNullable<DeviceCatalogue["bulbs"]> {
  const bulbs = record(value, name);
  const zones = array(bulbs.zones, `${name}.zones`).map(zone => string(zone, `${name}.zones`));
  const brush = array(bulbs.brush, `${name}.brush`).map(colour => rgb(colour, `${name}.brush`));
  if (brush.length !== zones.length) throw new Error(`Malformed Effect Studio server payload: ${name}.brush needs a colour for each zone.`);
  const looks = record(bulbs.looks, `${name}.looks`);
  return {
    brush,
    zones,
    looks: Object.fromEntries((["off", "one", "three", "moving", "drawing"] as const)
      .map(look => [look, string(looks[look], `${name}.looks.${look}`)])) as Record<BulbLook, string>,
  };
}

function decodeGroupedStarts(value: unknown, name: string): NonNullable<DeviceCatalogue["grouped_starts"]> {
  const starts = record(value, name);
  const colours = array(starts.colours, `${name}.colours`).map((colour, index) => rgb(colour, `${name}.colours[${index}]`));
  const still = record(starts.still, `${name}.still`);
  return {
    colours, background: rgb(starts.background, `${name}.background`),
    still: { speed: number(still.speed, `${name}.still.speed`), action: number(still.action, `${name}.still.action`) },
  };
}

function decodeModeOptions(value: unknown, name: string): EffectStudioModeOption[] {
  return array(value, name).map((item, index) => {
    const mode = record(item, `${name}[${index}]`);
    return { id: string(mode.id, `${name}[${index}].id`), label: string(mode.label, `${name}[${index}].label`) };
  });
}

function decodeValueLabels(value: unknown, name: string): { value: number; label: string }[] {
  return array(value, name).map((item, index) => {
    const option = record(item, `${name}[${index}]`);
    return { value: number(option.value, `${name}[${index}].value`), label: string(option.label, `${name}[${index}].label`) };
  });
}

function decodeLineWidth(value: unknown, name: string): NonNullable<import("./types").DiyEffectFamily["line_width"]> {
  const width = record(value, name);
  return { label: string(width.label, `${name}.label`), options: decodeValueLabels(width.options, `${name}.options`),
    default: number(width.default, `${name}.default`) };
}

function decodeDiyEffectSetting(value: unknown, name: string): import("./types").DiyEffectSetting {
  const setting = record(value, name);
  return {
    name: string(setting.name, `${name}.name`),
    label: string(setting.label, `${name}.label`),
    min: number(setting.min, `${name}.min`),
    max: number(setting.max, `${name}.max`),
    default: number(setting.default, `${name}.default`),
    ...(setting.options === undefined ? {} : {
      options: array(setting.options, `${name}.options`).map((option, index) => string(option, `${name}.options[${index}]`)),
    }),
    ...(setting.styles === undefined ? {} : {
      styles: array(setting.styles, `${name}.styles`).map((style, index) => number(style, `${name}.styles[${index}]`)),
    }),
    ...(setting.when === undefined ? {} : { when: decodeDiyEffectCondition(setting.when, `${name}.when`) }),
    ...(setting.palette_min === undefined ? {} : { palette_min: number(setting.palette_min, `${name}.palette_min`) }),
  };
}

function decodeDiyEffectCondition(value: unknown, name: string): import("./types").DiyEffectCondition {
  const condition = record(value, name);
  return { setting: string(condition.setting, `${name}.setting`), value: number(condition.value, `${name}.value`) };
}

function decodeDiyEffectFamily(value: unknown, name: string): import("./types").DiyEffectFamily {
  const effect = record(value, name);
  const secondary = effect.secondary === undefined ? undefined : array(effect.secondary, `${name}.secondary`);
  return {
    ...(secondary ? {
      secondary: [number(secondary[0], `${name}.secondary[0]`), number(secondary[1], `${name}.secondary[1]`)] as [number, number],
      secondary_default: effect.secondary_default === "palette"
        ? "palette" as const : rgb(effect.secondary_default, `${name}.secondary_default`),
      secondary_label: string(effect.secondary_label, `${name}.secondary_label`),
    } : {}),
    ...(effect.secondary_styles === undefined ? {} : {
      secondary_styles: array(effect.secondary_styles, `${name}.secondary_styles`).map((style, index) =>
        number(style, `${name}.secondary_styles[${index}]`)),
    }),
    ...(effect.secondary_when === undefined ? {} : { secondary_when: decodeDiyEffectCondition(effect.secondary_when, `${name}.secondary_when`) }),
    ...(effect.line_width === undefined ? {} : { line_width: decodeLineWidth(effect.line_width, `${name}.line_width`) }),
    style_label: string(effect.style_label, `${name}.style_label`),
    ...(effect.settings === undefined ? {} : {
      settings: array(effect.settings, `${name}.settings`).map((item, index) => decodeDiyEffectSetting(item, `${name}.settings[${index}]`)),
    }),
    ...(effect.grouped === undefined ? {} : { grouped: boolean(effect.grouped, `${name}.grouped`) }),
    rate_default: number(effect.rate_default, `${name}.rate_default`),
    ...(effect.palette_default === undefined ? {} : {
      palette_default: array(effect.palette_default, `${name}.palette_default`).map((colour, index) =>
        rgb(colour, `${name}.palette_default[${index}]`)),
    }),
    ...(effect.switch_label === undefined ? {} : {
      switch_label: string(effect.switch_label, `${name}.switch_label`),
      switch_default: boolean(effect.switch_default, `${name}.switch_default`),
    }),
    id: string(effect.id, `${name}.id`),
    label: string(effect.label, `${name}.label`),
    family: number(effect.family, `${name}.family`),
    start_style: number(effect.start_style, `${name}.start_style`),
    category: choice(effect.category, ["single_layer", "native"], `${name}.category`),
    rate: choice(effect.rate, ["speed", "sensitivity", "none"], `${name}.rate`),
    rate_min: number(effect.rate_min, `${name}.rate_min`),
    rate_max: number(effect.rate_max, `${name}.rate_max`),
    multi_rate_min: number(effect.multi_rate_min, `${name}.multi_rate_min`),
    supports_multi: boolean(effect.supports_multi, `${name}.supports_multi`),
    ...(effect.palette_max === undefined ? {} : { palette_max: number(effect.palette_max, `${name}.palette_max`) }),
    ...(effect.palette_min === undefined ? {} : { palette_min: number(effect.palette_min, `${name}.palette_min`) }),
    styles: array(effect.styles, `${name}.styles`).map((item, index) => {
      const option = record(item, `${name}.styles[${index}]`);
      return {
        id: string(option.id, `${name}.styles[${index}].id`),
        label: string(option.label, `${name}.styles[${index}].label`),
        style: number(option.style, `${name}.styles[${index}].style`),
        ...(option.palette_min === undefined ? {} : { palette_min: number(option.palette_min, `${name}.styles[${index}].palette_min`) }),
        ...(option.motion === undefined ? {} : { motion: choice(option.motion, ["up", "down", "both"], `${name}.styles[${index}].motion`) }),
      };
    }),
  };
}

function decodeVideoSettingDescriptor(value: unknown, name: string): VideoSettingDescriptor {
  const setting = record(value, name);
  const common = { id: string(setting.id, `${name}.id`), label: string(setting.label, `${name}.label`) };
  const kind = choice(setting.kind, ["scalar", "zones"], `${name}.kind`);
  if (kind === "zones") {
    const zones = array(setting.zones, `${name}.zones`).map((zone, index) =>
      choice(zone, ["left", "top", "right", "bottom"], `${name}.zones[${index}]`));
    const labels = record(setting.zone_labels, `${name}.zone_labels`);
    return {
      ...common,
      kind,
      key: string(setting.key, `${name}.key`),
      zones,
      zone_labels: Object.fromEntries(zones.map(zone => [zone, string(labels[zone], `${name}.zone_labels.${zone}`)])),
      min: number(setting.min, `${name}.min`),
      max: number(setting.max, `${name}.max`),
      default: number(setting.default, `${name}.default`),
    };
  }
  return {
    ...common,
    kind,
    fields: array(setting.fields, `${name}.fields`).map((item, index) => {
      const fieldName = `${name}.fields[${index}]`;
      const field = record(item, fieldName);
      return {
        key: string(field.key, `${fieldName}.key`),
        label: string(field.label, `${fieldName}.label`),
        section: choice(field.section, ["general", "image"], `${fieldName}.section`),
        ...(field.when_true === undefined ? {} : { when_true: string(field.when_true, `${fieldName}.when_true`) }),
        control: decodeVideoScalarControl(field.control, `${fieldName}.control`),
      };
    }),
    blank_screen_policy: setting.blank_screen_policy === null
      ? null
      : decodeVideoBlankScreenPolicy(setting.blank_screen_policy, `${name}.blank_screen_policy`),
    ...(setting.partial === undefined ? {} : { partial: boolean(setting.partial, `${name}.partial`) }),
    ...(setting.off_while === undefined ? {} : {
      off_while: string(setting.off_while, `${name}.off_while`),
      off_reason: string(setting.off_reason, `${name}.off_reason`),
    }),
  };
}

function decodeVideoScalarControl(value: unknown, name: string): import("./types").VideoScalarControl {
  const control = record(value, name);
  const kind = choice(control.kind, ["switch", "select", "number"], `${name}.kind`);
  if (kind === "switch") return { kind, default: boolean(control.default, `${name}.default`) };
  if (kind === "select") {
    return {
      kind,
      default: scalarOption(control.default, `${name}.default`),
      options: array(control.options, `${name}.options`).map((item, index) => {
        const option = record(item, `${name}.options[${index}]`);
        return {
          value: scalarOption(option.value, `${name}.options[${index}].value`),
          label: string(option.label, `${name}.options[${index}].label`),
        };
      }),
    };
  }
  const endpoints = control.endpoints === undefined
    ? undefined
    : array(control.endpoints, `${name}.endpoints`).map((endpoint, index) => string(endpoint, `${name}.endpoints[${index}]`));
  if (endpoints !== undefined && endpoints.length !== 2) {
    throw new Error(`Malformed Effect Studio server payload: ${name}.endpoints must contain two values.`);
  }
  return {
    kind,
    default: control.default === null ? null : number(control.default, `${name}.default`),
    min: number(control.min, `${name}.min`),
    max: number(control.max, `${name}.max`),
    ...(endpoints === undefined ? {} : { endpoints: endpoints as [string, string] }),
  };
}

function decodeVideoBlankScreenPolicy(value: unknown, name: string): import("./types").VideoBlankScreenPolicySpec {
  const policy = record(value, name);
  return {
    detections: array(policy.detections, `${name}.detections`).map((item, index) => {
      const path = `${name}.detections[${index}]`;
      const detection = record(item, path);
      const delay = record(detection.delay, `${path}.delay`);
      return {
        value: number(detection.value, `${path}.value`),
        label: string(detection.label, `${path}.label`),
        delay: {
          key: choice(delay.key, [
            "blank_screen_low_brightness_duration_seconds", "blank_screen_same_tone_duration_seconds",
          ], `${path}.delay.key`),
          label: string(delay.label, `${path}.delay.label`),
          choices: array(delay.choices, `${path}.delay.choices`).map(value => number(value, `${path}.delay.choices`)),
          default: number(delay.default, `${path}.delay.default`),
        },
      };
    }),
    default_detection: number(policy.default_detection, `${name}.default_detection`),
  };
}

function decodeVideoProfileContent(value: unknown): VideoProfileContent {
  const content = record(value, "video profile content");
  const decoded: VideoProfileContent = {
    kind: choice(content.kind, ["video"], "video profile content kind"),
    mode: string(content.mode, "video profile mode"),
  };
  if (content.relative_brightness !== undefined) {
    decoded.relative_brightness = content.relative_brightness === null
      ? null
      : decodeRelativeBrightness(content.relative_brightness, "video profile relative brightness");
  }
  for (const [key, value] of Object.entries(content)) {
    if (key !== "kind" && key !== "mode" && key !== "relative_brightness") {
      decoded[key] = scalarValue(value, `video profile ${key}`);
    }
  }
  return decoded;
}

function decodeRelativeBrightness(value: unknown, name: string): import("./types").RelativeBrightness {
  const brightness = record(value, name);
  return Object.fromEntries(Object.entries(brightness).map(([edge, level]) => [edge, number(level, `${name}.${edge}`)]));
}

export function decodeEffectCompatibility(value: unknown): EffectCompatibility {
  const compatibility = record(value, "effect compatibility");
  return {
    state: choice(compatibility.state, ["compatible", "incompatible"], "compatibility state"),
    reasons: strings(compatibility.reasons, "compatibility reasons"),
    version: number(compatibility.version, "compatibility version"),
    ...(compatibility.template === undefined ? {} : { template: sceneRef(compatibility.template) }),
  };
}

export function decodeRetainedMusicEdit(value: unknown): import("./types").RetainedMusicEdit | null {
  if (value === null) return null;
  const edit = record(value, "retained music edit");
  return {
    mode: string(edit.mode, "retained music mode"),
    revision: number(edit.revision, "retained music revision"),
    parameters: record(edit.parameters, "retained music parameters") as import("./types").RetainedMusicEdit["parameters"],
    calm: edit.calm === null ? null : boolean(edit.calm, "retained music calm"),
  };
}

export function decodeDeviceLiveState(value: unknown): DeviceLiveState {
  const state = record(value, "device state");
  const active = state.active_state === null ? null : decodeObservedEffectState(state.active_state);
  const compatibilities = record(state.effect_compatibilities, "device effect compatibilities");
  for (const [itemId, compatibility] of Object.entries(compatibilities)) {
    compatibilities[itemId] = decodeEffectCompatibility(compatibility);
  }
  return {
    config_entry_id: string(state.config_entry_id, "device config entry ID"),
    ...(state.capabilities_changed === undefined ? {} : { capabilities_changed: boolean(state.capabilities_changed, "device capabilities changed") }),
    can_control: boolean(state.can_control, "device can control"),
    ...(state.segment_count === undefined ? {} : { segment_count: number(state.segment_count, "device segment count") }),
    ...(state.light_count === undefined ? {} : { light_count: nullableNumber(state.light_count, "device light count") }),
    ...(state.scene_groups === undefined ? {} : {
      scene_groups: state.scene_groups === null ? null : decodeSceneGroupsCatalogue(state.scene_groups),
    }),
    active_state: active,
    effect_compatibilities: compatibilities as DeviceLiveState["effect_compatibilities"],
    retained_music_edit: decodeRetainedMusicEdit(state.retained_music_edit),
  };
}

function decodeObservedEffectState(value: unknown): DeviceLiveState["active_state"] {
  const state = record(value, "observed effect state");
  const hint = state.active_effect === null ? null : record(state.active_effect, "active effect hint");
  return {
    ...(state.mode === undefined ? {} : { mode: string(state.mode, "observed effect mode") }),
    ...(state.diy_code === undefined ? {} : { diy_code: nullableNumber(state.diy_code, "observed DIY code") }),
    active_effect: hint === null ? null : {
      source_kind: choice(hint.source_kind, ["saved_effect", "snapshot", "deleted_effect"], "active effect source kind"),
      content_hash: string(hint.content_hash, "active effect content hash"),
      observable_signature: string(hint.observable_signature, "active effect observable signature"),
      confidence: choice(hint.confidence, [
        "exact_session", "activation_match", "settings_match", "mode_match", "write_completed", "unknown",
      ], "active effect confidence"),
      item_id: hint.item_id === null ? null : string(hint.item_id, "active effect item ID"),
      item_version: hint.item_version === null ? null : number(hint.item_version, "active effect item version"),
    },
  };
}

export function decodeEffectUserState(value: unknown): EffectUserState {
  const state = record(value, "user state");
  return {
    owner_id: string(state.owner_id, "user-state owner"),
    recent_colours: array(state.recent_colours, "recent colours") as EffectUserState["recent_colours"],
    selected_config_entry_id: nullableString(state.selected_config_entry_id, "selected config entry"),
    navigation: record(state.navigation, "user-state navigation") as import("./types").JsonObject,
  };
}

export function decodeLibrarySnapshot(value: unknown): LibrarySnapshot {
  const snapshot = record(value, "library snapshot");
  return {
    items: array(snapshot.items, "library items").map(decodeLibrarySummary),
    ...(snapshot.generation === undefined ? {} : { generation: number(snapshot.generation, "library generation") }),
  };
}

export function decodeLibraryItem(value: unknown): LibraryItem {
  const item = record(value, "library item");
  return {
    schema_version: number(item.schema_version, "library schema version"),
    id: string(item.id, "library item ID"),
    version: number(item.version, "library item version"),
    updated_at: string(item.updated_at, "library item timestamp"),
    name: string(item.name, "library item name"),
    content: decodeEffectContent(item.content),
    content_hash: string(item.content_hash, "library content hash"),
    origin: record(item.origin, "library origin") as unknown as LibraryItem["origin"],
    extensions: record(item.extensions ?? {}, "library extensions"),
  };
}

function decodeLibrarySummary(value: unknown): LibrarySnapshot["items"][number] {
  const item = record(value, "library summary");
  return {
    id: string(item.id, "library item ID"),
    version: number(item.version, "library item version"),
    updated_at: string(item.updated_at, "library item timestamp"),
    name: string(item.name, "library item name"),
    kind: string(item.kind, "library item kind"),
    ...(item.design_ids === undefined ? {} : { design_ids: strings(item.design_ids, "linked designs") }),
    content_hash: string(item.content_hash, "library content hash"),
    origin: record(item.origin, "library origin") as unknown as LibraryItem["origin"],
    ...(item.template === undefined ? {} : { template: sceneRef(item.template) }),
  };
}

export function decodePreviewStatus(value: unknown): PreviewStatus {
  const status = record(value, "preview status");
  return {
    session_id: string(status.session_id, "preview session ID"),
    revision: number(status.revision, "preview revision"),
    sequence: number(status.sequence, "preview sequence"),
    config_entry_id: string(status.config_entry_id, "preview config entry ID"),
    phase: choice(status.phase, PREVIEW_PHASES, "preview phase"),
    content_kind: string(status.content_kind, "preview content kind"),
    confidence: status.confidence as PreviewStatus["confidence"],
    error_code: nullableString(status.error_code, "preview error code"),
    error_message: nullableString(status.error_message, "preview error message"),
    write_disposition: status.write_disposition === undefined ? "unknown" : choice(status.write_disposition,
      ["not_started", "may_have_started", "completed", "unknown"], "preview write disposition"),
    scene_id: nullableNumber(status.scene_id, "preview scene ID"),
    effect_id: nullableNumber(status.effect_id, "preview effect ID"),
  };
}

export function decodeSceneCatalogue(value: unknown): SceneCatalogue {
  const catalogue = record(value, "scene catalogue");
  return {
    enabled: boolean(catalogue.enabled, "scene catalogue enabled"),
    categories: array(catalogue.categories, "scene categories") as SceneCatalogue["categories"],
    scenes: array(catalogue.scenes, "scenes").map(decodeSceneSummary),
  };
}

function decodeSceneSummary(value: unknown): SceneSummary {
  const scene = record(value, "scene summary");
  return {
    scene_id: number(scene.scene_id, "scene ID"),
    effect_id: number(scene.effect_id, "effect ID"),
    category_id: number(scene.category_id, "category ID"),
    category: string(scene.category, "category"),
    display_name: string(scene.display_name, "scene display name"),
    selector_only: boolean(scene.selector_only, "scene selector-only"),
    parameter_kind: choice(scene.parameter_kind, ["none", "palette", "layers", "opaque"], "scene parameter kind"),
    speed: scene.speed === null ? null : decodeSceneSpeed(record(scene.speed, "scene speed")),
    directions: array(scene.directions, "scene directions").map(item => {
      const direction = record(item, "scene direction");
      return { value: number(direction.value, "scene direction code"), label: string(direction.label, "scene direction label") };
    }),
    ...(scene.recolouring === undefined || scene.recolouring === null ? {} : { recolouring: decodeSceneColours(scene.recolouring) }),
    ...(scene.palette === undefined || scene.palette === null ? {} : { palette: decodePaletteChoices(scene.palette) }),
  };
}

function decodePaletteChoices(value: unknown): NonNullable<SceneSummary["palette"]> {
  const choices = record(value, "scene palette");
  return { fewest: number(choices.fewest, "fewest scene colours"), most: number(choices.most, "most scene colours") };
}

function decodeSceneColours(value: unknown): SceneColours {
  const colours = record(value, "scene colours");
  return {
    start: number(colours.start, "scene colour start"),
    options: array(colours.options, "scene colour options").map(item => {
      const option = record(item, "scene colour option");
      const preview = array(option.colours, "scene colour preview");
      return {
        offset: number(option.offset, "scene colour offset"),
        colours: preview.map(colour => rgb(colour, "scene preview colour")),
      };
    }),
  };
}

function decodeSceneSpeed(speed: JsonRecord): SceneSummary["speed"] {
  if (speed.option_count !== undefined) strings(speed.option_labels, "scene speed labels");
  return speed as unknown as SceneSummary["speed"];
}

export function decodeSceneDetail(value: unknown): SceneDetail {
  const detail = record(value, "scene detail");
  return {
    scene: decodeSceneSummary(detail.scene),
    content: decodeEffectContent(detail.content) as SceneDetail["content"],
    catalogue_content: decodeEffectContent(detail.catalogue_content) as SceneDetail["catalogue_content"],
    has_default: boolean(detail.has_default, "scene has default"),
  };
}

export function decodeCatalogueTemplateDefaultDetail(value: unknown): CatalogueTemplateDefaultDetail {
  const detail = record(value, "template default");
  return {
    template_id: string(detail.template_id, "template ID"),
    content: decodeEffectContent(detail.content),
    catalogue_content: decodeEffectContent(detail.catalogue_content),
    has_default: boolean(detail.has_default, "template has default"),
  };
}

function decodeSpatialCatalogue(catalogue: JsonRecord) {
  if (catalogue.spatial === undefined && catalogue.spatial_controls === undefined) return {};
  const spatial = array(catalogue.spatial, "spatial").map(value => decodeSpatial(record(value, "spatial motion")));
  const controls = record(catalogue.spatial_controls, "spatial controls");
  const motions = new Set(spatial.map(item => item.motion));
  if (Object.keys(controls).length !== motions.size) throw new Error("Spatial controls must match defaults");
  const spatial_controls = Object.fromEntries([...motions].map(motion => {
    const spec = record(controls[motion], motion);
    return [motion, {
      label: string(spec.label, "motion name"), speed: limits(spec.speed, "speed"), palette: limits(spec.palette, "colours"),
      advanced: boolean(spec.advanced, "advanced"), options: decodeSpatialOptions(spec.options),
      ranges: decodeSpatialRanges(spec.ranges), labels: decodeLabels(spec.labels),
    }];
  }));
  return { spatial, spatial_controls, spatial_start: string(catalogue.spatial_start, "spatial start") };
}

function decodeSpatialOptions(value: unknown): SpatialControls["options"] {
  return Object.fromEntries(Object.entries(record(value, "options")).map(([field, choices]) => {
    const values = array(choices, field) as (string | number)[];
    if (!values.length || values.some(item => typeof item !== typeof values[0] || !["string", "number"].includes(typeof item))) {
      throw new Error(`Invalid ${field} choices`);
    }
    return [field, values];
  }));
}

function decodeSpatialRanges(value: unknown): SpatialControls["ranges"] {
  const bound = (item: unknown) => typeof item === "string" ? item : number(item, "range");
  return Object.fromEntries(Object.entries(record(value, "ranges")).map(([field, item]) => {
    const range = record(item, field);
    return [field, { min: bound(range.min), max: bound(range.max), step: number(range.step, "step"),
      gap: number(range.gap, "gap") }];
  }));
}

function decodeLabels(value: unknown): Record<string, string> {
  return Object.fromEntries(Object.entries(record(value, "labels")).map(([key, label]) => [key, string(label, "label")]));
}

function decodeSpatial(content: JsonRecord): SpatialContent {
  const { kind, motion, speed, palette, ...fields } = content;
  return {
    ...Object.fromEntries(Object.entries(fields).map(([key, value]) =>
      [key, Array.isArray(value) ? rgb(value, key) : typeof value === "string" || typeof value === "boolean" ? value : number(value, key)])),
    kind: choice(kind, ["spatial"], "spatial kind"), motion: string(motion, "motion"),
    speed: number(speed, "speed"), palette: array(palette, "palette").map(value => rgb(value, "colour")),
  };
}

function decodeDualSection(content: JsonRecord): DualSectionContent {
  function section(value: unknown) {
    if (value === null) return null;
    const layer = record(value, "colour section");
    return {
      effect: number(layer.effect, "effect"), speed: number(layer.speed, "speed"),
      palette: array(layer.palette, "palette").map(colour => rgb(colour, "palette colour")),
      parameter: number(layer.parameter, "parameter"), flag: number(layer.flag, "flag"),
      kelvin: number(layer.kelvin, "temperature"), background: layer.background === null ? null : rgb(layer.background, "background"),
    };
  }
  return {
    kind: choice(content.kind, ["dual_section"], "section kind"),
    family: number(content.family, "family"), basic: boolean(content.basic, "basic"),
    first: section(content.first), second: section(content.second),
  };
}

export function decodeEffectContent(value: unknown): EffectContent {
  const content = record(value, "effect content");
  const kind = string(content.kind, "effect content kind");
  if (kind === "dual_section") return decodeDualSection(content);
  if (kind === "spatial") return decodeSpatial(content);
  if (kind === "projection") return decodeProjection(content);
  if (kind === "drawing") return decodeDrawing(content);
  if (kind === "gif") return decodeGifContent(content);
  if (kind === "scene_groups") return { kind, assignments: array(content.assignments, "scene group assignments").map(sceneRef) };
  if (kind === "source_fade" || kind === "section_fade") {
    return { kind, ...fadePart(content), ...(content.side === undefined ? {} : { side: fadePart(record(content.side, "fade side")) }) };
  }
  if (kind === "music") {
    const music = content as unknown as import("./types").MusicProfileContent;
    if (content.part_palettes !== undefined) {
      for (const [target, colours] of Object.entries(record(content.part_palettes, "music palettes"))) {
        array(colours, `${target} palette`).forEach(colour => rgb(colour, `${target} colour`));
      }
    }
    if (content.colour_target !== undefined && content.colour_target !== null) {
      string(content.colour_target, "music colour target");
    }
    return {
      ...music,
      ...(music.part_palettes === undefined ? {} : { part_palettes: structuredClone(music.part_palettes) }),
      colour: music.colour ? cloneRgb(music.colour) : null,
      calm: music.calm ?? null,
      parameters: structuredClone(music.parameters ?? {}),
    };
  }
  if (kind === "video") return decodeVideoProfileContent(content);
  if (["static_rgb", "painted", "palette", "palette_combined", "grouped", "layered", "native_diy", "native_paint", "accumulation",
    "scene_builtin", "scene_palette", "scene_layered"].includes(kind)) {
    return content as unknown as EffectContent;
  }
  const { kind: _kind, ...body } = content;
  return { kind: "opaque", source_kind: kind, body };
}

export function effectContentToWire(content: EffectContent): EffectContent {
  if (content.kind === "grouped") {
    return { kind: content.kind, groups: content.groups.filter(group => group.bulbs.length).map(group => {
      const { designDraft, design_id, design_version, ...snapshot } = group;
      if (designDraft) return { bulbs: group.bulbs, child: group.child };
      return !design_id ? snapshot : { ...snapshot, design_id, design_version };
    }) };
  }
  return content.kind === "opaque"
    ? { kind: content.source_kind, ...structuredClone(content.body) } as EffectContent
    : structuredClone(content);
}

function sceneRef(value: unknown) {
  const ref = record(value, "scene reference");
  return { scene_id: number(ref.scene_id, "scene ID"), effect_id: number(ref.effect_id, "effect ID") };
}

function record(value: unknown, name: string): JsonRecord {
  if (typeof value !== "object" || value === null || Array.isArray(value)) throw new Error(
    `Malformed Effect Studio server payload: ${name} must be an object.`);
  return value as JsonRecord;
}
function array(value: unknown, name: string): unknown[] {
  if (!Array.isArray(value)) throw new Error(`Malformed Effect Studio server payload: ${name} must be an array.`); return value;
}
function string(value: unknown, name: string): string {
  if (typeof value !== "string") throw new Error(
    `Malformed Effect Studio server payload: ${name} must be a string.`);
  return value;
}
function optionalString(value: unknown, name: string): string | null { return value == null ? null : string(value, name); }
function nullableString(value: unknown, name: string): string | null { return value === null ? null : string(value, name); }
function number(value: unknown, name: string): number {
  if (typeof value !== "number" || !Number.isSafeInteger(value)) throw new Error(
    `Malformed Effect Studio server payload: ${name} must be an integer.`);
  return value;
}
function nullableNumber(value: unknown, name: string): number | null { return value === null ? null : number(value, name); }
function boolean(value: unknown, name: string): boolean {
  if (typeof value !== "boolean") throw new Error(`Malformed Effect Studio server payload: ${name} must be a boolean.`); return value;
}
function strings(value: unknown, name: string): string[] { return array(value, name).map((item, index) => string(item, `${name}[${index}]`)); }
function scalarOption(value: unknown, name: string): boolean | number | string {
  if (typeof value === "boolean") return value;
  return typeof value === "number" ? number(value, name) : string(value, name);
}
function scalarValue(value: unknown, name: string): boolean | number | string | null {
  if (value === null || typeof value === "boolean" || typeof value === "string") return value;
  if (typeof value !== "number" || !Number.isFinite(value)) throw new Error(
    `Malformed Effect Studio server payload: ${name} must be a scalar value.`);
  return value;
}
function rgb(value: unknown, name: string): import("./types").RGB {
  const channels = array(value, name);
  if (channels.length !== 3) throw new Error(`Malformed Effect Studio server payload: ${name} must be an RGB tuple.`);
  return channels.map((channel, index) => number(channel, `${name}[${index}]`)) as import("./types").RGB;
}
function choice<const T extends readonly string[]>(value: unknown, choices: T, name: string): T[number] {
  if (typeof value !== "string" || !choices.includes(value)) throw new Error(
    `Malformed Effect Studio server payload: ${name} is invalid.`);
  return value as T[number];
}
