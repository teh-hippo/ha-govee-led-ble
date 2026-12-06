import type {
  AdvancedContent,
  BuiltinSceneContent,
  CatalogueTemplateDefaultDetail,
  DeviceCapabilities,
  EditorApiInfo,
  EffectContent,
  EffectUserState,
  EffectLayer,
  TypedMixedDiyContent,
  TypedSingleDiyContent,
  JsonObject,
  KnownEffectContent,
  LayeredSceneContent,
  LibraryItem,
  LibrarySnapshot,
  MusicProfileContent,
  NativeEffectContent,
  PaletteSceneContent,
  PaletteDiyEffectContent,
  PreviewHealthStatus,
  PreviewStatus,
  RelativeBrightness,
  RGB,
  SceneCatalogue,
  SceneDetail,
  SceneSummary,
  VideoProfileContent,
  LayeredRetainedSceneContent,
  RgbRetainedSceneContent,
} from "./types";
import { decodeCustomCataloguePayload, decodeModelEffectCatalogue, decodeMusicSettings } from "./catalogue-validation";
import {
  EDITOR_API_VERSION,
  EFFECT_COMPILER_VERSION,
  EFFECT_SCHEMA_VERSION,
} from "./contracts";
import {
  arrayValue,
  assertBoundedJson,
  booleanValue,
  boundedString,
  boundedStringAllowEmpty,
  byteValue,
  capabilityValue,
  enumString,
  exactInteger,
  hexString,
  integerValue,
  invalid,
  MAX_JSON_COLLECTION_ITEMS,
  MAX_JSON_STRING_LENGTH,
  MAX_SAFE_REVISION,
  nullableInteger,
  objectValue,
  requireUnique,
  stringValue,
} from "./payload-validation";
import { PREVIEW_PHASES } from "./types";
import { installLibraryItemEditorMetadata } from "./effect-editor-model";
import {
  LAYER_UNKNOWN_FLAGS_MASK,
  MAX_CATALOGUE_BYTES,
  MAX_CATALOGUE_JSON_NODES,
  MAX_DEPLOYMENT_RECORDS,
  MAX_EDITOR_DEVICES,
  MAX_EFFECT_DOCUMENT_BYTES,
  MAX_EFFECT_NAME_LENGTH,
  MAX_IDENTIFIER_LENGTH,
  MAX_LIBRARY_ITEMS,
  MAX_SCENE_CATALOGUE_ENTRIES,
  MAX_TIMESTAMP_LENGTH,
  MAX_USER_STATE_NAVIGATION_BYTES,
  MOVEMENT_UNKNOWN_FLAGS_MASK,
  PALETTE_CONFIG_RESERVED_MASK,
  PAINTED_EFFECT_IDS,
  SCENE_TRAILING_PADDING_MAX,
} from "./validation-constants";
import { NATIVE_EFFECT_MODELS, nativeEffectPolicy } from "./native-effect-policies";

const VERIFICATION_CONFIDENCE = [
  "exact_session",
  "activation_match",
  "settings_match",
  "mode_match",
  "write_completed",
  "unknown",
] as const;
type WireOpaqueContent = Record<string, unknown> & { kind: string };
type WireEffectContent = KnownEffectContent | WireOpaqueContent;

export function decodeCustomCatalogue(value: unknown) {
  return decodeCustomCataloguePayload(value, decodeEffectContent);
}

export function decodeEditorApiInfo(value: unknown): EditorApiInfo {
  const info = objectValue(value, "editor info");
  const limits = objectValue(info.limits, "editor limits");
  return {
    integration_version: info.integration_version == null
      ? null
      : boundedString(info.integration_version, "integration version", MAX_IDENTIFIER_LENGTH),
    api_version: integerValue(info.api_version, "API version", 1),
    effect_schema_version: integerValue(
      info.effect_schema_version,
      "effect schema version",
      1,
    ),
    compiler_version: integerValue(
      info.compiler_version,
      "compiler version",
      1,
    ),
    limits: {
      effect_name: exactInteger(
        limits.effect_name,
        MAX_EFFECT_NAME_LENGTH,
        "effect-name limit",
      ),
      effect_document_bytes: exactInteger(
        limits.effect_document_bytes,
        MAX_EFFECT_DOCUMENT_BYTES,
        "effect-document limit",
      ),
      devices: exactInteger(
        limits.devices,
        MAX_EDITOR_DEVICES,
        "device limit",
      ),
      library_items: exactInteger(
        limits.library_items,
        MAX_LIBRARY_ITEMS,
        "library-item limit",
      ),
      deployment_records: exactInteger(
        limits.deployment_records,
        MAX_DEPLOYMENT_RECORDS,
        "deployment limit",
      ),
      scene_catalogue_entries: exactInteger(
        limits.scene_catalogue_entries,
        MAX_SCENE_CATALOGUE_ENTRIES,
        "scene catalogue limit",
      ),
    },
  };
}

export function decodeDevices(value: unknown): DeviceCapabilities[] {
  const devices = arrayValue(value, "devices", MAX_EDITOR_DEVICES).map((item, index) => {
    const device = objectValue(item, `devices[${index}]`);
    const effects = objectValue(
      device.custom_effects,
      `devices[${index}].custom_effects`,
    );
    const profiles = objectValue(
      device.profiles,
      `devices[${index}].profiles`,
    );
    const model = boundedString(device.model, `devices[${index}].model`, MAX_IDENTIFIER_LENGTH);
    const physicalIcCapacity = device.physical_ic_capacity == null
      ? undefined
      : integerValue(device.physical_ic_capacity, "physical IC capacity", 1, 32767);
    const physicalIcCount = device.physical_ic_count == null
      ? undefined
      : integerValue(device.physical_ic_count, "physical IC count", 1, physicalIcCapacity ?? 32767);
    return {
      config_entry_id: boundedString(
        device.config_entry_id,
        `devices[${index}].config_entry_id`,
        MAX_IDENTIFIER_LENGTH,
      ),
      light_entity_id: optionalLightEntityId(
        device.light_entity_id,
        `devices[${index}].light_entity_id`,
      ),
      can_read: booleanValue(device.can_read, `devices[${index}].can_read`),
      can_control: booleanValue(device.can_control, `devices[${index}].can_control`),
      model,
      ...(device.effect_compatibilities === undefined ? {} : {
        effect_compatibilities: decodeEffectCompatibilities(device.effect_compatibilities),
      }),
      ...(device.compatibility_revision === undefined ? {} : {
        compatibility_revision: boundedString(device.compatibility_revision, "compatibility revision", MAX_IDENTIFIER_LENGTH),
      }),
      ...(device.diy_destination_authority === undefined ? {} : {
        diy_destination_authority: boundedString(
          device.diy_destination_authority,
          "DIY destination authority",
          MAX_IDENTIFIER_LENGTH,
        ),
      }),
      ...(device.static_composition === undefined ? {} : {
        static_composition: booleanValue(device.static_composition, "static composition capability"),
      }),
      ...(device.catalogue === undefined ? {} : {
        catalogue: decodeModelEffectCatalogue(device.catalogue, `devices[${index}].catalogue`, model, decodeEffectContent),
      }),
      support_quality: enumString(
        device.support_quality,
        ["experimental", "supported"],
        `devices[${index}].support_quality`,
      ),
      confirmation_issue: device.confirmation_issue == null
        ? null
        : integerValue(device.confirmation_issue, "confirmation issue", 1),
      ...(device.show_experimental_feedback === undefined ? {} : {
        show_experimental_feedback: booleanValue(device.show_experimental_feedback, "experimental feedback preference"),
      }),
      ...(device.live_restore === undefined ? {} : {
        live_restore: booleanValue(device.live_restore, "Live restore support"),
      }),
      hw_version: device.hw_version == null ? null : boundedString(device.hw_version, "hardware version", MAX_IDENTIFIER_LENGTH),
      fw_version: device.fw_version == null ? null : boundedString(device.fw_version, "firmware version", MAX_IDENTIFIER_LENGTH),
      subordinate_20_version: device.subordinate_20_version == null
        ? null
        : boundedString(device.subordinate_20_version, "sub-controller 20 version", MAX_IDENTIFIER_LENGTH),
      subordinate_21_version: device.subordinate_21_version == null
        ? null
        : boundedString(device.subordinate_21_version, "sub-controller 21 version", MAX_IDENTIFIER_LENGTH),
      display_name: boundedString(
        device.display_name,
        `devices[${index}].display_name`,
        MAX_IDENTIFIER_LENGTH,
      ),
      segment_count: integerValue(
        device.segment_count,
        `devices[${index}].segment_count`,
        0,
        65_535,
      ),
      ...(physicalIcCount === undefined ? {} : {
        physical_ic_count: physicalIcCount,
      }),
      ...(physicalIcCapacity === undefined ? {} : {
        physical_ic_capacity: physicalIcCapacity,
      }),
      ...(device.music_settings === undefined ? {} : {
        music_settings: decodeMusicSettings(device.music_settings),
      }),
      ...(device.retained_music_edit === undefined ? {} : {
        retained_music_edit: decodeRetainedMusicEdit(device.retained_music_edit),
      }),
      custom_effects: {
        painted: capabilityValue(effects.painted, "painted capability"),
        single: capabilityValue(effects.single, "single capability"),
        multi: capabilityValue(effects.multi, "multi capability"),
        palette_diy: capabilityValue(
          effects.palette_diy,
          "palette DIY capability",
        ),
        advanced: capabilityValue(effects.advanced, "advanced capability"),
        workshop: capabilityValue(effects.workshop, "Workshop capability"),
      },
      profiles: {
        music: capabilityValue(profiles.music, "music profile capability"),
        video: capabilityValue(profiles.video, "video profile capability"),
      },
      ...(device.video_control_states === undefined ? {} : {
        video_control_states: Object.fromEntries(Object.entries(objectValue(device.video_control_states, "video control states"))
          .map(([control, state]) => [control, capabilityValue(state, `video control ${control}`)])),
      }),
      readback: boundedString(
        device.readback,
        `devices[${index}].readback`,
        MAX_IDENTIFIER_LENGTH,
      ),
      effect_categories: stringArray(
        device.effect_categories,
        `devices[${index}].effect_categories`,
        MAX_IDENTIFIER_LENGTH,
      ),
      preview_health: decodePreviewHealthStatus(
        device.preview_health,
      ),
      active_state:
        device.active_state === null
          ? null
          : decodeObservedEffectState(
              device.active_state,
              `devices[${index}].active_state`,
            ),
      ...(device.active_workspace === undefined
        ? {}
        : {
            active_workspace:
              device.active_workspace === null
                ? null
                : decodeActiveEffectWorkspace(
                    device.active_workspace,
                    `devices[${index}].active_workspace`,
                  ),
          }),
    };
  });
  requireUnique(devices, (device) => device.config_entry_id, "device IDs");
  return devices;
}

export function decodeEffectCompatibility(value: unknown): import("./types").EffectCompatibility {
  const result = objectValue(value, "effect compatibility");
  return {
    state: enumString(result.state, ["compatible", "incompatible", "unknown", "geometry_pending"] as const, "compatibility state"),
    reasons: arrayValue(result.reasons, "compatibility reasons", MAX_JSON_COLLECTION_ITEMS).map(reason =>
      boundedString(reason, "compatibility reason", MAX_JSON_STRING_LENGTH)),
    ...(result.version === undefined ? {} : {version: integerValue(result.version, "compatibility version", 1, MAX_SAFE_REVISION)}),
    ...(result.template === undefined ? {} : {template: catalogueRef(result.template, "target scene template")}),
  };
}

function decodeEffectCompatibilities(value: unknown): Record<string, import("./types").EffectCompatibility> {
  const results = objectValue(value, "effect compatibilities");
  if (Object.keys(results).length > MAX_LIBRARY_ITEMS) invalid("Too many effect compatibility results");
  return Object.fromEntries(Object.entries(results).map(([id, result]) => [
    boundedString(id, "effect compatibility ID", MAX_IDENTIFIER_LENGTH), decodeEffectCompatibility(result),
  ]));
}

export function decodeRetainedMusicEdit(value: unknown): import("./types").RetainedMusicEdit | null {
  if (value === null) return null;
  const edit = objectValue(value, "retained music edit");
  return {
    mode: boundedString(edit.mode, "retained music mode", MAX_IDENTIFIER_LENGTH),
    revision: integerValue(edit.revision, "music body revision", 0, Number.MAX_SAFE_INTEGER),
    parameters: objectValue(edit.parameters, "retained music parameters") as import("./types").JsonObject,
    calm: edit.calm === null ? null : booleanValue(edit.calm, "retained music style"),
    settings: decodeMusicSettings({ retained: edit.settings }).retained,
  };
}

function optionalLightEntityId(value: unknown, name: string): string | null {
  if (value === undefined || value === null) {
    return null;
  }
  const entityId = boundedString(value, name, MAX_IDENTIFIER_LENGTH);
  if (!entityId.startsWith("light.") || entityId.length === "light.".length) {
    invalid(`${name} must identify a light entity`);
  }
  return entityId;
}

export function decodeEffectUserState(value: unknown): EffectUserState {
  const state = objectValue(value, "user state");
  assertBoundedJson(
    state.navigation,
    "user-state navigation",
    MAX_USER_STATE_NAVIGATION_BYTES,
  );
  return {
    owner_id: boundedString(
      state.owner_id,
      "user-state owner",
      MAX_IDENTIFIER_LENGTH,
    ),
    recent_colours: arrayValue(
      state.recent_colours,
      "user-state recent colours",
      12,
    ).map((colour, index) =>
      rgbValue(colour, `user-state recent colours[${index}]`),
    ),
    selected_config_entry_id: nullableBoundedString(
      state.selected_config_entry_id,
      "user-state selected config entry ID",
    ),
    navigation: objectValue(
      state.navigation,
      "user-state navigation",
    ) as JsonObject,
  };
}

function decodeObservedEffectState(value: unknown, name: string) {
  const state = objectValue(value, name);
  const activeEffect =
    state.active_effect === null
      ? null
      : decodeActiveEffectHint(state.active_effect, `${name}.active_effect`);
  const confidence = enumString(
    state.confidence,
    VERIFICATION_CONFIDENCE,
    `${name}.confidence`,
  );
  if (activeEffect !== null && activeEffect.confidence !== confidence) {
    invalid(`${name} active-effect confidence does not match the observation`);
  }

  return {
    config_entry_id: boundedString(
      state.config_entry_id,
      `${name}.config_entry_id`,
      MAX_IDENTIFIER_LENGTH,
    ),
    mode: boundedString(state.mode, `${name}.mode`, MAX_IDENTIFIER_LENGTH),
    observed_at: timestampString(state.observed_at, `${name}.observed_at`),
    confidence,
    diy_code: nullableInteger(state.diy_code, `${name}.diy_code`, 0, 65_535),
    effect:
      state.effect === null
        ? null
        : boundedString(state.effect, `${name}.effect`, MAX_IDENTIFIER_LENGTH),
    native_mode:
      state.native_mode === null
        ? null
        : boundedString(
            state.native_mode,
            `${name}.native_mode`,
            MAX_IDENTIFIER_LENGTH,
          ),
    matched_operation_id:
      state.matched_operation_id === null
        ? null
        : boundedString(
            state.matched_operation_id,
            `${name}.matched_operation_id`,
            MAX_IDENTIFIER_LENGTH,
          ),
    active_effect: activeEffect,
  };
}

function decodeActiveEffectWorkspace(value: unknown, name: string) {
  const workspace = objectValue(value, name);
  return {
    config_entry_id: boundedString(
      workspace.config_entry_id,
      `${name}.config_entry_id`,
      MAX_IDENTIFIER_LENGTH,
    ),
    model: boundedString(
      workspace.model,
      `${name}.model`,
      MAX_IDENTIFIER_LENGTH,
    ),
    selector_label: boundedString(
      workspace.selector_label,
      `${name}.selector_label`,
      MAX_EFFECT_NAME_LENGTH,
    ),
    content: decodeEffectContent(workspace.content),
    content_hash: contentHash(
      workspace.content_hash,
      `${name}.content_hash`,
    ),
    origin: decodeOrigin(workspace.origin),
    observable_signature: boundedString(
      workspace.observable_signature,
      `${name}.observable_signature`,
      MAX_IDENTIFIER_LENGTH,
    ),
    updated_at: timestampString(workspace.updated_at, `${name}.updated_at`),
    generation: integerValue(
      workspace.generation,
      `${name}.generation`,
      1,
      MAX_SAFE_REVISION,
    ),
    confidence: enumString(
      workspace.confidence,
      VERIFICATION_CONFIDENCE,
      `${name}.confidence`,
    ),
  };
}

function decodeActiveEffectHint(value: unknown, name: string) {
  const hint = objectValue(value, name);
  const origin = objectValue(hint.origin, `${name}.origin`);
  const sourceKind = enumString(
    hint.source_kind,
    ["saved_effect", "snapshot", "deleted_effect"] as const,
    `${name}.source_kind`,
  );
  const itemId =
    hint.item_id === null
      ? null
      : boundedString(hint.item_id, `${name}.item_id`, MAX_IDENTIFIER_LENGTH);
  const itemVersion = nullableInteger(
    hint.item_version,
    `${name}.item_version`,
    1,
    MAX_SAFE_REVISION,
  );
  if (sourceKind === "saved_effect" ? itemId === null || itemVersion === null : itemId !== null || itemVersion !== null) {
    invalid(`${name} has inconsistent library identity`);
  }
  return {
    source_kind: sourceKind,
    selector_label: boundedString(
      hint.selector_label,
      `${name}.selector_label`,
      MAX_IDENTIFIER_LENGTH,
    ),
    content_hash: contentHash(hint.content_hash, `${name}.content_hash`),
    origin: {
      kind: boundedString(
        origin.kind,
        `${name}.origin.kind`,
        MAX_IDENTIFIER_LENGTH,
      ),
      source_id:
        origin.source_id === null
          ? null
          : boundedString(
              origin.source_id,
              `${name}.origin.source_id`,
              MAX_IDENTIFIER_LENGTH,
            ),
    },
    observable_signature: boundedString(
      hint.observable_signature,
      `${name}.observable_signature`,
      MAX_IDENTIFIER_LENGTH,
    ),
    confidence: enumString(
      hint.confidence,
      VERIFICATION_CONFIDENCE,
      `${name}.confidence`,
    ),
    item_id: itemId,
    item_version: itemVersion,
  };
}

export function decodeLibrarySnapshot(value: unknown): LibrarySnapshot {
  const snapshot = objectValue(value, "library snapshot");
  const decoded: LibrarySnapshot = {
    generation:
      snapshot.generation === undefined
        ? 0
        : integerValue(
            snapshot.generation,
            "library generation",
            0,
            MAX_SAFE_REVISION,
          ),
    items: arrayValue(
      snapshot.items,
      "library items",
      MAX_LIBRARY_ITEMS,
    ).map((item, index) => {
      const summary = objectValue(item, `library items[${index}]`);
      const template =
        summary.template === undefined
          ? undefined
          : catalogueRef(summary.template, `library items[${index}].template`);
      const model =
        summary.model === undefined
          ? undefined
          : boundedString(
              summary.model,
              `library items[${index}].model`,
              MAX_IDENTIFIER_LENGTH,
            );
      return {
        id: boundedString(summary.id, "library item ID", MAX_IDENTIFIER_LENGTH),
        version: revisionValue(summary.version, "library item version", 1),
        updated_at: timestampString(summary.updated_at, "library item timestamp"),
        name: boundedString(
          summary.name,
          "library item name",
          MAX_EFFECT_NAME_LENGTH,
        ),
        kind: boundedString(
          summary.kind,
          "library item kind",
          MAX_IDENTIFIER_LENGTH,
        ),
        content_hash: contentHash(summary.content_hash, "library item content hash"),
        origin: decodeOrigin(summary.origin),
        ...(model ? { model } : {}),
        ...(template ? { template } : {}),
        ...(summary.native_workflow === undefined ? {} : {
          native_workflow: enumString(summary.native_workflow, ["painted", "single", "multi", "advanced", "layered_scenes"], "native workflow"),
        }),
      };
    }),
  };
  requireUnique(decoded.items, (item) => item.id, "library item IDs");
  return decoded;
}

export function decodeLibraryItem(value: unknown): LibraryItem {
  assertBoundedJson(value, "library item", MAX_EFFECT_DOCUMENT_BYTES);
  const item = objectValue(value, "library item");
  const target =
    item.target_hint === undefined
      ? undefined
      : objectValue(item.target_hint, "target hint");
  return installLibraryItemEditorMetadata({
    schema_version: exactInteger(
      item.schema_version,
      EFFECT_SCHEMA_VERSION,
      "effect schema version",
    ),
    id: boundedString(item.id, "effect ID", MAX_IDENTIFIER_LENGTH),
    version: revisionValue(item.version, "effect version", 1),
    updated_at: timestampString(item.updated_at, "effect timestamp"),
    name: boundedString(item.name, "effect name", MAX_EFFECT_NAME_LENGTH),
    content: decodeEffectContent(item.content),
    content_hash: contentHash(item.content_hash, "effect content hash"),
    origin: decodeOrigin(item.origin),
    extensions: boundedRecord(item.extensions, "effect extensions"),
    ...(target
      ? {
          target_hint: {
            model:
              target.model === null
                ? null
                : boundedString(
                    target.model,
                    "target model",
                    MAX_IDENTIFIER_LENGTH,
                  ),
            segment_count:
              target.segment_count === null
                ? null
                : integerValue(
                    target.segment_count,
                    "target segment count",
                    1,
                    65_535,
                  ),
          },
        }
      : {}),
  });
}

export function decodePreviewStatus(value: unknown): PreviewStatus {
  const status = objectValue(value, "preview status");
  return {
    session_id: boundedString(
      status.session_id,
      "preview session ID",
      MAX_IDENTIFIER_LENGTH,
    ),
    revision: integerValue(
      status.revision,
      "preview revision",
      0,
      MAX_SAFE_REVISION,
    ),
    sequence: integerValue(
      status.sequence,
      "preview sequence",
      0,
      MAX_SAFE_REVISION,
    ),
    config_entry_id: boundedString(
      status.config_entry_id,
      "preview config entry ID",
      MAX_IDENTIFIER_LENGTH,
    ),
    phase: enumString(status.phase, PREVIEW_PHASES, "preview phase"),
    content_kind: boundedString(
      status.content_kind,
      "preview content kind",
      MAX_IDENTIFIER_LENGTH,
    ),
    confidence: enumString(
      status.confidence,
      VERIFICATION_CONFIDENCE,
      "preview confidence",
    ),
    error_code:
      status.error_code === null
        ? null
        : boundedString(
            status.error_code,
            "preview error code",
            MAX_IDENTIFIER_LENGTH,
          ),
    error_message:
      status.error_message === null
          ? null
          : boundedString(
              status.error_message,
              "preview error message",
              MAX_JSON_STRING_LENGTH,
            ),
    write_disposition: enumString(
      status.write_disposition,
      ["not_started", "may_have_started", "completed", "unknown"],
      "preview write disposition",
    ),
    persist_default: booleanValue(
      status.persist_default,
      "preview persist default",
    ),
    scene_id:
      status.scene_id === null
        ? null
        : integerValue(
            status.scene_id,
            "preview scene ID",
            0,
            0xffff,
          ),
    effect_id:
      status.effect_id === null
        ? null
        : integerValue(
            status.effect_id,
            "preview effect ID",
            0,
            0xffff,
          ),
    default_action:
      status.default_action === null
        ? null
        : enumString(
            status.default_action,
            ["set", "reset"],
            "preview default action",
          ),
    storage_only:
      status.storage_only === undefined
        ? false
        : booleanValue(status.storage_only, "preview storage-only status"),
  };
}

export function decodePreviewHealthStatus(
  value: unknown,
): PreviewHealthStatus {
  const status = objectValue(value, "preview health");
  return {
    config_entry_id: boundedString(
      status.config_entry_id,
      "preview health config entry ID",
      MAX_IDENTIFIER_LENGTH,
    ),
    revision: integerValue(
      status.revision,
      "preview health revision",
      0,
      MAX_SAFE_REVISION,
    ),
    phase: enumString(
      status.phase,
      ["healthy", "checking", "degraded"],
      "preview health phase",
    ),
    incident_id:
      status.incident_id === null
        ? null
        : boundedString(
            status.incident_id,
            "preview health incident ID",
            MAX_IDENTIFIER_LENGTH,
          ),
    error_code:
      status.error_code === null
        ? null
        : boundedString(
            status.error_code,
            "preview health error code",
            MAX_IDENTIFIER_LENGTH,
          ),
    error_message:
      status.error_message === null
        ? null
        : boundedString(
            status.error_message,
            "preview health error message",
            MAX_JSON_STRING_LENGTH,
          ),
    write_disposition: enumString(
      status.write_disposition,
      ["not_started", "may_have_started", "completed", "unknown"],
      "preview health write disposition",
    ),
    checked_at: timestampString(
      status.checked_at,
      "preview health checked time",
    ),
  };
}

export function decodeSceneCatalogue(value: unknown): SceneCatalogue {
  assertBoundedJson(
    value,
    "scene catalogue",
    MAX_CATALOGUE_BYTES,
    MAX_CATALOGUE_JSON_NODES,
  );
  const catalogue = objectValue(value, "scene catalogue");
  return {
    schema_version: integerValue(
      catalogue.schema_version,
      "scene catalogue schema",
      1,
    ),
    sku: boundedString(catalogue.sku, "scene catalogue SKU", MAX_IDENTIFIER_LENGTH),
    enabled: booleanValue(catalogue.enabled, "scene catalogue enabled"),
    categories: arrayValue(
      catalogue.categories,
      "scene categories",
      MAX_JSON_COLLECTION_ITEMS,
    ).map((item, index) => {
      const category = objectValue(item, `scene categories[${index}]`);
      return {
        id: integerValue(category.id, "scene category ID", 0, 65_535),
        name: boundedString(
          category.name,
          "scene category name",
          MAX_EFFECT_NAME_LENGTH,
        ),
      };
    }),
    scenes: arrayValue(
      catalogue.scenes,
      "scenes",
      MAX_SCENE_CATALOGUE_ENTRIES,
    ).map(decodeSceneSummary),
  };
}

export function decodeSceneDetail(value: unknown): SceneDetail {
  const detail = objectValue(value, "scene detail");
  assertBoundedJson(
    {
      scene: detail.scene,
      content: detail.content,
      catalogue_content: detail.catalogue_content,
    },
    "scene detail",
    MAX_EFFECT_DOCUMENT_BYTES * 2,
  );
  const content = decodeEffectContent(detail.content);
  const catalogueContent = decodeEffectContent(detail.catalogue_content);
  if (
    content.kind !== "scene_builtin" &&
    content.kind !== "scene_palette" &&
    content.kind !== "scene_layered" &&
    !(content.kind === "native_effect" && content.template !== null)
  ) {
    invalid("scene detail content is unsupported");
  }
  if (
    catalogueContent.kind !== "scene_builtin" &&
    catalogueContent.kind !== "scene_palette" &&
    catalogueContent.kind !== "scene_layered" &&
    !(catalogueContent.kind === "native_effect" && catalogueContent.template !== null)
  ) {
    invalid("scene detail catalogue content is unsupported");
  }
  const scene = decodeSceneSummary(detail.scene);
  return {
    scene,
    content: content as SceneDetail["content"],
    catalogue_content: catalogueContent as SceneDetail["content"],
    has_default: booleanValue(detail.has_default, "scene stored default"),
  };
}

export function decodeCatalogueTemplateDefaultDetail(
  value: unknown,
): CatalogueTemplateDefaultDetail {
  const detail = objectValue(value, "catalogue-template default detail");
  assertBoundedJson(
    {
      content: detail.content,
      catalogue_content: detail.catalogue_content,
    },
    "catalogue-template default detail",
    MAX_EFFECT_DOCUMENT_BYTES * 2,
  );
  const content = decodeEffectContent(detail.content);
  const catalogueContent = decodeEffectContent(detail.catalogue_content);
  const supported = new Set([
    "native_effect",
    "h617a_painted",
    "h617a_single",
    "h6179_single_diy",
    "palette_diy",
    "music_profile",
    "video_profile",
    "advanced",
  ]);
  if (!supported.has(content.kind) || !supported.has(catalogueContent.kind)) {
    invalid("catalogue-template default content is unsupported");
  }
  if ((content.kind === "advanced" && content.native_diy === undefined) ||
      (catalogueContent.kind === "advanced" && catalogueContent.native_diy === undefined)) {
    invalid("catalogue-template native DIY identity is missing");
  }
  return {
    template_id: boundedString(
      detail.template_id,
      "catalogue-template ID",
      MAX_IDENTIFIER_LENGTH,
    ),
    content: content as CatalogueTemplateDefaultDetail["content"],
    catalogue_content:
      catalogueContent as CatalogueTemplateDefaultDetail["catalogue_content"],
    has_default: booleanValue(
      detail.has_default,
      "catalogue-template stored default",
    ),
  };
}

export function decodeEffectContent(value: unknown): EffectContent {
  assertBoundedJson(value, "effect content", MAX_EFFECT_DOCUMENT_BYTES);
  const content = objectValue(value, "effect content");
  const kind = boundedString(
    content.kind,
    "effect content kind",
    MAX_IDENTIFIER_LENGTH,
  );
  switch (kind) {
    case "static_rgb": {
      const segments = arrayValue(content.segments, "static RGB segments", MAX_JSON_COLLECTION_ITEMS);
      if (segments.length === 0) invalid("static RGB composition must not be empty");
      return {
        kind,
        segments: segments.map((colour, index) => colour === null ? null : rgbValue(colour, `static RGB segment ${index}`)),
        rgb_scale: integerValue(content.rgb_scale, "RGB scale", 0, 100),
      };
    }
    case "native_effect":
      return nativeEffectContent(content);
    case "h617a_painted":
      const addressing = content.addressing === undefined ? "segments" : enumString(
        content.addressing, ["segments", "physical_ic"], "painted addressing",
      );
      const paintedSegments = arrayValue(
        content.segments,
        "painted segments",
        255,
      );
      if (paintedSegments.length === 0) invalid("painted effect must not be empty");
      return {
        kind,
        ...(content.addressing === undefined ? {} : { addressing }),
        ...(content.model === undefined ? {} : { model: boundedString(content.model, "painted model", MAX_IDENTIFIER_LENGTH) }),
        ...(content.background === undefined ? {} : { background: rgbValue(content.background, "painted background") }),
        effect: enumString(
          content.effect,
          PAINTED_EFFECT_IDS,
          "painted effect",
        ),
        speed: integerValue(content.speed, "painted speed", 0, 100),
        brightness: integerValue(
          content.brightness,
          "painted brightness",
          0,
          100,
        ),
        segments: paintedSegments.map((segment, index) =>
          segment === null
            ? null
            : rgbValue(segment, `painted segments[${index}]`),
        ),
      };
    case "h617a_single":
      return {
        kind,
        family: integerValue(content.family, "Single family", 0, 254),
        variant: integerValue(content.variant, "Single variant", 0, 255),
        speed: integerValue(content.speed, "Single speed", 0, 100),
        palette: paletteValue(content.palette, "Single palette", 85),
      };
    case "h617a_multi":
      return {
        kind,
        effects: arrayValue(content.effects, "Multi effects", 4).map(
          (item, index) => {
            const effect = objectValue(item, `Multi effects[${index}]`);
            return {
              family: integerValue(effect.family, "Multi family", 0, 254),
              variant: integerValue(effect.variant, "Multi variant", 0, 255),
            };
          },
        ),
        speed: integerValue(content.speed, "Multi speed", 0, 100),
        palette: paletteValue(content.palette, "Multi palette", 85),
      };
    case "h6179_single_diy":
      return {
        kind,
        model: enumString(
          content.model,
          ["H6179"],
          "H6179 Single DIY model",
        ),
        family: integerValue(
          content.family,
          "H6179 Single DIY family",
          0,
          2,
        ),
        variant: integerValue(
          content.variant,
          "H6179 Single DIY variant",
          0,
          0,
        ),
        speed: integerValue(content.speed, "H6179 Single DIY speed", 0, 100),
        palette: paletteValue(content.palette, "H6179 Single DIY palette", 8),
      } satisfies TypedSingleDiyContent;
    case "h6179_mixed_diy": {
      const components = arrayValue(
        content.components,
        "H6179 Mixed DIY components",
        4,
      );
      if (components.length === 0) {
        invalid("H6179 Mixed DIY components must not be empty");
      }
      return {
        kind,
        model: enumString(
          content.model,
          ["H6179"],
          "H6179 Mixed DIY model",
        ),
        components: components.map((item, index) => {
          const component = objectValue(
            item,
            `H6179 Mixed DIY components[${index}]`,
          );
          return {
            family: integerValue(
              component.family,
              `H6179 Mixed DIY components[${index}] family`,
              0,
              2,
            ),
            variant: integerValue(
              component.variant,
              `H6179 Mixed DIY components[${index}] variant`,
              0,
              0,
            ),
          };
        }),
        speed: integerValue(content.speed, "H6179 Mixed DIY speed", 0, 100),
        palette: paletteValue(content.palette, "H6179 Mixed DIY palette", 8),
      } satisfies TypedMixedDiyContent;
    }
    case "palette_diy":
      return {
        kind,
        model: boundedString(
          content.model,
          "palette DIY model",
          MAX_IDENTIFIER_LENGTH,
        ),
        family: integerValue(content.family, "palette DIY family", 0, 255),
        variant: integerValue(content.variant, "palette DIY variant", 0, 255),
        speed: integerValue(content.speed, "palette DIY speed", 0, 100),
        palette: paletteValue(content.palette, "palette DIY palette", 85),
      } satisfies PaletteDiyEffectContent;
    case "music_profile":
      return {
        kind,
        model: boundedString(
          content.model,
          "music profile model",
          MAX_IDENTIFIER_LENGTH,
        ),
        mode: boundedString(
          content.mode,
          "music profile mode",
          MAX_IDENTIFIER_LENGTH,
        ),
        sensitivity: integerValue(
          content.sensitivity,
          "music profile sensitivity",
          0,
          100,
        ),
        colour: nullableRgbValue(content.colour, "music profile colour"),
        ...(content.palette === undefined ? {} : { palette: paletteValue(content.palette, "music profile palette", 8) }),
        calm: nullableBooleanValue(content.calm, "music profile calm"),
        parameters: boundedRecord(
          content.parameters,
          "music profile parameters",
        ) as JsonObject,
        ...(content.zones === undefined ? {} : {
          zones: arrayValue(content.zones, "music zones", 2).map(value => {
            const zone = boundedRecord(value, "music zone");
            const body = zone.body === undefined ? undefined : hexString(zone.body, "music zone body");
            if (body !== undefined && (body.length < 2 || body.length > 512)) throw new Error("Music zone body exceeds its byte budget");
            return {
              id: boundedString(zone.id, "music zone identity", MAX_IDENTIFIER_LENGTH),
              mode: boundedString(zone.mode, "music zone mode", MAX_IDENTIFIER_LENGTH),
              parameters: boundedRecord(zone.parameters, "music zone parameters") as JsonObject,
              ...(zone.palette === undefined ? {} : { palette: paletteValue(zone.palette, "music zone palette", 8) }),
              ...(body === undefined ? {} : { body }),
              ...(zone.calm === undefined ? {} : { calm: nullableBooleanValue(zone.calm, "music source style") }),
            };
          }),
        }),
      } satisfies MusicProfileContent;
    case "video_profile":
      if (
        [content.hdmi_box_light, content.hdmi_box_brightness, content.hdmi_box_automatic, content.hdmi_box_effect]
          .some(value => value !== undefined) &&
        [content.hdmi_box_light, content.hdmi_box_brightness, content.hdmi_box_automatic, content.hdmi_box_effect]
          .some(value => value === undefined)
      ) {
        throw new Error("HDMI box light requires enabled, brightness, automatic and effect");
      }
      if ((content.hdr_enabled === undefined) !== (content.hdr_contrast === undefined)) {
        throw new Error("HDR requires both enabled and contrast values");
      }
      const cameraPolicy = [content.blank_screen_detection, content.blank_screen_low_brightness_duration_seconds,
        content.blank_screen_same_tone_duration_seconds].some(value => value !== undefined) &&
        (content.blank_screen == null || [content.blank_screen_detection,
          content.blank_screen_low_brightness_duration_seconds,
          content.blank_screen_same_tone_duration_seconds].some(value => value === undefined));
      if (cameraPolicy) {
        throw new Error("Blank-screen policy requires the toggle, detection and both durations");
      }
      if (
        content.blank_screen_duration_seconds !== undefined &&
        (content.blank_screen == null ||
          content.blank_screen_detection !== undefined ||
          content.blank_screen_low_brightness_duration_seconds !== undefined ||
          content.blank_screen_same_tone_duration_seconds !== undefined)
      ) {
        throw new Error("HDMI blank-screen duration requires the toggle and cannot include camera policy");
      }
      return {
        kind,
        model: boundedString(
          content.model,
          "video profile model",
          MAX_IDENTIFIER_LENGTH,
        ),
        mode: boundedString(
          content.mode,
          "video profile mode",
          MAX_IDENTIFIER_LENGTH,
        ),
        full_screen: nullableBooleanValue(
          content.full_screen,
          "video profile full-screen flag",
        ),
        saturation: nullableInteger(
          content.saturation,
          "video profile saturation",
          0,
          100,
        ),
        sound_effects: nullableBooleanValue(
          content.sound_effects,
          "video profile sound-effects flag",
        ),
        sound_effects_softness: nullableInteger(
          content.sound_effects_softness,
          "video profile sound-effects softness",
          0,
          100,
        ),
        ...(content.video_sensitivity === undefined ? {} : {
          video_sensitivity: integerValue(content.video_sensitivity, "video sensitivity", 0, 100),
        }),
        ...(content.hdmi_input === undefined ? {} : {
          hdmi_input: integerValue(content.hdmi_input, "HDMI input", 1, 15),
        }),
        ...(content.hdmi_box_light === undefined ? {} : {
          hdmi_box_light: booleanValue(content.hdmi_box_light, "HDMI box light"),
          hdmi_box_brightness: integerValue(content.hdmi_box_brightness, "HDMI box brightness", 1, 100),
          hdmi_box_automatic: booleanValue(content.hdmi_box_automatic, "HDMI box automatic mode"),
          hdmi_box_effect: integerValue(content.hdmi_box_effect, "HDMI box effect", 0, 255),
        }),
        ...(content.color_calibration === undefined ? {} : {
          color_calibration: arrayValue(content.color_calibration, "video colour calibration", 4).map(value =>
            integerValue(value, "video colour calibration channel", 1, 100)),
        }),
        white_balance_position: nullableInteger(
          content.white_balance_position,
          "video profile white-balance position",
          1,
          255,
        ),
        ...(content.white_balance_value === undefined ? {} : {
          white_balance_value: integerValue(content.white_balance_value, "video white balance", 0, 255),
        }),
        relative_brightness: nullableRelativeBrightnessValue(
          content.relative_brightness,
          "video profile relative brightness",
        ),
        ...(content.whole_relative_brightness === undefined ? {} : {
          whole_relative_brightness: integerValue(content.whole_relative_brightness, "whole-video brightness", 0, 100),
        }),
        blank_screen: nullableBooleanValue(
          content.blank_screen,
          "video profile blank-screen flag",
        ),
        ...(content.black_border === undefined ? {} : {
          black_border: booleanValue(content.black_border, "video black border"),
        }),
        ...(content.hdr_enabled === undefined ? {} : {
          hdr_enabled: booleanValue(content.hdr_enabled, "HDR enabled"),
          hdr_contrast: integerValue(content.hdr_contrast, "HDR contrast", 0, 255),
        }),
        ...(content.blank_screen_duration_seconds === undefined ? {} : {
          blank_screen_duration_seconds: integerValue(
            content.blank_screen_duration_seconds,
            "HDMI blank-screen duration",
            0,
            65_535,
          ),
        }),
        ...(content.blank_screen_detection === undefined ? {} : {
          blank_screen_detection: integerValue(content.blank_screen_detection, "blank-screen detection", 1, 2),
          blank_screen_low_brightness_duration_seconds: integerValue(
            content.blank_screen_low_brightness_duration_seconds, "low-brightness seconds", 0, 65535),
          blank_screen_same_tone_duration_seconds: integerValue(
            content.blank_screen_same_tone_duration_seconds, "same-tone seconds", 0, 65535),
        }),
      } satisfies VideoProfileContent;
    case "advanced":
      const nativeDiy = content.native_diy === undefined
        ? undefined
        : integerValue(content.native_diy, "native DIY template", 17, 507);
      if (nativeDiy !== undefined && !(
        (nativeDiy >= 17 && nativeDiy <= 19) ||
        (nativeDiy >= 501 && nativeDiy <= 507)
      )) {
        invalid("native DIY template");
      }
      return {
        kind,
        layers: layerArray(content.layers, "Advanced layers"),
        ...(nativeDiy === undefined ? {} : { native_diy: nativeDiy }),
      } satisfies AdvancedContent;
    case "workshop_rgb":
    case "shared_scene_rgb": {
      if (content.effect !== null || content.trailing_padding !== 0) invalid("RGB retained scene content");
      return {
        kind,
        model: boundedString(content.model, "Workshop model", MAX_IDENTIFIER_LENGTH),
        template: boundedString(content.template, "Workshop template", MAX_IDENTIFIER_LENGTH),
        effect: null,
        raw_param: hexString(content.raw_param, "Workshop source parameter"),
        trailing_padding: 0,
      } satisfies RgbRetainedSceneContent;
    }
    case "workshop":
    case "shared_scene_rgbic_v1":
    case "workshop_rgbic_v2": {
      const effect = objectValue(content.effect, "Workshop effect");
      return {
        kind,
        model: boundedString(
          content.model,
          "Workshop model",
          MAX_IDENTIFIER_LENGTH,
        ),
        template: boundedString(
          content.template,
          "Workshop template",
          MAX_IDENTIFIER_LENGTH,
        ),
        effect: {
          layers: layerArray(effect.layers, "Workshop layers"),
        },
        raw_param: hexString(
          content.raw_param,
          "Workshop source parameter",
        ),
        trailing_padding: integerValue(
          content.trailing_padding,
          "Workshop trailing padding",
          0,
          SCENE_TRAILING_PADDING_MAX,
        ),
      } satisfies LayeredRetainedSceneContent;
    }
    case "scene_builtin":
      return {
        kind,
        template: catalogueRef(content.template, "scene template"),
        speed_index: nullableInteger(
          content.speed_index,
          "scene speed index",
          0,
          255,
        ),
      } satisfies BuiltinSceneContent;
    case "scene_palette":
      return paletteSceneContent(content);
    case "scene_layered": {
      const effect = objectValue(content.effect, "layered scene effect");
      const trailingPadding = sceneTrailingPadding(
        content.trailing_padding,
        "layered scene trailing padding",
      );
      return {
        kind,
        template: catalogueRef(content.template, "layered scene template"),
        effect: {
          layers: layerArray(effect.layers, "layered scene layers"),
        },
        speed_index: nullableInteger(
          content.speed_index,
          "layered scene speed index",
          0,
          255,
        ),
        raw_param: hexString(content.raw_param, "layered scene raw parameter"),
        ...(trailingPadding === undefined
          ? {}
          : { trailing_padding: trailingPadding }),
        ...(content.ripple_layers === undefined ? {} : {
          ripple_layers: arrayValue(content.ripple_layers, "ripple layers", 255).map(value => {
            const layer = objectValue(value, "ripple layer");
            return {
              effect: byteValue(layer.effect, "ripple effect"),
              duration: integerValue(layer.duration, "ripple duration", 0, 65535),
              movement_speed: byteValue(layer.movement_speed, "ripple movement speed"),
              movement: byteValue(layer.movement, "ripple movement"),
              colour_mode: byteValue(layer.colour_mode, "ripple colour mode"),
              colour_speed: byteValue(layer.colour_speed, "ripple colour speed"),
              retention: integerValue(layer.retention, "ripple retention", 0, 65535),
              palette: arrayValue(layer.palette, "ripple palette", 255).map(value => rgbValue(value, "ripple colour")),
              opaque: hexString(layer.opaque, "ripple suffix"),
            };
          }),
        }),
      } satisfies LayeredSceneContent;
    }

    default: {
      const { kind: _kind, ...body } = content;
      return {
        kind: "opaque",
        source_kind: kind,
        body,
      };
    }
  }
}

function projectorLayer(value: unknown): NonNullable<NativeEffectContent["projector_layers"]>[number] {
  const layer = objectValue(value, "projector layer");
  const source = (value: unknown) => {
    const source = objectValue(value, "projector source");
    const enabled = booleanValue(source.enabled, "projector source enabled");
    const palette = arrayValue(source.palette, "projector palette", 8).map(value => rgbValue(value, "projector colour"));
    if (enabled && !palette.length) invalid("enabled projector sources require a palette");
    return {
      enabled, palette,
      brightness: integerValue(source.brightness, "projector brightness", 0, 100),
      pattern: integerValue(source.pattern, "projector pattern", 0, 4),
      speed: integerValue(source.speed, "projector speed", 0, 100),
    };
  };
  const stars = objectValue(layer.stars, "projector stars");
  const enabled = booleanValue(stars.enabled, "stars enabled");
  const flicker_enabled = booleanValue(stars.flicker_enabled, "star flicker");
  const movement_enabled = booleanValue(stars.movement_enabled, "star movement");
  return {
    movement_speed: integerValue(layer.movement_speed, "projector movement", 0, 100),
    direction: integerValue(layer.direction, "projector direction", 0, 1),
    coarse: source(layer.coarse), fine: layer.fine === null ? null : source(layer.fine),
    stars: {
      enabled, flicker_enabled, movement_enabled,
      brightness: integerValue(stars.brightness, "star brightness", 0, enabled ? 100 : 255),
      flicker_speed: integerValue(stars.flicker_speed, "star flicker speed", 0, flicker_enabled ? 100 : 255),
      movement_speed: integerValue(stars.movement_speed, "star movement speed", 0, movement_enabled ? 100 : 255),
    },
    duration: integerValue(layer.duration, "projector duration", 0, 65535),
    opaque: hexString(layer.opaque, "projector opaque"),
  };
}

function nativeEffectContent(content: Record<string, unknown>): NativeEffectContent {
  const model = enumString(content.model, NATIVE_EFFECT_MODELS, "native model");
  const policy = nativeEffectPolicy(model);
  const family = integerValue(content.family, "native family", 0, 65535);
  const revision = policy.revisioned ? integerValue(content.revision, "native revision", 0, 3) : undefined;
  const combined = policy.combinedFamily === family;
  if (!policy.acceptsFamily(family)) invalid("unsupported native family");
  const layerValues = arrayValue(content.layers, "native layers", 255);
  if (!policy.acceptsLayout({ family, revision, layerCount: layerValues.length })) invalid(policy.layoutError);
  if (!policy.projector && content.projector_layers !== undefined) invalid("projector layers require their native model");
  return {
    kind: "native_effect",
    model,
    family,
    ...(policy.projector ? {
      projector_layers: (() => {
        const layers = arrayValue(content.projector_layers, "projector layers", 255).map(projectorLayer);
        if (!layers.length) invalid("projector effects require at least one layer");
        return layers;
      })(),
    } : {}),
    layers: layerValues.map(value => {
      const layer = objectValue(value, "native layer");
      const type = enumString(layer.type, ["diy", "paint", "opaque"], "native layer type");
      if (type === "opaque") return { type, kind: byteValue(layer.kind, "native kind"), data: hexString(layer.data, "native data") };
      if (type === "diy") {
        if (policy.diyFamily !== undefined && family !== policy.diyFamily) invalid("DIY layer does not match native family");
        return {
          type, kind: byteValue(layer.kind, "native kind"), speed: integerValue(layer.speed, "native speed", 0, 100),
          palette: arrayValue(layer.palette, "native palette", 255).map(value => rgbValue(value, "native colour")),
          parameters: hexString(layer.parameters, "native parameters"),
          parameter: byteValue(layer.parameter, "native parameter"), flag: byteValue(layer.flag, "native flag"),
          points: arrayValue(layer.points, "native points", 255).map(value => byteValue(value, "native point")),
          direction: byteValue(layer.direction, "native direction"), angle: integerValue(layer.angle, "native angle", 0, 65535),
          opaque: hexString(layer.opaque, "native opaque"),
          ...(policy.zoned ? {
            enabled: booleanValue(layer.enabled ?? true, "native effect section"),
            secondary_palette: arrayValue(layer.secondary_palette ?? [], "native secondary palette", 255).map(value => rgbValue(value, "native colour")),
            ...(policy.temperatures ? {
              temperatures: arrayValue(layer.temperatures ?? [], "native temperatures", 8)
                .map(value => integerValue(value, "native temperature", 2700, 6500)),
            } : {}),
          } : {}),
        };
      }
      if (policy.paintFamily !== family) invalid("paint layer does not match native family");
      const opaque = hexString(layer.opaque, "native paint opaque");
      if (opaque.length !== 8) invalid("native paint opaque must contain four bytes");
      return {
        type, groups: arrayValue(layer.groups, "native groups", 65535).map(value => {
          const group = objectValue(value, "native group");
          return {
            colour: rgbValue(group.colour, "native group colour"),
            indices: arrayValue(group.indices, "native indices", 65535).map(value => integerValue(value, "native physical point", 0, 132)),
          };
        }),
        action: byteValue(layer.action, "native action"), speed: byteValue(layer.speed, "native speed"),
        brightness: byteValue(layer.brightness, "native brightness"), priority: byteValue(layer.priority, "native priority"),
        duration: integerValue(layer.duration, "native duration", 0, 65535), opaque,
        data_opaque: hexString(layer.data_opaque, "native data opaque"), trailing: hexString(layer.trailing, "native trailing"),
      };
    }),
    backgrounds: arrayValue(content.backgrounds, "native backgrounds", 255).map(value => rgbValue(value, "native background")),
    background_flag: byteValue(content.background_flag, "native background flag"),
    background: rgbValue(content.background, "native background"),
    background_brightness: byteValue(content.background_brightness, "native background brightness"),
    show_type: byteValue(content.show_type, "native show type"), opaque: hexString(content.opaque, "native opaque"),
    ...(policy.sectionTail ? { section_tail: hexString(content.section_tail ?? "", "native section tail") } : {}),
    ...(revision === undefined ? {} : { revision }),
    ...(combined ? {
      combined: (() => {
        const nested = objectValue(content.combined, "combined effect");
        const decoded = decodeEffectContent({ ...nested, kind: "scene_layered" });
        if (decoded.kind !== "scene_layered" || decoded.template.sku !== model || !decoded.ripple_layers?.length) invalid("invalid combined effect");
        const { kind: _kind, ...body } = decoded;
        return body;
      })(),
    } : {}),
    preset_id: nullableInteger(content.preset_id, "native preset", 0, 255),
    template: content.template === null ? null : catalogueRef(content.template, "native scene template"),
    speed_index: nullableInteger(content.speed_index, "native scene speed index", 0, 255),
  };
}

function sceneTrailingPadding(
  value: unknown,
  label: string,
): number | undefined {
  if (value === undefined) {
    return undefined;
  }
  return integerValue(value, label, 0, SCENE_TRAILING_PADDING_MAX);
}

function paletteSceneContent(
  content: Record<string, unknown>,
): PaletteSceneContent {
  const layoutValue = integerValue(
    content.layout,
    "palette scene layout",
    0,
    1,
  );
  const layout: 0 | 1 = layoutValue === 0 ? 0 : 1;
  const steps = arrayValue(
    content.steps,
    "palette scene steps",
    255,
  ).map((item, index) => {
    const step = objectValue(item, `palette scene steps[${index}]`);
    const inlineColour =
      layout === 0
        ? (() => {
            if (step.inline_colour !== null) {
              invalid(
                `palette scene steps[${index}].inline_colour must be null for layout 0`,
              );
            }
            return null;
          })()
        : rgbValue(
            step.inline_colour,
            `palette scene steps[${index}].inline_colour`,
          );
    const inlineExtra =
      step.inline_extra === undefined || step.inline_extra === null
        ? undefined
        : layout === 0
          ? invalid(
              `palette scene steps[${index}].inline_extra is not valid for layout 0`,
            )
          : integerValue(
              step.inline_extra,
              `palette scene steps[${index}].inline_extra`,
              0,
              65_535,
            );
    return {
      value: integerValue(
        step.value,
        `palette scene steps[${index}].value`,
        0,
        65_535,
      ),
      colour: rgbValue(
        step.colour,
        `palette scene steps[${index}].colour`,
      ),
      inline_colour: inlineColour,
      ...(inlineExtra === undefined ? {} : { inline_extra: inlineExtra }),
    };
  });
  if (
    layout === 1 &&
    steps.some((step) => step.inline_extra !== undefined) &&
    steps.some((step) => step.inline_extra === undefined)
  ) {
    invalid("palette scene layout 1 steps must agree on inline_extra presence");
  }
  const palette = paletteValue(
    content.palette,
    "palette scene shared palette",
    255,
    true,
  );
  if (layout === 1 && palette.length !== 0) {
    invalid("palette scene layout 1 must not have a shared palette");
  }
  let configFlags: number | undefined;
  if (content.config_flags !== undefined) {
    configFlags = integerValue(content.config_flags, "palette scene config flags", 0, 255);
    if (configFlags & ~PALETTE_CONFIG_RESERVED_MASK) {
      invalid("palette scene config flags must only set reserved config bits");
    }
  }
  const trailingPadding = sceneTrailingPadding(
    content.trailing_padding,
    "palette scene trailing padding",
  );
  return {
    kind: "scene_palette",
    template: catalogueRef(content.template, "palette scene template"),
    layout,
    brightness_flag: booleanValue(
      content.brightness_flag,
      "palette scene brightness flag",
    ),
    steps,
    palette,
    speed_index: nullableInteger(
      content.speed_index,
      "palette scene speed index",
      0,
      255,
    ),
    ...(configFlags === undefined ? {} : { config_flags: configFlags }),
    ...(trailingPadding === undefined
      ? {}
      : { trailing_padding: trailingPadding }),
  };
}

export function effectContentToWire(
  content: EffectContent,
): WireEffectContent {
  if (content.kind !== "opaque") {
    return content;
  }
  assertBoundedJson(content.body, "opaque content", MAX_EFFECT_DOCUMENT_BYTES);
  return {
    ...content.body,
    kind: boundedString(
      content.source_kind,
      "opaque source kind",
      MAX_IDENTIFIER_LENGTH,
    ),
  };
}

export function decodeSceneSummary(value: unknown): SceneSummary {
  const scene = objectValue(value, "scene");
  const parameterKind = stringValue(
    scene.parameter_kind,
    "scene parameter kind",
  );
  if (
    parameterKind !== "none" &&
    parameterKind !== "palette" &&
    parameterKind !== "layers" &&
    parameterKind !== "opaque"
  ) {
    invalid("scene parameter kind is invalid");
  }
  const speed =
    scene.speed === null
      ? null
      : (() => {
          const raw = objectValue(scene.speed, "scene speed");
          const optionCount = integerValue(raw.option_count, "scene speed option count", 1, 256);
          const layerSpeeds = raw.layer_speeds === undefined ? undefined :
            arrayValue(raw.layer_speeds, "native scene speed rows", 256).map(row =>
              arrayValue(row, "native scene layer speeds", 255).map(speed => integerValue(speed, "native scene layer speed", 0, 100)));
          if (layerSpeeds !== undefined && (layerSpeeds.length !== optionCount || layerSpeeds.some(row => !row.length))) {
            invalid("native scene speed rows must match the option count and contain layer speeds");
          }
          return {
            option_count: optionCount,
            ...(layerSpeeds === undefined ? {} : { layer_speeds: layerSpeeds }),
            default_index: integerValue(
              raw.default_index,
              "scene default speed",
              0,
              255,
            ),
          };
        })();
  return {
    scene_id: integerValue(scene.scene_id, "scene ID", 0, 65_535),
    effect_id: integerValue(scene.effect_id, "scene effect ID", 0, 65_535),
    category_id: integerValue(scene.category_id, "scene category ID", 0, 65_535),
    category: boundedString(
      scene.category,
      "scene category",
      MAX_EFFECT_NAME_LENGTH,
    ),
    name: boundedString(scene.name, "scene name", MAX_EFFECT_NAME_LENGTH),
    variant: boundedStringAllowEmpty(
      scene.variant,
      "scene variant",
      MAX_IDENTIFIER_LENGTH,
    ),
    display_name: boundedString(
      scene.display_name,
      "scene display name",
      MAX_EFFECT_NAME_LENGTH,
    ),
    scene_type: integerValue(scene.scene_type, "scene type", 0, 255),
    selector_only: booleanValue(
      scene.selector_only,
      "scene selector-only flag",
    ),
    parameter_kind: parameterKind,
    speed,
  };
}

function layerArray(value: unknown, name: string): EffectLayer[] {
  return arrayValue(value, name, 255).map((item, index) =>
    layerValue(item, `${name}[${index}]`),
  );
}

function layerValue(value: unknown, name: string): EffectLayer {
  const layer = objectValue(value, name);
  const area = objectValue(layer.area, `${name}.area`);
  const selection = objectValue(layer.selection, `${name}.selection`);
  const distribution = objectValue(
    layer.distribution,
    `${name}.distribution`,
  );
  return {
    area: {
      start_tenths: integerValue(
        area.start_tenths,
        `${name}.area.start_tenths`,
        0,
        15,
      ),
      width_tenths: integerValue(
        area.width_tenths,
        `${name}.area.width_tenths`,
        0,
        15,
      ),
    },
    selection: {
      type: byteValue(selection.type, `${name}.selection.type`),
      param_1: byteValue(selection.param_1, `${name}.selection.param_1`),
      param_2: byteValue(selection.param_2, `${name}.selection.param_2`),
    },
    brightness_gradient: booleanValue(
      layer.brightness_gradient,
      `${name}.brightness_gradient`,
    ),
    brightness_patterns: arrayValue(
      layer.brightness_patterns,
      `${name}.brightness_patterns`,
      255,
    ).map((item, index) => {
      const pattern = objectValue(
        item,
        `${name}.brightness_patterns[${index}]`,
      );
      return {
        scope_high: byteValue(pattern.scope_high, "brightness scope high"),
        scope_low: byteValue(pattern.scope_low, "brightness scope low"),
        order: byteValue(pattern.order, "brightness order"),
        change_speed: byteValue(pattern.change_speed, "brightness change speed"),
        brightest_retention: byteValue(
          pattern.brightest_retention,
          "brightest retention",
        ),
        darkest_retention: byteValue(
          pattern.darkest_retention,
          "darkest retention",
        ),
      };
    }),
    distribution: {
      method: integerValue(
        distribution.method,
        `${name}.distribution.method`,
        0,
        127,
      ),
      backwards: booleanValue(
        distribution.backwards,
        `${name}.distribution.backwards`,
      ),
      ...(distribution.extensions === undefined ? {} : {
        extensions: unknownFlagsValue(distribution.extensions, 0x70, "distribution extensions"),
      }),
    },
    colour_speed: byteValue(layer.colour_speed, `${name}.colour_speed`),
    colour_retention: byteValue(
      layer.colour_retention,
      `${name}.colour_retention`,
    ),
    palette: paletteValue(layer.palette, `${name}.palette`, 255, true),
    selected_movement: movementValue(
      layer.selected_movement,
      `${name}.selected_movement`,
    ),
    overall_movement: movementValue(
      layer.overall_movement,
      `${name}.overall_movement`,
    ),
    priority: byteValue(layer.priority, `${name}.priority`),
    unknown_flags: unknownFlagsValue(
      layer.unknown_flags,
      LAYER_UNKNOWN_FLAGS_MASK,
      `${name}.unknown_flags`,
    ),
    excess: hexString(layer.excess, `${name}.excess`),
  };
}

function movementValue(value: unknown, name: string) {
  const movement = objectValue(value, name);
  return {
    enabled: booleanValue(movement.enabled, `${name}.enabled`),
    enter_exit: booleanValue(movement.enter_exit, `${name}.enter_exit`),
    direction: integerValue(movement.direction, `${name}.direction`, 0, 3),
    distance: byteValue(movement.distance, `${name}.distance`),
    speed: byteValue(movement.speed, `${name}.speed`),
    unknown_flags: unknownFlagsValue(
      movement.unknown_flags,
      MOVEMENT_UNKNOWN_FLAGS_MASK,
      `${name}.unknown_flags`,
    ),
  };
}

function catalogueRef(value: unknown, name: string) {
  const reference = objectValue(value, name);
  return {
    sku: boundedString(reference.sku, `${name}.sku`, MAX_IDENTIFIER_LENGTH),
    scene_id: integerValue(reference.scene_id, `${name}.scene_id`, 0, 65_535),
    effect_id: integerValue(
      reference.effect_id,
      `${name}.effect_id`,
      0,
      65_535,
    ),
    catalogue_schema_version: integerValue(
      reference.catalogue_schema_version,
      `${name}.catalogue_schema_version`,
      1,
      MAX_SAFE_REVISION,
    ),
  };
}

function paletteValue(
  value: unknown,
  name: string,
  maximum: number,
  allowEmpty = false,
): RGB[] {
  const palette = arrayValue(value, name, maximum);
  if (!allowEmpty && palette.length === 0) {
    invalid(`${name} must not be empty`);
  }
  return palette.map((colour, index) =>
    rgbValue(colour, `${name}[${index}]`),
  );
}

function rgbValue(value: unknown, name: string): RGB {
  const channels = arrayValue(value, name, 3);
  if (channels.length !== 3) {
    invalid(`${name} must contain three channels`);
  }
  return channels.map((channel) =>
    integerValue(channel, `${name} channel`, 0, 255),
  ) as RGB;
}

function nullableRgbValue(value: unknown, name: string): RGB | null {
  return value === null ? null : rgbValue(value, name);
}

function nullableBooleanValue(value: unknown, name: string): boolean | null {
  return value === null ? null : booleanValue(value, name);
}

function relativeBrightnessValue(
  value: unknown,
  name: string,
): RelativeBrightness {
  const brightness = objectValue(value, name);
  return {
    left: integerValue(brightness.left, `${name}.left`, 1, 100),
    top: integerValue(brightness.top, `${name}.top`, 1, 100),
    right: integerValue(brightness.right, `${name}.right`, 1, 100),
    bottom: integerValue(brightness.bottom, `${name}.bottom`, 1, 100),
    ...(brightness.strip_left === undefined && brightness.strip_right === undefined ? {} : {
      strip_left: integerValue(brightness.strip_left, `${name}.strip_left`, 1, 100),
      strip_right: integerValue(brightness.strip_right, `${name}.strip_right`, 1, 100),
    }),
  };
}

function boundedRecord(value: unknown, name: string): Record<string, unknown> {
  assertBoundedJson(value, name, MAX_EFFECT_DOCUMENT_BYTES);
  return objectValue(value, name);
}

function stringArray(
  value: unknown,
  name: string,
  maximumItemLength: number,
): string[] {
  if (!Array.isArray(value)) {
    invalid(`${name} must be an array`);
  }
  return value.map((item, index) =>
    boundedString(item, `${name}[${index}]`, maximumItemLength),
  );
}


function decodeOrigin(value: unknown): LibraryItem["origin"] {
  const origin = objectValue(value, "effect origin");
  return {
    kind: boundedString(origin.kind, "effect origin kind", MAX_IDENTIFIER_LENGTH),
    source_id: nullableBoundedString(origin.source_id, "effect origin source ID"),
  };
}


function contentHash(value: unknown, name: string): string {
  const hash = hexString(value, name);
  if (hash.length !== 64) {
    invalid(`${name} must contain 64 hexadecimal characters`);
  }
  return hash;
}


function nullableRelativeBrightnessValue(
  value: unknown,
  name: string,
): RelativeBrightness | null {
  return value === null ? null : relativeBrightnessValue(value, name);
}


function nullableBoundedString(value: unknown, name: string): string | null {
  return value === null
    ? null
    : boundedString(value, name, MAX_IDENTIFIER_LENGTH);
}

function timestampString(value: unknown, name: string): string {
  const timestamp = boundedString(value, name, MAX_TIMESTAMP_LENGTH);
  if (
    !/T.*(?:Z|[+-]\d{2}:\d{2})$/.test(timestamp) ||
    Number.isNaN(Date.parse(timestamp))
  ) {
    invalid(`${name} must be an ISO 8601 timestamp with a UTC offset`);
  }
  return timestamp;
}

function revisionValue(
  value: unknown,
  name: string,
  minimum: number,
): number {
  return integerValue(value, name, minimum, MAX_SAFE_REVISION);
}

function unknownFlagsValue(value: unknown, mask: number, name: string): number {
  const flags = byteValue(value, name);
  if (flags & ~mask) {
    invalid(`${name} must only set reserved bits, not bits explicit fields carry`);
  }
  return flags;
}

export function isCompatibleEditorInfo(info: EditorApiInfo): boolean {
  return (
    info.api_version === EDITOR_API_VERSION &&
    info.effect_schema_version === EFFECT_SCHEMA_VERSION &&
    info.compiler_version === EFFECT_COMPILER_VERSION
  );
}
