import { useCallback, useEffect, useState } from "react";

import type { BayramApi } from "@/api/bayram";
import type { EventSourceFactory } from "@/api/events";
import { AppProvider } from "@/app/AppContext";
import { PATHS, matchRoute, navigate, useLocation } from "@/app/router";
import { Header } from "@/components/Header";
import { LoginReturn } from "@/features/auth/LoginReturn";
import { Checkout } from "@/features/checkout/Checkout";
import { type LandingStart, Landing } from "@/features/landing/Landing";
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

/** The route switch (router.tsx). The landing's try-it answers ride in memory to the wizard. */
function Routes() {
  const { pathname } = useLocation();
  const route = matchRoute(pathname);
  const [seed, setSeed] = useState<LandingStart | null>(null);
  const clearSeed = useCallback(() => setSeed(null), []);

  switch (route.name) {
    case "landing":
      return (
        <>
          <Header />
          <Landing
            onStart={(start) => {
              setSeed(start);
              navigate(PATHS.wizardStep(1));
            }}
          />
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
  }
}

export function App({ platform, api, eventSource, language }: AppProps) {
  useEffect(() => {
    document.documentElement.dataset["theme"] = platform.colorScheme();
    platform.ready();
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
