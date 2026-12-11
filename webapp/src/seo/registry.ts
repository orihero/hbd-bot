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
 * under `/en/`, Uzbek Cyrillic under `/uz-cyrl/` (home, the birthday hub and, since
 * KEYWORD_RESEARCH_2026-12 §4 W11, the mother page, on the uz-Latn slug). Slugs are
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

/** The occasion and recipient hubs (§6.1); features/hubs/hubs.ts holds what each one says. */
export type HubId = "newYear" | "birthday" | "uzbekSong" | "mum" | "dad" | "sweetheart" | "husband" | "wife" | "wedding" | "womensDay" | "hayit" | "navroz";

/** One id per page, shared by its language versions. */
export type PublicPageId = "home" | HubId;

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
  // The hubs (§6.1 wave 1: uz + ru; en for hubs 2–4 only; uz-Cyrl for the birthday hub only,
  // §5.3). Yangi yil first: its peak is 31 December (§3.4).
  { path: "/yangi-yil", page: "newYear", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-na-novyj-god", page: "newYear", language: "ru", lastmod: "2026-12-07" },
  { path: "/tugilgan-kun", page: "birthday", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-na-den-rozhdeniya", page: "birthday", language: "ru", lastmod: "2026-12-07" },
  { path: "/en/birthday-song", page: "birthday", language: "en", lastmod: "2026-12-07" },
  { path: "/uz-cyrl/tugilgan-kun", page: "birthday", language: "uz_cyrl", lastmod: "2026-12-07" },
  // Wave 2 (KEYWORD_RESEARCH_2026-12 §4). A page in one language only has no alternates: it is
  // not a translation of anything, so it lists itself and x-default → itself.
  { path: "/ru/pesnya-na-uzbekskom", page: "uzbekSong", language: "ru", lastmod: "2026-12-07" },
  { path: "/onamga", page: "mum", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-mame", page: "mum", language: "ru", lastmod: "2026-12-07" },
  { path: "/en/song-for-mom", page: "mum", language: "en", lastmod: "2026-12-07" },
  // §4 W11: the Cyrillic mirror of /onamga, on the Latin slug like /uz-cyrl/tugilgan-kun.
  { path: "/uz-cyrl/onamga", page: "mum", language: "uz_cyrl", lastmod: "2026-12-07" },
  // §4 W6: the father page, uz + ru as each other's alternates.
  { path: "/dadamga", page: "dad", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-pape", page: "dad", language: "ru", lastmod: "2026-12-07" },
  // §4 W7: the partner pages. Not translations of one another (a sweetheart is not a spouse),
  // so each stands alone.
  { path: "/sevgilimga", page: "sweetheart", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-muzhu", page: "husband", language: "ru", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-zhene", page: "wife", language: "ru", lastmod: "2026-12-07" },
  { path: "/toy", page: "wedding", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-na-svadbu", page: "wedding", language: "ru", lastmod: "2026-12-07" },
  { path: "/en/wedding-song", page: "wedding", language: "en", lastmod: "2026-12-07" },
  { path: "/8-mart", page: "womensDay", language: "uz_latn", lastmod: "2026-12-07" },
  { path: "/ru/pesnya-na-8-marta", page: "womensDay", language: "ru", lastmod: "2026-12-07" },
  // §4 W4: Ramazon and Qurbon hayiti, uz-Latn first (`/uz-cyrl/hayit` later).
  { path: "/hayit", page: "hayit", language: "uz_latn", lastmod: "2026-12-07" },
  // §4 W8: 21 March. The navroʻz / navruz slug question is open (content/navroz.ts).
  { path: "/navroz", page: "navroz", language: "uz_latn", lastmod: "2026-12-07" },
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

/** The bot's username until the catalog says otherwise. Confirm it with `getMe` (§2.7). */
export const DEFAULT_BOT_USERNAME = "bayram_uzbot";

/**
 * The `/start` payload a link from the page at `path` carries (§8.4): `web_<page>_<lang>`,
 * `<page>` the last path segment (`home` for a language's front page) and `<lang>` the
 * lower-cased hreflang — `web_yangi-yil_uz`, `web_home_ru`, `web_tugilgan-kun_uz-cyrl`. The
 * bot stores it whole (`web` is not a prefix bayram.channels strips), so neither part may
 * hold `_`; Telegram allows `[A-Za-z0-9_-]`, at most 64 characters.
 */
export function webStartParam(path: string, language: Language): string {
  const page = path.split("/").filter((segment) => segment !== "").pop();
  const slug = page === undefined || path === homePathFor(language) ? "home" : page;
  return `web_${slug}_${HREFLANG[language].toLowerCase()}`;
}

/** A link to the bot that says which page sent the reader (§8.4). */
export function botStartUrl(username: string, path: string, language: Language): string {
  return `https://t.me/${username}?start=${webStartParam(path, language)}`;
}
