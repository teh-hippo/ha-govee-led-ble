import type { FadeDirection, FadePart, FadeTemplate, RGB } from "./types";

export type FadeOption<T extends string> = { value: T; label: string; selected: boolean };

const directionLabels: Record<FadeDirection, string> = { clockwise: "Clockwise", anticlockwise: "Anticlockwise", turn_back: "Turn back" };
const maxColours = 8;

export function fadeDirectionOptions(part: FadePart, item: FadeTemplate | undefined): FadeOption<FadeDirection>[] {
  const directions = item?.directions ?? (part.direction === undefined ? [] : [part.direction]);
  return directions.map(value => ({ value, label: directionLabels[value], selected: value === part.direction }));
}

export function fadeCompanionOptions(side: FadePart, main: FadeTemplate | undefined, find: (target: string) => FadeTemplate | undefined): FadeOption<string>[] {
  return (main?.companions ?? [side.target]).map(value => ({ value, label: find(value)?.label ?? value, selected: value === side.target }));
}

export function fadeCompanion(side: FadePart, target: string, item: FadeTemplate | undefined): FadePart {
  const palette = side.palette.slice(0, maxColours);
  const last: RGB = palette[palette.length - 1] ?? [255, 255, 255];
  while (palette.length < (item?.palette_min ?? 1)) palette.push([last[0], last[1], last[2]]);
  return {
    target, speed: side.speed, palette,
    ...(item?.directions ? { direction: item.directions[0] } : {}),
    ...(item?.background ? { background: item.background } : {}),
    ...(item?.colourful ? { colourful: false } : {}),
  };
}
