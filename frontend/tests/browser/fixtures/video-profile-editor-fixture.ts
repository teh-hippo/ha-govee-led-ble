import "../../../src/video-profile-editor";
import type { GoveeVideoProfileEditor } from "../../../src/video-profile-editor";
import type { VideoProfileContent, VideoSettingDescriptor } from "../../../src/types";

const editor = document.querySelector<GoveeVideoProfileEditor>("govee-video-profile-editor");
if (!editor) throw new Error("Video profile editor fixture is missing.");

const saturation: VideoSettingDescriptor = {
  id: "saturation", label: "Saturation", kind: "scalar",
  fields: [{ key: "saturation", label: "Saturation", section: "image",
    control: { kind: "number", default: 50, min: 0, max: 100 } }],
  blank_screen_policy: null,
};
const capture: VideoSettingDescriptor = {
  id: "capture_region", label: "Capture region", kind: "scalar",
  fields: [{ key: "full_screen", label: "Capture area", section: "general", control: {
    kind: "select", default: true,
    options: [{ value: true, label: "Full screen" }, { value: false, label: "Part screen" }],
  } }],
  blank_screen_policy: null,
};
const sound: VideoSettingDescriptor = {
  id: "sound_effects", label: "Sound effects", kind: "scalar",
  fields: [
    { key: "sound_effects", label: "Sound effects", section: "general", control: { kind: "switch", default: false } },
    { key: "sound_effects_softness", label: "Softness", section: "general", when_true: "sound_effects",
      control: { kind: "number", default: 50, min: 1, max: 99 } },
  ],
  blank_screen_policy: null,
};
const blank: VideoSettingDescriptor = {
  id: "blank_screen", label: "Blank screen", kind: "scalar",
  fields: [{ key: "blank_screen", label: "Blank screen", section: "general", control: { kind: "switch", default: false } }],
  blank_screen_policy: {
    default_detection: 2,
    detections: [
      { value: 1, label: "Low Brightness", delay: { key: "blank_screen_low_brightness_duration_seconds", label: "Duration",
        choices: [10, 59, 60, 300], default: 10 } },
      { value: 2, label: "Same Hue", delay: { key: "blank_screen_same_tone_duration_seconds", label: "Duration",
        choices: [120, 600, 1800], default: 120 } },
    ],
  },
};
const whiteBalance: VideoSettingDescriptor = {
  id: "white_balance", label: "White balance", kind: "scalar",
  fields: [{ key: "white_balance_position", label: "White balance", section: "image", control: {
    kind: "number", default: 1, min: 0, max: 2, endpoints: ["Cool", "Warm"],
  } }],
  blank_screen_policy: null,
};
const relativeBrightness: VideoSettingDescriptor = {
  id: "relative_brightness", label: "Relative brightness", kind: "zones",
  key: "relative_brightness", zones: ["left", "top", "right", "bottom"], zone_labels: { left: "Left", top: "Top", right: "Right", bottom: "Bottom" }, min: 1, max: 100, default: 100,
};

const base: VideoProfileContent = {
  kind: "video", mode: "movie", full_screen: null, saturation: 50, sound_effects: null,
  sound_effects_softness: null, white_balance_position: null, relative_brightness: null, blank_screen: null,
};
editor.settings = [saturation];
editor.content = base;
const query = new URLSearchParams(location.search);

editor.addEventListener("content-changed", event => {
  editor.content = (event as CustomEvent<{ content: VideoProfileContent }>).detail.content;
});
if (query.has("alternate")) {
  editor.settings = [whiteBalance, relativeBrightness];
  editor.content = { ...base, saturation: null, white_balance_position: 1,
    relative_brightness: { left: 10, top: 20, right: 30, bottom: 40 } };
}
if (query.has("camera")) {
  editor.settings = [capture, saturation, sound, { ...blank, fields: blank.kind === "scalar" ? blank.fields : [] }];
  editor.content = { ...base, full_screen: true, blank_screen: false };
}
if (query.has("whole")) {
  editor.settings = [sound, relativeBrightness];
  editor.content = { ...base, sound_effects: true, sound_effects_softness: 1,
    relative_brightness: { left: 47, top: 47, right: 47, bottom: 47 }, saturation: null };
}
if (query.has("custom")) {
  editor.settings = [{
    id: "contrast", label: "Contrast", kind: "scalar",
    fields: [
      { key: "contrast", label: "Contrast", section: "image",
        control: { kind: "number", default: 25, min: 0, max: 50 } },
      { key: "colour_shift", label: "Colour shift", section: "image", control: {
        kind: "select", default: "auto",
        options: [{ value: "auto", label: "Auto" }, { value: "warm", label: "Warm" }],
      } },
    ],
    blank_screen_policy: null,
  }];
  editor.content = { ...base, saturation: null, contrast: 12, colour_shift: "warm" };
}
if (query.has("three-edges")) {
  editor.settings = [{ ...relativeBrightness, zones: ["left", "top", "right"] } as VideoSettingDescriptor];
  editor.content = { ...base, saturation: null, relative_brightness: { left: 10, top: 20, right: 30 } };
}
if (query.has("unset-edges")) {
  editor.settings = [relativeBrightness as VideoSettingDescriptor];
  editor.content = { ...base, saturation: null, relative_brightness: null };
}
