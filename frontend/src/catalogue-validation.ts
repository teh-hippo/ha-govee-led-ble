import {
  arrayValue,
  assertBoundedJson,
  booleanValue,
  boundedString,
  capabilityValue,
  enumString,
  exactInteger,
  integerValue,
  invalid,
  MAX_JSON_COLLECTION_ITEMS,
  objectValue,
  requireUnique,
  stringValue,
} from "./payload-validation";
import type {
  CatalogueTemplate,
  CustomEffectCatalogue,
  EffectContent,
  EffectStudioCatalogue,
  EffectStudioModeOption,
  ModelEffectCatalogue,
  MusicSettings,
  RGB,
  PaintedContent,
  PaintedEffectTemplate,
  PaletteDiyFamily,
  ReleaseWorkflowCapability,
  ReleaseWorkflowId,
  VideoProfileSetting,
  VideoControls,
  WorkshopTemplate,
} from "./types";
import {
  CUSTOM_CATALOGUE_SCHEMA_VERSION,
  LEGACY_CUSTOM_CATALOGUE_SKU,
  MAX_CATALOGUE_BYTES,
  MAX_CATALOGUE_JSON_NODES,
  MAX_CUSTOM_CATALOGUE_BYTES,
  MAX_EFFECT_NAME_LENGTH,
  MAX_IDENTIFIER_LENGTH,
  PAINTED_EFFECT_IDS,
} from "./validation-constants";

const RELEASE_WORKFLOW_IDS = [
  "native_scenes",
  "edited_palette_scenes",
  "layered_scenes",
  "painted",
  "single",
  "multi",
  "native_music",
  "video",
  "palette_diy",
  "advanced",
  "workshop",
] as const;
const RELEASE_WORKFLOW_APPLICATIONS = [
  "studio",
  "home_assistant",
  "planned",
] as const;
function decodeVideoControls(value: unknown): VideoControls {
  const controls = objectValue(value, "video controls");
  const white = objectValue(controls.white_balance, "white balance control");
  const blankScreen = objectValue(controls.blank_screen, "blank-screen control");
  const blankScreenControls = {
    representation: enumString(
      blankScreen.representation,
      ["camera", "hdmi"] as const,
      "blank-screen representation",
    ),
    duration_min: integerValue(blankScreen.duration_min, "blank-screen duration minimum", 0, 65_535),
    duration_max: integerValue(blankScreen.duration_max, "blank-screen duration maximum", 0, 65_535),
    duration_default: integerValue(blankScreen.duration_default, "blank-screen duration default", 0, 65_535),
  };
  if (
    blankScreenControls.duration_min > blankScreenControls.duration_max
    || blankScreenControls.duration_default < blankScreenControls.duration_min
    || blankScreenControls.duration_default > blankScreenControls.duration_max
  ) {
    invalid("blank-screen duration default is outside its limits");
  }
  return {
    saturation_min: integerValue(controls.saturation_min, "video saturation minimum", 0, 100),
    ...(controls.softness_min === undefined ? {} : {softness_min: integerValue(controls.softness_min, "video softness minimum", 0, 100)}),
    ...(controls.softness_max === undefined ? {} : {softness_max: integerValue(controls.softness_max, "video softness maximum", 0, 100)}),
    video_sensitivity: {
      minimum: integerValue(objectValue(controls.video_sensitivity, "video sensitivity control").minimum, "video sensitivity minimum", 0, 255),
      maximum: integerValue(objectValue(controls.video_sensitivity, "video sensitivity control").maximum, "video sensitivity maximum", 0, 255),
      default: integerValue(objectValue(controls.video_sensitivity, "video sensitivity control").default, "video sensitivity default", 0, 255),
    },
    ...(controls.hdmi_input_count === undefined ? {} : {
      hdmi_input_count: integerValue(controls.hdmi_input_count, "HDMI input count", 0, 16),
    }),
    ...(controls.hdmi_box_effect_max === undefined ? {} : {
      hdmi_box_effect_max: integerValue(controls.hdmi_box_effect_max, "HDMI box effect maximum", 0, 255),
    }),
    color_calibration: {
      minimum: integerValue(objectValue(controls.color_calibration, "colour calibration control").minimum, "colour calibration minimum", 0, 255),
      maximum: integerValue(objectValue(controls.color_calibration, "colour calibration control").maximum, "colour calibration maximum", 0, 255),
      default: arrayValue(objectValue(controls.color_calibration, "colour calibration control").default, "colour calibration default", 4)
        .map(value => integerValue(value, "colour calibration default channel", 0, 255)),
      channels: arrayValue(objectValue(controls.color_calibration, "colour calibration control").channels, "colour calibration channels", 4)
        .map(value => integerValue(value, "colour calibration channel count", 1, 4)),
    },
    white_balance: {
      representation: enumString(white.representation, ["position", "scalar"] as const, "white balance representation"),
      minimum: integerValue(white.minimum, "white balance minimum", 0, 255),
      maximum: integerValue(white.maximum, "white balance maximum", 0, 255),
      default: integerValue(white.default, "white balance default", 0, 255),
    },
    ...(controls.hdr_contrast === undefined ? {} : {
      hdr_contrast: {
        minimum: integerValue(objectValue(controls.hdr_contrast, "HDR contrast control").minimum, "HDR contrast minimum", 0, 255),
        maximum: integerValue(objectValue(controls.hdr_contrast, "HDR contrast control").maximum, "HDR contrast maximum", 0, 255),
      },
    }),
    blank_screen: blankScreenControls,
    brightness_zones: arrayValue(controls.brightness_zones, "brightness zones", 6).map(zone =>
      enumString(zone, ["left", "top", "right", "bottom", "strip_left", "strip_right"] as const, "brightness zone")),
  };
}

const VIDEO_PROFILE_SETTINGS = [
  "capture_region",
  "saturation",
  "sound_effects",
  "video_sensitivity",
  "hdmi_input",
  "hdmi_box_light",
  "color_calibration",
  "white_balance",
  "relative_brightness",
  "whole_relative_brightness",
  "blank_screen",
  "black_border",
  "hdr_contrast",
] as const;
export function decodeCustomCataloguePayload(
  value: unknown,
  decodeContent: (value: unknown) => EffectContent,
): CustomEffectCatalogue {
  assertBoundedJson(
    value,
    "custom-effect catalogue",
    MAX_CUSTOM_CATALOGUE_BYTES,
    MAX_CATALOGUE_JSON_NODES,
  );
  const catalogue = objectValue(value, "custom-effect catalogue");
  const { models: modelPayloads, ...legacyPayload } = catalogue;
  const models = decodeModelCatalogues(modelPayloads, decodeContent);
  const legacy = decodeModelEffectCatalogue(
    legacyPayload,
    "custom-effect catalogue",
    LEGACY_CUSTOM_CATALOGUE_SKU,
    decodeContent,
  );
  if (
    JSON.stringify(legacy) !==
    JSON.stringify(models[LEGACY_CUSTOM_CATALOGUE_SKU])
  ) {
    throw new Error(
      `Malformed Effect Studio server payload: legacy custom-effect catalogue view does not match models.${LEGACY_CUSTOM_CATALOGUE_SKU}.`,
    );
  }
  exactInteger(
    catalogue.schema_version,
    CUSTOM_CATALOGUE_SCHEMA_VERSION,
    "catalogue schema",
  );
  const decoded: EffectStudioCatalogue = {
    ...legacy,
    schema_version: CUSTOM_CATALOGUE_SCHEMA_VERSION,
    sku: LEGACY_CUSTOM_CATALOGUE_SKU,
    models,
  };
  return decoded;
}

function decodeModelCatalogues(
  value: unknown,
  decodeContent: (value: unknown) => EffectContent,
): Record<string, ModelEffectCatalogue> {
  const models = objectValue(value, "custom-effect catalogue models");
  if (!Object.hasOwn(models, LEGACY_CUSTOM_CATALOGUE_SKU)) {
    throw new Error(
      `Malformed Effect Studio server payload: missing catalogue model ${LEGACY_CUSTOM_CATALOGUE_SKU}.`,
    );
  }
  return Object.fromEntries(
    Object.entries(models).map(([key, catalogue]) => {
      const model = boundedString(
        key,
        "catalogue model key",
        MAX_IDENTIFIER_LENGTH,
      );
      return [
        model,
        decodeModelEffectCatalogue(
          catalogue,
          `catalogue model ${model}`,
          model,
          decodeContent,
        ),
      ];
    }),
  );
}

export function decodeModelEffectCatalogue(
  value: unknown,
  name: string,
  expectedSku: string,
  decodeContent: (value: unknown) => EffectContent,
): ModelEffectCatalogue {
  assertBoundedJson(value, name, MAX_CATALOGUE_BYTES, MAX_CATALOGUE_JSON_NODES);
  const catalogue = objectValue(value, name);
  const limits = objectValue(catalogue.limits, `${name} limits`);
  const supports = objectValue(
    catalogue.supports,
    `${name} support capabilities`,
  );
  const apply = objectValue(catalogue.apply, `${name} Apply capabilities`);
  const sku = boundedString(
    catalogue.sku,
    `${name} SKU`,
    MAX_IDENTIFIER_LENGTH,
  );
  if (sku !== expectedSku) {
    throw new Error(
      `Malformed Effect Studio server payload: ${name} is keyed as ${expectedSku} but declares ${sku}.`,
    );
  }
  const musicSensitivityMinimum = integerValue(
    limits.music_sensitivity_min,
    `${name} minimum music sensitivity`,
    0,
    100,
  );
  const musicSensitivityMaximum = integerValue(
    limits.music_sensitivity_max,
    `${name} maximum music sensitivity`,
    0,
    100,
  );
  if (musicSensitivityMinimum > musicSensitivityMaximum) {
    invalid(`${name} music sensitivity limits are inverted`);
  }
  for (const field of ["palette", "speed", "brightness"]) {
    if (Number(limits[`${field}_min`]) > Number(limits[`${field}_max`])) {
      invalid(`${name} ${field} limits are inverted`);
    }
  }
  if (catalogue.painted_addressing !== undefined &&
      arrayValue(catalogue.painted_background, "painted background", 3).length !== 3) {
    invalid("painted background must contain three channels");
  }
  const diyDestinationPolicy = enumString(
    catalogue.diy_destination_policy ?? "fixed",
    ["fixed", "explicit_destination"],
    `${name} DIY destination policy`,
  );
  const diyDestinationRoute = catalogue.diy_destination_route === undefined
    ? undefined
    : boundedString(
        catalogue.diy_destination_route,
        `${name} DIY destination route`,
        MAX_IDENTIFIER_LENGTH,
      );
  if (diyDestinationPolicy === "explicit_destination" && diyDestinationRoute === undefined) {
    invalid(`${name} explicit DIY destination route is missing`);
  }
  return {
    sku,
    ...(catalogue.native_zones === undefined ? {} : {
      native_zones: arrayValue(catalogue.native_zones, `${name} native zones`, 255).map((value) => {
        const zone = objectValue(value, "native zone");
        return {
          id: boundedString(zone.id, "native zone ID", MAX_IDENTIFIER_LENGTH),
          label: boundedString(zone.label, "native zone label", MAX_EFFECT_NAME_LENGTH),
          segment_count: integerValue(zone.segment_count, "native logical segments", 1, 255),
          physical_ic_budget: zone.physical_ic_budget === null ? null : integerValue(zone.physical_ic_budget, "native physical budget", 1, 65535),
        };
      }),
      ...(catalogue.music_zone_modes === undefined ? {} : {
        music_zone_modes: Object.fromEntries(Object.entries(objectValue(catalogue.music_zone_modes, "music source modes"))
          .map(([id, modes]) => [
            boundedString(id, "music source identity", MAX_IDENTIFIER_LENGTH),
            arrayValue(modes, "music source choices", 255).map(mode => boundedString(mode, "music source mode", MAX_IDENTIFIER_LENGTH)),
          ])),
      }),
    }),
    diy_destination_policy: diyDestinationPolicy,
    ...(diyDestinationRoute === undefined ? {} : { diy_destination_route: diyDestinationRoute }),
    diy_destination_min: integerValue(
      catalogue.diy_destination_min ?? 0,
      `${name} DIY destination minimum`,
      0,
      65_535,
    ),
    diy_destination_max: integerValue(
      catalogue.diy_destination_max ?? 65_535,
      `${name} DIY destination maximum`,
      integerValue(catalogue.diy_destination_min ?? 0, `${name} DIY destination minimum`, 0, 65_535),
      65_535,
    ),
    advanced_create: catalogue.advanced_create === undefined
      ? true
      : booleanValue(catalogue.advanced_create, `${name} unrestricted advanced creation`),
    native_diy_templates: arrayValue(
      catalogue.native_diy_templates ?? [],
      `${name} native DIY templates`,
      MAX_JSON_COLLECTION_ITEMS,
    ).map((value, index) => {
      const contract = objectValue(value, `${name} native DIY templates[${index}]`);
      const rateMinimum = integerValue(contract.rate_min, "native DIY minimum rate", 0, 255);
      const rateMaximum = integerValue(contract.rate_max, "native DIY maximum rate", rateMinimum, 255);
      return {
        template_id: integerValue(contract.template_id, "native DIY template ID", 0, 65_535),
        body_effect: integerValue(contract.body_effect, "native DIY body effect", 0, 65_535),
        upload_subtype: integerValue(contract.upload_subtype, "native DIY upload subtype", 0, 255),
        layer_count: integerValue(contract.layer_count, "native DIY layer count", 1, 255),
        palette_min: integerValue(contract.palette_min, "native DIY minimum palette", 1, 8),
        palette_max: integerValue(contract.palette_max, "native DIY maximum palette", 1, 8),
        rate_field: enumString(
          contract.rate_field,
          ["selected_movement_speed", "colour_brightness_speed"],
          "native DIY rate field",
        ),
        rate_min: rateMinimum,
        rate_max: rateMaximum,
        rate_default: integerValue(contract.rate_default, "native DIY default rate", rateMinimum, rateMaximum),
      };
    }),
    ...(catalogue.painted_addressing === undefined ? {} : {
      painted_addressing: enumString(catalogue.painted_addressing, ["segments", "physical_ic"], "painted addressing"),
      painted_background: arrayValue(catalogue.painted_background, "painted background", 3).map(
        (channel) => integerValue(channel, "painted background channel", 0, 255),
      ) as [number, number, number],
    }),
    ...(catalogue.native_actions === undefined ? {} : {
      native_actions: arrayValue(catalogue.native_actions, "native actions", 255).map(value => {
        const action = objectValue(value, "native action");
        return { id: stringValue(action.id, "native action ID"), label: stringValue(action.label, "native action label") };
      }),
    }),
    painted_effects: decodePaintedEffectTemplates(
      catalogue.painted_effects,
      `${name} painted-effect templates`,
    ),
    effects: decodePaletteDiyFamilies(
      catalogue.effects,
      `${name} custom-effect templates`,
    ),
    music_modes: decodeModeOptions(
      catalogue.music_modes,
      `${name} music modes`,
    ),
    music_settings: decodeMusicSettings(catalogue.music_settings),
    video_modes: decodeModeOptions(
      catalogue.video_modes,
      `${name} video modes`,
    ),
    video_settings: decodeVideoSettings(
      catalogue.video_settings,
      `${name} video settings`,
    ),
    ...(catalogue.video_controls === undefined ? {} : {video_controls: decodeVideoControls(catalogue.video_controls)}),
    templates: decodeCatalogueTemplates(
      catalogue.templates,
      `${name} catalogue templates`,
      expectedSku,
      decodeContent,
    ),
    workshop_templates: decodeWorkshopTemplates(
      catalogue.workshop_templates,
      `${name} Workshop templates`,
      expectedSku,
      decodeContent,
    ),
    workflows: decodeReleaseWorkflows(
      catalogue.workflows,
      `${name} release workflows`,
    ),
    supports: {
      multi: capabilityValue(supports.multi, `${name} Multi support`),
      advanced: capabilityValue(
        supports.advanced,
        `${name} advanced support`,
      ),
      workshop: capabilityValue(
        supports.workshop,
        `${name} Workshop support`,
      ),
    },
    limits: {
      speed_min: integerValue(limits.speed_min, `${name} minimum speed`, 0, 100),
      speed_max: integerValue(limits.speed_max, `${name} maximum speed`, 0, 100),
      brightness_min: integerValue(limits.brightness_min, `${name} minimum brightness`, 0, 100),
      brightness_max: integerValue(limits.brightness_max, `${name} maximum brightness`, 0, 100),
      palette_min: integerValue(
        limits.palette_min,
        `${name} minimum palette`,
        1,
        85,
      ),
      palette_max: integerValue(
        limits.palette_max,
        `${name} maximum palette`,
        1,
        85,
      ),
      multi_max: integerValue(
        limits.multi_max,
        `${name} maximum Multi effects`,
        1,
        4,
      ),
      music_sensitivity_min: musicSensitivityMinimum,
      music_sensitivity_max: musicSensitivityMaximum,
    },
    apply: {
      painted: capabilityValue(
        apply.painted,
        `${name} Painted Apply capability`,
      ),
      single: capabilityValue(
        apply.single,
        `${name} Single Apply capability`,
      ),
      multi: capabilityValue(apply.multi, `${name} Multi Apply capability`),
      palette_diy: capabilityValue(
        apply.palette_diy,
        `${name} palette DIY Apply capability`,
      ),
      workshop: capabilityValue(
        apply.workshop,
        `${name} Workshop Apply capability`,
      ),
    },
  };
}


export function decodeMusicSettings(value: unknown): Record<string, MusicSettings> {
  return Object.fromEntries(Object.entries(objectValue(value, "music settings")).map(([mode, raw]) => {
    const settings = objectValue(raw, "music mode settings");
    const parameters = objectValue(settings.parameters, "music parameters");
    const palette = settings.palette === undefined ? undefined : objectValue(settings.palette, "music palette");
    const minimum = palette ? integerValue(palette.min, "music palette minimum", 1, 8) : 1;
    const maximum = palette ? integerValue(palette.max, "music palette maximum", minimum, 8) : 8;
    const defaults = palette ? arrayValue(palette.default, "music default palette", maximum).map((value) => {
      const rgb = arrayValue(value, "music palette colour", 3);
      if (rgb.length !== 3) invalid("music palette colour");
      return rgb.map(channel => integerValue(channel, "music palette channel", 0, 255)) as RGB;
    }) : [];
    if (palette && defaults.length < minimum) invalid("music default palette");
    const colourDefault = settings.colour_default === undefined ? undefined
      : arrayValue(settings.colour_default, "music default colour", 3)
        .map(channel => integerValue(channel, "music default colour channel", 0, 255)) as RGB;
    if (colourDefault && colourDefault.length !== 3) invalid("music default colour");
    return [mode, {
      available: booleanValue(settings.available, "music availability"),
      style: booleanValue(settings.style, "music style"),
      calm_default: booleanValue(settings.calm_default, "music default style"),
      colour: booleanValue(settings.colour, "music colour"),
      ...(colourDefault === undefined ? {} : { colour_default: colourDefault }),
      evidence: settings.evidence === null ? null : boundedString(settings.evidence, "music evidence", 1024),
      palette_size: integerValue(settings.palette_size, "music palette size", 0, 255),
      ...(palette ? { palette: { min: minimum, max: maximum, default: defaults } } : {}),
      parameters: Object.fromEntries(Object.entries(parameters).map(([key, rawSpec]) => {
        const spec = objectValue(rawSpec, "music parameter");
        const kind = enumString(spec.kind, ["number", "switch", "select"] as const, "music parameter kind");
        const min = integerValue(spec.min, "music minimum", 0, 0xffffff);
        const max = integerValue(spec.max, "music maximum", min, 0xffffff);
        const options = arrayValue(spec.options, "music options", 255).map((option) => boundedString(option, "music option", 128));
        const defaultValue = kind === "number" ? integerValue(spec.default, "music default", min, max)
          : kind === "switch" ? booleanValue(spec.default, "music default")
          : enumString(spec.default, options, "music default");
        return [key, {kind, default: defaultValue, min, max, options}];
      })),
    }];
  }));
}

function decodeVideoSettings(
  value: unknown,
  name: string,
): VideoProfileSetting[] {
  const settings = arrayValue(value, name, VIDEO_PROFILE_SETTINGS.length).map(
    (setting, index) =>
      enumString(
        setting,
        VIDEO_PROFILE_SETTINGS,
        `${name}[${index}]`,
      ) as VideoProfileSetting,
  );
  requireUnique(settings, (setting) => setting, name);
  return settings;
}


function decodeCatalogueTemplates(
  value: unknown,
  name: string,
  model: string,
  decodeContent: (value: unknown) => EffectContent,
): CatalogueTemplate[] {
  const templates = arrayValue(value, name, MAX_JSON_COLLECTION_ITEMS).map(
    (item, index): CatalogueTemplate => {
      const template = objectValue(item, `${name}[${index}]`);
      const content = decodeContent(template.content);
      if (
        content.kind !== "h617a_painted" &&
        content.kind !== "h617a_single" &&
        content.kind !== "h6179_single_diy" &&
        content.kind !== "palette_diy" &&
        content.kind !== "music_profile" &&
        content.kind !== "video_profile" &&
        content.kind !== "advanced"
        && content.kind !== "native_effect"
      ) {
        invalid(`${name}[${index}] content is not a supported built-in template`);
      }
      if (
        "model" in content &&
        content.model !== model
      ) {
        invalid(`${name}[${index}] content does not target ${model}`);
      }
      return {
        id: boundedString(
          template.id,
          `${name}[${index}] ID`,
          MAX_IDENTIFIER_LENGTH,
        ),
        label: boundedString(
          template.label,
          `${name}[${index}] label`,
          MAX_EFFECT_NAME_LENGTH,
        ),
        category: enumString(
          template.category,
          ["single-layer", "multi-layer", "music", "video", "advanced"],
          `${name}[${index}] category`,
        ) as CatalogueTemplate["category"],
        content,
        ...(template.rate_min === undefined ? {} : { rate_min: integerValue(template.rate_min, "template minimum rate", 0, 100) }),
      };
    },
  );
  requireUnique(templates, (template) => template.id, `${name} IDs`);
  return templates;
}

function decodeReleaseWorkflows(
  value: unknown,
  name: string,
): ReleaseWorkflowCapability[] {
  const workflows = arrayValue(value, name, RELEASE_WORKFLOW_IDS.length).map(
    (item, index): ReleaseWorkflowCapability => {
      const workflow = objectValue(item, `${name}[${index}]`);
      return {
        id: enumString(
          workflow.id,
          RELEASE_WORKFLOW_IDS,
          `${name}[${index}] ID`,
        ) as ReleaseWorkflowId,
        label: boundedString(
          workflow.label,
          `${name}[${index}] label`,
          MAX_EFFECT_NAME_LENGTH,
        ),
        content_kind: boundedString(
          workflow.content_kind,
          `${name}[${index}] content kind`,
          MAX_IDENTIFIER_LENGTH,
        ),
        application: enumString(
          workflow.application,
          RELEASE_WORKFLOW_APPLICATIONS,
          `${name}[${index}] application`,
        ) as ReleaseWorkflowCapability["application"],
      };
    },
  );
  requireUnique(workflows, (workflow) => workflow.id, `${name} IDs`);
  return workflows;
}

function decodePaintedEffectTemplates(
  value: unknown,
  name: string,
): PaintedEffectTemplate[] {
  const templates = arrayValue(
    value,
    name,
    MAX_JSON_COLLECTION_ITEMS,
  ).map((item, index) => {
    const effect = objectValue(item, `${name}[${index}]`);
    return {
      id: enumString(
        effect.id,
        PAINTED_EFFECT_IDS,
        `${name} ID`,
      ) as PaintedContent["effect"],
      label: boundedString(
        effect.label,
        `${name} label`,
        MAX_EFFECT_NAME_LENGTH,
      ),
    };
  });
  requireUnique(templates, (template) => template.id, `${name} IDs`);
  return templates;
}

function decodePaletteDiyFamilies(
  value: unknown,
  name: string,
): PaletteDiyFamily[] {
  const effects = arrayValue(value, name, MAX_JSON_COLLECTION_ITEMS).map(
    (item, index) => {
      const effect = objectValue(item, `${name}[${index}]`);
      const variations = arrayValue(
        effect.variations,
        `${name}[${index}].variations`,
        MAX_JSON_COLLECTION_ITEMS,
      );
      if (variations.length === 0) {
        throw new Error(
          "Malformed Effect Studio server payload: custom-effect template has no variations.",
        );
      }
      const decoded: PaletteDiyFamily = {
        ...(effect.palette_min === undefined ? {} : { palette_min: integerValue(effect.palette_min, "family palette minimum", 1, 85) }),
        ...(effect.secondary_palette === undefined ? {} : {
          secondary_palette: (() => {
            const bounds = objectValue(effect.secondary_palette, "secondary palette bounds");
            const minimum = integerValue(bounds.min, "secondary palette minimum", 1, 85);
            const maximum = integerValue(bounds.max, "secondary palette maximum", minimum, 85);
            return { min: minimum, max: maximum };
          })(),
        }),
        ...(effect.palette_labels === undefined ? {} : {
          palette_labels: (() => {
            const labels = arrayValue(effect.palette_labels, "native palette labels", 2);
            if (labels.length !== 2) invalid("native palette labels require two names");
            return labels.map(value => boundedString(value, "palette label", MAX_EFFECT_NAME_LENGTH)) as [string, string];
          })(),
        }),
        ...(effect.palette_max === undefined ? {} : { palette_max: integerValue(effect.palette_max, "family palette maximum", 1, 85) }),
        rate_min: integerValue(effect.rate_min, `${name} minimum rate`, 0, 100),
        ...(effect.multi_rate_min === undefined ? {} : { multi_rate_min: integerValue(effect.multi_rate_min, `${name} Multi minimum rate`, 0, 100) }),
        rate_max: integerValue(effect.rate_max, `${name} maximum rate`, 0, 100),
        id: boundedString(
          effect.id,
          `${name}[${index}] ID`,
          MAX_IDENTIFIER_LENGTH,
        ),
        label: boundedString(
          effect.label,
          `${name}[${index}] label`,
          MAX_EFFECT_NAME_LENGTH,
        ),
        family: integerValue(
          effect.family,
          `${name}[${index}] family`,
          0,
          255,
        ),
        variations: variations.map((item, variationIndex) => {
          const variation = objectValue(
            item,
            `${name}[${index}].variations[${variationIndex}]`,
          );
          return {
            id: boundedString(
              variation.id,
              `${name}[${index}].variations[${variationIndex}] ID`,
              MAX_IDENTIFIER_LENGTH,
            ),
            label: boundedString(
              variation.label,
              `${name}[${index}].variations[${variationIndex}] label`,
              MAX_EFFECT_NAME_LENGTH,
            ),
            variant: integerValue(
              variation.variant,
              `${name}[${index}].variations[${variationIndex}] variant`,
              0,
              255,
            ),
          };
        }),
        supports_multi: booleanValue(
          effect.supports_multi,
          `${name}[${index}] Multi support`,
        ),
        rate: enumString(
          effect.rate,
          ["speed", "sensitivity", "none"],
          `${name}[${index}] rate parameter`,
        ) as "speed" | "sensitivity",
        category: enumString(
          effect.category,
          ["single_layer", "native"],
          `${name}[${index}] category`,
        ) as "single_layer" | "native",
      };
      requireUnique(
        decoded.variations,
        (variation) => variation.id,
        `${name}[${index}] variation IDs`,
      );
      if (decoded.rate_min > decoded.rate_max) invalid(`${name} rate limits are inverted`);
      requireUnique(decoded.variations, (variation) => String(variation.variant), `${name} variation values`);
      return decoded;
    },
  );
  requireUnique(effects, (effect) => effect.id, `${name} IDs`);
  requireUnique(effects, (effect) => String(effect.family), `${name} family values`);
  return effects;
}

function decodeModeOptions(
  value: unknown,
  name: string,
): EffectStudioModeOption[] {
  const modes = arrayValue(value, name, MAX_JSON_COLLECTION_ITEMS).map(
    (item, index) => {
      const mode = objectValue(item, `${name}[${index}]`);
      return {
        id: boundedString(
          mode.id,
          `${name}[${index}] ID`,
          MAX_IDENTIFIER_LENGTH,
        ),
        label: boundedString(
          mode.label,
          `${name}[${index}] label`,
          MAX_EFFECT_NAME_LENGTH,
        ),
      };
    },
  );
  requireUnique(modes, (mode) => mode.id, `${name} IDs`);
  return modes;
}

function decodeWorkshopTemplates(
  value: unknown,
  name: string,
  model: string,
  decodeContent: (value: unknown) => EffectContent,
): WorkshopTemplate[] {
  const templates = arrayValue(value, name, MAX_JSON_COLLECTION_ITEMS).map(
    (item, index): WorkshopTemplate => {
      const template = objectValue(item, `${name}[${index}]`);
      const content = decodeContent(template.content);
      if (content.kind !== "workshop" || content.model !== model) {
        invalid(`${name}[${index}] content does not target ${model}`);
      }
      return {
        id: boundedString(
          template.id,
          `${name}[${index}] ID`,
          MAX_IDENTIFIER_LENGTH,
        ),
        label: boundedString(
          template.label,
          `${name}[${index}] label`,
          MAX_EFFECT_NAME_LENGTH,
        ),
        content,
      };
    },
  );
  requireUnique(templates, (template) => template.id, `${name} IDs`);
  return templates;
}
