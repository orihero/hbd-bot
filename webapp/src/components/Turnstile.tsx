/**
 * Cloudflare Turnstile, invisible unless Cloudflare wants an interaction (MOCKUP_SPEC W-2
 * step 3: "an invisible Turnstile check"). The free lyric write is the one vendor spend a
 * stranger can reach without paying, so an anonymous write carries a token
 * (webapi/routers/lyrics.py). Tokens are single-use: the controller resets the widget after
 * every write so the next one (a regenerate) gets a fresh token.
 *
 * The script is Cloudflare's, from the one third-party script origin the CSP allows
 * (webapi/csp.py). With no site key configured (local development) there is no widget and
 * `getToken` answers `null` at once.
 */
import { useEffect, useRef } from "react";

export const TURNSTILE_SCRIPT =
  "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";

interface TurnstileApi {
  render(
    container: HTMLElement,
    options: {
      sitekey: string;
      appearance?: "always" | "execute" | "interaction-only";
      callback?: (token: string) => void;
      "expired-callback"?: () => void;
      "error-callback"?: () => void;
      language?: string;
    },
  ): string;
  reset(widgetId: string): void;
  remove(widgetId: string): void;
}

declare global {
  interface Window {
    turnstile?: TurnstileApi;
  }
}

let scriptPromise: Promise<TurnstileApi | null> | null = null;

function loadTurnstile(): Promise<TurnstileApi | null> {
  if (window.turnstile !== undefined) return Promise.resolve(window.turnstile);
  scriptPromise ??= new Promise((resolve) => {
    const script = document.createElement("script");
    script.src = TURNSTILE_SCRIPT;
    script.async = true;
    script.onload = () => resolve(window.turnstile ?? null);
    script.onerror = () => {
      scriptPromise = null;
      resolve(null);
    };
    document.head.append(script);
  });
  return scriptPromise;
}

const TOKEN_WAIT_MS = 20_000;

/** Hands the wizard a token when it needs one. */
export interface TurnstileController {
  /** A fresh token, or `null` (no widget, or none came in time — the server then says why). */
  getToken(): Promise<string | null>;
  /** Spend the current token; the widget fetches the next. */
  consumed(): void;
}

export function createTurnstileController(): TurnstileController & {
  attach(api: TurnstileApi, widgetId: string): void;
  detach(): void;
  receive(token: string | null): void;
  enabled: boolean;
} {
  let token: string | null = null;
  let waiters: ((value: string | null) => void)[] = [];
  let api: TurnstileApi | null = null;
  let widgetId: string | null = null;
  const controller = {
    enabled: false,
    attach(nextApi: TurnstileApi, nextId: string) {
      api = nextApi;
      widgetId = nextId;
    },
    detach() {
      api = null;
      widgetId = null;
      token = null;
    },
    receive(next: string | null) {
      token = next;
      if (next !== null) {
        const pending = waiters;
        waiters = [];
        pending.forEach((resolve) => resolve(next));
      }
    },
    getToken(): Promise<string | null> {
      if (!controller.enabled) return Promise.resolve(null);
      if (token !== null) return Promise.resolve(token);
      return new Promise((resolve) => {
        const timer = setTimeout(() => {
          waiters = waiters.filter((waiter) => waiter !== done);
          resolve(null);
        }, TOKEN_WAIT_MS);
        const done = (value: string | null) => {
          clearTimeout(timer);
          resolve(value);
        };
        waiters.push(done);
      });
    },
    consumed() {
      token = null;
      if (api !== null && widgetId !== null) api.reset(widgetId);
    },
  };
  return controller;
}

export interface TurnstileSlotProps {
  readonly siteKey: string | null;
  readonly controller: ReturnType<typeof createTurnstileController>;
  readonly language: string;
}

/** The widget's host element. Renders nothing visible until Cloudflare asks for a click. */
export function TurnstileSlot({ siteKey, controller, language }: TurnstileSlotProps) {
  const host = useRef<HTMLDivElement>(null);
  useEffect(() => {
    controller.enabled = siteKey !== null;
    if (siteKey === null) return;
    let widgetId: string | null = null;
    let loadedApi: TurnstileApi | null = null;
    let live = true;
    void loadTurnstile().then((api) => {
      const element = host.current;
      if (!live || api === null || element === null) return;
      loadedApi = api;
      widgetId = api.render(element, {
        sitekey: siteKey,
        appearance: "interaction-only",
        language: language.startsWith("uz") ? "uz" : language,
        callback: (token) => controller.receive(token),
        "expired-callback": () => controller.receive(null),
        "error-callback": () => controller.receive(null),
      });
      controller.attach(api, widgetId);
    });
    return () => {
      live = false;
      if (loadedApi !== null && widgetId !== null) loadedApi.remove(widgetId);
      controller.detach();
    };
  }, [siteKey, controller, language]);
  return siteKey === null ? null : <div ref={host} />;
}
