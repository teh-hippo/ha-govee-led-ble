import { carryColours, carrySpeed } from "./effect-editor-model";
import type { FadeDirection, FadePart, FadeTemplate } from "./types";

export type FadeOption<T extends string> = { value: T; label: string; selected: boolean };

export function fadeDirectionOptions(part: FadePart, item: FadeTemplate | undefined): FadeOption<FadeDirection>[] {
  return (item?.directions ?? []).map(value => ({ value, label: item!.direction_labels![value]!, selected: value === part.direction }));
}

export function fadeCompanionOptions(side: FadePart, main: FadeTemplate | undefined, find: (target: string) => FadeTemplate | undefined): FadeOption<string>[] {
  return (main?.companions ?? [side.target]).map(value => ({ value, label: find(value)?.label ?? value, selected: value === side.target }));
}

export function fadeCompanion(side: FadePart, target: string, item: FadeTemplate | undefined, previous: FadeTemplate | undefined): FadePart {
  const palette = item ? carryColours(side.palette, item.palette) : side.palette;
  // Only what the user changed from the previous fade's start goes with it.
  const speed = !item || !previous ? side.speed
    : side.speed === previous.speed_start ? item.speed_start : carrySpeed(side.speed, previous.speed, item.speed);
  const direction = side.direction && side.direction !== previous?.direction_start && item?.directions?.includes(side.direction)
    ? side.direction : item?.direction_start;
  const changed = previous?.background && side.background && String(side.background) !== String(previous.background);
  return {
    target, speed, palette,
    ...(item?.directions ? { direction } : {}),
    ...(item?.background ? { background: changed ? side.background : item.background } : {}),
    ...(item?.colourful === undefined ? {} : { colourful: item.colourful }),
  };
}
