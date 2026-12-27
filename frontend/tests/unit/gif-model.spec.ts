import { describe, expect, it } from "vitest";
import { cropFrames, decodeGif, DEFAULT_CROP } from "../../src/gif-model";

const curtain = { width: 20, height: 26 };
const bytes = (base64: string) => Uint8Array.from(atob(base64), character => character.charCodeAt(0));
const hex = (colour: string, count = 1) => colour.repeat(count);
// 40 × 26: red left half and blue right; then a green 4 × 4 corner patch over it; then all blue. 300, 10 and 50 ms.
const halves = bytes("R0lGODlhKAAaAIEAAP8AAAAA/wAAAAAAACH/C05FVFNDQVBFMi4wAwEAAAAh+QQAHgAAACwAAAAAKAAaAAAIaAABCBxIsGDBAAgTKly40KBDhwwjRnxIcaDEiwkrVsSIUSNFjhc9PgQp" +
  "USREkgxNGkSZUiVBlg1dWoSZUaZAmjVt4kRo8+bOngB2BgAqlOjPnkWRHtW5VGZSpjiNRlU6FSpNqVep0gwIACH5BAEBAAMALAAAAAAEAAQAgQD/AP8AAAAA/wAAAAgJAAEIHEiwIICA" +
  "ACH5BAEFAAEALAAAAAAUABoAgQAA/wAAAAAAAAAAAAgnAAEIHEiwoMGDCBMqXMiwocOHECNKnEixosWLGDNq3Mixo8ePGAMCADs=");
// 20 × 26 interlaced: the top five rows red, the rest blue.
const banded = bytes("R0lGODdhFAAaAIEAAP8AAAAA/wAAAAAAACwAAAAAFAAaAEAIOQABCBxIsGDBAAgTKlzIsKHDhxAXGpw4MaLFiwopahyIsaPHjyBDBthIsmRFkShTqlzJsqXLlwkDAgA7");

describe("GIF import", () => {
  it("builds each frame on the last and keeps its timing", () => {
    const gif = decodeGif(halves);
    expect([gif.width, gif.height, gif.frames.map(frame => frame.delay)]).toStrictEqual([40, 26, [300, 10, 50]]);
    const [, patched, blue] = cropFrames(gif, curtain, { ...DEFAULT_CROP, x: 0 }).frames;
    expect(patched.pixels.slice(0, 24)).toBe(hex("00ff00", 4));
    expect(patched.pixels.slice(24, 120)).toBe(hex("ff0000", 16));
    expect(blue.pixels).toBe(hex("0000ff", 520));
  });

  it("shows the chosen part of the picture", () => {
    const gif = decodeGif(halves);
    expect(cropFrames(gif, curtain, { ...DEFAULT_CROP, x: 0 }).frames[0].pixels).toBe(hex("ff0000", 520));
    expect(cropFrames(gif, curtain, { ...DEFAULT_CROP, x: 100 }).frames[0].pixels).toBe(hex("0000ff", 520));
    const middle = cropFrames(gif, curtain, DEFAULT_CROP).frames[0].pixels;
    expect(middle.slice(0, 6)).toBe("ff0000");
    expect(middle.slice(19 * 6, 20 * 6)).toBe("0000ff");
  });

  it("reads interlaced rows in place", () => {
    const [frame] = cropFrames(decodeGif(banded), curtain, DEFAULT_CROP).frames;
    expect(frame.pixels).toBe(hex("ff0000", 100) + hex("0000ff", 420));
  });

  it("refuses a file that is not a GIF", () => {
    expect(() => decodeGif(Uint8Array.from([0x89, 0x50, 0x4e, 0x47, 0, 0, 0, 0]))).toThrow("not a GIF");
  });
});
