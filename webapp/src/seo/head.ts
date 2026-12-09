/**
 * The `<head>` a prerendered page carries (SEO_AND_LLM_SEO_RESEARCH §5.4, §5.3, §5.6): title,
 * description, canonical, reciprocal hreflang with `x-default`, Open Graph and Twitter tags,
 * and the page's JSON-LD. Built as data (`HeadSpec`) and rendered to a string here, so the
 * prerender and the tests read the same thing. Bare section numbers in this file are
 * SEO_AND_LLM_SEO_RESEARCH's.
 */
import { type Language, translate } from "@/i18n";

import {
  HREFLANG,
  type PublicRoute,
  X_DEFAULT_LANGUAGE,
  absoluteUrl,
  alternatesOf,
} from "./registry";
import { type JsonLd, graphLd } from "./structuredData";

/** The site-wide link-preview card (§5.4.1): 1200 × 630, from the brand robot. */
export const OG_IMAGE = { path: "/assets/og/site-card-v1.jpg", width: 1200, height: 630 } as const;

/** Open Graph wants a territory; these are the closest honest ones. */
const OG_LOCALE: Readonly<Record<Language, string>> = {
  uz_latn: "uz_UZ",
  uz_cyrl: "uz_UZ",
  ru: "ru_RU",
  en: "en_US",
};

export interface Alternate {
  readonly hreflang: string;
  readonly href: string;
}

export interface HeadSpec {
  /** `<html lang>`: the hreflang value, e.g. `uz-Cyrl`. */
  readonly htmlLang: string;
  readonly title: string;
  readonly description: string;
  readonly canonical: string;
  readonly alternates: readonly Alternate[];
  readonly ogLocale: string;
  readonly ogLocaleAlternates: readonly string[];
  readonly imageAlt: string;
  readonly jsonLd: readonly JsonLd[];
  /** `noindex` pages (the 404) still get a title, but no canonical or alternates. */
  readonly noindex?: boolean;
}

/** Every alternate of `route`, plus `x-default` (the root language's version, if it has one). */
export function alternateLinks(route: PublicRoute): readonly Alternate[] {
  const versions = alternatesOf(route);
  const links = versions.map((version) => ({
    hreflang: HREFLANG[version.language],
    href: absoluteUrl(version.path),
  }));
  const fallback = versions.find((version) => version.language === X_DEFAULT_LANGUAGE) ?? versions[0];
  return fallback === undefined ? links : [...links, { hreflang: "x-default", href: absoluteUrl(fallback.path) }];
}

export interface HeadCopy {
  readonly title: string;
  readonly description: string;
  readonly jsonLd: readonly JsonLd[];
}

export function buildHead(route: PublicRoute, copy: HeadCopy): HeadSpec {
  const others = alternatesOf(route)
    .map((version) => OG_LOCALE[version.language])
    .filter((locale) => locale !== OG_LOCALE[route.language]);
  return {
    htmlLang: HREFLANG[route.language],
    title: copy.title,
    description: copy.description,
    canonical: absoluteUrl(route.path),
    alternates: alternateLinks(route),
    ogLocale: OG_LOCALE[route.language],
    ogLocaleAlternates: [...new Set(others)],
    imageAlt: translate(route.language, "web.seo.robot_alt"),
    jsonLd: copy.jsonLd,
  };
}

const ESCAPES: Readonly<Record<string, string>> = {
  "&": "&amp;",
  "<": "&lt;",
  ">": "&gt;",
  '"': "&quot;",
  "'": "&#39;",
};

export function escapeHtml(text: string): string {
  return text.replace(/[&<>"']/g, (char) => ESCAPES[char] ?? char);
}

/**
 * JSON inside `<script>`: `<` is escaped so no string in it can close the element, and the
 * two line separators JSON allows but old JavaScript parsers did not are escaped too.
 */
export function jsonLdScript(data: JsonLd): string {
  const json = JSON.stringify(data)
    .replace(/</g, "\\u003c")
    .replace(/\u2028/g, "\\u2028")
    .replace(/\u2029/g, "\\u2029");
  return `<script type="application/ld+json">${json}</script>`;
}

function meta(attribute: "name" | "property", key: string, content: string): string {
  return `<meta ${attribute}="${key}" content="${escapeHtml(content)}" />`;
}

/** The tags, one per line, ready to replace the shell's `<title>`. */
export function renderHeadTags(head: HeadSpec): string {
  const image = absoluteUrl(OG_IMAGE.path);
  const lines = [
    `<title>${escapeHtml(head.title)}</title>`,
    meta("name", "description", head.description),
  ];
  if (head.noindex === true) {
    lines.push(meta("name", "robots", "noindex"));
  } else {
    lines.push(`<link rel="canonical" href="${escapeHtml(head.canonical)}" />`);
    for (const alternate of head.alternates) {
      lines.push(
        `<link rel="alternate" hreflang="${escapeHtml(alternate.hreflang)}" href="${escapeHtml(alternate.href)}" />`,
      );
    }
    lines.push(
      meta("property", "og:type", "website"),
      meta("property", "og:site_name", "Bayram"),
      meta("property", "og:title", head.title),
      meta("property", "og:description", head.description),
      meta("property", "og:url", head.canonical),
      meta("property", "og:locale", head.ogLocale),
      ...head.ogLocaleAlternates.map((locale) => meta("property", "og:locale:alternate", locale)),
      meta("property", "og:image", image),
      meta("property", "og:image:width", String(OG_IMAGE.width)),
      meta("property", "og:image:height", String(OG_IMAGE.height)),
      meta("property", "og:image:alt", head.imageAlt),
      meta("name", "twitter:card", "summary_large_image"),
      meta("name", "twitter:title", head.title),
      meta("name", "twitter:description", head.description),
      meta("name", "twitter:image", image),
    );
  }
  if (head.jsonLd.length > 0) lines.push(jsonLdScript(graphLd(head.jsonLd)));
  return lines.join("\n    ");
}
