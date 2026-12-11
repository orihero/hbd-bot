/**
 * What each public page renders and what its `<head>` says (SEO_AND_LLM_SEO_RESEARCH §5.1,
 * §5.4, §5.6). The registry (registry.ts) says WHERE a page lives in each language; this says
 * WHAT it is. App.tsx renders `component` for a registry path, entry-server.tsx prerenders it
 * with `head`, and the two can never disagree because they read this one record.
 *
 * The occasion hubs (§6.1) are one component and one head builder for all of them: the
 * page's words live in features/hubs (hubs.ts and content/), and a new hub is an id in
 * `HubId`, an entry in `HUBS`, a line here and its routes in `PUBLIC_ROUTES`. Bare section
 * numbers in this file are SEO_AND_LLM_SEO_RESEARCH's.
 */
import type { ComponentType } from "react";

import { Header } from "@/components/Header";
import { HubPage } from "@/features/hubs/HubPage";
import { hubHead } from "@/features/hubs/hubs";
import { type LandingStart, Landing } from "@/features/landing/Landing";
import { homeFaq } from "@/features/landing/homeCopy";
import { translate } from "@/i18n";

import type { HeadCopy } from "./head";
import { BAKED_PRICE, BAKED_PRICE_MINOR } from "./price";
import { HREFLANG, type PublicPageId, type PublicRoute } from "./registry";
import { faqPageLd, organizationLd, serviceLd, webSiteLd } from "./structuredData";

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
    head: (route) => {
      const description = translate(route.language, "web.seo.home.description", { price: BAKED_PRICE });
      return {
        title: translate(route.language, "web.seo.home.title"),
        description,
        // The front page sells the song too, at the price its copy shows (§5.6).
        jsonLd: [
          organizationLd(),
          webSiteLd(),
          serviceLd({
            name: translate(route.language, "web.seo.home.service_name"),
            description,
            path: route.path,
            inLanguage: HREFLANG[route.language],
            priceMinor: BAKED_PRICE_MINOR,
          }),
          // The FAQ the page shows (features/landing/homeCopy.ts), at the baked price.
          faqPageLd(homeFaq(route.language, BAKED_PRICE)),
        ],
      };
    },
  },
  newYear: { component: HubPage, head: hubHead },
  birthday: { component: HubPage, head: hubHead },
  uzbekSong: { component: HubPage, head: hubHead },
  mum: { component: HubPage, head: hubHead },
  dad: { component: HubPage, head: hubHead },
  sweetheart: { component: HubPage, head: hubHead },
  husband: { component: HubPage, head: hubHead },
  wife: { component: HubPage, head: hubHead },
  wedding: { component: HubPage, head: hubHead },
  womensDay: { component: HubPage, head: hubHead },
  hayit: { component: HubPage, head: hubHead },
  navroz: { component: HubPage, head: hubHead },
};

/** The title every non-public screen keeps: the shell's own (webapp/index.html). */
export const APP_TITLE = "Bayram — shaxsiy qoʻshiq";
