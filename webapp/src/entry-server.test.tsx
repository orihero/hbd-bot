// @vitest-environment node
/**
 * The prerender, in Node — where `renderToString` really runs at build time, with no `window`
 * and no storage — against the source shell (index.html): what a crawler that runs no
 * JavaScript reads on each public page (SEO_AND_LLM_SEO_RESEARCH §5.1, §5.3–§5.6).
 */
import { readFileSync } from "node:fs";

import { describe, expect, it } from "vitest";

import {
  MANIFEST_FILE,
  type PrerenderManifest,
  TELEGRAM_GUARD_SCRIPT,
  fileFor,
  fillShell,
  headFor,
  prerenderSite,
  renderBody,
} from "./entry-server";
import { PUBLIC_ROUTES, findPublicRoute } from "./seo/registry";

const SHELL = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const FILES = new Map(prerenderSite(SHELL).map(({ file, contents }) => [file, contents]));

function page(file: string): string {
  const html = FILES.get(file);
  if (html === undefined) throw new Error(`not prerendered: ${file}`);
  return html;
}

/** The text a crawler would index: the body with its tags dropped. */
function visibleText(html: string): string {
  const body = html.slice(html.indexOf("<body>"));
  return body
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/[ \t\r\n]+/g, " ");
}

function jsonLd(html: string): { "@graph": { "@type": string }[] } {
  const match = /<script type="application\/ld\+json">(.*?)<\/script>/s.exec(html);
  if (match?.[1] === undefined) throw new Error("no JSON-LD");
  return JSON.parse(match[1]) as { "@graph": { "@type": string }[] };
}

describe("prerender (SEO_AND_LLM_SEO_RESEARCH §5.1)", () => {
  it("runs where the build runs: Node, with no window", () => {
    expect(typeof window).toBe("undefined");
    expect(FILES.size).toBe(PUBLIC_ROUTES.length + 4);
  });

  it("writes one file per registered route, the 404, the sitemap, llms.txt and the manifest", () => {
    expect([...FILES.keys()].sort()).toEqual(
      [
        "prerender/index.html",
        "prerender/ru/index.html",
        "prerender/en/index.html",
        "prerender/uz-cyrl/index.html",
        "prerender/404.html",
        "prerender/sitemap.xml",
        "prerender/llms.txt",
        MANIFEST_FILE,
      ].sort(),
    );
    expect(fileFor("/tugilgan-kun")).toBe("prerender/tugilgan-kun/index.html");
  });

  it("puts the H1, the copy, the price and the bot link in the HTML of `/`", () => {
    const html = page("prerender/index.html");
    const text = visibleText(html);
    expect(html).toMatch(/<h1[^>]*>Ismingiz kuylangan qoʻshiq — tugʻilgan kun, toʻy va har qanday sana uchun<\/h1>/);
    expect(text).toContain("Siz yaxshi koʻrgan odam hali birorta qoʻshiqda oʻz ismini eshitmagan.");
    expect(text).toContain("Qanday ishlaydi");
    expect(text).toContain("15\u00a0000 soʻm");
    expect(text).not.toContain("—\u00a0soʻm");
    expect(html).toContain('href="https://t.me/bayram_uzbot"');
    expect(html).toContain('<div id="root" data-prerendered="">');
  });

  it.each([
    ["prerender/index.html", "uz", "Ismli qoʻshiq buyurtma — tugʻilgan kun qoʻshigʻi · Bayram", "https://bayrambot.uz/"],
    ["prerender/ru/index.html", "ru", "Песня с именем на заказ — на день рождения, свадьбу · Bayram", "https://bayrambot.uz/ru/"],
    ["prerender/en/index.html", "en", "Personalized birthday song with a name · Bayram", "https://bayrambot.uz/en/"],
    ["prerender/uz-cyrl/index.html", "uz-Cyrl", "Исмли қўшиқ буюртма — туғилган кун қўшиғи · Bayram", "https://bayrambot.uz/uz-cyrl/"],
  ])("%s: <html lang>, title, description, canonical and OG tags", (file, lang, title, canonical) => {
    const html = page(file);
    expect(html).toContain(`<html lang="${lang}">`);
    expect(html).toContain(`<title>${title}</title>`);
    expect(title.length).toBeLessThanOrEqual(65);
    const description = /<meta name="description" content="([^"]+)"/.exec(html)?.[1] ?? "";
    expect(description).toContain("15\u00a0000");
    expect(description.length).toBeLessThanOrEqual(160);
    expect(html).toContain(`<link rel="canonical" href="${canonical}" />`);
    expect(html).toContain(`<meta property="og:url" content="${canonical}" />`);
    expect(html).toContain('<meta property="og:image" content="https://bayrambot.uz/assets/og/site-card-v1.jpg" />');
    expect(html).toContain('<meta name="twitter:card" content="summary_large_image" />');
    expect(html.match(/<title>/g)).toHaveLength(1);
  });

  it("speaks each page's language in its body, not the default's", () => {
    expect(visibleText(page("prerender/ru/index.html"))).toContain(
      "Песня с именем близкого человека — в подарок на день рождения, свадьбу, юбилей",
    );
    expect(visibleText(page("prerender/en/index.html"))).toContain("How it works");
    expect(visibleText(page("prerender/uz-cyrl/index.html"))).toContain("Исмингиз куйланган қўшиқ");
    expect(visibleText(page("prerender/ru/index.html"))).toContain("15\u00a0000 сум");
  });

  it("lists every language version reciprocally, plus x-default → `/` (§5.3)", () => {
    for (const route of PUBLIC_ROUTES) {
      const html = page(fileFor(route.path));
      const links = [...html.matchAll(/<link rel="alternate" hreflang="([^"]+)" href="([^"]+)" \/>/g)].map(
        ([, hreflang, href]) => `${hreflang ?? ""} ${href ?? ""}`,
      );
      expect(links).toEqual([
        "uz https://bayrambot.uz/",
        "ru https://bayrambot.uz/ru/",
        "en https://bayrambot.uz/en/",
        "uz-Cyrl https://bayrambot.uz/uz-cyrl/",
        "x-default https://bayrambot.uz/",
      ]);
    }
  });

  it("makes the language switcher real links to the counterpart URLs", () => {
    const html = page("prerender/en/index.html");
    for (const path of ["/", "/ru/", "/uz-cyrl/"]) {
      expect(html).toMatch(new RegExp(`<a href="${path}" lang="[^"]+" hrefLang="[^"]+"`));
    }
  });

  it("carries Organization + WebSite JSON-LD, with the bot and Instagram as sameAs (§5.6)", () => {
    const graph = jsonLd(page("prerender/index.html"))["@graph"];
    expect(graph.map((node) => node["@type"])).toEqual(["Organization", "WebSite"]);
    expect(graph[0]).toMatchObject({
      name: "Bayram",
      sameAs: ["https://t.me/bayram_uzbot", "https://www.instagram.com/bayrambot_uz/"],
    });
  });

  it("guards the Mini App: the launch script loads before anything paints, from /assets/", () => {
    const html = page("prerender/index.html");
    const guard = html.indexOf(`<script src="${TELEGRAM_GUARD_SCRIPT}"></script>`);
    expect(guard).toBeGreaterThan(0);
    expect(guard).toBeLessThan(html.indexOf("<title>"));
    expect(TELEGRAM_GUARD_SCRIPT.startsWith("/assets/")).toBe(true);
    // No inline script: the only <script> without src is the JSON-LD data block.
    const inline = [...html.matchAll(/<script(?![^>]*\bsrc=)([^>]*)>/g)].map(([, attributes]) => attributes);
    expect(inline).toEqual([' type="application/ld+json"']);
  });

  it("keeps the CSP nonce placeholder for the server to fill", () => {
    expect(page("prerender/index.html")).toContain('<meta name="csp-nonce" content="__BAYRAM_CSP_NONCE__" />');
  });

  it("renders a noindex 404 with links home in every language", () => {
    const html = page("prerender/404.html");
    expect(html).toContain('<meta name="robots" content="noindex" />');
    expect(html).not.toContain('rel="canonical"');
    expect(html).toContain("Bu sahifa topilmadi");
    for (const path of ["/", "/ru/", "/en/", "/uz-cyrl/"]) expect(html).toContain(`href="${path}"`);
  });

  it("writes a sitemap of the public pages only, with hreflang alternates and lastmod (§5.5)", () => {
    const xml = page("prerender/sitemap.xml");
    const locs = [...xml.matchAll(/<loc>([^<]+)<\/loc>/g)].map(([, loc]) => loc);
    expect(locs).toEqual([
      "https://bayrambot.uz/",
      "https://bayrambot.uz/ru/",
      "https://bayrambot.uz/en/",
      "https://bayrambot.uz/uz-cyrl/",
    ]);
    expect(xml).toContain('xmlns:xhtml="http://www.w3.org/1999/xhtml"');
    expect(xml.match(/<lastmod>\d{4}-\d{2}-\d{2}<\/lastmod>/g)).toHaveLength(4);
    expect(xml.match(/hreflang="x-default"/g)).toHaveLength(4);
    for (const app of ["/yangi", "/tolov", "/kirish", "/qoshiq", "/o/", "/g/"]) expect(xml).not.toContain(app);
  });

  it("writes the manifest the web API serves from", () => {
    const manifest = JSON.parse(page(MANIFEST_FILE)) as PrerenderManifest;
    expect(manifest.origin).toBe("https://bayrambot.uz");
    expect(manifest.pages).toContainEqual({
      path: "/ru/",
      file: "prerender/ru/index.html",
      hreflang: "ru",
      lastmod: PUBLIC_ROUTES[1]?.lastmod,
    });
    expect(manifest.notFound).toBe("prerender/404.html");
  });

  it("writes a short, factual llms.txt that links the pages and the bot (§7.2)", () => {
    const text = page("prerender/llms.txt");
    expect(text.startsWith("# Bayram\n")).toBe(true);
    expect(text).toContain("15 000 soʻm");
    expect(text).toContain("https://t.me/bayram_uzbot");
    expect(text).toContain("(https://bayrambot.uz/ru/)");
  });

  it("refuses a shell it cannot fill rather than write a page without its head", () => {
    const route = findPublicRoute("/");
    if (route === null) throw new Error("no home");
    expect(() => fillShell("<html><body></body></html>", headFor(route), "")).toThrow(/shell has no/);
  });

  it("renders the same body for both slash forms of a page", () => {
    expect(renderBody("/ru", "ru")).toBe(renderBody("/ru/", "ru"));
  });
});
