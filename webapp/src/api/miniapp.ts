/**
 * The Mini App's identity (WEB_AND_MINI_APP_BUILD_PLAN §11): Telegram's `initData` exchanged at
 * `POST /api/auth/miniapp` for a one-hour bearer, held **in memory only** — never in storage,
 * never in a URL — and renewed by exchanging the same `initData` again (Telegram's model: it
 * stays a credential for its 24 hours).
 *
 * {@link withBearer} wraps the API client so screens never see any of it: every request waits
 * for a token, and one refused as `session_expired` (or sent before one existed) is retried
 * once after a fresh exchange. A failed exchange (`login_expired`: the Mini App was left open
 * past a day) leaves requests to answer 401, and the app reads as signed out.
 */
import type { ApiClient, ApiResult } from "@bayram/api-core";

import type { MiniAppSession } from "./schemas";

/** Renew this long before the server's `expiresAt`, so a request never races the expiry. */
export const RENEW_EARLY_MS = 60_000;

const RENEWABLE_CODES = new Set(["session_expired", "auth_required"]);

export type InitDataExchange = (initData: string) => Promise<ApiResult<MiniAppSession>>;

export interface MiniAppAuth {
  /** The live bearer, or `null` before the first exchange or after a failed one. */
  token(): string | null;
  /** A usable token, exchanging if there is none or it is about to expire. `false` if none. */
  ensure(): Promise<boolean>;
  /** Exchange again now (single-flight: concurrent callers share one request). */
  renew(): Promise<boolean>;
}

export function createMiniAppAuth(
  initData: string,
  exchange: InitDataExchange,
  now: () => number = Date.now,
): MiniAppAuth {
  let current: { readonly token: string; readonly expiresAtMs: number } | null = null;
  let inflight: Promise<boolean> | null = null;
  // A 4xx answer (forged, malformed or stale initData) cannot change for this launch: stop
  // asking. A transport failure or a 5xx may, so it is retried on the next request.
  let refused = false;

  const renew = (): Promise<boolean> => {
    if (refused) return Promise.resolve(false);
    inflight ??= exchange(initData)
      .then((result) => {
        if (!result.ok) {
          current = null;
          refused = result.status >= 400 && result.status < 500 && result.status !== 429;
          return false;
        }
        const expiresAtMs = Date.parse(result.data.expiresAt);
        current = {
          token: result.data.accessToken,
          // An unparsable expiry is treated as "renew on the next request".
          expiresAtMs: Number.isNaN(expiresAtMs) ? now() : expiresAtMs,
        };
        return true;
      })
      .finally(() => {
        inflight = null;
      });
    return inflight;
  };

  return {
    token: () => current?.token ?? null,
    ensure: () =>
      current !== null && current.expiresAtMs - RENEW_EARLY_MS > now()
        ? Promise.resolve(true)
        : renew(),
    renew,
  };
}

/** `client` with the bearer waited for, and one renewal-and-retry on a dead session. */
export function withBearer(client: ApiClient, auth: MiniAppAuth): ApiClient {
  return {
    request: async (options) => {
      await auth.ensure();
      const first = await client.request(options);
      if (first.ok || first.status !== 401 || !RENEWABLE_CODES.has(first.code)) return first;
      if (!(await auth.renew())) return first;
      return client.request(options);
    },
  };
}
