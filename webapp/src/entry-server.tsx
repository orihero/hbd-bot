/**
 * The build-time prerender (SEO_AND_LLM_SEO_RESEARCH §5.1): every public page is rendered to
 * HTML once, at `npm run build`, so a crawler that runs no JavaScript — GPTBot, ClaudeBot,
 * PerplexityBot, Yandex in part (§2.1) — reads the H1, the copy, the price, the links, the
 * head tags and the JSON-LD. The browser then hydrates the same markup (main.tsx).
 *
 * Built by `vite build --ssr` (vite.config.ts) and driven by scripts/prerender.mjs, which only
 * reads the built shell and writes what `prerenderSite` returns. Everything decided is here,
 * typed and under test (entry-server.test.tsx):
 *
 * * `prerender/<path>/index.html` for each route in the registry (seo/registry.ts) — the
 *   shell, with the page's head, `<html lang>`, the rendered body and the Mini App guard;
 * * `prerender/404.html` — the page the web API sends with a real 404;
 * * `prerender/sitemap.xml` (§5.5) and `prerender/llms.txt` (§7.2);
 * * `prerender/manifest.json` — what the web API reads to serve all of it
 *   (bayram.webapi.site): each path, its file, its language and its lastmod.
 *
 * Bare section numbers in this file are SEO_AND_LLM_SEO_RESEARCH's.
 */
import { StrictMode } from "react";
import { renderToString } from "react-dom/server";

import { App } from "./App";
import { ServerLocation } from "./app/router";
import { INSTAGRAM_URL, SUPPORT_PHONE_DISPLAY } from "./app/contact";
import { DEFAULT_LANGUAGE, type Language, translate } from "./i18n";
import { createWebPlatform } from "./platform/web";
import { type HeadSpec, alternateLinks, buildHead, escapeHtml, renderHeadTags } from "./seo/head";
import { PUBLIC_PAGES } from "./seo/pages";
import { BAKED_PRICE } from "./seo/price";
import { HREFLANG, PUBLIC_ROUTES, type PublicRoute, SITE_ORIGIN, absoluteUrl } from "./seo/registry";
import { TELEGRAM_BOT_URL } from "./seo/structuredData";

export { PUBLIC_ROUTES };

/** The attribute main.tsx looks for to hydrate rather than render afresh. */
export const PRERENDERED_ATTRIBUTE = "data-prerendered";

/**
 * The Mini App guard (§5.1 step 6). Telegram opens the Mini App at `/`, which is now the
 * prerendered *landing*; the launch data rides in the URL fragment, which the server never
 * sees, so only the page can tell. This classic, render-blocking script — a file under
 * `/assets/` (CSP `script-src 'self'`; no inline script, no nonce, no hash) — marks `<html>`
 * before the first paint, `styles/index.css` hides the prerendered body under that mark, and
 * main.tsx renders MiniAppHome in its place. A website visitor pays one cached, 300-byte
 * request. No BotFather or menu-button URL changes.
 */
export const TELEGRAM_GUARD_SCRIPT = "/assets/boot/tg-launch-v1.js";

/** Nothing on the platform is called while rendering to a string; it only has to be "web". */
const SERVER_PLATFORM = createWebPlatform({} as Window);

/** The body for `path`, exactly as the browser's first render will produce it. */
export function renderBody(path: string, language: Language): string {
  return renderToString(
    <StrictMode>
      <ServerLocation.Provider value={path}>
        <App platform={SERVER_PLATFORM} language={language} />
      </ServerLocation.Provider>
    </StrictMode>,
  );
}

export function headFor(route: PublicRoute): HeadSpec {
  return buildHead(route, PUBLIC_PAGES[route.page].head(route));
}

/** The 404's head: a title in the default language, `noindex`, no canonical. */
function notFoundHead(): HeadSpec {
  const title = `${translate(DEFAULT_LANGUAGE, "web.not_found.title")} · Bayram`;
  return {
    htmlLang: HREFLANG[DEFAULT_LANGUAGE],
    title,
    description: translate(DEFAULT_LANGUAGE, "web.not_found.body"),
    canonical: "",
    alternates: [],
    ogLocale: "",
    ogLocaleAlternates: [],
    imageAlt: "",
    jsonLd: [],
    noindex: true,
  };
}

function replaceOnce(html: string, needle: RegExp, replacement: string, what: string): string {
  if (!needle.test(html)) throw new Error(`prerender: the shell has no ${what}; was index.html changed?`);
  return html.replace(needle, () => replacement);
}

/** The built shell (static/index.html) with one page's head, language and body in it. */
export function fillShell(shell: string, head: HeadSpec, body: string): string {
  let html = replaceOnce(shell, /<html lang="[^"]*">/, `<html lang="${escapeHtml(head.htmlLang)}">`, "<html lang>");
  html = replaceOnce(
    html,
    /<meta charset="UTF-8" \/>/,
    `<meta charset="UTF-8" />\n    <script src="${TELEGRAM_GUARD_SCRIPT}"></script>`,
    "<meta charset>",
  );
  html = replaceOnce(html, /<title>[^<]*<\/title>/, renderHeadTags(head), "<title>");
  return replaceOnce(
    html,
    /<div id="root"><\/div>/,
    `<div id="root" ${PRERENDERED_ATTRIBUTE}="">${body}</div>`,
    'empty <div id="root">',
  );
}

/** `/` → `prerender/index.html`; `/ru/` → `prerender/ru/index.html`; `/tugilgan-kun` likewise. */
export function fileFor(path: string): string {
  const trimmed = path.replace(/^\/+|\/+$/g, "");
  return trimmed === "" ? "prerender/index.html" : `prerender/${trimmed}/index.html`;
}

export function renderSitemap(routes: readonly PublicRoute[] = PUBLIC_ROUTES): string {
  const urls = routes.map((route) => {
    const links = alternateLinks(route).map(
      (link) =>
        `    <xhtml:link rel="alternate" hreflang="${escapeHtml(link.hreflang)}" href="${escapeHtml(link.href)}"/>`,
    );
    return [
      "  <url>",
      `    <loc>${escapeHtml(absoluteUrl(route.path))}</loc>`,
      `    <lastmod>${route.lastmod}</lastmod>`,
      ...links,
      "  </url>",
    ].join("\n");
  });
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">',
    ...urls,
    "</urlset>",
    "",
  ].join("\n");
}

const LANGUAGE_NAMES: Readonly<Record<Language, string>> = {
  uz_latn: "Uzbek, Latin script",
  uz_cyrl: "Uzbek, Cyrillic script",
  ru: "Russian",
  en: "English",
};

/**
 * `/llms.txt` (§7.2): short and factual, in English, from the same facts the landing states.
 * Low priority by the report's own verdict; it costs nothing because it is generated.
 */
export function renderLlmsTxt(routes: readonly PublicRoute[] = PUBLIC_ROUTES): string {
  const pages = routes.map(
    (route) =>
      `- [${PUBLIC_PAGES[route.page].head(route).title}](${absoluteUrl(route.path)}): ${LANGUAGE_NAMES[route.language]}`,
  );
  return [
    "# Bayram",
    "",
    "> Bayram makes personalized songs as gifts: a song written for one person, with their name sung in it,",
    "> for a birthday, a wedding, an anniversary or any day. Order on the website or in Telegram.",
    "",
    `- Price: one song is ${BAKED_PRICE.replace(/\u00a0/g, " ")} soʻm (UZS).`,
    // Not "change": the website offers another version, not editing (own lyrics are bot-only).
    "- The lyrics come first and are free to read; if you don't like them you can ask for another version. Payment is only for the recording.",
    "- Songs and the interface are in Uzbek (Latin and Cyrillic), Russian and English.",
    "- Ten musical styles. The songs are generated with AI.",
    "- On the website, payment is by bank card through Rahmat.",
    "",
    "## Pages",
    "",
    ...pages,
    "",
    "## Contact",
    "",
    `- Telegram bot: ${TELEGRAM_BOT_URL}`,
    `- Instagram: ${INSTAGRAM_URL}`,
    `- Phone: ${SUPPORT_PHONE_DISPLAY}`,
    "",
  ].join("\n");
}

export interface ManifestPage {
  readonly path: string;
  readonly file: string;
  readonly hreflang: string;
  readonly lastmod: string;
}

/** What bayram.webapi.site reads. Paths are relative to the static directory. */
export interface PrerenderManifest {
  readonly version: 1;
  readonly origin: string;
  readonly pages: readonly ManifestPage[];
  readonly notFound: string;
  readonly sitemap: string;
  readonly llms: string;
}

export interface PrerenderedFile {
  readonly file: string;
  readonly contents: string;
}

export const MANIFEST_FILE = "prerender/manifest.json";

/** Every file the prerender writes, from the built shell. Pure: the script does the I/O. */
export function prerenderSite(shell: string, routes: readonly PublicRoute[] = PUBLIC_ROUTES): PrerenderedFile[] {
  const files: PrerenderedFile[] = routes.map((route) => ({
    file: fileFor(route.path),
    contents: fillShell(shell, headFor(route), renderBody(route.path, route.language)),
  }));
  // The 404's body is language-neutral (features/notfound); any unregistered path renders it.
  const notFound = "prerender/404.html";
  files.push({
    file: notFound,
    contents: fillShell(shell, notFoundHead(), renderBody("/404", DEFAULT_LANGUAGE)),
  });
  const manifest: PrerenderManifest = {
    version: 1,
    origin: SITE_ORIGIN,
    pages: routes.map((route) => ({
      path: route.path,
      file: fileFor(route.path),
      hreflang: HREFLANG[route.language],
      lastmod: route.lastmod,
    })),
    notFound,
    sitemap: "prerender/sitemap.xml",
    llms: "prerender/llms.txt",
  };
  files.push(
    { file: manifest.sitemap, contents: renderSitemap(routes) },
    { file: manifest.llms, contents: renderLlmsTxt(routes) },
    { file: MANIFEST_FILE, contents: `${JSON.stringify(manifest, null, 2)}\n` },
  );
  return files;
}
