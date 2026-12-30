import type {
  MusicProfileContent,
  VideoProfileContent,
  VideoSettingDescriptor,
} from "./types";
import { cloneRgb } from "./ui-utils";

export type MusicStyleValue = "dynamic" | "calm";

export const musicStyleHelp = ([dynamic, soft]: [string, string]) => ({
  label: "Style information",
  text: `${dynamic} uses the effect's more active response.  ${soft} uses a more restrained response.`,
});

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
          : {})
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
  if (!included && setting.blank_screen_policy !== null) {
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
