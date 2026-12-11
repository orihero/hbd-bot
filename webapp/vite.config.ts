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

/**
 * The prerender's server bundle (SEO_AND_LLM_SEO_RESEARCH §5.1): `vite build --ssr` compiles
 * src/entry-server.tsx for Node with the SAME plugins and CSS-module names as the browser
 * bundle — hydration needs identical class names — and scripts/prerender.mjs runs it.
 * Gitignored, and never shipped: only what the script writes into static/ is.
 */
export const SSR_OUT_DIR = "dist-ssr";

const SSR_ENTRY = fileURLToPath(new URL("./src/entry-server.tsx", import.meta.url));

const ssrBuild = {
  ssr: SSR_ENTRY,
  rollupOptions: { input: SSR_ENTRY },
  outDir: SSR_OUT_DIR,
  emptyOutDir: true,
  target: "node20",
  sourcemap: false,
  /* public/ is the browser build's to copy; the server bundle needs none of it. */
  copyPublicDir: false,
} as const;

export default defineConfig(({ isSsrBuild }) => ({
  plugins: [react()],
  resolve: {
    alias: { "@": srcDir },
  },
  /* The workspace's api-core ships TypeScript source (its package.json): Node cannot import it. */
  ssr: { noExternal: ["@bayram/api-core"] },
  build: isSsrBuild === true ? ssrBuild : {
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
}));
