import "../../../src/music-profile-editor";
import type { GoveeMusicProfileEditor } from "../../../src/music-profile-editor";
import type { DeviceCatalogue, RGB } from "../../../src/types";
import { studioTokenStyles } from "../../../src/studio-styles";

const editor = document.querySelector<GoveeMusicProfileEditor>("govee-music-profile-editor")!;
await editor.updateComplete;
const tokens = new CSSStyleSheet();
tokens.replaceSync(studioTokenStyles.cssText);
editor.shadowRoot!.adoptedStyleSheets = [...editor.shadowRoot!.adoptedStyleSheets, tokens];

const catalogue: DeviceCatalogue = {
  custom_kinds: [],
  painted: null,
  palette: null,
  layered: null, layer_limits: null,
  music: {
    modes: [
      { id: "separation", label: "Separation" },
      { id: "fountain", label: "Fountain" },
      { id: "piano_keys", label: "Piano Keys" },
    ],
    start_mode: "separation",
    settings: {
    separation: {
      available: true, calm_default: false, starts_fixed: false, colour: false,
      palette_size: 0,
      parameters: {
        point: { kind: "number", label: "Point", default: 8, min: 6, max: 12, options: [], counted: true },
        gradient: { kind: "switch", label: "Gradient", default: false, options: [] },
        background: { kind: "colour", label: "Background colour", default: [255, 0, 0], allow_none: true },
      },
    },
    fountain: {
      available: true, calm_default: false, starts_fixed: false, colour: false,
      palette_size: 0,
      parameters: {
        direction: { kind: "select", label: "Direction", default: "clockwise",
          options: ["clockwise", "counterclockwise", "two_way"], option_labels: ["Clockwise", "Counterclockwise", "Two-way"] },
        speed: { kind: "number", label: "Speed", default: 80, min: 16, max: 80, options: [], counted: false },
      },
    },
    piano_keys: {
      available: true, calm_default: false, starts_fixed: false, colour: false,
      palette_size: 0,
      parameters: {
        key_count: { kind: "number", label: "Key count", default: 12, min: 8, max: 30, options: [], counted: true },
      },
    },
    },
    sensitivity_min: 0,
    sensitivity_max: 99,
    sensitivity_start: 99,
    carry: { sensitivity: true, style: [], colour_mode: [], colour: [] },
  },
  video: null,
};
const query = new URLSearchParams(location.search);
if (query.has("unknown")) catalogue.music!.settings.separation.parameters = {};
if (query.has("palette")) {
  catalogue.music!.settings.separation.palette = { min: 1, max: 8, default: [[12, 34, 56], [78, 90, 123]] };
}
editor.catalogue = catalogue;
editor.modeSelectionEnabled = true;
editor.content = {
  kind: "music", mode: query.has("fountain") ? "fountain" : "separation",
  sensitivity: 50, colour: null, calm: null, parameters: {},
};
if (query.has("fixed-start")) {
  catalogue.music!.settings.separation.colour = true;
  catalogue.music!.settings.separation.colour_default = [255, 0, 0];
  delete catalogue.music!.settings.separation.parameters.background;
  editor.content = { ...editor.content, colour: [255, 0, 0] };
}
if (query.has("fixed-only")) {
  catalogue.music!.settings.separation.colour = true;
  catalogue.music!.settings.separation.colour_fixed = true;
  catalogue.music!.settings.separation.colour_default = [255, 0, 0];
}
if (query.has("targets")) {
  catalogue.music!.settings.separation.colour = true;
  catalogue.music!.settings.separation.colour_targets = [
    { id: "left", label: "Left" }, { id: "right", label: "Right" },
  ];
  editor.content = { ...editor.content, colour: [12, 34, 56] };
}
if (query.has("selector-parameter")) {
  catalogue.music!.settings.separation.parameters = {
    response: { kind: "select", label: "Response", default: "soft", options: ["dynamic", "soft"], option_labels: ["Dynamic", "Soft"] },
  };
}
if (query.has("paired")) {
  const settings = catalogue.music!.settings;
  const fountain = { min: 1, max: 8, default: [[4, 5, 6]] as RGB[] };
  const piano = { min: 4, max: 8, default: [[7, 8, 9], [10, 11, 12], [13, 14, 15], [16, 17, 18]] as RGB[] };
  settings.separation.part_palettes = {
    pole: { fountain, ripple: { min: 1, max: 8, default: [[90, 91, 92]] } },
    base: { fountain, piano_keys: piano },
  };
  settings.separation.parameters = {
    pole: { kind: "select", label: "Pole", default: "fountain", options: ["fountain", "ripple", "none"], option_labels: ["Fountain", "Ripple", "None"] },
    base: { kind: "select", label: "Base", default: "fountain", options: ["fountain", "piano_keys"], option_labels: ["Fountain", "Piano keys"] },
  };
  settings.separation.palette = { min: 1, max: 8, default: [[1, 2, 3]] };
  if (query.get("paired") !== "default") editor.content = { ...editor.content, palette: [[20, 30, 40]] };
}
if (query.has("bar-colours")) {
  catalogue.music!.settings.separation.parameters = {
    left_colour: { kind: "colour", label: "Left colour", default: [255, 0, 0], allow_none: false },
    right_colour: { kind: "colour", label: "Right colour", default: [0, 255, 0], allow_none: false },
  };
}
if (query.has("outside-start")) {
  catalogue.music!.settings.separation.parameters = {
    point: { kind: "number", label: "Point", default: 7, min: 1, max: 6, options: [], counted: true },
  };
  editor.content = { ...editor.content, parameters: { point: 7 } };
}
const mode = query.get("mode");
if (mode && catalogue.music!.modes.some(candidate => candidate.id === mode)) {
  editor.content = { ...editor.content, mode };
}
