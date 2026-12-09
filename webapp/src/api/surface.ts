/**
 * The API and the progress stream for the surface the app runs on — the one place the two
 * identity shapes are told apart (WEB_AND_MINI_APP_PLAN §0):
 *
 * * **website**: the `__Host-` session cookie, the CSRF token echoed from memory, and the
 *   browser's `EventSource` (the cookie rides along);
 * * **Mini App**: `initData` exchanged for an in-memory bearer (api/miniapp.ts) on every
 *   request, and the progress stream over `fetch` so it can carry that header (api/stream.ts).
 */
import { createClient } from "@bayram/api-core";

import type { Platform } from "@/platform";

import { type BayramApi, createBayramApi } from "./bayram";
import { createWebApiClient } from "./client";
import { type EventSourceFactory, browserEventSource } from "./events";
import { createMiniAppAuth, withBearer } from "./miniapp";
import { fetchEventSource } from "./stream";

export interface ApiSurface {
  readonly api: BayramApi;
  readonly eventSource: EventSourceFactory;
}

export function createApiSurface(
  platform: Platform,
  getCsrfToken: () => string | null,
  /**
   * Called with the welcome credits a Mini App sign-in granted (DECISIONS.md D34). The
   * exchange is hidden from the screens, so this is how the gift reaches them.
   */
  onWelcomeCredits: (count: number) => void = () => undefined,
): ApiSurface {
  const initData = platform.initData();
  if (platform.kind !== "telegram" || initData === null || initData === "") {
    return {
      api: createBayramApi(createWebApiClient(platform.kind, { getCsrfToken })),
      eventSource: browserEventSource,
    };
  }
  // The exchange itself carries no credential: it is how one is obtained.
  const anonymous = createBayramApi(createClient({ auth: { kind: "none" } }));
  const auth = createMiniAppAuth(initData, async (data) => {
    const result = await anonymous.signInMiniApp(data);
    const granted = result.ok ? (result.data.welcomeCredits ?? 0) : 0;
    if (granted > 0) onWelcomeCredits(granted);
    return result;
  });
  const client = createWebApiClient("telegram", { getBearerToken: () => auth.token() });
  return {
    api: createBayramApi(withBearer(client, auth)),
    eventSource: fetchEventSource({
      headers: async () => {
        await auth.ensure();
        const token = auth.token();
        return token === null ? {} : { Authorization: `Bearer ${token}` };
      },
      renew: () => auth.renew(),
    }),
  };
}
