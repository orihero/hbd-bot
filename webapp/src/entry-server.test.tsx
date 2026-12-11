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
import { COMMON_FAQ, HUBS, hubFor, hubRoutesIn, updatedLine } from "./features/hubs/hubs";
import type { HubCopy } from "./features/hubs/types";
import { HOME_COPY } from "./features/landing/homeCopy";
import type { Language } from "./i18n";
import {
  HREFLANG as HREFLANG_OF,
  PUBLIC_ROUTES,
  absoluteUrl,
  alternatesOf,
  findPublicRoute,
  webStartParam,
} from "./seo/registry";

const SHELL = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const FILES = new Map(prerenderSite(SHELL).map(({ file, contents }) => [file, contents]));

function page(file: string): string {
  const html = FILES.get(file);
  if (html === undefined) throw new Error(`not prerendered: ${file}`);
  return html;
}

/** The text a crawler would index: the body with its tags dropped. */
function visibleText(html: string): string {
  return stripTags(html.slice(html.indexOf("<body>")));
}

function stripTags(html: string): string {
  return html
    .replace(/<[^>]+>/g, " ")
    .replace(/&#x27;|&#39;/g, "'")
    .replace(/&amp;/g, "&")
    .replace(/[ \t\r\n]+/g, " ");
}

type LdNode = { "@type": string } & Record<string, unknown>;

function jsonLd(html: string): { "@graph": LdNode[] } {
  const match = /<script type="application\/ld\+json">(.*?)<\/script>/s.exec(html);
  if (match?.[1] === undefined) throw new Error("no JSON-LD");
  return JSON.parse(match[1]) as { "@graph": LdNode[] };
}

function ldNode(html: string, type: string): LdNode {
  const node = jsonLd(html)["@graph"].find((candidate) => candidate["@type"] === type);
  if (node === undefined) throw new Error(`no ${type} node`);
  return node;
}

/** Every string a hub's copy holds, for the checks that read the words themselves. */
function copyStrings(copy: HubCopy): string[] {
  return [
    copy.navLabel,
    copy.teaser,
    copy.title,
    copy.description,
    copy.h1,
    copy.lead,
    ...copy.intro,
    ...copy.sections.flatMap((section) => [
      section.heading,
      ...(section.paragraphs ?? []),
      ...(section.items ?? []).flatMap((item) => [item.title, item.body]),
      ...(section.more === undefined ? [] : [section.more.label]),
    ]),
    ...copy.how.flatMap((step) => [step.title, step.body]),
    copy.genresLine,
    ...copy.faq.flatMap((item) => [item.question, item.answer]),
  ];
}

/** Every string a home's own copy holds (features/landing/homeCopy.ts). */
function homeStrings(language: Language): string[] {
  const copy = HOME_COPY[language];
  return [
    ...copy.sections.flatMap((section) => [
      section.heading,
      ...(section.paragraphs ?? []),
      ...(section.items ?? []).flatMap((item) => [item.title, item.body]),
      ...(section.more === undefined ? [] : [section.more.label]),
    ]),
    ...copy.faq.flatMap((item) => [item.question, item.answer]),
  ];
}

/** The words a hub's page counts as its copy: its own, its FAQ and the shared FAQ (§6.1). */
function hubWords(route: (typeof PUBLIC_ROUTES)[number]): number {
  const hub = hubFor(route);
  if (hub === null) throw new Error("not a hub");
  const { copy } = hub;
  return wordCount(
    [
      ...copyStrings(copy).filter((text) => ![copy.navLabel, copy.teaser, copy.title, copy.description].includes(text)),
      ...COMMON_FAQ[route.language].flatMap((item) => [item.question, item.answer]),
    ].join(" "),
  );
}

/** The `<link rel="alternate">`s of the prerendered page at `path`, as `hreflang href`. */
function alternatesIn(path: string): string[] {
  return [...page(fileFor(path)).matchAll(/<link rel="alternate" hreflang="([^"]+)" href="([^"]+)" \/>/g)].map(
    ([, hreflang, href]) => `${hreflang ?? ""} ${href ?? ""}`,
  );
}

function wordCount(text: string): number {
  return text.split(/\s+/).filter((word) => /[\p{L}\p{N}]/u.test(word)).length;
}

/** The prerendered text from `<main>` up to the footer. */
function mainText(html: string): string {
  return stripTags(html.slice(html.indexOf("<main"), html.indexOf("<footer")));
}

describe("prerender (SEO_AND_LLM_SEO_RESEARCH §5.1)", () => {
  it("runs where the build runs: Node, with no window", () => {
    expect(typeof window).toBe("undefined");
    expect(FILES.size).toBe(PUBLIC_ROUTES.length + 4);
  });

  it("writes one file per registered route, the 404, the sitemap, llms.txt and the manifest", () => {
    expect([...FILES.keys()].sort()).toEqual(
      [
        ...PUBLIC_ROUTES.map((route) => fileFor(route.path)),
        "prerender/404.html",
        "prerender/sitemap.xml",
        "prerender/llms.txt",
        MANIFEST_FILE,
      ].sort(),
    );
    for (const file of [
      "prerender/index.html",
      "prerender/ru/index.html",
      "prerender/en/index.html",
      "prerender/uz-cyrl/index.html",
      "prerender/yangi-yil/index.html",
      "prerender/ru/pesnya-na-novyj-god/index.html",
      "prerender/uz-cyrl/tugilgan-kun/index.html",
    ]) {
      expect(FILES.has(file)).toBe(true);
    }
    expect(fileFor("/tugilgan-kun")).toBe("prerender/tugilgan-kun/index.html");
  });

  it("puts the H1, the copy, the price and the bot link in the HTML of `/`", () => {
    const html = page("prerender/index.html");
    const text = visibleText(html);
    expect(html).toMatch(/<h1[^>]*>Yaqiningiz ismi kuylangan qoʻshiq — tugʻilgan kun, toʻy va har qanday sana uchun<\/h1>/);
    // Titles only: the hero has no lead line under the H1.
    expect(text).not.toContain("Siz yaxshi koʻrgan odam hali birorta qoʻshiqda oʻz ismini eshitmagan.");
    expect(text).toContain("Qanday ishlaydi");
    expect(text).toContain("15\u00a0000 soʻm");
    expect(text).not.toContain("—\u00a0soʻm");
    // The bot link says which page sent the reader (§8.4).
    expect(html).toContain('href="https://t.me/bayram_uzbot?start=web_home_uz"');
    expect(html).toContain('<div id="root" data-prerendered="">');
  });

  it.each([
    ["prerender/index.html", "uz", "Qoʻshiq buyurtma berish — ismiga tabrik qoʻshigʻi · Bayram", "https://bayrambot.uz/"],
    ["prerender/ru/index.html", "ru", "Именная песня на заказ — в подарок, на узбекском · Bayram", "https://bayrambot.uz/ru/"],
    ["prerender/en/index.html", "en", "Personalized song gift with their name · Bayram", "https://bayrambot.uz/en/"],
    ["prerender/uz-cyrl/index.html", "uz-Cyrl", "Исмига кушик — буюртма қилинг · Bayram", "https://bayrambot.uz/uz-cyrl/"],
  ])("%s: <html lang>, title, description, canonical and OG tags", (file, lang, title, canonical) => {
    const html = page(file);
    expect(html).toContain(`<html lang="${lang}">`);
    expect(html).toContain(`<title>${title}</title>`);
    expect(title.length).toBeLessThanOrEqual(60);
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
    expect(visibleText(page("prerender/uz-cyrl/index.html"))).toContain("Яқинингиз исми куйланган қўшиқ");
    expect(visibleText(page("prerender/ru/index.html"))).toContain("15\u00a0000 сум");
  });

  it("lists every language version reciprocally, plus x-default → the Uzbek page (§5.3)", () => {
    const alternates = (path: string) =>
      [...page(fileFor(path)).matchAll(/<link rel="alternate" hreflang="([^"]+)" href="([^"]+)" \/>/g)].map(
        ([, hreflang, href]) => `${hreflang ?? ""} ${href ?? ""}`,
      );
    expect(alternates("/")).toEqual([
      "uz https://bayrambot.uz/",
      "ru https://bayrambot.uz/ru/",
      "en https://bayrambot.uz/en/",
      "uz-Cyrl https://bayrambot.uz/uz-cyrl/",
      "x-default https://bayrambot.uz/",
    ]);
    expect(alternates("/ru/pesnya-na-novyj-god")).toEqual([
      "uz https://bayrambot.uz/yangi-yil",
      "ru https://bayrambot.uz/ru/pesnya-na-novyj-god",
      "x-default https://bayrambot.uz/yangi-yil",
    ]);
    // Reciprocity: every page lists each of its versions, and each of those lists it back.
    for (const route of PUBLIC_ROUTES) {
      const links = alternates(route.path);
      for (const version of alternatesOf(route)) {
        expect(links).toContain(`${HREFLANG_OF[version.language]} ${absoluteUrl(version.path)}`);
        expect(alternates(version.path)).toContain(`${HREFLANG_OF[route.language]} ${absoluteUrl(route.path)}`);
      }
      expect(links.filter((link) => link.startsWith("x-default "))).toHaveLength(1);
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
    expect(graph.map((node) => node["@type"])).toEqual(["Organization", "WebSite", "Service", "FAQPage"]);
    expect(graph[0]).toMatchObject({
      name: "Bayram",
      sameAs: ["https://t.me/bayram_uzbot", "https://www.instagram.com/bayrambot_uz/"],
    });
  });

  it.each([
    ["prerender/index.html", "/", "uz"],
    ["prerender/ru/index.html", "/ru/", "ru"],
    ["prerender/en/index.html", "/en/", "en"],
    ["prerender/uz-cyrl/index.html", "/uz-cyrl/", "uz-Cyrl"],
  ])("%s sells the song: Service + Offer at the baked price, provided by the page's own Organization (§5.6)", (file, path, inLanguage) => {
    const html = page(file);
    const service = ldNode(html, "Service");
    expect(service).toMatchObject({
      url: absoluteUrl(path),
      inLanguage,
      provider: { "@id": ldNode(html, "Organization")["@id"] },
      offers: { "@type": "Offer", price: "15000", priceCurrency: "UZS", availability: "https://schema.org/InStock" },
    });
    expect(typeof service["name"]).toBe("string");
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
    expect(locs).toEqual(PUBLIC_ROUTES.map((route) => absoluteUrl(route.path)));
    expect(locs.slice(0, 4)).toEqual([
      "https://bayrambot.uz/",
      "https://bayrambot.uz/ru/",
      "https://bayrambot.uz/en/",
      "https://bayrambot.uz/uz-cyrl/",
    ]);
    expect(locs).toContain("https://bayrambot.uz/yangi-yil");
    expect(xml).toContain('xmlns:xhtml="http://www.w3.org/1999/xhtml"');
    expect(xml.match(/<lastmod>\d{4}-\d{2}-\d{2}<\/lastmod>/g)).toHaveLength(PUBLIC_ROUTES.length);
    expect(xml.match(/hreflang="x-default"/g)).toHaveLength(PUBLIC_ROUTES.length);
    // No app route (§5.2) — matched by path, as `/yangi` is a prefix of the `/yangi-yil` hub.
    const paths = [...xml.matchAll(/href="https:\/\/bayrambot\.uz([^"]*)"/g)].map(([, path]) => path ?? "");
    for (const path of [...locs.map((loc) => new URL(loc ?? "").pathname), ...paths]) {
      expect(path).not.toMatch(/^\/(yangi|tolov|kirish|qoshiqlarim|qoshiq|o|g|m|api)(\/|$)/);
    }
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

describe("occasion hubs (SEO_AND_LLM_SEO_RESEARCH §6.1)", () => {
  const hubRoutes = PUBLIC_ROUTES.filter((route) => route.page !== "home");

  it("registers the wave-1 hubs in uz and ru, the birthday hub in uz-Cyrl, en for hubs 2–4, and the wave-2 pages", () => {
    expect(hubRoutes.map((route) => route.path)).toEqual([
      "/yangi-yil",
      "/ru/pesnya-na-novyj-god",
      "/tugilgan-kun",
      "/ru/pesnya-na-den-rozhdeniya",
      "/en/birthday-song",
      "/uz-cyrl/tugilgan-kun",
      "/ru/pesnya-na-uzbekskom",
      "/onamga",
      "/ru/pesnya-mame",
      "/en/song-for-mom",
      "/uz-cyrl/onamga",
      "/dadamga",
      "/ru/pesnya-pape",
      "/sevgilimga",
      "/ru/pesnya-muzhu",
      "/ru/pesnya-zhene",
      "/toy",
      "/ru/pesnya-na-svadbu",
      "/en/wedding-song",
      "/8-mart",
      "/ru/pesnya-na-8-marta",
      "/hayit",
      "/navroz",
    ]);
    // Slugs are ASCII, hyphenated, apostrophe-free (§3.2, §5.3), and pages end without a slash.
    for (const route of hubRoutes) expect(route.path).toMatch(/^(\/(ru|en|uz-cyrl))?\/[a-z0-9]+(-[a-z0-9]+)*$/);
  });

  it.each(hubRoutes.map((route) => [route.path, route] as const))(
    "%s: keyword H1, head tags with the price, and the copy in the HTML without JavaScript",
    (_path, route) => {
      const hub = hubFor(route);
      if (hub === null) throw new Error("not a hub");
      const html = page(fileFor(route.path));
      expect(html).toContain(`<html lang="${HREFLANG_OF[route.language]}">`);
      expect(html.match(/<h1[^>]*>/g)).toHaveLength(1);
      expect(mainText(html)).toContain(hub.copy.h1);
      const title = /<title>([^<]+)<\/title>/.exec(html)?.[1] ?? "";
      expect(title.length).toBeLessThanOrEqual(60);
      expect(title.endsWith(" · Bayram")).toBe(true);
      const description = /<meta name="description" content="([^"]+)"/.exec(html)?.[1] ?? "";
      expect(description).toContain("15\u00a0000");
      expect(description.length).toBeLessThanOrEqual(160);
      expect(html).toContain(`<link rel="canonical" href="${absoluteUrl(route.path)}" />`);
      // The price, in the body, before any catalog call; never a typed number.
      expect(mainText(html)).toContain("15\u00a0000");
      // 300–1300 words of copy on the page — the hub's own, its FAQ and the shared FAQ (§6.1:
      // enough to be useful, not padded). The ceiling was 700 until KEYWORD_RESEARCH_2026-12 §3
      // added the greeting-line blocks and recipient sections the searches ask for; the
      // competitors that rank run 1,700–2,000 words a page (§4.2).
      const words = hubWords(route);
      expect(words).toBeGreaterThanOrEqual(300);
      expect(words).toBeLessThanOrEqual(1300);
    },
  );

  it.each(hubRoutes.map((route) => [route.path, route] as const))(
    "%s: Service + Offer, a FAQPage that matches the visible FAQ, and a breadcrumb (§5.6)",
    (_path, route) => {
      const html = page(fileFor(route.path));
      const text = mainText(html);
      expect(jsonLd(html)["@graph"].map((node) => node["@type"])).toEqual([
        "Organization",
        "WebPage",
        "Service",
        "FAQPage",
        "BreadcrumbList",
      ]);
      // dateModified is the route's lastmod, and the page says the same date in words
      // (KEYWORD_RESEARCH_2026-12 §3.5).
      expect(ldNode(html, "WebPage")).toMatchObject({ url: absoluteUrl(route.path), dateModified: route.lastmod });
      expect(html).toContain(`<time dateTime="${route.lastmod}">${updatedLine(route.language, route.lastmod)}</time>`);
      // The provider's @id resolves on this page: a crawler reading it alone sees who sells.
      expect(ldNode(html, "Organization")).toMatchObject({ "@id": "https://bayrambot.uz/#organization", name: "Bayram" });
      expect(ldNode(html, "Service")).toMatchObject({
        provider: { "@id": "https://bayrambot.uz/#organization" },
        url: absoluteUrl(route.path),
        inLanguage: HREFLANG_OF[route.language],
        offers: { "@type": "Offer", price: "15000", priceCurrency: "UZS" },
      });
      const faq = ldNode(html, "FAQPage")["mainEntity"] as { name: string; acceptedAnswer: { text: string } }[];
      expect(faq.length).toBeGreaterThanOrEqual(6);
      const visibleQuestions = [...html.matchAll(/<h3 class="[^"]*faqQuestion[^"]*">([^<]+)<\/h3>/g)].map(
        ([, question]) => stripTags(question ?? "").trim(),
      );
      expect(visibleQuestions).toEqual(faq.map((item) => item.name));
      for (const item of faq) expect(text).toContain(item.acceptedAnswer.text);
      const crumbs = ldNode(html, "BreadcrumbList")["itemListElement"] as { item: string }[];
      expect(crumbs.map((crumb) => crumb.item)).toEqual([
        absoluteUrl(route.language === "uz_latn" ? "/" : `/${route.path.split("/")[1] ?? ""}/`),
        absoluteUrl(route.path),
      ]);
    },
  );

  it.each(hubRoutes.map((route) => [route.path, route] as const))(
    "%s: links to the bot with the page's start payload, and across to the sibling hubs",
    (_path, route) => {
      const html = page(fileFor(route.path));
      const payload = webStartParam(route.path, route.language);
      expect(payload).toMatch(/^web_[a-z0-9-]+_[a-z-]+$/);
      expect(payload.length).toBeLessThanOrEqual(64);
      expect(html).toContain(`href="https://t.me/bayram_uzbot?start=${payload}"`);
      for (const { route: sibling } of hubRoutesIn(route.language)) {
        expect(html).toContain(`href="${sibling.path}"`);
      }
    },
  );

  it("names the start payloads the way the bot stores them (§8.4)", () => {
    expect(webStartParam("/yangi-yil", "uz_latn")).toBe("web_yangi-yil_uz");
    expect(webStartParam("/ru/pesnya-na-novyj-god", "ru")).toBe("web_pesnya-na-novyj-god_ru");
    expect(webStartParam("/uz-cyrl/tugilgan-kun", "uz_cyrl")).toBe("web_tugilgan-kun_uz-cyrl");
    expect(webStartParam("/ru/", "ru")).toBe("web_home_ru");
    expect(webStartParam("/", "uz_latn")).toBe("web_home_uz");
  });

  it.each([
    ["prerender/index.html", "uz_latn"],
    ["prerender/ru/index.html", "ru"],
    ["prerender/en/index.html", "en"],
    ["prerender/uz-cyrl/index.html", "uz_cyrl"],
  ] as const)("%s links down to every hub in its language", (file, language: Language) => {
    const html = page(file);
    const hubs = hubRoutesIn(language);
    expect(hubs.length).toBeGreaterThan(0);
    for (const { route, hub } of hubs) {
      expect(html).toContain(`href="${route.path}"`);
      expect(html).toContain(hub.copy.navLabel);
    }
  });

  it("lists the hubs in the sitemap and in llms.txt", () => {
    const xml = page("prerender/sitemap.xml");
    const llms = page("prerender/llms.txt");
    for (const route of hubRoutes) {
      expect(xml).toContain(`<loc>${absoluteUrl(route.path)}</loc>`);
      expect(llms).toContain(`(${absoluteUrl(route.path)})`);
    }
  });

  it("leads /yangi-yil and /ru/pesnya-na-novyj-god with the 2027 searches (KEYWORD_RESEARCH_2026-12 §3.5–§3.6)", () => {
    const uz = page("prerender/yangi-yil/index.html");
    expect(uz).toContain("<title>Yangi yil qoʻshiqlari 2027 — ismi bilan tabrik · Bayram</title>");
    expect(uz).toMatch(/<h1[^>]*>Yangi yil qoʻshigʻi 2027 — yaqiningiz ismi bilan<\/h1>/);
    const uzText = mainText(uz);
    expect(uzText).toContain("Yangi yil tabriklari 2027: sevgilimga, onamga, dadamga");
    expect(uzText).toContain("Yangi yil qoʻshiqlari: bolalar uchun ham");
    // `2027` only (§6.2 "Year stamps"); the page's "updated" date is the one 2026 on it.
    for (const copy of [HUBS.newYear.copy.uz_latn, HUBS.newYear.copy.ru]) {
      for (const text of copy === undefined ? [] : copyStrings(copy)) expect(text).not.toContain("2026");
    }

    const ru = page("prerender/ru/pesnya-na-novyj-god/index.html");
    // The fallback title: the lyrics carry Дед Мороз only when the reader asks (§3.6).
    expect(ru).toContain("<title>Новогодняя песня с именем — поздравление 2027 · Bayram</title>");
    const ruText = mainText(ru);
    expect(ruText).toContain("Именное поздравление от Деда Мороза — песней");
    expect(ruText).toContain("Голос Деда Мороза мы не изображаем");
    expect(/<meta name="description" content="([^"]+)"/.exec(ru)?.[1]).toMatch(/2027.*ребёнку/);
  });

  it("retargets the home pages on the order phrases people type (KEYWORD_RESEARCH_2026-12 §3.1–§3.4)", () => {
    expect(mainText(page("prerender/index.html"))).toContain("Tabriklash xizmati: ismi kuylangan qoʻshiq-tabrik, 15\u00a0000 soʻm");
    const ru = mainText(page("prerender/ru/index.html"));
    expect(ru).toContain("Песня на заказ: цена и сроки");
    expect(ru).toContain("Песня на узбекском языке с именем");
    expect(ru).toContain("Можно ли заказать песню со своими словами?");
    // The birthday hubs own every birthday phrase (§6.2 row 1): not in a home's title,
    // headings or questions.
    const homes = [
      ["prerender/index.html", /tugʻilgan kun/i],
      ["prerender/uz-cyrl/index.html", /туғилган кун|тугилган кун/i],
      ["prerender/ru/index.html", /день рождения/i],
    ] as const;
    for (const [file, birthday] of homes) {
      const html = page(file);
      expect(/<title>([^<]+)<\/title>/.exec(html)?.[1]).not.toMatch(birthday);
      for (const [, heading] of html.matchAll(/<h[23][^>]*>(.*?)<\/h[23]>/g)) {
        expect(stripTags(heading ?? "")).not.toMatch(birthday);
      }
    }
    // The typed Cyrillic spelling, once, in the description (§3.3 fallback).
    expect(/<meta name="description" content="([^"]+)"/.exec(page("prerender/uz-cyrl/index.html"))?.[1]).toContain(
      "«исмига кушик»",
    );
  });

  it.each([
    [
      "/tugilgan-kun",
      "Tugʻilgan kun tabrik qoʻshigʻi — ismi bilan, MP3 · Bayram",
      ["Sevgilimga", "Jiyanimga", "Turmush oʻrtogʻimga", "Tugʻilgan kun tabriklari", "Tugʻilgan kun qoʻshiqlari — tayyorini emas, ismi bilan yangisini oling"],
    ],
    [
      "/uz-cyrl/tugilgan-kun",
      "Тугилган кун табриги — исми билан қўшиқ · Bayram",
      ["Неварамга", "Қизимга", "Ўғлимга", "Туғилган кун табриги аёл кишига ва эркак кишига"],
    ],
    [
      "/ru/pesnya-na-den-rozhdeniya",
      "Песня на день рождения на заказ — с именем · Bayram",
      ["Брату (от сестры)", "Бабушке", "Внучке от бабушки и дедушки", "Девушке или парню", "Именное музыкальное поздравление с днём рождения", "На каком языке будет песня"],
    ],
    [
      "/en/birthday-song",
      "Personalized birthday song with their name · Bayram",
      ["Your child", "Happy birthday in Uzbek — a song with their name", "Is it free?"],
    ],
  ])("%s carries the KEYWORD_RESEARCH_2026-12 §3.7–§3.10 title and sections", (path, title, headings) => {
    const html = page(fileFor(path));
    expect(html).toContain(`<title>${title}</title>`);
    const text = mainText(html);
    for (const heading of headings) expect(text).toContain(heading);
  });

  it.each([
    [
      "/onamga",
      "Onamga qoʻshiq — onajonim, tugʻilgan kuningiz bilan · Bayram",
      "Onamga qoʻshiq — tugʻilgan kun va 8 Mart uchun",
      ["Onalar haqida qoʻshiq — onangizning ismi bilan", "Onajonim, tugʻilgan kuningiz bilan: tabrik soʻzlari"],
    ],
    [
      "/ru/pesnya-mame",
      "Песня маме на день рождения — с её именем · Bayram",
      "Песня маме в подарок — на день рождения и юбилей",
      ["От дочери", "От сына", "Песня маме на юбилей от детей и внуков"],
    ],
    [
      "/en/song-for-mom",
      "Birthday song for mom — from daughter or son · Bayram",
      "A birthday song for mom, with her name in it",
      ["Can it be from me and my siblings together?"],
    ],
  ])("%s carries the KEYWORD_RESEARCH_2026-12 §3.11–§3.13 title, H1 and sections", (path, title, h1, headings) => {
    const html = page(fileFor(path));
    expect(html).toContain(`<title>${title}</title>`);
    expect(html).toMatch(new RegExp(`<h1[^>]*>${h1}</h1>`));
    const text = mainText(html);
    for (const heading of headings) expect(text).toContain(heading);
  });

  it.each([
    [
      "/toy",
      "Toʻyga qoʻshiq — kelin-kuyov uchun, ismi bilan · Bayram",
      ["Kelin-kuyov kirib kelishi uchun qoʻshiq", "Toʻyga tabrik — soʻz bilan emas, qoʻshiq bilan", "Kelin-kuyov kirib kelishiga qoʻyib bersa boʻladimi?"],
    ],
    [
      "/ru/pesnya-na-svadbu",
      "Песня в подарок на свадьбу — с именем · Bayram",
      ["Дочери от мамы", "Сыну от мамы", "Сестре или брату на свадьбу", "Подруге на свадьбу", "Молодожёнам от родителей", "Песня на свадьбу на узбекском — для тоя"],
    ],
    [
      "/en/wedding-song",
      "Wedding song gift — for the couple, with a name · Bayram",
      ["A wedding song for your brother or sister", "An anniversary song for your parents"],
    ],
  ])("%s carries the KEYWORD_RESEARCH_2026-12 §3.14–§3.16 title and sections", (path, title, headings) => {
    const html = page(fileFor(path));
    expect(html).toContain(`<title>${title}</title>`);
    const text = mainText(html);
    for (const heading of headings) expect(text).toContain(heading);
  });

  it.each([
    [
      "/8-mart",
      "8 Mart qoʻshiqlari — onaga, opaga, ismi bilan · Bayram",
      ["8 Mart qoʻshiqlari — onalar va ayollar haqida", "8 Mart tabriklari onalar va ustozlar uchun"],
    ],
    ["/ru/pesnya-na-8-marta", "Песня на 8 Марта маме, жене — с именем · Bayram", ["Маме от детей"]],
  ])("%s carries the KEYWORD_RESEARCH_2026-12 §3.17–§3.18 title and sections", (path, title, headings) => {
    const html = page(fileFor(path));
    expect(html).toContain(`<title>${title}</title>`);
    const text = mainText(html);
    for (const heading of headings) expect(text).toContain(heading);
    // The mother item links to the mother page in its language.
    expect(html).toMatch(new RegExp(`<h3[^>]*><a href="${path.startsWith("/ru/") ? "/ru/pesnya-mame" : "/onamga"}"`));
  });

  it("keeps the mother phrases on the mother page (KEYWORD_RESEARCH_2026-12 §6.2)", () => {
    // The ru birthday hub's Маме item stays plain: `от дочери / от сына` belong to /ru/pesnya-mame.
    expect(mainText(page("prerender/ru/pesnya-na-den-rozhdeniya/index.html"))).not.toMatch(/от дочери|от сына/);
    // /onamga owns `onajonim, tugʻilgan kuningiz bilan`; the birthday hub uses another greeting.
    expect(mainText(page("prerender/tugilgan-kun/index.html"))).not.toMatch(/onajonim/i);
  });

  it("carries the Cyrillic New Year section on /uz-cyrl/ until the hub exists (KEYWORD_RESEARCH_2026-12 §3.3)", () => {
    const text = mainText(page("prerender/uz-cyrl/index.html"));
    expect(text).toContain("Янги йил табриги 2027 — исми билан қўшиқ");
    for (const recipient of ["Онамга", "Дадамга", "Акажонимга", "Қудамга"]) expect(text).toContain(recipient);
  });

  it.each([
    ["prerender/index.html", "uz_latn"],
    ["prerender/ru/index.html", "ru"],
    ["prerender/en/index.html", "en"],
    ["prerender/uz-cyrl/index.html", "uz_cyrl"],
  ] as const)("%s: a FAQPage that matches the visible FAQ, home questions first (§5.6)", (file, language: Language) => {
    const html = page(file);
    const faq = ldNode(html, "FAQPage")["mainEntity"] as { name: string; acceptedAnswer: { text: string } }[];
    const visibleQuestions = [...html.matchAll(/<h3 class="[^"]*faqQuestion[^"]*">([^<]+)<\/h3>/g)].map(
      ([, question]) => stripTags(question ?? "").trim(),
    );
    expect(visibleQuestions).toEqual(faq.map((item) => item.name));
    expect(faq).toHaveLength(HOME_COPY[language].faq.length + COMMON_FAQ[language].length);
    const text = mainText(html);
    for (const item of faq) expect(text).toContain(item.acceptedAnswer.text);
  });

  it("keeps the brand rule: no bare common-noun «bayram» on the Uzbek pages (bc681be)", () => {
    const uzbek = [
      ...Object.values(HUBS).flatMap((config) => [config.copy.uz_latn, config.copy.uz_cyrl]),
    ].flatMap((copy) => (copy === undefined ? [] : copyStrings(copy)));
    const homes = (["uz_latn", "uz_cyrl"] as const).flatMap((language) => homeStrings(language));
    for (const text of [...uzbek, ...homes]) {
      expect(text).not.toMatch(/(^|[^\p{L}])bayram/u);
      expect(text).not.toMatch(/(^|[^\p{L}])байрам/iu);
    }
  });

  it("writes the typed spellings only where KEYWORD_RESEARCH_2026-12 §3.3 allows them", () => {
    // Uzbek Latin: the apostrophe-free forms people type, at most once a page, inside one quoted
    // search phrase — never a bare misspelling (§3.2 of SEO_AND_LLM_SEO_RESEARCH).
    const typedLatin = /(^|[^\p{L}])(tugilgan|qoshiq)/iu;
    const latinPages = [
      ...Object.values(HUBS).flatMap((config) => (config.copy.uz_latn === undefined ? [] : [copyStrings(config.copy.uz_latn)])),
      homeStrings("uz_latn"),
    ];
    for (const strings of latinPages) {
      const text = strings.join("\n");
      const quoted = [...text.matchAll(/«[^»]*»/g)].map(([quote]) => quote).filter((quote) => typedLatin.test(quote));
      expect(quoted.length).toBeLessThanOrEqual(1);
      expect(text.replace(/«[^»]*»/g, "")).not.toMatch(typedLatin);
    }
    // Uzbek Cyrillic: the Russian-keyboard spellings appear in the description and the first
    // paragraph, and (DECISIONS.md D33) in the <title> of /uz-cyrl/ and /uz-cyrl/tugilgan-kun;
    // the H1, headings and FAQ are spelt correctly, and no page is split by spelling.
    const typedCyrillic = /(тугилган|кушик)/iu;
    const typedTitles = new Set<string>(["birthday"]);
    for (const [id, config] of Object.entries(HUBS)) {
      const copy = config.copy.uz_cyrl;
      if (copy === undefined) continue;
      const allowed = [copy.description, copy.intro[0], ...(typedTitles.has(id) ? [copy.title] : [])];
      for (const text of copyStrings(copy).filter((candidate) => !allowed.includes(candidate))) {
        expect(text).not.toMatch(typedCyrillic);
      }
    }
    const home = HOME_COPY.uz_cyrl;
    const firstParagraph = home.sections[0]?.paragraphs?.[0];
    for (const text of homeStrings("uz_cyrl").filter((candidate) => candidate !== firstParagraph)) {
      expect(text).not.toMatch(typedCyrillic);
    }
    for (const file of ["prerender/uz-cyrl/index.html", "prerender/uz-cyrl/tugilgan-kun/index.html"]) {
      const html = page(file);
      expect(/<title>([^<]+)<\/title>/.exec(html)?.[1]).toMatch(typedCyrillic);
      expect(html).not.toMatch(/<(h1|h2|h3)[^>]*>[^<]*(тугилган|кушик)/iu);
    }
  });

  it("types no price into the copy and writes Uzbek in the site's letters", () => {
    for (const [id, config] of Object.entries(HUBS)) {
      for (const [language, copy] of Object.entries(config.copy)) {
        const strings = copyStrings(copy);
        for (const text of strings) {
          // The one price comes from `{price}` (seo/price.ts), never a number in the words.
          expect(text, `${id}/${language}`).not.toMatch(/\d[\d\s\u00a0]{2,}\s*(soʻm|so'm|сум|сўм|UZS)/i);
        }
        if (language === "uz_latn") {
          // oʻ and gʻ with U+02BB, as the catalogues write them — never ' or ‘ or ’.
          for (const text of strings) expect(text, `${id}/${language}`).not.toMatch(/[oOgG]['‘’`]/);
        }
        if (language === "uz_cyrl") {
          // Cyrillic throughout; only the names that are always Latin stay so.
          const latin = strings.flatMap((text) => text.replaceAll("{price}", "").match(/[A-Za-z][A-Za-z0-9]*/g) ?? []);
          for (const word of latin) expect(["Bayram", "MP3", "Rahmat"], `${id}/${language}`).toContain(word);
        }
      }
    }
  });
});

/**
 * The wave-2 pages (KEYWORD_RESEARCH_2026-12 §4): each a hub on the same system, so the
 * per-hub checks above (head, JSON-LD, FAQPage, breadcrumb, bot payload, sitemap, llms.txt)
 * already run on them. These are what is particular to each.
 */
describe("wave-2 pages (KEYWORD_RESEARCH_2026-12 §4)", () => {
  const WAVE_2 = ["/ru/pesnya-na-uzbekskom", "/dadamga", "/ru/pesnya-pape", "/sevgilimga", "/ru/pesnya-muzhu", "/ru/pesnya-zhene", "/hayit", "/navroz", "/uz-cyrl/onamga"];

  it.each(WAVE_2)("%s: 300–700 words of copy, as §6.1 of SEO_AND_LLM_SEO_RESEARCH asks of a new page", (path) => {
    const route = findPublicRoute(path);
    if (route === null) throw new Error(`no route ${path}`);
    const words = hubWords(route);
    expect(words).toBeGreaterThanOrEqual(300);
    expect(words).toBeLessThanOrEqual(700);
  });

  it("/ru/pesnya-na-uzbekskom: the W3 title and H1, its own hreflang only, and the pages that now link to it", () => {
    const html = page("prerender/ru/pesnya-na-uzbekskom/index.html");
    expect(html).toContain("<title>Песня на узбекском с именем — с днём рождения · Bayram</title>");
    expect(html).toMatch(/<h1[^>]*>Песня с днём рождения на узбекском языке — с именем<\/h1>/);
    expect(/<meta name="description" content="([^"]+)"/.exec(html)?.[1]).toMatch(
      /^Музыкальное поздравление с днём рождения на узбекском языке/,
    );
    const text = mainText(html);
    for (const heading of [
      "Как заказать песню на узбекском, если вы пишете по-русски",
      "Кому её дарят",
      "ИИ-песня на узбекском: что получится",
    ]) {
      expect(text).toContain(heading);
    }
    // A Russian page with no Uzbek twin: it is not a translation, so no uz alternate.
    expect(alternatesIn("/ru/pesnya-na-uzbekskom")).toEqual([
      "ru https://bayrambot.uz/ru/pesnya-na-uzbekskom",
      "x-default https://bayrambot.uz/ru/pesnya-na-uzbekskom",
    ]);
    // The ru birthday hub's interim section shrinks to a link (§6.2); the ru home links here (§3.2).
    for (const file of ["prerender/ru/pesnya-na-den-rozhdeniya/index.html", "prerender/ru/index.html"]) {
      expect(page(file)).toMatch(/<p class="[^"]*more[^"]*"><a href="\/ru\/pesnya-na-uzbekskom"/);
    }
    // The birthday hub hands the phrase over: no H2 there repeats the W3 H1 (§6.2).
    expect(page("prerender/ru/pesnya-na-den-rozhdeniya/index.html")).not.toMatch(
      /<h2[^>]*>Песня с днём рождения на узбекском языке/,
    );
    // No translation is promised: the product shows none.
    expect(text).toContain("Перевода рядом с текстом нет.");
  });

  it.each([
    [
      "/dadamga",
      "Dadamga tugʻilgan kun tabrigi — ismi bilan qoʻshiq · Bayram",
      "Dadamga qoʻshiq — tugʻilgan kuningiz bilan, dadajonim",
      ["Ota haqida qoʻshiq — dadangizning ismi bilan", "Tugʻilgan kuning bilan, dadajonim: tabrik soʻzlari", "Qizidan", "Oʻgʻlidan"],
    ],
    [
      "/ru/pesnya-pape",
      "Песня папе на день рождения — от дочери и сына · Bayram",
      "Песня папе на день рождения — с его именем",
      ["От дочери", "От сына", "Песня папе на юбилей от детей и внуков"],
    ],
  ])("%s: the W6 father page, paired with its translation, linked from the birthday hub", (path, title, h1, headings) => {
    const html = page(fileFor(path));
    expect(html).toContain(`<title>${title}</title>`);
    expect(html).toMatch(new RegExp(`<h1[^>]*>${h1}</h1>`));
    const text = mainText(html);
    for (const heading of headings) expect(text).toContain(heading);
    expect(alternatesIn(path)).toEqual([
      "uz https://bayrambot.uz/dadamga",
      "ru https://bayrambot.uz/ru/pesnya-pape",
      "x-default https://bayrambot.uz/dadamga",
    ]);
    const birthday = page(fileFor(path === "/dadamga" ? "/tugilgan-kun" : "/ru/pesnya-na-den-rozhdeniya"));
    expect(birthday).toMatch(new RegExp(`<h3[^>]*><a href="${path}"`));
  });

  it("keeps the father phrases on the father page (KEYWORD_RESEARCH_2026-12 §6.2)", () => {
    expect(mainText(page("prerender/tugilgan-kun/index.html"))).not.toMatch(/dadajonim/i);
    expect(mainText(page("prerender/ru/pesnya-na-den-rozhdeniya/index.html"))).not.toMatch(/папе от дочери|папе от сына/i);
  });

  it("/sevgilimga: the W7 page, alone in its language, owning the sweetheart vocative", () => {
    const html = page("prerender/sevgilimga/index.html");
    expect(html).toContain("<title>Tugʻilgan kuning bilan, sevgilim — tabrik qoʻshigʻi · Bayram</title>");
    expect(html).toMatch(/<h1[^>]*>Sevgilimga qoʻshiq — tugʻilgan kun, Yangi yil va 14-fevral uchun<\/h1>/);
    const text = mainText(html);
    for (const heading of ["Tugʻilgan kun tabriklari sevgilimga", "Sevgilimga sovgʻa: nega qoʻshiq", "14-fevralga"]) {
      expect(text).toContain(heading);
    }
    // The lyric rules forbid romance: the page says so instead of promising a love song.
    expect(text).toContain("Ochiq sevgi izhorlari va ishqiy soʻzlar matnga yozilmaydi");
    expect(alternatesIn("/sevgilimga")).toEqual([
      "uz https://bayrambot.uz/sevgilimga",
      "x-default https://bayrambot.uz/sevgilimga",
    ]);
    // The other hubs' Sevgilimga items link here, and the birthday hub gives the vocative up (§6.2).
    for (const file of ["prerender/tugilgan-kun/index.html", "prerender/yangi-yil/index.html"]) {
      expect(page(file)).toMatch(/<h3[^>]*><a href="\/sevgilimga">Sevgilimga<\/a>/);
    }
    expect(mainText(page("prerender/tugilgan-kun/index.html"))).not.toMatch(/kuning bilan, sevgilim/);
  });

  it.each([
    [
      "/ru/pesnya-muzhu",
      "Песня мужу на день рождения — от жены, с именем · Bayram",
      "Песня мужу на день рождения — с его именем",
      ["Песня любимому мужу — за что вы ему благодарны", "Песня мужу от жены и детей", "На 14 февраля"],
      "Мужу",
    ],
    [
      "/ru/pesnya-zhene",
      "Песня жене на день рождения — от мужа, с именем · Bayram",
      "Песня жене на день рождения — с её именем",
      ["Песня жене от мужа — что в неё написать", "Песня жене от мужа и детей", "На 8 Марта"],
      "Жене",
    ],
  ])("%s: a W7 spouse page, alone in its language, linked from the ru birthday hub", (path, title, h1, headings, item) => {
    const html = page(fileFor(path));
    expect(html).toContain(`<title>${title}</title>`);
    expect(html).toMatch(new RegExp(`<h1[^>]*>${h1}</h1>`));
    const text = mainText(html);
    for (const heading of headings) expect(text).toContain(heading);
    // The lyric rules forbid romance: the page says so instead of promising a love song.
    expect(text).toContain("Откровенно романтических признаний в текстах нет");
    expect(alternatesIn(path)).toEqual([`ru ${absoluteUrl(path)}`, `x-default ${absoluteUrl(path)}`]);
    expect(page("prerender/ru/pesnya-na-den-rozhdeniya/index.html")).toContain(`<a href="${path}">${item}</a>`);
  });

  it("never targets the bare «песня жене» (KEYWORD_RESEARCH_2026-12 §6.1)", () => {
    const html = page("prerender/ru/pesnya-zhene/index.html");
    for (const [, text] of html.matchAll(/<(?:title|h1|h2|h3)[^>]*>(.*?)<\/(?:title|h1|h2|h3)>/g)) {
      expect(stripTags(text ?? "").trim()).not.toMatch(/^Песня жене$/i);
    }
    // The 8 March hub's Жене item links here too.
    expect(page("prerender/ru/pesnya-na-8-marta/index.html")).toContain('<a href="/ru/pesnya-zhene">Жене</a>');
  });

  it("/hayit: the W4 page opens with Ramadan, names both Hayits, and prints no date", () => {
    const html = page("prerender/hayit/index.html");
    expect(html).toContain("<title>Hayit tabrigi — yaqiningiz ismi bilan qoʻshiq · Bayram</title>");
    expect(html).toMatch(/<h1[^>]*>Hayit tabrigi — yaqiningiz ismi kuylangan qoʻshiq<\/h1>/);
    const headings = [...html.matchAll(/<h2[^>]*>(.*?)<\/h2>/g)].map(([, heading]) => stripTags(heading ?? "").trim());
    // Searches build through Ramadan, so the Ramadan greetings come first (§4 W4).
    expect(headings[0]).toBe("Ramazon tabriklari: Ramazon oyi muborak boʻlsin");
    expect(headings).toContain("Ramazon hayiti va Qurbon hayiti");
    expect(headings).toContain("Hayit tabrigi kimga");
    // The date is the Muslim Board's to announce: no day, month or year anywhere in the copy
    // (the visible "updated" line is the page's own date, not Hayit's).
    const copy = HUBS.hayit.copy.uz_latn;
    if (copy === undefined) throw new Error("no /hayit copy");
    const months = /\b(yanvar|fevral|mart|aprel|may|iyun|iyul|avgust|sentabr|oktabr|noyabr|dekabr)/i;
    for (const text of copyStrings(copy)) {
      expect(text.replaceAll("{price}", "")).not.toMatch(/\d/);
      expect(text).not.toMatch(months);
    }
    // The wizard learns the day from the note (as on /yangi-yil).
    expect(copy.noteSeed).toBe("Hayit.");
    expect(HUBS.hayit.occasion).toBe("holiday");
    expect(alternatesIn("/hayit")).toEqual(["uz https://bayrambot.uz/hayit", "x-default https://bayrambot.uz/hayit"]);
    // /onamga hands `hayit tabrigi onamga` over with a Hayitda item (§3.11, §6.2).
    expect(page("prerender/onamga/index.html")).toContain('<a href="/hayit">Hayitda</a>');
  });

  it("/navroz: the W8 page, its note seed, and the link from the 8 March hub", () => {
    const html = page("prerender/navroz/index.html");
    expect(html).toContain("<title>Navroʻz tabriklari — ismi kuylangan qoʻshiq · Bayram</title>");
    expect(html).toMatch(/<h1[^>]*>Navroʻz tabrigi — yaqiningiz ismi kuylangan qoʻshiq<\/h1>/);
    const text = mainText(html);
    for (const heading of ["Navroʻz tabriklari: kimga va qanday", "Tabriknoma oʻrniga qoʻshiq"]) expect(text).toContain(heading);
    expect(/<meta name="description" content="([^"]+)"/.exec(html)?.[1]).toContain("Navroʻz muborak");
    expect(HUBS.navroz.copy.uz_latn?.noteSeed).toBe("Navroʻz.");
    expect(HUBS.navroz.occasion).toBe("holiday");
    expect(alternatesIn("/navroz")).toEqual(["uz https://bayrambot.uz/navroz", "x-default https://bayrambot.uz/navroz"]);
    expect(page("prerender/8-mart/index.html")).toMatch(/<p class="[^"]*more[^"]*"><a href="\/navroz"/);
  });

  it("/uz-cyrl/onamga: the W11 mirror, paired with every mother page, taking онажоним over", () => {
    const html = page("prerender/uz-cyrl/onamga/index.html");
    expect(html).toContain('<html lang="uz-Cyrl">');
    expect(html).toContain("<title>Онамга қўшиқ — онажоним, туғилган кунингиз билан · Bayram</title>");
    expect(html).toMatch(/<h1[^>]*>Онамга қўшиқ — туғилган кун ва 8 Март учун<\/h1>/);
    expect(mainText(html)).toContain("Онажоним, туғилган кунингиз билан: табрик сўзлари");
    // The typed spelling once, in the description (and the first paragraph), never in a heading.
    expect(/<meta name="description" content="([^"]+)"/.exec(html)?.[1]).toContain("«Онажоним тугилган кунингиз билан»");
    expect(html).not.toMatch(/<(title|h1|h2|h3)[^>]*>[^<]*(тугилган|кушик)/iu);
    expect(alternatesIn("/uz-cyrl/onamga")).toEqual([
      "uz https://bayrambot.uz/onamga",
      "ru https://bayrambot.uz/ru/pesnya-mame",
      "en https://bayrambot.uz/en/song-for-mom",
      "uz-Cyrl https://bayrambot.uz/uz-cyrl/onamga",
      "x-default https://bayrambot.uz/onamga",
    ]);
    // /uz-cyrl/tugilgan-kun gives the phrase up and links here (§6.2 "Mother, uz-Cyrl").
    const birthday = page("prerender/uz-cyrl/tugilgan-kun/index.html");
    expect(mainText(birthday)).not.toMatch(/онажоним/i);
    expect(birthday).toContain('<a href="/uz-cyrl/onamga">Онамга</a>');
    expect(page("prerender/uz-cyrl/index.html")).toContain('<a href="/uz-cyrl/onamga">Онамга</a>');
  });
});

