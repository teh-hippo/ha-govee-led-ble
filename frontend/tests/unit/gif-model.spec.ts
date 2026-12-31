import { describe, expect, it } from "vitest";
import { cropFrames, decodeGif, DEFAULT_CROP, fitFrames, pngFrame } from "../../src/gif-model";

const curtain = { width: 20, height: 26, budget: 4907, frame_head: 4, bits: [5, 6, 5] as [number, number, number] };
const pixels = (gif: ReturnType<typeof decodeGif>, crop = DEFAULT_CROP) =>
  cropFrames(gif, curtain, crop).map(frame => Array.from(frame.pixels, value => value.toString(16).padStart(2, "0")).join(""));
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
    const [, patched, blue] = pixels(gif, { ...DEFAULT_CROP, x: 0 });
    expect(patched.slice(0, 24)).toBe(hex("00ff00", 4));
    expect(patched.slice(24, 120)).toBe(hex("ff0000", 16));
    expect(blue).toBe(hex("0000ff", 520));
    expect(cropFrames(gif, curtain, DEFAULT_CROP).map(frame => frame.delay)).toStrictEqual([300, 100, 50]);
  });

  it("shows the chosen part of the picture", () => {
    const gif = decodeGif(halves);
    expect(pixels(gif, { ...DEFAULT_CROP, x: 0 })[0]).toBe(hex("ff0000", 520));
    expect(pixels(gif, { ...DEFAULT_CROP, x: 100 })[0]).toBe(hex("0000ff", 520));
    const middle = pixels(gif)[0];
    expect(middle.slice(0, 6)).toBe("ff0000");
    expect(middle.slice(19 * 6, 20 * 6)).toBe("0000ff");
  });

  it("reads interlaced rows in place", () => {
    const [frame] = pixels(decodeGif(banded));
    expect(frame).toBe(hex("ff0000", 100) + hex("0000ff", 420));
  });

  it("keeps only the colour depth the light states", async () => {
    const png = await pngFrame(Uint8Array.of(0x9c, 0x9c, 0x9c), 1, [4, 5, 8]);
    const compressed = png.subarray(41, 41 + new DataView(png.buffer).getUint32(33));
    const rows = new Uint8Array(await new Response(new Blob([new Uint8Array(compressed)]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
    expect([...rows]).toStrictEqual([0, 0x99, 0x9c, 0x9c]);
  });

  // The same rule as tests/protocol/test_drawing_colours.py.
  it("rounds every channel value to the nearest level of the light's colour depth", async () => {
    const png = await pngFrame(Uint8Array.from({ length: 256 * 3 }, (_, index) => Math.floor(index / 3)), 256, [5, 6, 5]);
    const compressed = png.subarray(41, 41 + new DataView(png.buffer).getUint32(33));
    const rows = new Uint8Array(await new Response(new Blob([new Uint8Array(compressed)]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
    const nearest = (value: number, bits: number) => Math.round(Math.round(value * ((1 << bits) - 1) / 255) * 255 / ((1 << bits) - 1));
    expect([...rows.subarray(1)]).toStrictEqual(Array.from({ length: 256 }, (_, value) => [5, 6, 5].map(bits => nearest(value, bits))).flat());
  });

  it("stores each frame as the light's RGB565 picture", async () => {
    const png = await pngFrame(Uint8Array.from({ length: 1560 }, (_, index) => [0x9c, 0x9c, 0x9c][index % 3]), 20, curtain.bits);
    const view = new DataView(png.buffer);
    expect([view.getUint32(16), view.getUint32(20), ...png.subarray(24, 29)]).toStrictEqual([20, 26, 8, 2, 0, 0, 0]);
    const compressed = png.subarray(41, 41 + view.getUint32(33));
    const rows = new Uint8Array(await new Response(new Blob([new Uint8Array(compressed)]).stream().pipeThrough(new DecompressionStream("deflate"))).arrayBuffer());
    expect(rows.length).toBe(26 * 61);
    expect([...rows.subarray(0, 4)]).toStrictEqual([0, 0x9c, 0x9e, 0x9c]);
  });

  it("keeps every frame that fits one upload and spreads fewer once a byte over", () => {
    const frames = Array.from({ length: 7 }, (_, index) => ({ image: new Uint8Array(index ? 696 : 697), duration: 100 }));
    expect(fitFrames(frames, { budget: 7 * 700 + 1, frame_head: 4 })).toHaveLength(7);
    const fitted = fitFrames(frames, { budget: 7 * 700, frame_head: 4 });
    expect(fitted.map(frame => frame.duration)).toStrictEqual([100, 100, 100, 100, 100, 200]);
  });

  it("gives the first of two frames both delays and the last none, like the reference", () => {
    const frames = [{ image: new Uint8Array(96), duration: 100 }, { image: new Uint8Array(96), duration: 200 }];
    expect(fitFrames(frames, { budget: 200, frame_head: 4 }).map(frame => frame.duration)).toStrictEqual([300, 0]);
    expect(fitFrames(frames, { budget: 199, frame_head: 4 }).map(frame => frame.duration)).toStrictEqual([300]);
  });

  it("adds up delays already added when retrying fewer frames, like the reference", () => {
    const frames = Array.from({ length: 7 }, (_, index) => ({ image: new Uint8Array(index === 6 ? 196 : 96), duration: 10 * (index + 1) }));
    expect(fitFrames(frames, { budget: 450, frame_head: 4 }).map(frame => frame.duration)).toStrictEqual([120, 210, 70]);
  });

  it("counts each frame's head against the allowance", () => {
    const frames = Array.from({ length: 45 }, () => ({ image: new Uint8Array(106), duration: 100 }));
    expect(fitFrames(frames, curtain)).toHaveLength(44);
  });

  it("refuses a file that is not a GIF", () => {
    expect(() => decodeGif(Uint8Array.from([0x89, 0x50, 0x4e, 0x47, 0, 0, 0, 0]))).toThrow("not a GIF");
  });
});
