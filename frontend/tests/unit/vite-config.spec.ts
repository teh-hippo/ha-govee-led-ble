import { mkdtemp, mkdir, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { afterEach, expect, test } from "vitest";

import { editorManifest } from "../../vite.config";

const directories: string[] = [];

afterEach(async () => {
  await Promise.all(
    directories.splice(0).map((directory) =>
      rm(directory, { force: true, recursive: true }),
    ),
  );
});

test("legacy frontend chunks are pruned only after a successful write", async () => {
  const root = await mkdtemp(join(tmpdir(), "govee-vite-"));
  const output = join(root, "frontend");
  directories.push(root);
  await mkdir(output);
  const legacy = join(output, "effect-studio-shell-legacy.js");
  await writeFile(legacy, "legacy");
  const plugin = editorManifest() as unknown as {
    closeBundle?: unknown;
    configResolved(config: {
      root: string;
      build: { outDir: string };
    }): void;
    writeBundle(): Promise<void>;
  };
  plugin.configResolved({ root, build: { outDir: output } });

  expect(plugin.closeBundle).toBeUndefined();
  await expect(readFile(legacy, "utf8")).resolves.toBe("legacy");
  await plugin.writeBundle();
  await expect(readFile(legacy, "utf8")).rejects.toMatchObject({ code: "ENOENT" });
});
