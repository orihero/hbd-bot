/**
 * What each public page renders and what its `<head>` says (SEO_AND_LLM_SEO_RESEARCH §5.1,
 * §5.4, §5.6). The registry (registry.ts) says WHERE a page lives in each language; this says
 * WHAT it is. App.tsx renders `component` for a registry path, entry-server.tsx prerenders it
 * with `head`, and the two can never disagree because they read this one record.
 *
 * A hub (§6.1) adds an entry here, e.g.
 *
 *     birthday: {
 *       component: BirthdayHub,
 *       head: (route) => ({
 *         title: translate(route.language, "web.seo.birthday.title"),
 *         description: translate(route.language, "web.seo.birthday.description", { price: BAKED_PRICE }),
 *         jsonLd: [serviceLd({ … }), faqPageLd(faq), breadcrumbLd([…])],
 *       }),
 *     },
 *
 * and its routes to `PUBLIC_ROUTES`. Bare section numbers in this file are
 * SEO_AND_LLM_SEO_RESEARCH's.
 */
import type { ComponentType } from "react";

import { Header } from "@/components/Header";
import { type LandingStart, Landing } from "@/features/landing/Landing";
import { translate } from "@/i18n";

import type { HeadCopy } from "./head";
import { BAKED_PRICE } from "./price";
import type { PublicPageId, PublicRoute } from "./registry";
import { organizationLd, webSiteLd } from "./structuredData";

export interface PublicPageProps {
  readonly route: PublicRoute;
  /** Start the wizard, with the hero's answers if the page has a try-it form. */
  readonly onStart: (start: LandingStart | null) => void;
}

export interface PublicPageDefinition {
  readonly component: ComponentType<PublicPageProps>;
  /**
   * Title ≤ ~60 chars, keyword first, brand last; description ≤ ~155 chars with the price
   * (§5.4).
   */
  readonly head: (route: PublicRoute) => HeadCopy;
}

function HomePage({ onStart }: PublicPageProps) {
  return (
    <>
      <Header />
      <Landing onStart={onStart} />
    </>
  );
}

export const PUBLIC_PAGES: Readonly<Record<PublicPageId, PublicPageDefinition>> = {
  home: {
    component: HomePage,
    head: (route) => ({
      title: translate(route.language, "web.seo.home.title"),
      description: translate(route.language, "web.seo.home.description", { price: BAKED_PRICE }),
      jsonLd: [organizationLd(), webSiteLd()],
    }),
  },
};

/** The title every non-public screen keeps: the shell's own (webapp/index.html). */
export const APP_TITLE = "Bayram — shaxsiy qoʻshiq";
