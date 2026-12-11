/**
 * JSON-LD builders (SEO_AND_LLM_SEO_RESEARCH §5.6). Plain objects; `head.ts` serialises them
 * into `<script type="application/ld+json">`, which the CSP leaves alone: a data block is
 * never executed, so `script-src` does not apply to it.
 *
 * Home carries `Organization` + `WebSite` + `Service` (with the one `Offer`) + `FAQPage`. The
 * occasion hubs (§6.1) carry `Organization` + `WebPage` (its `dateModified`) + `Service`,
 * `FAQPage` for a FAQ that is visible on the page, and `BreadcrumbList`. Every page that references the Organization by `@id` also
 * defines it: a crawler reading one page alone must still see who the provider is (§5.6
 * "disambiguation matters"). `Service`, not `Product`: one or the other per page, and a song
 * made to order is a service. No `AggregateRating`: self-served reviews are ineligible (§5.6).
 *
 * Bare section numbers in this file are SEO_AND_LLM_SEO_RESEARCH's.
 */
import { INSTAGRAM_URL, SUPPORT_PHONE_TEL } from "@/app/contact";

import { HREFLANG, PUBLIC_ROUTES, SITE_ORIGIN, absoluteUrl } from "./registry";

export type JsonLd = Readonly<Record<string, unknown>>;

/** The bot's public profile. Before baking it into more pages, confirm it with `getMe` (§2.7). */
export const TELEGRAM_BOT_URL = "https://t.me/bayram_uzbot";

export const ORGANIZATION_ID = `${SITE_ORIGIN}/#organization`;
export const WEBSITE_ID = `${SITE_ORIGIN}/#website`;

/** The logo Google may show: square, crawlable, at least 112 px (the 480-px robot). */
export const LOGO_URL = absoluteUrl("/assets/brand/robot-480-v1.jpg");

/** The price in UZS as schema.org wants it: a plain number, no grouping. */
export function priceNumber(amountMinor: number): string {
  return String(Math.floor(amountMinor / 100));
}

/**
 * "Bayram" is a common word and a common name, so the entity is pinned by its profiles
 * (`sameAs`) and alternate names (§5.6 "disambiguation matters").
 */
export function organizationLd(): JsonLd {
  return {
    "@type": "Organization",
    "@id": ORGANIZATION_ID,
    name: "Bayram",
    alternateName: ["Bayram bot", "bayrambot.uz", "@bayram_uzbot"],
    url: absoluteUrl("/"),
    logo: { "@type": "ImageObject", url: LOGO_URL, width: 480, height: 480 },
    sameAs: [TELEGRAM_BOT_URL, INSTAGRAM_URL],
    contactPoint: {
      "@type": "ContactPoint",
      contactType: "customer support",
      telephone: SUPPORT_PHONE_TEL.replace(/^tel:/, ""),
      availableLanguage: ["uz", "ru", "en"],
    },
  };
}

/** One site in four languages: `inLanguage` lists every language a public page exists in. */
export function webSiteLd(): JsonLd {
  const languages = [...new Set(PUBLIC_ROUTES.map((route) => HREFLANG[route.language]))];
  return {
    "@type": "WebSite",
    "@id": WEBSITE_ID,
    name: "Bayram",
    url: absoluteUrl("/"),
    inLanguage: languages,
    publisher: { "@id": ORGANIZATION_ID },
  };
}

export interface ServiceInput {
  readonly name: string;
  readonly description: string;
  readonly path: string;
  readonly inLanguage: string;
  readonly priceMinor: number;
}

/** What is sold, and the one price (§5.6 "`Product` or `Service` with `Offer`"): home and hubs. */
export function serviceLd({ name, description, path, inLanguage, priceMinor }: ServiceInput): JsonLd {
  return {
    "@type": "Service",
    name,
    description,
    url: absoluteUrl(path),
    inLanguage,
    serviceType: "Personalized song",
    areaServed: { "@type": "Country", name: "Uzbekistan" },
    provider: { "@id": ORGANIZATION_ID },
    offers: offerLd(path, priceMinor),
  };
}

function offerLd(path: string, priceMinor: number): JsonLd {
  return {
    "@type": "Offer",
    price: priceNumber(priceMinor),
    priceCurrency: "UZS",
    availability: "https://schema.org/InStock",
    url: absoluteUrl(path),
  };
}

export interface WebPageInput {
  readonly path: string;
  readonly name: string;
  readonly inLanguage: string;
  /** `YYYY-MM-DD`: the route's `lastmod`, which the page also shows. */
  readonly dateModified: string;
}

/**
 * The page itself, for its `dateModified` (KEYWORD_RESEARCH_2026-12 §3.5: a seasonal page
 * says how fresh it is). The same date is visible on the page, as Google asks.
 */
export function webPageLd({ path, name, inLanguage, dateModified }: WebPageInput): JsonLd {
  return {
    "@type": "WebPage",
    "@id": `${absoluteUrl(path)}#webpage`,
    url: absoluteUrl(path),
    name,
    inLanguage,
    dateModified,
  };
}

export interface FaqItem {
  readonly question: string;
  readonly answer: string;
}

/**
 * Only for a FAQ that is visible on the page. Google stopped showing FAQ rich results on
 * 2026-05-07 (§5.6); the markup stays for entity clarity and for engines that still read it.
 */
export function faqPageLd(items: readonly FaqItem[]): JsonLd {
  return {
    "@type": "FAQPage",
    mainEntity: items.map(({ question, answer }) => ({
      "@type": "Question",
      name: question,
      acceptedAnswer: { "@type": "Answer", text: answer },
    })),
  };
}

export function breadcrumbLd(trail: readonly { readonly name: string; readonly path: string }[]): JsonLd {
  return {
    "@type": "BreadcrumbList",
    itemListElement: trail.map(({ name, path }, index) => ({
      "@type": "ListItem",
      position: index + 1,
      name,
      item: absoluteUrl(path),
    })),
  };
}

/** Several nodes in one block, as one `@graph`. */
export function graphLd(nodes: readonly JsonLd[]): JsonLd {
  return { "@context": "https://schema.org", "@graph": nodes };
}
