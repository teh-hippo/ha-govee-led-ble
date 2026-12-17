import { expect, test } from "vitest";

import { editorManifest } from "../../vite.config";

test("editorManifest accepts only the single Effect Studio bootstrap entry chunk", () => {
  const plugin = editorManifest() as unknown as {
    generateBundle(
      options: unknown,
      bundle: Record<string, { type: string; isEntry?: boolean; fileName: string }>,
    ): void;
  };

  expect(() =>
    plugin.generateBundle({}, {
      "effect-studio-bootstrap.js": {
        type: "chunk",
        isEntry: true,
        fileName: "effect-studio-bootstrap.js",
      },
    }),
  ).not.toThrow();

  expect(() =>
    plugin.generateBundle({}, {
      "effect-studio-bootstrap.js": {
        type: "chunk",
        isEntry: true,
        fileName: "effect-studio-bootstrap.js",
      },
      "extra.js": {
        type: "chunk",
        isEntry: false,
        fileName: "extra.js",
      },
    }),
  ).toThrow("Effect Studio must emit exactly one entry chunk");
});
