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
    settings: {
    separation: {
      available: true, style: false, calm_default: false, colour: false,
      evidence: "fixture", palette_size: 0,
      parameters: {
        point: { kind: "number", default: 8, min: 6, max: 12, options: [], counted: true },
        gradient: { kind: "switch", default: false, min: 0, max: 0, options: [] },
        background: { kind: "colour", default: [255, 0, 0], allow_none: true },
      },
    },
    fountain: {
      available: true, style: false, calm_default: false, colour: false,
      evidence: "fixture", palette_size: 0,
      parameters: {
        direction: { kind: "select", default: "clockwise", min: 0, max: 0,
          options: ["clockwise", "counterclockwise", "two_way"] },
        speed: { kind: "number", default: 80, min: 16, max: 80, options: [], counted: false },
      },
    },
    piano_keys: {
      available: true, style: false, calm_default: false, colour: false,
      evidence: "fixture", palette_size: 0,
      parameters: {
        key_count: { kind: "number", default: 12, min: 8, max: 30, options: [], counted: true },
      },
    },
    },
    sensitivity_min: 0,
    sensitivity_max: 99,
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
    response: { kind: "select", default: "soft", min: 0, max: 0, options: ["dynamic", "soft"] },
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
    pole: { kind: "select", default: "fountain", min: 0, max: 0, options: ["fountain", "ripple", "none"] },
    base: { kind: "select", default: "fountain", min: 0, max: 0, options: ["fountain", "piano_keys"] },
  };
  settings.separation.palette = { min: 1, max: 8, default: [[1, 2, 3]] };
  if (query.get("paired") !== "default") editor.content = { ...editor.content, palette: [[20, 30, 40]] };
}
if (query.has("bar-colours")) {
  catalogue.music!.settings.separation.parameters = {
    left_colour: { kind: "colour", default: [255, 0, 0], allow_none: false },
    right_colour: { kind: "colour", default: [0, 255, 0], allow_none: false },
  };
}
const mode = query.get("mode");
if (mode && catalogue.music!.modes.some(candidate => candidate.id === mode)) {
  editor.content = { ...editor.content, mode };
}
