import { expect, it } from "vitest";
import { chooseFillPattern, fillBounds } from "../../src/advanced-effect-model";
import type { FillParameter, FillPattern } from "../../src/types";
import { blankLayer } from "../advanced-content";

const count: FillParameter = { key: "quantity", label: "", minimum: 1, share: 2, less: 1, at_most: 100, start: null, not_above: null, not_below: null };
const least: FillParameter = { ...count, key: "param_2", start: 2, not_above: "param_1", share: null };
const most: FillParameter = { ...count, key: "param_1", start: 4, not_below: "param_2", share: null };
const counted: FillPattern = { type: 11, label: "", parameters: [count] };
const random: FillPattern = { type: 12, label: "", parameters: [least, most] };

it("limits a count by the lights in its area", () => {
  const layer = blankLayer();
  expect(fillBounds(count, layer, 30).maximum).toBe(14);
  expect(fillBounds(count, { ...layer, area: { start_tenths: 0, width_tenths: 5 } }, 30).maximum).toBe(6);
  expect(fillBounds(count, layer, null).maximum).toBe(count.at_most);
});

it("starts a pattern as the lamp says, keeps each pattern's values and holds random counts apart", () => {
  const first = chooseFillPattern(blankLayer(), counted, 30);
  expect(first.selection).toMatchObject({ type: 11, param_1: 0, param_2: 14 });
  const second = chooseFillPattern(first, random, 30);
  expect(second.selection).toEqual({ type: 12, param_1: 4, param_2: 2 });
  second.selection = { ...second.selection, param_1: 9 };
  expect(fillBounds(least, second, 30).maximum).toBe(9);
  expect(fillBounds(most, second, 30).minimum).toBe(2);
  expect(chooseFillPattern(chooseFillPattern(second, counted, 30), random, 30).selection).toEqual(second.selection);
});
