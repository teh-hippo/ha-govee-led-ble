import { unlink, readdir } from "node:fs/promises";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";
import {
  EDITOR_API_VERSION,
  EDITOR_ASSET_VERSION,
  EFFECT_COMPILER_VERSION,
  EFFECT_SCHEMA_VERSION,
} from "./src/contracts.ts";

const panelEntry = resolve(import.meta.dirname, "src/panel.ts");

export function editorManifest(): Plugin {
  let outputDirectory: string | undefined;
  return {
    name: "editor-manifest",
    configResolved(config) {
      outputDirectory = resolve(config.root, config.build.outDir);
    },
    generateBundle(_options, bundle) {
      const outputs = Object.values(bundle);
      const entry = outputs[0];
      if (
        outputs.length !== 1 ||
        !entry ||
        entry.type !== "chunk" ||
        !entry.isEntry ||
        entry.fileName !== "effect-studio-bootstrap.js"
      ) {
        throw new Error(
          `Effect Studio must emit exactly one entry chunk: ${outputs.map((output) => output.fileName).join(", ")}`,
        );
      }
      this.emitFile({
        type: "asset",
        fileName: "manifest.json",
        source: `${JSON.stringify({
          bootstrap: entry.fileName,
          chunks: [],
          asset_version: EDITOR_ASSET_VERSION,
          api_version: EDITOR_API_VERSION,
          effect_schema_version: EFFECT_SCHEMA_VERSION,
          compiler_version: EFFECT_COMPILER_VERSION,
        }, null, 2)}\n`,
      });
    },
    async writeBundle() {
      if (!outputDirectory) {
        return;
      }
      for (const output of await readdir(outputDirectory, {
        withFileTypes: true,
      })) {
        if (
          output.isFile() &&
          output.name !== "effect-studio-bootstrap.js" &&
          /^effect-studio-.*\.js$/.test(output.name)
        ) {
          await unlink(resolve(outputDirectory, output.name));
        }
      }
    },
  };
}

export default defineConfig({
  base: "./",
  plugins: [editorManifest()],
  build: {
    outDir: resolve(
      process.env.FRONTEND_OUT_DIR ??
        resolve(
          import.meta.dirname,
          "../custom_components/ha_govee_led_ble/frontend",
        ),
    ),
    emptyOutDir: false,
    target: "safari15.6",
    rollupOptions: {
      input: panelEntry,
      output: {
        entryFileNames: "effect-studio-bootstrap.js",
      },
    },
  },
});
