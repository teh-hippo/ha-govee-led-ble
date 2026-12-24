import type {
  MusicProfileContent,
  MusicSettings,
  VideoProfileContent,
  VideoSettingDescriptor,
} from "./types";
import { cloneRgb } from "./ui-utils";

export type MusicStyleValue = "dynamic" | "calm";

export function positionalMusicControls(
  settings: MusicSettings,
  parameters: MusicProfileContent["parameters"],
  update: (key: string, value: number) => void,
) {
  if (!settings.positional_day_and_night) return undefined;
  const { segment_count: speed, speed: fade } = settings.parameters;
  if (speed?.kind !== "number" || fade?.kind !== "number") throw new Error("Invalid Day and Night settings");
  return {
    speed: typeof parameters.segment_count === "number" ? parameters.segment_count : speed.default,
    min: speed.min,
    max: speed.max,
    fade: (parameters.speed ?? fade.default) === 1,
    setSpeed: (value: number) => update("segment_count", value),
    setFade: (enabled: boolean) => update("speed", enabled ? 1 : fade.default),
  };
}

export const MUSIC_STYLE_HELP = {
  label: "Style information",
  text: "Dynamic uses the effect's more active response.  Calm uses a more restrained response.",
} as const;

export function musicStyleValue(calm: boolean | null): MusicStyleValue {
  return calm === true ? "calm" : "dynamic";
}

export function musicStyleCalm(value: string): boolean {
  return value === "calm";
}

export function cloneVideoProfileContent(
  content: VideoProfileContent,
): VideoProfileContent {
  return {
    ...content,
    ...(content.relative_brightness === null || content.relative_brightness === undefined
      ? {}
      : { relative_brightness: { ...content.relative_brightness } }),
  };
}

export function videoSettingIncluded(
  content: VideoProfileContent,
  setting: VideoSettingDescriptor,
): boolean {
  if (setting.kind === "zones") {
    return content[setting.key] !== null && content[setting.key] !== undefined;
  }
  return setting.fields.some(field => content[field.key] !== null && content[field.key] !== undefined);
}

export function updateVideoSetting(
  content: VideoProfileContent,
  setting: VideoSettingDescriptor,
  included: boolean,
): void {
  if (setting.kind === "zones") {
    content[setting.key] = included
      ? (content[setting.key] && typeof content[setting.key] === "object"
          ? content[setting.key]
          : setting.partial ? {} : Object.fromEntries(setting.zones.map(zone => [zone, setting.default])))
      : null;
    return;
  }
  for (const [index, field] of setting.fields.entries()) {
    if (!included) {
      content[field.key] = null;
    } else if ((!setting.partial || index === 0) && (content[field.key] === null || content[field.key] === undefined)) {
      content[field.key] = field.control.default;
    }
  }
  if (!included && setting.id === "blank_screen") {
    delete content.blank_screen_detection;
    delete content.blank_screen_low_brightness_duration_seconds;
    delete content.blank_screen_same_tone_duration_seconds;
  }
}

export function cloneMusicProfileContent(
  content: MusicProfileContent,
): MusicProfileContent {
  return {
    ...content,
    colour: content.colour ? cloneRgb(content.colour) : null,
    calm: content.calm ?? null,
    parameters: structuredClone(content.parameters ?? {}),
    ...(content.palette === undefined ? {} : { palette: content.palette.map(cloneRgb) }),
    ...(content.part_palettes === undefined ? {} : { part_palettes: structuredClone(content.part_palettes) }),
  };
}
