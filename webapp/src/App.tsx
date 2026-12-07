import { useCallback, useEffect, useRef, useState } from "react";

import type { BayramApi } from "@/api/bayram";
import type { EventSourceFactory } from "@/api/events";
import { AppProvider, useApp } from "@/app/AppContext";
import { PATHS, matchRoute, navigate, useLocation } from "@/app/router";
import { launchHandledStore, referralStore } from "@/app/storage";
import { Header } from "@/components/Header";
import { LoginReturn } from "@/features/auth/LoginReturn";
import { Checkout } from "@/features/checkout/Checkout";
import { MiniAppHome } from "@/features/home/MiniAppHome";
import { type LandingStart, Landing } from "@/features/landing/Landing";
import { LegalPage } from "@/features/legal/LegalPage";
import { Library } from "@/features/library/Library";
import { OrderPage } from "@/features/order/OrderPage";
import { PlayerPage } from "@/features/player/Player";
import { Wizard } from "@/features/wizard/Wizard";
import type { Language } from "@/i18n";
import type { Platform } from "@/platform";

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
  const { platform } = useApp();
  const { pathname } = useLocation();
  const route = matchRoute(pathname);
  const [seed, setSeed] = useState<LandingStart | null>(null);
  const clearSeed = useCallback(() => setSeed(null), []);
  const startWizard = useCallback((start: LandingStart | null) => {
    setSeed(start);
    navigate(PATHS.newSong);
  }, []);
  useLaunch(startWizard);

  switch (route.name) {
    case "landing":
      if (platform.kind === "telegram") return <MiniAppHome onStart={startWizard} />;
      return (
        <>
          <Header />
          <Landing onStart={startWizard} />
        </>
      );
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
