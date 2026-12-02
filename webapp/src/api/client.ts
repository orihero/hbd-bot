/**
 * The web API client: the shared never-throw core (packages/api-core) bound to this SPA's
 * auth, per surface (WEB_AND_MINI_APP_PLAN §0):
 *
 * * website — the `__Host-` session cookie set at the Telegram login step, with the session's
 *   CSRF token echoed in `X-CSRF-Token` on every non-GET. The token is answered in the body of
 *   `GET /api/auth/session` and `POST /api/auth/telegram` (the cookie is `HttpOnly`), so the
 *   SPA keeps it in memory and hands this client a getter;
 * * Mini App — `Authorization: Bearer` with the short-lived token minted from initData (M2).
 *
 * Screens import from here (via `bayram.ts`), never `fetch`.
 */
import { type ApiClient, createClient } from "@bayram/api-core";

import type { PlatformKind } from "@/platform";

export type { ApiClient, ApiFailure, ApiOk, ApiResult } from "@bayram/api-core";

/** Unused by the web API today (its CSRF token travels in a body); kept as the fallback name. */
export const WEB_CSRF_COOKIE_NAME = "__Host-bayram_web_csrf";
/** `bayram.webapi.identity.CSRF_HEADER`. */
export const WEB_CSRF_HEADER_NAME = "X-CSRF-Token";

export interface WebApiAuth {
  /** The Mini App's bearer token (M2). */
  readonly getBearerToken?: () => string | null;
  /** The website session's CSRF token, held in memory. */
  readonly getCsrfToken?: () => string | null;
}

export function createWebApiClient(kind: PlatformKind, auth: WebApiAuth = {}): ApiClient {
  const getBearerToken = auth.getBearerToken ?? (() => null);
  return kind === "telegram"
    ? createClient({ auth: { kind: "bearer", getToken: getBearerToken } })
    : createClient({
        auth: {
          kind: "cookie",
          csrfCookieName: WEB_CSRF_COOKIE_NAME,
          csrfHeaderName: WEB_CSRF_HEADER_NAME,
          ...(auth.getCsrfToken === undefined ? {} : { getCsrfToken: auth.getCsrfToken }),
        },
      });
}
