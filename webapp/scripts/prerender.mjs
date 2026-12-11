/**
 * Write the prerendered public pages into the built bundle (SEO_AND_LLM_SEO_RESEARCH §5.1).
 *
 * The last step of `npm run build`: `vite build` wrote the shell (static/index.html),
 * `vite build --ssr` compiled src/entry-server.tsx into dist-ssr/, and this only does the I/O
 * around `prerenderSite` — read the shell, write each file it returns under static/. What is
 * rendered, and where, is decided (and tested) in entry-server.tsx.
 */
import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname, join } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

const webappDir = fileURLToPath(new URL("..", import.meta.url));
/* vite.config.ts build.outDir and SSR_OUT_DIR. */
const staticDir = join(webappDir, "..", "src", "bayram", "webapi", "static");
const serverEntry = join(webappDir, "dist-ssr", "entry-server.js");

const { prerenderSite } = await import(pathToFileURL(serverEntry).href);
const shell = await readFile(join(staticDir, "index.html"), "utf8");

for (const { file, contents } of prerenderSite(shell)) {
  const target = join(staticDir, file);
  await mkdir(dirname(target), { recursive: true });
  await writeFile(target, contents, "utf8");
  console.log(`prerender: ${file} (${Buffer.byteLength(contents)} bytes)`);
}
