import { expect, test } from "vitest";

import { cloneMusicProfileContent, cloneVideoProfileContent, positionalMusicControls, updateVideoSetting, videoSettingIncluded } from "../../src/profile-model";
import { decodeEffectContent, decodeModelEffectCatalogue } from "../../src/validation";
import type { MusicProfileContent, MusicSettings, VideoSettingDescriptor, VideoProfileContent } from "../../src/types";

test("positional controls edit only the effective fields of a saved music profile", () => {
  const settings: MusicSettings = {
    available: true, colour: false, style: false, calm_default: false, evidence: null, palette_size: 0,
    parameters: {
      segment_count: { kind: "number", default: 7, min: 1, max: 10, options: [] },
      speed: { kind: "number", default: 20, min: 1, max: 50, options: [] },
      gradient: { kind: "switch", default: false, min: 0, max: 0, options: [] },
    },
  };
  const parameters: MusicProfileContent["parameters"] = { segment_count: 3, speed: 50, gradient: true };
  const controls = (values = parameters) => positionalMusicControls(settings, values, (key, value) => { values[key] = value; });
  expect(controls()).toBeUndefined();
  settings.positional_day_and_night = true;
  expect(controls({})).toMatchObject({ speed: 7, min: 1, max: 10, fade: false });
  expect(controls()).toMatchObject({ speed: 3, fade: false });
  controls()!.setSpeed(10);
  expect(parameters).toEqual({ segment_count: 10, speed: 50, gradient: true });
  controls()!.setFade(true);
  expect(parameters.speed).toBe(1);
  expect(controls()!.fade).toBe(true);
  controls()!.setFade(false);
  expect(parameters).toEqual({ segment_count: 10, speed: 20, gradient: true });
  expect(controls({ speed: 2 })!.fade).toBe(false);
});

test("music profiles normalise omitted optional fields when decoding and cloning", () => {
  const raw = {
    kind: "music",
    mode: "rhythm",
    sensitivity: 80,
  };
  const expected = {
    ...raw,
    colour: null,
    calm: null,
    parameters: {},
  };

  const decoded = decodeEffectContent(raw);
  expect(decoded).toEqual(expected);
  expect(cloneMusicProfileContent(decoded as MusicProfileContent)).toEqual(expected);
  expect(cloneMusicProfileContent(raw as MusicProfileContent)).toEqual(expected);
});

test("music target survives decoding and cloning and rejects non-string targets", () => {
  const raw = {kind: "music", mode: "rhythm", sensitivity: 80, colour: [1, 2, 3], colour_target: "left"};
  const decoded = decodeEffectContent(raw) as MusicProfileContent;
  expect(cloneMusicProfileContent(decoded).colour_target).toBe("left");
  expect(() => decodeEffectContent({...raw, colour_target: ["left", "right"]})).toThrow();
});

test("video descriptors toggle custom scalar fields and all declared zones", () => {
  const custom: VideoSettingDescriptor = {
    id: "custom",
    label: "Contrast",
    kind: "scalar",
    fields: [{ key: "contrast", label: "Contrast", section: "image",
      control: { kind: "number", default: 25, min: 0, max: 50 } }],
    blank_screen_policy: null,
  };
  const zones: VideoSettingDescriptor = {
    id: "relative_brightness",
    label: "Relative brightness",
    kind: "zones",
    key: "relative_brightness",
    zones: ["left", "top", "right"],
    min: 1,
    max: 100,
    default: 70,
  };
  const content: VideoProfileContent = { kind: "video", mode: "movie", contrast: 12, relative_brightness: null };

  expect(videoSettingIncluded(content, custom)).toBe(true);
  updateVideoSetting(content, custom, false);
  expect(content.contrast).toBeNull();
  updateVideoSetting(content, custom, true);
  expect(content.contrast).toBe(25);
  updateVideoSetting(content, zones, true);
  expect(content.relative_brightness).toEqual({ left: 70, top: 70, right: 70 });
});

test("partial video settings do not invent sibling values", () => {
  const sound: VideoSettingDescriptor = {
    id: "sound_effects", label: "Sound effects", kind: "scalar", partial: true,
    fields: [
      { key: "sound_effects", label: "Sound effects", section: "general", control: { kind: "switch", default: false } },
      { key: "sound_effects_softness", label: "Softness", section: "general",
        control: { kind: "number", default: 50, min: 0, max: 99 } },
    ],
    blank_screen_policy: null,
  };
  const content: VideoProfileContent = { kind: "video", mode: "movie", sound_effects: null, sound_effects_softness: null };
  const zones: VideoSettingDescriptor = {
    id: "relative_brightness", label: "Relative brightness", kind: "zones", partial: true,
    key: "relative_brightness", zones: ["left", "top", "right", "bottom"], min: 1, max: 100, default: 100,
  };
  const catalogue = {
    custom_kinds: [], painted: null, palette: null, layered: null, music: null,
    video: { modes: [], settings: [sound, zones] },
  };
  expect(decodeModelEffectCatalogue(catalogue).video?.settings).toEqual([sound, zones]);
  updateVideoSetting(content, sound, true);
  expect(content.sound_effects).toBe(false);
  expect(content.sound_effects_softness).toBeNull();
});

test("video profile decoding preserves unknown scalar setting keys", () => {
  expect(decodeEffectContent({
    kind: "video",
    mode: "movie",
    contrast: 12,
    camera_mode: "wide",
    enabled: true,
    relative_brightness: { left: 10, top: 20, right: 30 },
  })).toEqual({
    kind: "video",
    mode: "movie",
    contrast: 12,
    camera_mode: "wide",
    enabled: true,
    relative_brightness: { left: 10, top: 20, right: 30 },
  });
});

test("unchecking blank screen removes its policy overrides", () => {
  const setting: VideoSettingDescriptor = {
    id: "blank_screen",
    label: "Blank screen",
    kind: "scalar",
    fields: [{ key: "blank_screen", label: "Blank screen", section: "general",
      control: { kind: "switch", default: false } }],
    blank_screen_policy: {
      default_detection: 2,
      default_low_brightness_seconds: 10,
      default_same_tone_seconds: 120,
      timer_choices: { low_brightness: [10, 60], same_tone: [120, 600] },
    },
  };
  const content: VideoProfileContent = {
    kind: "video",
    mode: "movie",
    blank_screen: true,
    blank_screen_detection: 1,
    blank_screen_low_brightness_duration_seconds: 20,
    blank_screen_same_tone_duration_seconds: 40,
  };

  updateVideoSetting(content, setting, false);
  expect(content).toEqual({ kind: "video", mode: "movie", blank_screen: null });
});

test("black border remains independent and omitted until explicitly included", () => {
  const setting: VideoSettingDescriptor = {
    id: "black_border", label: "Black bar elimination", kind: "scalar",
    fields: [{ key: "black_border", label: "Black bar elimination", section: "image",
      control: { kind: "switch", default: false } }],
    blank_screen_policy: null,
  };
  const content: VideoProfileContent = { kind: "video", mode: "movie", black_border: null, blank_screen: true };
  expect(videoSettingIncluded(content, setting)).toBe(false);
  updateVideoSetting(content, setting, true);
  expect(content.black_border).toBe(false);
  content.black_border = true;
  const cloned = cloneVideoProfileContent(decodeEffectContent(content) as VideoProfileContent);
  expect(cloned).toEqual(content);
  updateVideoSetting(cloned, setting, false);
  expect(cloned).toEqual({ kind: "video", mode: "movie", black_border: null, blank_screen: true });
});

test("partial multi-field video overrides count as included and keep existing values", () => {
  const sound: VideoSettingDescriptor = {
    id: "sound_effects",
    label: "Sound effects",
    kind: "scalar",
    fields: [
      { key: "sound_effects", label: "Sound effects", section: "general", control: { kind: "switch", default: false } },
      { key: "sound_effects_softness", label: "Softness", section: "general", when_true: "sound_effects",
        control: { kind: "number", default: 50, min: 1, max: 100 } },
    ],
    blank_screen_policy: null,
  };
  const content: VideoProfileContent = {
    kind: "video",
    mode: "movie",
    sound_effects: true,
    sound_effects_softness: null,
  };

  expect(videoSettingIncluded(content, sound)).toBe(true);
  updateVideoSetting(content, sound, true);
  expect(content).toEqual({ kind: "video", mode: "movie", sound_effects: true, sound_effects_softness: 50 });
  updateVideoSetting(content, sound, false);
  expect(content).toEqual({ kind: "video", mode: "movie", sound_effects: null, sound_effects_softness: null });
});

test("direct white balance keeps an unknown default through decoding and profile edits", () => {
  const setting: VideoSettingDescriptor = {
    id: "white_balance", label: "White balance", kind: "scalar", blank_screen_policy: null,
    fields: [{ key: "white_balance_position", label: "White balance", section: "image",
      control: { kind: "number", default: null, min: 1, max: 100 } }],
  };
  const catalogue = {
    custom_kinds: [], painted: null, palette: null, layered: null, music: null,
    video: { modes: [], settings: [setting] },
  };
  expect(decodeModelEffectCatalogue(catalogue).video?.settings).toEqual([setting]);
  const content: VideoProfileContent = { kind: "video", mode: "movie", white_balance_position: null };
  updateVideoSetting(content, setting, true);
  expect(content.white_balance_position).toBeNull();
  content.white_balance_position = 50;
  expect(cloneVideoProfileContent(decodeEffectContent(content) as VideoProfileContent)).toEqual(content);
  updateVideoSetting(content, setting, false);
  expect(content.white_balance_position).toBeNull();
});

test("model catalogues require the optional capability block shape", () => {
  const catalogue = {
    custom_kinds: [],
      painted: null,
    palette: null,
    layered: null,
    music: null,
    video: null,
  };
  expect(decodeModelEffectCatalogue(catalogue)).toEqual(catalogue);
  expect(() => decodeModelEffectCatalogue({
    ...catalogue,
    painted: { count: 15 },
  })).toThrow(/painted.defaults/);
});
