/**
 * The public route registry: every URL a search engine may index, and nothing else
 * (SEO_AND_LLM_SEO_RESEARCH §5.1 step 2, §5.3). React-free, so the router, the prerender
 * (entry-server.tsx) and the sitemap all read the same list.
 *
 * **Adding a page** (an occasion hub, §6.1): give it a `PublicPageId`, register its component
 * and head in `seo/pages.tsx`, and add one `PublicRoute` per language here. Routes sharing a
 * `page` are each other's hreflang alternates, so a hub that exists in uz and ru only lists
 * exactly those two — reciprocity is by construction. `npm run build` then prerenders it, the
 * sitemap lists it and the web API serves it (bayram.webapi.site reads the manifest the build
 * writes); nothing on the Python side needs editing.
 *
 * URL rules (owner decision, §5.3): Uzbek Latin at the root, Russian under `/ru/`, English
 * under `/en/`, Uzbek Cyrillic under `/uz-cyrl/` (home and the birthday hub only). Slugs are
 * ASCII, hyphenated and apostrophe-free (§3.2: the 2027 alphabet change). A language folder
 * ends in `/`; a page under it does not, as in `/tugilgan-kun` and `/ru/pesnya-na-den-rozhdeniya`
 * (§5.2 "trailing-slash variants"). The `path` written here IS the canonical form; the server
 * 301s the other slash form to it.
 *
 * Bare section numbers in this file are SEO_AND_LLM_SEO_RESEARCH's.
 */
import type { Language } from "@/i18n";

/** The one origin every canonical, hreflang, sitemap and OG URL is absolute against. */
export const SITE_ORIGIN = "https://bayrambot.uz";

/** One id per page, shared by its language versions. Hubs extend this union. */
export type PublicPageId = "home";

export interface PublicRoute {
  /** The canonical path, e.g. `/` or `/ru/`. */
  readonly path: string;
  readonly page: PublicPageId;
  readonly language: Language;
  /** `YYYY-MM-DD`: when this page's copy last changed. The sitemap's `<lastmod>`. */
  readonly lastmod: string;
}

/** hreflang values (§5.3): no region suffix — `ru-UZ` would be a regional variant we don't have. */
export const HREFLANG: Readonly<Record<Language, string>> = {
  uz_latn: "uz",
  uz_cyrl: "uz-Cyrl",
  ru: "ru",
  en: "en",
};

/** Where each language's pages live. Uzbek Latin owns the root (§5.3). */
export const LANGUAGE_PREFIX: Readonly<Record<Language, string>> = {
  uz_latn: "/",
  uz_cyrl: "/uz-cyrl/",
  ru: "/ru/",
  en: "/en/",
};

/** The language `x-default` points at: the root's. */
export const X_DEFAULT_LANGUAGE: Language = "uz_latn";

export const PUBLIC_ROUTES: readonly PublicRoute[] = [
  { path: "/", page: "home", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/", page: "home", language: "ru", lastmod: "2026-12-07" },
  { path: "/en/", page: "home", language: "en", lastmod: "2026-12-07" },
  { path: "/uz-cyrl/", page: "home", language: "uz_cyrl", lastmod: "2026-12-07" },
];

/** `/ru` and `/ru/` are one page; the server redirects whichever is not canonical. */
function slashless(path: string): string {
  return path.replace(/\/+$/, "") || "/";
}

/** The registered page at `pathname`, in either slash form; `null` for anything else. */
export function findPublicRoute(
  pathname: string,
  routes: readonly PublicRoute[] = PUBLIC_ROUTES,
): PublicRoute | null {
  const wanted = slashless(pathname);
  return routes.find((route) => slashless(route.path) === wanted) ?? null;
}

/** Every language version of `route`'s page, itself included, in registry order. */
export function alternatesOf(
  route: PublicRoute,
  routes: readonly PublicRoute[] = PUBLIC_ROUTES,
): readonly PublicRoute[] {
  // One page id today, so the comparison reads as constant; the hubs make it a real one.
  // eslint-disable-next-line @typescript-eslint/no-unnecessary-condition
  return routes.filter((candidate) => candidate.page === route.page);
}

/** The home page in `language`. */
export function homePathFor(language: Language): string {
  return LANGUAGE_PREFIX[language];
}

/**
 * Where the language switcher sends a reader of `route` who picks `language`: the same page
 * in that language, else that language's home (a hub with no Cyrillic version, §5.3).
 */
export function counterpartPath(route: PublicRoute, language: Language): string {
  return alternatesOf(route).find((candidate) => candidate.language === language)?.path ?? homePathFor(language);
}

export function absoluteUrl(path: string): string {
  return `${SITE_ORIGIN}${path}`;
}
