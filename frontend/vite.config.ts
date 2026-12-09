import { unlink, readdir } from "node:fs/promises";
import { resolve } from "node:path";
import { defineConfig, type Plugin } from "vite";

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
