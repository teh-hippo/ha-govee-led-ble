import { describe, expect, test, vi } from "vitest";

import backendContracts from "../fixtures/backend-contracts.json";
import { EffectStudioApi } from "../../src/api";
import { effectContentEligible } from "../../src/effect-editor-model";
import {
  decodeCustomCatalogue,
  decodeDevices,
  decodeEditorApiInfo,
  decodeEffectContent,
  decodeEffectUserState,
  decodeLibraryItem,
  decodeLibrarySnapshot,
  decodePreviewStatus,
  decodeSceneCatalogue,
  decodeSceneDetail,
  decodeSceneSummary,
  effectContentToWire,
  isCompatibleEditorInfo,
} from "../../src/validation";
import type { HomeAssistant } from "../../src/types";

type JsonObject = Record<string, unknown>;

const responses = backendContracts.responses;
const contentSamples: Record<string, unknown> = backendContracts.content_samples;
const knownContentFamilies = [
  "static_rgb",
  "h617a_painted",
  "h617a_single",
  "h617a_multi",
  "h6179_single_diy",
  "h6179_mixed_diy",
  "palette_diy",
  "music_profile",
  "video_profile",
  "advanced",
  "workshop",
  "workshop_rgb",
  "workshop_rgbic_v2",
  "shared_scene_rgb",
  "shared_scene_rgbic_v1",
  "scene_builtin",
  "scene_palette",
  "scene_layered",
  "native_effect",
] as const;

function cloneObject(value: unknown): JsonObject {
  return structuredClone(value) as JsonObject;
}

function objectArray(value: unknown): JsonObject[] {
  return value as JsonObject[];
}

test("custom catalogue admission remains bounded with the complete model inventory", () => {
  const catalogue = cloneObject(responses.custom_catalogue);
  catalogue.excess = Array.from({ length: 100 }, () => "x".repeat(4096));
  expect(() => decodeCustomCatalogue(catalogue)).toThrow(/custom-effect catalogue must not exceed .* bytes/);
});

test("H8604 exposes only the admitted unverified frontend workflows", () => {
  const model = decodeCustomCatalogue(responses.custom_catalogue).models.H8604;
  expect(model.workflows.map(({ id, content_kind, application }) => ({
    id,
    content_kind,
    application,
  }))).toEqual([
    { id: "native_scenes", content_kind: "scene_builtin", application: "studio" },
    { id: "edited_palette_scenes", content_kind: "scene_palette", application: "home_assistant" },
    { id: "layered_scenes", content_kind: "scene_layered", application: "home_assistant" },
    { id: "painted", content_kind: "h617a_painted", application: "home_assistant" },
    { id: "single", content_kind: "h617a_single", application: "home_assistant" },
    { id: "multi", content_kind: "h617a_multi", application: "home_assistant" },
    { id: "native_music", content_kind: "music_profile", application: "home_assistant" },
    { id: "video", content_kind: "video_profile", application: "home_assistant" },
    { id: "advanced", content_kind: "advanced", application: "home_assistant" },
    { id: "workshop", content_kind: "workshop", application: "home_assistant" },
  ]);
  expect(model.apply.palette_diy).toBe("unsupported");
});

test("Mixed speed zero remains eligible independently of Basic speed bounds", () => {
  const catalogue = decodeCustomCatalogue(responses.custom_catalogue).models.H1AB2;
  const palette: [number, number, number][] = [[255, 0, 0], [0, 0, 255]];
  expect(effectContentEligible({
    kind: "h617a_multi", effects: [{ family: 0, variant: 0 }], speed: 0, palette,
  }, catalogue, "H1AB2", 10)).toBe(true);
  expect(effectContentEligible({
    kind: "h617a_single", family: 0, variant: 0, speed: 0, palette,
  }, catalogue, "H1AB2", 10)).toBe(false);
});

test("non-15 painted content crosses the API boundary with exact target qualification", async () => {
  const raw = {
    kind: "h617a_painted",
    effect: "clockwise",
    speed: 50,
    brightness: 80,
    segments: Array.from({ length: 23 }, (_, index) =>
      index === 0 ? [255, 0, 0] : null),
  };
  const decoded = decodeEffectContent(raw);
  const callWS = vi.fn().mockResolvedValue({
    compatibility: { state: "compatible", reasons: [] },
  });
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);

  await api.contentCompatibility("painted-target", decoded);
  expect(effectContentToWire(decoded)).toEqual(raw);
  expect(callWS).toHaveBeenCalledWith(
    expect.objectContaining({ content: raw }),
  );

  const catalogue = decodeCustomCatalogue(responses.custom_catalogue).models.H617A;
  expect(effectContentEligible(decoded, catalogue, "H617A", 23)).toBe(true);
  expect(effectContentEligible(decoded, catalogue, "H617A", 22)).toBe(false);
});

test("painted physical addressing remains structurally bounded", () => {
  expect(() => decodeEffectContent({
    ...cloneObject(contentSamples.h617a_painted),
    addressing: "physical_ic",
    segments: Array(256).fill(null),
  })).toThrow(/painted segments/);
});

test("canonical backend responses decode through the production validators", () => {
  const info = decodeEditorApiInfo(responses.editor_info);
  expect(isCompatibleEditorInfo(info)).toBe(true);
  const devices = decodeDevices(responses.devices);
  expect(devices.map((device) => device.model)).toEqual([
    "H705A",
    "H60B2",
    "H60B0",
    "H605C",
    "H1771",
    "H6046",
    "H6053",
    "H60A1",
    "H60A6",
    "H6102",
    "H6097",
    "H6099",
    "H66A0",
    "H8604",
    "H1A42",
    "H1A43",
    "H1AB2",
    "H61E5",
    "H61F5",
    "H6117",
    "H612A",
    "H6125",
    "H617A",
    "H70C2",
    "H6022",
    "H617C",
    "H617E",
    "H617F",
    "H6127",
    "H6138",
    "H6139",
    "H6159",
    "H6181",
    "H6182",
    "H6179",
    "H618A",
    "H619A",
    "H6199",
    "H6072",
    "H607C",
    "H6076",
    "H7020",
    "H7029",
    "H7025",
    "H600A",
    "H601C",
    "H6093",
  ]);
  expect(responses.scene_catalogues).toHaveProperty("H601C");
  expect(responses.scene_catalogues).toHaveProperty("H7025");
  expect(devices.find((device) => device.model === "H617A")?.light_entity_id).toBe("light.h617a_main");
  expect(devices.find((device) => device.model === "H617E")?.light_entity_id).toBeNull();
  expect(devices.find((device) => device.model === "H617A")?.active_state?.active_effect?.observable_signature).toBe(
    "custom:800",
  );
  expect(decodeCustomCatalogue(responses.custom_catalogue).models).toHaveProperty(
    "H6179",
  );
  expect(decodeLibrarySnapshot(responses.library_snapshot).items).toHaveLength(
    4,
  );
  expect(decodeLibraryItem(responses.library_item).content.kind).toBe(
    "h617a_painted",
  );
  expect(decodePreviewStatus(responses.preview_status).phase).toBe("confirmed");
  expect(
    decodeEffectUserState({
      owner_id: "user-a",
      recent_colours: [[1, 2, 3]],
      selected_config_entry_id: "entry-a",
      navigation: { section: "scenes" },
    }),
  ).toEqual({
    owner_id: "user-a",
    recent_colours: [[1, 2, 3]],
    selected_config_entry_id: "entry-a",
    navigation: { section: "scenes" },
  });

  for (const catalogue of Object.values(responses.scene_catalogues)) {
    const decoded = decodeSceneCatalogue(catalogue);
    expect(decoded.scenes.length).toBeGreaterThan(0);
    expect(decodeSceneSummary(decoded.scenes[0])).toEqual(decoded.scenes[0]);
  }
  for (const detail of Object.values(responses.scene_details)) {
    const decoded = decodeSceneDetail(detail);
    expect(decoded.scene.display_name).not.toBe("");
    expect(typeof decoded.has_default).toBe("boolean");
  }
});

test.each(["preview", "device health"])("%s preserves full recovery diagnostics without accepting oversized strings", (kind) => {
  const message = "Live needs a complete original static layout with its required colour observations; "
    + "establish static state first or use Apply for supported write-only layouts";
  const device = cloneObject(responses.devices[0]);
  const decode = (error_message: string) => kind === "preview"
    ? decodePreviewStatus({ ...responses.preview_status, phase: "failed", error_code: "state_not_restorable", error_message })
    : decodeDevices([{
        ...device,
        preview_health: {
          ...cloneObject(device.preview_health),
          phase: "degraded",
          incident_id: "recovery-incident",
          error_code: "state_not_restorable",
          error_message,
        },
      }])[0].preview_health;

  expect(decode(message).error_message).toBe(message);
  expect(() => decode("x".repeat(16_385))).toThrow(/error message must contain/);
});

test.each([false, true])("saved Apply preserves its route and carries Live evidence policy (%s)", async (live) => {
  const callWS = vi.fn().mockResolvedValue(undefined);
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);
  const item = { id: "00000000-0000-0000-0000-000000000001", version: 2 };

  await api.applySavedEffect("entry-a", item, undefined, live);

  expect(callWS).toHaveBeenCalledWith({
    type: "ha_govee_led_ble/editor/apply",
    config_entry_id: "entry-a",
    item_id: item.id,
    expected_version: 2,
    updated_at: expect.any(String),
    ...(live ? { live: true } : {}),
  });
});

test("snapshot previews pass catalogue provenance through the API boundary", async () => {
  const callWS = vi.fn().mockResolvedValue(undefined);
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: {
      subscribeMessage: vi.fn(),
    },
  } as unknown as HomeAssistant);

  await api.previewSnapshot(
    "session-a",
    1,
    "entry-a",
    "Flow",
    decodeEffectContent(contentSamples.h617a_painted),
    false,
    {
      origin_kind: "catalogue_template",
      origin_id: "template:single:1:0",
    },
  );

  expect(callWS).toHaveBeenCalledWith(
    expect.objectContaining({
      type: "ha_govee_led_ble/editor/preview/apply_snapshot",
      origin_kind: "catalogue_template",
      origin_id: "template:single:1:0",
    }),
  );
});

test("H6179 DIY actions carry an explicit code while other actions omit it", async () => {
  const callWS = vi.fn().mockResolvedValue(undefined);
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: {
      subscribeMessage: vi.fn(),
    },
  } as unknown as HomeAssistant);
  const h6179Content = decodeEffectContent(
    contentSamples.h6179_single_diy,
  );
  const h617aContent = decodeEffectContent(contentSamples.h617a_single);
  const consent = {
    config_entry_id: "h6179-main",
    model: "H6199",
    destination: 73,
    minimum: 1,
    maximum: 240,
    route: "H6199:H6199:default:ack",
    authority: "1:1",
    overwrite_confirmed: true as const,
  };

  await api.applySnapshot(
    "h6179-main",
    "Disposable",
    h6179Content,
    undefined,
    undefined,
    consent,
  );
  await api.previewSnapshot(
    "session-a",
    1,
    "h6179-main",
    "Disposable",
    h6179Content,
    false,
    undefined,
    undefined,
    consent,
  );
  await api.applySnapshot("h617a-main", "Compatible", h617aContent);

  expect(callWS.mock.calls[0][0]).toMatchObject({ diy_destination_consent: consent });
  expect(callWS.mock.calls[1][0]).toMatchObject({ diy_destination_consent: consent });
  expect(callWS.mock.calls[0][0].content).not.toHaveProperty("diy_destination_consent");
  expect(callWS.mock.calls[1][0].content).not.toHaveProperty("diy_destination_consent");
  expect(callWS.mock.calls[2][0]).not.toHaveProperty("diy_code");
  expect(callWS.mock.calls[2][0]).not.toHaveProperty("diy_destination_consent");
});

test("saved-name collisions confirm a guarded overwrite and accept its generation", async () => {
  const original = cloneObject(responses.library_item);
  const target = {
    id: "target",
    version: 4,
    updated_at: "2026-08-27T00:00:00Z",
    name: "Existing",
    kind: "h617a_painted",
    content_hash: "4".repeat(64),
    origin: { kind: "authored", source_id: null },
  };
  const overwritten = {
    ...original,
    id: target.id,
    version: 5,
    updated_at: "2026-08-27T00:00:01Z",
    name: target.name,
  };
  const callWS = vi.fn(async (message: Record<string, unknown>) => {
    if (message.type === "ha_govee_led_ble/editor/library/create") {
      throw { code: "name_conflict", message: "name conflict" };
    }
    if (message.type === "ha_govee_led_ble/editor/library/name_status") {
      return { status: { kind: "saved", item: target } };
    }
    if (message.type === "ha_govee_led_ble/editor/library/overwrite") {
      return {
        item: overwritten,
        library: { generation: 8, items: [target] },
      };
    }
    throw new Error(`Unexpected command ${String(message.type)}`);
  });
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);
  const confirm = vi.fn().mockResolvedValue(true);
  const accept = vi.fn().mockReturnValue(true);
  api.setOverwriteConfirmation(confirm);
  api.setLibrarySnapshotHandler(accept);

  const result = await api.createItem(
    "Existing",
    decodeEffectContent(contentSamples.h617a_painted),
  );

  expect(confirm).toHaveBeenCalledWith("Existing");
  expect(result).toMatchObject({ id: "target", version: 5 });
  expect(accept).toHaveBeenCalledWith(
    expect.objectContaining({ generation: 8 }),
  );
  expect(callWS).toHaveBeenLastCalledWith(
    expect.objectContaining({
      type: "ha_govee_led_ble/editor/library/overwrite",
      target_item_id: "target",
      expected_version: 4,
      expected_updated_at: "2026-08-27T00:00:00Z",
    }),
  );
});

test("reserved names surface a direct unavailable-name error", async () => {
  const api = new EffectStudioApi({
    callWS: vi.fn().mockRejectedValue({
      code: "reserved_name",
      message: "reserved",
    }),
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);

  await expect(
    api.createItem(
      "Mysterious",
      decodeEffectContent(contentSamples.h617a_painted),
    ),
  ).rejects.toThrow('An effect named "Mysterious" already exists.');
});

test("abandoned collision classification cannot issue an overwrite", async () => {
  let active = true;
  const target = {
    id: "target",
    version: 4,
    updated_at: "2026-08-27T00:00:00Z",
    name: "Existing",
    kind: "h617a_painted",
    content_hash: "4".repeat(64),
    origin: { kind: "authored", source_id: null },
  };
  const callWS = vi.fn(async (message: Record<string, unknown>) => {
    if (message.type === "ha_govee_led_ble/editor/library/create") {
      throw { code: "name_conflict", message: "name conflict" };
    }
    if (message.type === "ha_govee_led_ble/editor/library/name_status") {
      active = false;
      return { status: { kind: "saved", item: target } };
    }
    throw new Error(`Unexpected command ${String(message.type)}`);
  });
  const api = new EffectStudioApi({
    callWS,
    callService: vi.fn(),
    connection: { subscribeMessage: vi.fn() },
  } as unknown as HomeAssistant);
  const confirm = vi.fn().mockResolvedValue(true);
  api.setOverwriteConfirmation(confirm);

  await expect(
    api.createItem(
      "Existing",
      decodeEffectContent(contentSamples.h617a_painted),
      () => active,
    ),
  ).rejects.toMatchObject({ code: "save_cancelled" });

  expect(confirm).not.toHaveBeenCalled();
  expect(
    callWS.mock.calls.some(
      ([message]) =>
        message.type === "ha_govee_led_ble/editor/library/overwrite",
    ),
  ).toBe(false);
});

test.each(knownContentFamilies)(
  "canonical %s content decodes and preserves its wire form",
  (family) => {
    const payload = contentSamples[family];
    const decoded = decodeEffectContent(payload);
    expect(decoded.kind).toBe(family);
    expect(effectContentToWire(decoded)).toEqual(payload);
  },
);

test("unknown content remains opaque and preserves its wire form", () => {
  const payload = contentSamples.future_wave;
  const decoded = decodeEffectContent(payload);
  expect(decoded).toMatchObject({
    kind: "opaque",
    source_kind: "future_wave",
  });
  expect(effectContentToWire(decoded)).toEqual(payload);
});

describe("focused response mutations", () => {
  test("device permissions are required booleans", () => {
    const missing = structuredClone(responses.devices) as JsonObject[];
    delete missing[0].can_control;
    expect(() => decodeDevices(missing)).toThrow(
      "devices[0].can_control must be a boolean",
    );

    const invalid = structuredClone(responses.devices) as JsonObject[];
    invalid[0].can_read = "yes";
    expect(() => decodeDevices(invalid)).toThrow(
      "devices[0].can_read must be a boolean",
    );
  });

  test("device entity references tolerate old payloads and reject non-light IDs", () => {
    const oldPayload = structuredClone(responses.devices) as JsonObject[];
    delete oldPayload[0].light_entity_id;
    expect(decodeDevices(oldPayload)[0].light_entity_id).toBeNull();

    const invalid = structuredClone(responses.devices) as JsonObject[];
    invalid[0].light_entity_id = "switch.cupboard";
    expect(() => decodeDevices(invalid)).toThrow(
      "devices[0].light_entity_id must identify a light entity",
    );
  });

  test("devices accept an optional active workspace without requiring it", () => {
    const payload = structuredClone(responses.devices) as JsonObject[];
    payload[0].active_workspace = {
      config_entry_id: payload[0].config_entry_id,
      model: payload[0].model,
      selector_label: "Flow",
      content: contentSamples.h617a_painted,
      content_hash: "a".repeat(64),
      origin: { kind: "catalogue_template", source_id: "template:single:1:0" },
      observable_signature: "custom:800",
      updated_at: "2026-08-25T00:00:00Z",
      generation: 1,
      confidence: "write_completed",
    };

    const devices = decodeDevices(payload);

    expect(devices[0].active_workspace).toMatchObject({
      selector_label: "Flow",
      content: { kind: "h617a_painted" },
      origin: {
        kind: "catalogue_template",
        source_id: "template:single:1:0",
      },
    });
    expect(devices[1].active_workspace).toBeUndefined();
  });

  test("API version drift is incompatible without making the payload malformed", () => {
    const payload = cloneObject(responses.editor_info);
    payload.api_version = 999;
    expect(isCompatibleEditorInfo(decodeEditorApiInfo(payload))).toBe(false);
  });

  test("future library models remain bounded compatibility hints", () => {
    const payload = cloneObject(responses.library_snapshot);
    objectArray(payload.items)[0].model = "future-model";
    expect(decodeLibrarySnapshot(payload).items[0].model).toBe("future-model");

    objectArray(payload.items)[0].model = "x".repeat(256);
    expect(() => decodeLibrarySnapshot(payload)).toThrow(
      "library items[0].model must contain 1 to 255 characters",
    );
  });

  test("profile models and video modes accept bounded future identifiers", () => {
    const payload = cloneObject(contentSamples.video_profile);
    payload.model = "H7000";
    payload.mode = "cinema";
    expect(decodeEffectContent(payload)).toMatchObject({
      kind: "video_profile",
      model: "H7000",
      mode: "cinema",
    });

    payload.model = "x".repeat(256);
    expect(() => decodeEffectContent(payload)).toThrow(
      "video profile model must contain 1 to 255 characters",
    );
  });

  test("library snapshots reject duplicate IDs and malformed item collections", () => {
    const duplicate = cloneObject(responses.library_snapshot);
    const items = objectArray(duplicate.items);
    items[1].id = items[0].id;
    expect(() => decodeLibrarySnapshot(duplicate)).toThrow(
      "library item IDs must be unique",
    );

    const malformed = cloneObject(responses.library_snapshot);
    malformed.items = {};
    expect(() => decodeLibrarySnapshot(malformed)).toThrow(
      "library items must be an array",
    );
  });

  test("scene details reject non-scene content", () => {
    const payload = cloneObject(responses.scene_details.scene_builtin);
    payload.content = contentSamples.h617a_painted;
    expect(() => decodeSceneDetail(payload)).toThrow(
      "scene detail content is unsupported",
    );
  });
});

describe("focused effect-content mutations", () => {
  test("H6179 DIY content is exact while shared profiles remain model-driven", () => {
    const unsupportedPair = cloneObject(contentSamples.h6179_single_diy);
    unsupportedPair.variant = 1;
    expect(() => decodeEffectContent(unsupportedPair)).toThrow(
      "H6179 Single DIY variant must be an integer from 0 to 0",
    );

    const emptyMixed = cloneObject(contentSamples.h6179_mixed_diy);
    emptyMixed.components = [];
    expect(() => decodeEffectContent(emptyMixed)).toThrow(
      "H6179 Mixed DIY components must not be empty",
    );

    const music = {
      ...cloneObject(contentSamples.music_profile),
      model: "H6179",
      mode: "mode_0",
      sensitivity: 99,
      calm: null,
      parameters: {},
    };
    expect(decodeEffectContent(music)).toMatchObject({
      model: "H6179",
      mode: "mode_0",
      sensitivity: 99,
    });
    expect(
      decodeEffectContent({ ...music, sensitivity: 100, calm: false }),
    ).toMatchObject({
      model: "H6179",
      sensitivity: 100,
      calm: false,
    });

    const paletteDiy = cloneObject(contentSamples.palette_diy);
    paletteDiy.model = "H6179";
    expect(decodeEffectContent(paletteDiy)).toMatchObject({
      kind: "palette_diy",
      model: "H6179",
    });
  });

  test("palette scenes reject invalid layouts, flags, colours, and padding", () => {
    const mutations: Array<(payload: JsonObject) => void> = [
      (payload) => {
        payload.layout = 2;
      },
      (payload) => {
        objectArray(payload.steps)[0].inline_colour = [1, 2, 3];
      },
      (payload) => {
        payload.config_flags = 1;
      },
      (payload) => {
        payload.trailing_padding = 0xff * 17 + 1;
      },
      (payload) => {
        objectArray(payload.steps)[0].colour = [1, 2];
      },
      (payload) => {
        objectArray(payload.steps)[0].inline_extra = 0;
      },
      (payload) => {
        payload.layout = 1;
        payload.palette = [];
        const steps = objectArray(payload.steps);
        steps.forEach((step) => {
          step.inline_colour = [1, 2, 3];
        });
        steps[0].inline_extra = 0xcafe;
      },
    ];

    for (const mutate of mutations) {
      const payload = cloneObject(contentSamples.scene_palette);
      mutate(payload);
      expect(() => decodeEffectContent(payload)).toThrow(
        "Malformed Effect Studio server payload",
      );
    }

    const stride5 = cloneObject(contentSamples.scene_palette);
    stride5.layout = 1;
    stride5.palette = [];
    objectArray(stride5.steps).forEach((step) => {
      step.inline_colour = [4, 5, 6];
      step.inline_extra = 0xcafe;
    });
    const decodedStride5 = decodeEffectContent(stride5);
    expect(decodeEffectContent(effectContentToWire(decodedStride5))).toEqual(
      decodedStride5,
    );
  });

  test("layer and movement reserved bits round-trip while explicit bits are rejected", () => {
    const reserved = cloneObject(contentSamples.advanced);
    const reservedLayer = objectArray(reserved.layers)[0];
    reservedLayer.unknown_flags = 0xfd;
    (reservedLayer.selected_movement as JsonObject).unknown_flags = 0xe8;
    (reservedLayer.overall_movement as JsonObject).unknown_flags = 0xe8;
    const decoded = decodeEffectContent(reserved);
    expect(decodeEffectContent(effectContentToWire(decoded))).toEqual(decoded);

    const invalidLayer = cloneObject(contentSamples.scene_layered);
    const layeredEffect = invalidLayer.effect as JsonObject;
    objectArray(layeredEffect.layers)[0].unknown_flags = 0x02;
    expect(() => decodeEffectContent(invalidLayer)).toThrow(
      "must only set reserved bits",
    );

    const invalidMovement = cloneObject(contentSamples.advanced);
    const advancedLayer = objectArray(invalidMovement.layers)[0];
    (advancedLayer.selected_movement as JsonObject).unknown_flags = 0x01;
    expect(() => decodeEffectContent(invalidMovement)).toThrow(
      "must only set reserved bits",
    );
  });

  test("layered scene padding remains bounded", () => {
    const payload = cloneObject(contentSamples.scene_layered);
    payload.trailing_padding = 0xff * 17 + 1;
    expect(() => decodeEffectContent(payload)).toThrow(
      "layered scene trailing padding must be an integer",
    );
  });
});
