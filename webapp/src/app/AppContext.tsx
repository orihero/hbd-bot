/**
 * What every screen needs, provided once: the platform adapter, the typed API, the language,
 * the catalog and the sign-in state. The session's CSRF token lives in a ref here — in memory
 * only, never in storage — and the API client reads it per request.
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

import { afterLoginStore, languageStore } from "./storage";

export type Translate = (key: string, params?: Readonly<Record<string, string | number>>) => string;

export interface AppServices {
  readonly platform: Platform;
  readonly api: BayramApi;
  readonly language: Language;
  readonly setLanguage: (language: Language) => void;
  readonly t: Translate;
  /** `null` until loaded; a failed load stays `null` and screens degrade to defaults. */
  readonly catalog: Catalog | null;
  /** `null` until the first `GET /api/auth/session` answers. */
  readonly session: Session | null;
  readonly acceptSession: (session: Session) => void;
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

function initialLanguage(): Language {
  const stored = languageStore.get();
  return LANGUAGE_VALUES.find((language) => language === stored) ?? DEFAULT_LANGUAGE;
}

export interface AppProviderProps {
  readonly platform: Platform;
  readonly children: ReactNode;
  /** Tests hand in a fake API; production builds one over `fetch`. */
  readonly api?: BayramApi;
  readonly eventSource?: EventSourceFactory;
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
  // Cookie + CSRF on the website, an initData-minted bearer in the Mini App (api/surface.ts).
  const surface = useMemo(() => createApiSurface(platform, () => csrf.current), [platform]);
  const api = injected ?? surface.api;
  const eventSource = injectedEventSource ?? surface.eventSource;
  const [language, setLanguageState] = useState<Language>(forcedLanguage ?? initialLanguage);
  const [catalog, setCatalog] = useState<Catalog | null>(null);
  const [session, setSession] = useState<Session | null>(null);

  const acceptSession = useCallback((next: Session) => {
    csrf.current = next.csrfToken;
    setSession(next);
  }, []);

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
    setLanguageState(next);
  }, []);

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
      t,
      catalog,
      session,
      acceptSession,
      signOut,
      startSignIn,
      eventSource,
    }),
    [platform, api, language, setLanguage, t, catalog, session, acceptSession, signOut, startSignIn, eventSource],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}
