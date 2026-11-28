/**
 * The web API client: the shared never-throw core (packages/api-core) bound to this SPA's
 * auth, per surface (WEB_AND_MINI_APP_PLAN §0):
 *
 * * website — the session cookie set at the Telegram login step, with the CSRF token echoed on
 *   every non-GET;
 * * Mini App — `Authorization: Bearer` with the short-lived token minted from initData (M2).
 *
 * Screens import from here, never `fetch`. The cookie and header names are provisional until
 * the M1 auth router fixes them; they are named once, here.
 */
import { type ApiClient, createClient } from "@bayram/api-core";

import type { PlatformKind } from "@/platform";

export type { ApiFailure, ApiOk, ApiResult } from "@bayram/api-core";

export const WEB_CSRF_COOKIE_NAME = "__Host-bayram_web_csrf";
export const WEB_CSRF_HEADER_NAME = "X-CSRF-Token";

export function createWebApiClient(
  kind: PlatformKind,
  getBearerToken: () => string | null = () => null,
): ApiClient {
  return kind === "telegram"
    ? createClient({ auth: { kind: "bearer", getToken: getBearerToken } })
    : createClient({
        auth: {
          kind: "cookie",
          csrfCookieName: WEB_CSRF_COOKIE_NAME,
          csrfHeaderName: WEB_CSRF_HEADER_NAME,
        },
      });
}
