import { describe, expect, it } from "vitest";
import { decodeProjection, projectionLabel, type ProjectionControls } from "../../src/projection-editor";

const sky = { kind: "projection", mode: "simple", motion: "starry_sky", layer: "movement", speed: 0, colours: [[0, 255, 0]] };
const fade = { ...sky, motion: "gradient", layer: "unified", direction: "down" };
const stars = { enabled: true, brightness: 1, flicker: false, flicker_speed: 1, movement: true, movement_speed: 100 };
const coarse = { enabled: false, brightness: 100, pattern: "rainbow", speed: 0, colours: [[255, 0, 255]] };
const aurora = { enabled: true, speed: 100, direction: "up", coarse, fine: { ...coarse, enabled: true, pattern: "twinkle" } };
const advanced = { kind: "projection", mode: "advanced", stars, aurora };

const controls: ProjectionControls = {
  patterns: ["twinkle"], directions: ["up"], palette: [1, 8], speed: [0, 100], star_speed: [1, 100], level: [1, 100],
  labels: { gradient: "Gradient", alternate: "Alternate", unified: "Unified", movement: "Movement", coarse: "Waves" },
  headings: {},
};
const label = (value: unknown) => projectionLabel(decodeProjection(value), controls);

describe("projection documents", () => {
  it("distinguishes simple presets without inventing a sky direction", () => {
    expect(decodeProjection(sky)).toStrictEqual(sky);
    expect(label(fade)).toBe("Gradient · Unified");
    expect(label({ ...fade, motion: "alternate", layer: "movement" })).toBe("Alternate · Movement");
    expect(label({ ...fade, layer: "coarse" })).toBe("Gradient · Waves");
  });

  it("keeps inactive component settings independent of the catalogue", () => {
    const copy = decodeProjection(advanced);
    expect(copy).toStrictEqual(advanced);
    if (copy.mode !== "advanced") throw new Error("Expected advanced projection");
    expect(copy.aurora.coarse.colours).not.toBe(coarse.colours);
  });

  it.each([
    { ...advanced, aurora: { ...aurora, fine: coarse } },
    { ...advanced, stars: { ...stars, enabled: false }, aurora: { ...aurora, enabled: false } },
    { ...fade, speed: 0.5 },
    { ...fade, colours: [] },
    { ...fade, colours: [[0, 256, 0]] },
    { ...advanced, stars: { ...stars, flicker_speed: 101 } },
    { ...advanced, stars: { ...stars, movement: 1 } },
    { ...advanced, aurora: { ...aurora, fine: { ...coarse, pattern: 1 } } },
    { ...advanced, aurora: { ...aurora, coarse: { ...coarse, brightness: 101 } } },
    { ...advanced, aurora: { ...aurora, coarse: { ...coarse, colours: [[1, 2]] } } },
    { ...advanced, aurora: { ...aurora, extra: false } },
  ])("rejects invalid document %#", value => {
    expect(() => decodeProjection(value)).toThrow(/projection/);
  });
});
