import { useCallback, useEffect, useRef, useState } from "react";

import type { BayramApi } from "@/api/bayram";
import type { EventSourceFactory } from "@/api/events";
import { AppProvider, useApp } from "@/app/AppContext";
import { PATHS, matchRoute, navigate, useLocation } from "@/app/router";
import { launchHandledStore, referralStore } from "@/app/storage";
import { LoginReturn } from "@/features/auth/LoginReturn";
import { Checkout } from "@/features/checkout/Checkout";
import { MiniAppHome } from "@/features/home/MiniAppHome";
import type { LandingStart } from "@/features/landing/Landing";
import { LegalPage, legalTitle } from "@/features/legal/LegalPage";
import { Library } from "@/features/library/Library";
import { NotFound } from "@/features/notfound/NotFound";
import { OrderPage } from "@/features/order/OrderPage";
import { PlayerPage } from "@/features/player/Player";
import { Wizard } from "@/features/wizard/Wizard";
import type { Language } from "@/i18n";
import type { Platform } from "@/platform";
import { APP_TITLE, PUBLIC_PAGES } from "@/seo/pages";
import { homePathFor } from "@/seo/registry";

export interface AppProps {
  readonly platform: Platform;
  readonly api?: BayramApi;
  readonly eventSource?: EventSourceFactory;
  readonly language?: Language;
}

/**
 * Answer the Mini App's `startapp` once per tab (platform/launch.ts): `o_<ref>` is the order
 * page (where Rahmat's return lands), `new_<occasion>` the wizard with an occasion the
 * catalog offers, `ref_<code>` is only kept for later attribution.
 */
function useLaunch(startWizard: (start: LandingStart) => void): void {
  const { platform, catalog } = useApp();
  const done = useRef(false);
  useEffect(() => {
    if (done.current) return;
    const start = platform.startParam();
    const launch = start === null ? null : JSON.stringify(start);
    if (start === null || launchHandledStore.get() === launch) {
      done.current = true;
      return;
    }
    if (start.kind === "new" && catalog === null) return; // wait for the catalog
    done.current = true;
    if (launch !== null) launchHandledStore.set(launch);
    if (start.kind === "order") navigate(PATHS.order(start.ref), { replace: true });
    else if (start.kind === "ref") referralStore.set(start.code);
    else if (catalog?.occasions.includes(start.occasion) === true) {
      startWizard({ occasion: start.occasion, recipientName: "" });
    }
  }, [platform, catalog, startWizard]);
}

/** The route switch (router.tsx). The landing's try-it answers ride in memory to the wizard. */
function Routes() {
  const { platform, language, setLanguage } = useApp();
  const { pathname } = useLocation();
  const route = matchRoute(pathname);
  const [seed, setSeed] = useState<LandingStart | null>(null);
  const clearSeed = useCallback(() => setSeed(null), []);
  const startWizard = useCallback((start: LandingStart | null) => {
    setSeed(start);
    navigate(PATHS.newSong);
  }, []);
  useLaunch(startWizard);

  // The prerendered head is right on first load; this keeps the tab title right after an
  // in-app navigation (a public page's own title, a legal page's own, the shell's everywhere
  // else — and always the shell's inside the Mini App).
  const onWeb = platform.kind === "web";
  const publicRoute = route.name === "public" && onWeb ? route.route : null;
  const legalKind = (route.name === "terms" || route.name === "privacy") && onWeb ? route.name : null;
  useEffect(() => {
    if (publicRoute !== null) document.title = PUBLIC_PAGES[publicRoute.page].head(publicRoute).title;
    else if (legalKind !== null) document.title = legalTitle(language, legalKind);
    else document.title = APP_TITLE;
  }, [publicRoute, legalKind, language]);

  switch (route.name) {
    case "public": {
      // Inside Telegram the home page is the Mini App's own (main.tsx renders it fresh rather
      // than hydrating the prerendered landing; SEO_AND_LLM_SEO_RESEARCH §5.1 step 6).
      if (platform.kind === "telegram" && route.route.path === homePathFor(route.route.language)) {
        return <MiniAppHome onStart={startWizard} />;
      }
      const Page = PUBLIC_PAGES[route.route.page].component;
      const page = route.route;
      // Starting a song from a page is choosing its language for the wizard and what follows;
      // reading the page alone is not (AppContext.tsx).
      const startFromPage = (start: LandingStart | null) => {
        setLanguage(page.language);
        startWizard(start);
      };
      return <Page route={page} onStart={startFromPage} />;
    }
    case "wizard":
      return <Wizard seed={seed} onSeedUsed={clearSeed} />;
    case "checkout":
      return <Checkout />;
    case "login":
      return <LoginReturn />;
    case "order":
      return <OrderPage key={route.ref} paymentRef={route.ref} />;
    case "song":
      return <PlayerPage key={route.orderId} orderId={route.orderId} />;
    case "library":
      return <Library />;
    case "terms":
      return <LegalPage kind="terms" />;
    case "privacy":
      return <LegalPage kind="privacy" />;
    case "notFound":
      // The Mini App only ever opens `/`; an odd path inside it is still home, as before.
      if (platform.kind === "telegram") return <MiniAppHome onStart={startWizard} />;
      return <NotFound />;
  }
}

export function App({ platform, api, eventSource, language }: AppProps) {
  useEffect(() => {
    const stopTheme = platform.applyTheme(document.documentElement);
    platform.ready();
    return stopTheme;
  }, [platform]);

  return (
    <AppProvider
      platform={platform}
      {...(api === undefined ? {} : { api })}
      {...(eventSource === undefined ? {} : { eventSource })}
      {...(language === undefined ? {} : { language })}
    >
      <Routes />
    </AppProvider>
  );
}
