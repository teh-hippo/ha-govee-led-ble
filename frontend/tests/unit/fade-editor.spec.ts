import { expect, test } from "vitest";
import { fadeCompanion, fadeCompanionOptions, fadeDirectionOptions } from "../../src/fade-editor";
import type { FadePart, FadeTemplate } from "../../src/types";

const item = (target: string, extra: Partial<FadeTemplate> = {}): FadeTemplate => ({ id: `template:${target}`, label: target, target, palette: [2, 8], speed: [1, 100], speed_start: 50, flow_rate: [0, 100], flow_rate_label: "Flow rate", ...extra });

test("the direction select marks the stored direction rather than the first option", () => {
  const part: FadePart = { target: "top_fade", speed: 50, palette: [[1, 2, 3]], direction: "turn_back" };
  const options = fadeDirectionOptions(part, item("top_fade", {
    directions: ["clockwise", "anticlockwise", "turn_back"], direction_start: "clockwise",
    direction_labels: { clockwise: "Clockwise", anticlockwise: "Counterclockwise", turn_back: "Reverse" },
  }));
  expect(options.filter(option => option.selected).map(option => option.value)).toEqual(["turn_back"]);
});

test("the companion select marks the stored side target rather than the first companion", () => {
  const side: FadePart = { target: "meteor", speed: 50, palette: [[1, 2, 3], [4, 5, 6]] };
  const fades = [item("fade", { label: "Side fade" }), item("meteor", { label: "Side meteor" })];
  const options = fadeCompanionOptions(side, item("top_fade", { companions: ["fade", "meteor"] }), target => fades.find(fade => fade.target === target));
  expect(options).toEqual([
    { value: "fade", label: "Side fade", selected: false },
    { value: "meteor", label: "Side meteor", selected: true },
  ]);
});

test("switching companion fills the new target's minimum colours and caps at eight", () => {
  const single: FadePart = { target: "graffiti", speed: 40, palette: [[9, 8, 7]] };
  expect(fadeCompanion(single, "fade", item("fade"), undefined).palette).toEqual([[9, 8, 7], [9, 8, 7]]);
  const many: FadePart = { ...single, palette: Array.from({ length: 9 }, (_, index) => [index, 0, 0] as [number, number, number]) };
  expect(fadeCompanion(many, "fade", item("fade"), undefined).palette).toHaveLength(8);
});

test("a new companion's colour switch starts where the lamp states", () => {
  const side: FadePart = { target: "fade", speed: 40, palette: [[9, 8, 7]] };
  expect(fadeCompanion(side, "meteor", item("meteor", { colourful: true }), undefined).colourful).toBe(true);
  expect(fadeCompanion(side, "fade", item("fade"), undefined)).not.toHaveProperty("colourful");
});
