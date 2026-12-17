import { describe, expect, it } from "vitest";
import { decodeProjection, projectionLabel } from "../../src/projection-editor";

const sky = { kind: "projection", mode: "simple", motion: "sky", variant: "movement", speed: 0, colours: [[0, 255, 0]] };
const fade = { ...sky, motion: "fade", variant: "unified", direction: "down" };
const stars = { enabled: true, brightness: 1, flicker: false, flicker_speed: 1, movement: true, movement_speed: 100 };
const coarse = { enabled: false, brightness: 100, pattern: "stream", speed: 0, colours: [[255, 0, 255]] };
const aurora = { enabled: true, speed: 100, direction: "up", coarse, fine: { ...coarse, enabled: true, pattern: "blink" } };
const advanced = { kind: "projection", mode: "advanced", stars, aurora };

describe("projection documents", () => {
  it("distinguishes simple presets without inventing a sky direction", () => {
    expect(decodeProjection(sky)).toStrictEqual(sky);
    expect(projectionLabel(decodeProjection(fade))).toBe("Fade · Unified");
    expect(projectionLabel(decodeProjection({ ...fade, motion: "stream", variant: "movement" }))).toBe("Stream · Movement");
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
    { ...sky, direction: "up" },
    { ...sky, motion: "stream" },
    { ...sky, variant: "fine" },
    { ...fade, variant: "flicker" },
    { ...fade, speed: 0.5 },
    { ...fade, colours: [] },
    { ...fade, colours: Array(9).fill([0, 0, 0]) },
    { ...fade, colours: [[0, 256, 0]] },
    { ...advanced, stars: { ...stars, flicker_speed: 0 } },
    { ...advanced, stars: { ...stars, movement: 1 } },
    { ...advanced, aurora: { ...aurora, fine: { ...coarse, pattern: "sky" } } },
    { ...advanced, aurora: { ...aurora, coarse: { ...coarse, brightness: 0 } } },
    { ...advanced, aurora: { ...aurora, coarse: { ...coarse, colours: [[1, 2]] } } },
    { ...advanced, aurora: { ...aurora, extra: false } },
  ])("rejects invalid document %#", value => {
    expect(() => decodeProjection(value)).toThrow(/projection/);
  });
});
