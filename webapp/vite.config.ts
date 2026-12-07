import { fileURLToPath } from "node:url";

import react from "@vitejs/plugin-react-swc";
import { defineConfig } from "vite";

const srcDir = fileURLToPath(new URL("./src", import.meta.url));

/** Where `make webapi` listens (deploy/systemd/bayram-webapi.service binds the same port). */
export const DEV_API_TARGET = "http://127.0.0.1:8092";

/**
 * Everything the web API owns. Only these prefixes are proxied; the rest is the SPA.
 * `/m` (signed media) is included so a dev player can stream from a local archive.
 */
export const PROXIED_PREFIXES = ["/api", "/g", "/m", "/healthz", "/readyz"] as const;

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": srcDir },
  },
  build: {
    /*
     * Gitignored, and packaged into the wheel as a hatchling artifact (pyproject.toml,
     * [tool.hatch.build.targets.wheel]). Changing one means changing both — and the release
     * workflow's and bayram-release's assertions on bayram/webapi/static/index.html.
     */
    outDir: "../src/bayram/webapi/static",
    emptyOutDir: true,
    assetsDir: "assets",
    assetsInlineLimit: (filePath) => (filePath.endsWith(".woff2") ? false : undefined),
    target: "es2022",
    sourcemap: true,
    rollupOptions: {
      /* Two pages: the app, and the /g/<code> share page the web API fills in server-side. */
      input: {
        index: fileURLToPath(new URL("./index.html", import.meta.url)),
        share: fileURLToPath(new URL("./share.html", import.meta.url)),
      },
    },
  },
  server: {
    // 5175: admin-dashboard's dev server owns 5174.
    port: 5175,
    strictPort: true,
    proxy: Object.fromEntries(
      PROXIED_PREFIXES.map((prefix) => [
        prefix,
        /* `changeOrigin: false` so the web API's Origin check is exercised in development. */
        { target: DEV_API_TARGET, changeOrigin: false, secure: false },
      ]),
    ),
  },
});
