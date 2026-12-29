import type { FadeDirection, FadePart, FadeTemplate, RGB } from "./types";

export type FadeOption<T extends string> = { value: T; label: string; selected: boolean };

export function fadeDirectionOptions(part: FadePart, item: FadeTemplate | undefined): FadeOption<FadeDirection>[] {
  return (item?.directions ?? []).map(value => ({ value, label: item!.direction_labels![value]!, selected: value === part.direction }));
}

export function fadeCompanionOptions(side: FadePart, main: FadeTemplate | undefined, find: (target: string) => FadeTemplate | undefined): FadeOption<string>[] {
  return (main?.companions ?? [side.target]).map(value => ({ value, label: find(value)?.label ?? value, selected: value === side.target }));
}

export function fadeCompanion(side: FadePart, target: string, item: FadeTemplate | undefined): FadePart {
  const palette = side.palette.slice(0, item?.palette[1]);
  while (item && palette.length < item.palette[0]) palette.push([...palette[palette.length - 1]] as RGB);
  return {
    target, speed: side.speed, palette,
    ...(item?.directions ? { direction: item.direction_start } : {}),
    ...(item?.background ? { background: item.background } : {}),
    ...(item?.colourful === undefined ? {} : { colourful: item.colourful }),
  };
}
