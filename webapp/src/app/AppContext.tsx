/**
 * What every screen needs, provided once: the platform adapter, the typed API, the language,
 * the catalog and the sign-in state. The session's CSRF token lives in a ref here — in memory
 * only, never in storage — and the API client reads it per request.
 *
 * **The language comes from the URL on a public page** (SEO_AND_LLM_SEO_RESEARCH §5.3): `/ru/`
 * is Russian whatever was stored, so the HTML a crawler gets, the HTML the browser hydrates and
 * the language a reader sees are one and the same. The stored preference is only read where the
 * URL says nothing — the app routes, and the Mini App, whose `/` is MiniAppHome, not a public
 * page — and it is never a redirect. Reading a public page records its language as the
 * preference, so the wizard a reader of `/ru/` opens is Russian.
 *
 * Nothing here touches `window` or storage while rendering on the server: the prerender passes
 * `language` and a server location (router.tsx `ServerLocation`), and every browser access sits
 * in an effect or behind the web platform check.
 */
import {
  type ReactNode,
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
} from "react";

import type { BayramApi } from "@/api/bayram";
import type { EventSourceFactory } from "@/api/events";
import type { Catalog, Session } from "@/api/schemas";
import { createApiSurface } from "@/api/surface";
import { DEFAULT_LANGUAGE, type Language, translate } from "@/i18n";
import type { Platform } from "@/platform";
import { findPublicRoute, homePathFor } from "@/seo/registry";

import { useLocation } from "./router";
import { afterLoginStore, languageStore } from "./storage";

export type Translate = (key: string, params?: Readonly<Record<string, string | number>>) => string;

export interface AppServices {
  readonly platform: Platform;
  readonly api: BayramApi;
  readonly language: Language;
  /** Remember `language` for the app routes. A public page's URL still decides its own. */
  readonly setLanguage: (language: Language) => void;
  /** Home in the current language: `/ru/` for a Russian reader; `/` inside the Mini App. */
  readonly homePath: string;
  readonly t: Translate;
  /** `null` until loaded; a failed load stays `null` and screens degrade to defaults. */
  readonly catalog: Catalog | null;
  /** `null` until the first `GET /api/auth/session` answers. */
  readonly session: Session | null;
  readonly acceptSession: (session: Session) => void;
  /** Welcome credits a sign-in just granted (DECISIONS.md D34); 0 when none or dismissed. */
  readonly welcomeGift: number;
  readonly dismissWelcomeGift: () => void;
  readonly signOut: () => Promise<void>;
  /** Leave for Telegram's sign-in page; come back to `returnPath`. `false` if unavailable. */
  readonly startSignIn: (returnPath: string) => Promise<boolean>;
  readonly eventSource: EventSourceFactory;
}

const AppContext = createContext<AppServices | null>(null);

export function useApp(): AppServices {
  const services = useContext(AppContext);
  if (services === null) throw new Error("useApp() outside <AppProvider>");
  return services;
}

const LANGUAGE_VALUES: readonly Language[] = ["uz_latn", "uz_cyrl", "ru", "en"];

function storedLanguage(): Language {
  if (typeof window === "undefined") return DEFAULT_LANGUAGE;
  const stored = languageStore.get();
  return LANGUAGE_VALUES.find((language) => language === stored) ?? DEFAULT_LANGUAGE;
}

export interface AppProviderProps {
  readonly platform: Platform;
  readonly children: ReactNode;
  /** Tests hand in a fake API; production builds one over `fetch`. */
  readonly api?: BayramApi;
  readonly eventSource?: EventSourceFactory;
  /** The starting preference (tests, the prerender); a public page's URL still wins. */
  readonly language?: Language;
}

export function AppProvider({
  platform,
  children,
  api: injected,
  eventSource: injectedEventSource,
  language: forcedLanguage,
}: AppProviderProps) {
  const csrf = useRef<string | null>(null);
  const [welcomeGift, setWelcomeGift] = useState(0);
  // Cookie + CSRF on the website, an initData-minted bearer in the Mini App (api/surface.ts).
  const surface = useMemo(
    () => createApiSurface(platform, () => csrf.current, setWelcomeGift),
    [platform],
  );
  const api = injected ?? surface.api;
  const eventSource = injectedEventSource ?? surface.eventSource;
  const [preferred, setPreferred] = useState<Language>(forcedLanguage ?? storedLanguage);
  const { pathname } = useLocation();
  // The Mini App's `/` is MiniAppHome, not the landing: it keeps the reader's preference.
  const pageLanguage = platform.kind === "web" ? (findPublicRoute(pathname)?.language ?? null) : null;
  const language = pageLanguage ?? preferred;
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [session, setSession] = useState<Session | null>(null);

  const acceptSession = useCallback((next: Session) => {
    csrf.current = next.csrfToken;
    setSession(next);
    // Only a sign-in answer carries it, and only the one sign-in that granted the gift.
    const granted = next.welcomeCredits ?? 0;
    if (granted > 0) setWelcomeGift(granted);
  }, []);

  const dismissWelcomeGift = useCallback(() => setWelcomeGift(0), []);

  useEffect(() => {
    let live = true;
    void api.getCatalog().then((result) => {
      if (live && result.ok) setCatalog(result.data);
    });
    void api.getSession().then((result) => {
      if (!live) return;
      acceptSession(
        result.ok
          ? result.data
          : { isSignedIn: false, telegramUserId: null, csrfToken: null, telegramBotUsername: null },
      );
    });
    return () => {
      live = false;
    };
  }, [api, acceptSession]);

  useEffect(() => {
    document.documentElement.lang = language === "uz_cyrl" ? "uz-Cyrl" : language === "uz_latn" ? "uz" : language;
  }, [language]);

  const setLanguage = useCallback((next: Language) => {
    languageStore.set(next);
    setPreferred(next);
  }, []);

  // Merely reading a public page never overwrites a preference: the URL decides the page's
  // language, and the stored one only serves the app routes (SEO_AND_LLM_SEO_RESEARCH §5.3) —
  // a Russian customer who opens `/` from a poster still gets a Russian library. A preference is
  // changed by an action: starting the wizard from the page (App.tsx) or the switcher
  // (Header.tsx). A first visit, with nothing stored yet, does adopt the page's language.
  useEffect(() => {
    if (pageLanguage !== null && languageStore.get() === null) setLanguage(pageLanguage);
  }, [pageLanguage, setLanguage]);

  const homePath = platform.kind === "telegram" ? "/" : homePathFor(language);

  const signOut = useCallback(async () => {
    await api.signOut();
    acceptSession({
      isSignedIn: false,
      telegramUserId: null,
      csrfToken: null,
      telegramBotUsername: session?.telegramBotUsername ?? null,
    });
  }, [api, acceptSession, session?.telegramBotUsername]);

  const startSignIn = useCallback(
    async (returnPath: string) => {
      // The Mini App is signed in by initData; there is no login page to leave for.
      if (platform.kind === "telegram") return false;
      const result = await api.getLoginStart();
      if (!result.ok || result.data.url === null) return false;
      afterLoginStore.set(returnPath);
      platform.openExternal(result.data.url);
      return true;
    },
    [api, platform],
  );

  const t = useCallback<Translate>(
    (key, params) => translate(language, key, params ?? {}),
    [language],
  );

  const value = useMemo<AppServices>(
    () => ({
      platform,
      api,
      language,
      setLanguage,
      homePath,
      t,
      catalog,
      session,
      acceptSession,
      welcomeGift,
      dismissWelcomeGift,
      signOut,
      startSignIn,
      eventSource,
    }),
    [
      platform,
      api,
      language,
      setLanguage,
      homePath,
      t,
      catalog,
      session,
      acceptSession,
      welcomeGift,
      dismissWelcomeGift,
      signOut,
      startSignIn,
      eventSource,
    ],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}
