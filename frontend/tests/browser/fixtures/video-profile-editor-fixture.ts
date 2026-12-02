import "../../../src/video-profile-editor";
import type { GoveeVideoProfileEditor } from "../../../src/video-profile-editor";

const editor = document.querySelector<GoveeVideoProfileEditor>(
  "govee-video-profile-editor",
);
if (!editor) {
  throw new Error("Video profile editor fixture is missing.");
}

editor.settings = ["saturation"];
editor.content = {
  kind: "video_profile",
  model: "H7000",
  mode: "movie",
  full_screen: null,
  saturation: 50,
  sound_effects: null,
  sound_effects_softness: null,
  white_balance_position: null,
  relative_brightness: null,
  blank_screen: null,
};

if (new URLSearchParams(location.search).has("alternate")) {
  editor.settings = ["white_balance", "relative_brightness"];
  editor.controls = {
    saturation_min: 0,
    blank_screen: {representation: "camera", duration_min: 0, duration_max: 65_535, duration_default: 30},
    white_balance: {representation: "scalar", minimum: 0, maximum: 2, default: 1},
    brightness_zones: ["left", "top", "right", "bottom", "strip_left", "strip_right"],
  };
  editor.content = {...editor.content, saturation: null, white_balance_value: 1,
    relative_brightness: {left: 10, top: 20, right: 30, bottom: 40, strip_left: 50, strip_right: 60}};
  editor.addEventListener("content-changed", event => {
    editor.content = (event as CustomEvent).detail.content;
  });
}
if (new URLSearchParams(location.search).has("gated")) {
  editor.applicability = {white_balance: "evidence_gap"};
}
if (new URLSearchParams(location.search).has("h6099")) {
  editor.settings = ["saturation", "blank_screen", "black_border"];
  editor.content = {...editor.content, model: "H6099", blank_screen: false};
  editor.controls = {
    saturation_min: 1,
    blank_screen: {representation: "camera", duration_min: 0, duration_max: 65_535, duration_default: 30},
    white_balance: {representation: "scalar", minimum: 1, maximum: 100, default: 50},
    brightness_zones: ["left", "top", "right", "bottom"],
  };
  editor.applicability = {black_border: "evidence_gap", saturation: "supported", blank_screen: "supported"};
  editor.addEventListener("content-changed", event => {
    editor.content = (event as CustomEvent).detail.content;
  });
}
if (new URLSearchParams(location.search).has("whole")) {
  editor.settings = ["sound_effects", "whole_relative_brightness"];
  editor.controls = {
    saturation_min: 1, softness_min: 0, softness_max: 99,
    blank_screen: {representation: "camera", duration_min: 0, duration_max: 65_535, duration_default: 30},
    white_balance: {representation: "position", minimum: 1, maximum: 25, default: 13},
    brightness_zones: ["left", "top", "right", "bottom"],
  };
  editor.content = {...editor.content, sound_effects: true, sound_effects_softness: 0,
    whole_relative_brightness: 47, saturation: null};
  editor.addEventListener("content-changed", event => {
    editor.content = (event as CustomEvent).detail.content;
  });
}
if (new URLSearchParams(location.search).has("h8604")) {
  editor.settings = ["blank_screen"];
  editor.content = {...editor.content, model: "H8604", blank_screen: false};
  editor.controls = {
    saturation_min: 1,
    blank_screen: {representation: "hdmi", duration_min: 15, duration_max: 300, duration_default: 30},
    white_balance: {representation: "scalar", minimum: 1, maximum: 100, default: 50},
    brightness_zones: ["left", "top", "right", "bottom"],
  };
  editor.addEventListener("content-changed", event => {
    editor.content = (event as CustomEvent).detail.content;
  });
}
