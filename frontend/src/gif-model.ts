export interface GifCatalogue { width: number; height: number }
export interface GifFrame { pixels: string; duration: number }
export interface GifContent { kind: "gif"; frames: GifFrame[] }
export interface GifCrop { zoom: number; x: number; y: number }

/** A decoded GIF: every frame composited to full RGBA at the GIF's size, with its delay in milliseconds. */
export interface DecodedGif { width: number; height: number; frames: { rgba: Uint8ClampedArray; delay: number }[] }

export const MAX_GIF_FRAMES = 500;
export const MAX_GIF_BYTES = 4 * 1024 * 1024;
export const DEFAULT_CROP: GifCrop = { zoom: 100, x: 50, y: 50 };

class GifError extends Error {}

function fail(): never {
  throw new GifError("This file is not a GIF Studio can read.");
}

function lzw(data: Uint8Array, minimumSize: number, pixels: number): Uint8Array {
  if (minimumSize < 2 || minimumSize > 8) fail();
  const clear = 1 << minimumSize;
  const end = clear + 1;
  const prefix = new Uint16Array(4096);
  const suffix = new Uint8Array(4096);
  const output = new Uint8Array(pixels);
  const stack = new Uint8Array(4097);
  for (let code = 0; code < clear; code++) suffix[code] = code;
  let size = minimumSize + 1;
  let next = end + 1;
  let previous = -1;
  let written = 0;
  let bits = 0;
  let buffer = 0;
  for (let index = 0; index < data.length && written < pixels;) {
    while (bits < size && index < data.length) { buffer |= data[index++] << bits; bits += 8; }
    if (bits < size) break;
    const code = buffer & ((1 << size) - 1);
    buffer >>= size;
    bits -= size;
    if (code === clear) { size = minimumSize + 1; next = end + 1; previous = -1; continue; }
    if (code === end) break;
    if (code > next || (code === next && previous < 0)) fail();
    let current = code === next ? previous : code;
    let depth = 0;
    while (current >= clear) { stack[depth++] = suffix[current]; current = prefix[current]; }
    const first = current;
    stack[depth++] = first;
    if (code === next) {
      stack.copyWithin(1, 0, depth);
      stack[0] = first;
      depth++;
    }
    while (depth && written < pixels) output[written++] = stack[--depth];
    if (previous >= 0 && next < 4096) {
      prefix[next] = previous;
      suffix[next] = first;
      next++;
      if (next === 1 << size && size < 12) size++;
    }
    previous = code;
  }
  return output;
}

/** Decodes every frame of a GIF, applying each frame's disposal so later frames build on earlier ones. */
export function decodeGif(bytes: Uint8Array): DecodedGif {
  const header = String.fromCharCode(...bytes.subarray(0, 6));
  if (header !== "GIF87a" && header !== "GIF89a") fail();
  let position = 6;
  const byte = () => position < bytes.length ? bytes[position++] : fail();
  const word = () => byte() | (byte() << 8);
  const table = (flags: number) => {
    const length = 3 << ((flags & 7) + 1);
    if (position + length > bytes.length) fail();
    const colours = bytes.subarray(position, position + length);
    position += length;
    return colours;
  };
  const blocks = () => {
    const parts: Uint8Array[] = [];
    for (let length = byte(); length; length = byte()) {
      if (position + length > bytes.length) fail();
      parts.push(bytes.subarray(position, position + length));
      position += length;
    }
    return parts;
  };
  const width = word();
  const height = word();
  if (!width || !height) fail();
  const screenFlags = byte();
  position += 2;
  const global = screenFlags & 0x80 ? table(screenFlags) : undefined;
  const canvas = new Uint8ClampedArray(width * height * 4);
  const frames: DecodedGif["frames"] = [];
  let control = { delay: 0, transparent: -1, disposal: 0 };
  for (;;) {
    const introducer = byte();
    if (introducer === 0x3b) break;
    if (introducer === 0x21) {
      const label = byte();
      const parts = blocks();
      if (label === 0xf9 && parts[0]?.length >= 4) {
        const [flags, low, high, transparent] = parts[0];
        control = { delay: (low | (high << 8)) * 10, transparent: flags & 1 ? transparent : -1, disposal: (flags >> 2) & 7 };
      }
      continue;
    }
    if (introducer !== 0x2c) fail();
    const left = word();
    const top = word();
    const frameWidth = word();
    const frameHeight = word();
    const flags = byte();
    const colours = flags & 0x80 ? table(flags) : global ?? fail();
    const minimumSize = byte();
    const data = blocks();
    const joined = new Uint8Array(data.reduce((total, part) => total + part.length, 0));
    data.reduce((offset, part) => { joined.set(part, offset); return offset + part.length; }, 0);
    const indices = lzw(joined, minimumSize, frameWidth * frameHeight);
    const restore = control.disposal === 3 ? canvas.slice() : undefined;
    const rows = flags & 0x40
      ? [[0, 8], [4, 8], [2, 4], [1, 2]].flatMap(([start, step]) =>
        Array.from({ length: Math.max(0, Math.ceil((frameHeight - start) / step)) }, (_, index) => start + index * step))
      : Array.from({ length: frameHeight }, (_, index) => index);
    rows.forEach((row, line) => {
      const y = top + row;
      if (y >= height) return;
      for (let column = 0; column < frameWidth; column++) {
        const x = left + column;
        const index = indices[line * frameWidth + column];
        if (x >= width || index === control.transparent || index * 3 + 2 >= colours.length) continue;
        const target = (y * width + x) * 4;
        canvas.set([colours[index * 3], colours[index * 3 + 1], colours[index * 3 + 2], 255], target);
      }
    });
    frames.push({ rgba: canvas.slice(), delay: control.delay });
    if (control.disposal === 2) {
      for (let y = top; y < Math.min(height, top + frameHeight); y++) {
        canvas.fill(0, (y * width + left) * 4, (y * width + Math.min(width, left + frameWidth)) * 4);
      }
    } else if (restore) canvas.set(restore);
    control = { delay: 0, transparent: -1, disposal: 0 };
  }
  if (!frames.length) fail();
  return { width, height, frames };
}

/** The part of the picture the light shows: its shape at the zoom, placed by percent across the rest. */
export function cropBox(gif: Pick<DecodedGif, "width" | "height">, catalogue: GifCatalogue, crop: GifCrop) {
  const scale = Math.min(gif.width / catalogue.width, gif.height / catalogue.height) * crop.zoom / 100;
  const width = catalogue.width * scale;
  const height = catalogue.height * scale;
  const left = (gif.width - width) * crop.x / 100;
  const top = (gif.height - height) * crop.y / 100;
  return { left, top, width, height };
}

/** Each light's colour is the average of the picture it covers, with transparency shown as black. */
export function cropFrames(gif: DecodedGif, catalogue: GifCatalogue, crop: GifCrop): GifContent {
  const box = cropBox(gif, catalogue, crop);
  const cellWidth = box.width / catalogue.width;
  const cellHeight = box.height / catalogue.height;
  const frames = gif.frames.map(({ rgba, delay }) => {
    const pixels: string[] = [];
    for (let row = 0; row < catalogue.height; row++) {
      for (let column = 0; column < catalogue.width; column++) {
        const x0 = box.left + column * cellWidth;
        const y0 = box.top + row * cellHeight;
        const sum = [0, 0, 0];
        let weight = 0;
        for (let y = Math.floor(y0); y < Math.min(gif.height, Math.ceil(y0 + cellHeight)); y++) {
          const covered = Math.min(y + 1, y0 + cellHeight) - Math.max(y, y0);
          for (let x = Math.floor(x0); x < Math.min(gif.width, Math.ceil(x0 + cellWidth)); x++) {
            const share = covered * (Math.min(x + 1, x0 + cellWidth) - Math.max(x, x0));
            const offset = (y * gif.width + x) * 4;
            const alpha = rgba[offset + 3] / 255;
            for (let channel = 0; channel < 3; channel++) sum[channel] += rgba[offset + channel] * alpha * share;
            weight += share;
          }
        }
        pixels.push(sum.map(total => Math.round(weight ? total / weight : 0).toString(16).padStart(2, "0")).join(""));
      }
    }
    return { pixels: pixels.join(""), duration: delay };
  });
  return { kind: "gif", frames };
}

export function gifError(error: unknown): string {
  return error instanceof GifError ? error.message : "This file is not a GIF Studio can read.";
}

export function decodeGifContent(value: Record<string, unknown>): GifContent {
  const frames = value.frames;
  if (!Array.isArray(frames)) throw new Error("GIF frames must be a list.");
  return {
    kind: "gif",
    frames: frames.map(frame => {
      const { pixels, duration } = (frame ?? {}) as Record<string, unknown>;
      if (typeof pixels !== "string" || !/^[0-9a-f]*$/i.test(pixels) || typeof duration !== "number" || !Number.isInteger(duration)) {
        throw new Error("Each GIF frame needs hex pixels and a whole-number duration.");
      }
      return { pixels, duration };
    }),
  };
}

export function decodeGifCatalogue(value: unknown): GifCatalogue {
  const { width, height } = (value ?? {}) as Record<string, unknown>;
  if (!Number.isInteger(width) || !Number.isInteger(height) || Number(width) < 1 || Number(height) < 1) {
    throw new Error("The GIF catalogue needs a width and height.");
  }
  return { width: Number(width), height: Number(height) };
}
