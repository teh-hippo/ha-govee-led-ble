import { expect, it } from "vitest";
import { blankCustomEffect, carryChoices, carryColours, carrySpeed, type CarriedChoices } from "../../src/effect-editor-model";
import type { PaletteContent, RGB } from "../../src/types";
import { testCatalogue } from "./panel-test-support";

it("keeps a changed speed at the same place in the new effect's range", () => {
  expect(carrySpeed(75, [0, 100], [1, 9])).toBe(7);
  expect(carrySpeed(75, [50, 50], [0, 60])).toBe(60);
});

it("fits changed colours to the new effect's count", () => {
  const colours: RGB[] = [[1, 1, 1], [2, 2, 2]];
  expect(carryColours(colours, [3, 5])).toEqual([...colours, colours[1]]);
  expect(carryColours(colours, [1, 1])).toEqual([colours[0]]);
});

it("takes only what the user changed to the next effect", () => {
  const catalogue = testCatalogue();
  const [fade] = catalogue.palette!.effects;
  catalogue.palette!.effects.push({ ...fade, id: "other", family: 2, rate_min: 1, rate_max: 9, rate_default: 3 });
  const blank = (family: number) => blankCustomEffect("palette", catalogue, family) as PaletteContent;
  const record: CarriedChoices = {};
  expect(carryChoices(record, catalogue, blank(1), blank(2))).toEqual(blank(2));
  const changed = carryChoices(record, catalogue, { ...blank(1), speed: 75, palette: [[1, 2, 3]] }, blank(2));
  expect(changed).toMatchObject({ speed: 7, palette: [[1, 2, 3]] });
});
