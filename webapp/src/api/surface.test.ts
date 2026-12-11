import { afterEach, describe, expect, it, vi } from "vitest";

import { telegramPlatform } from "@/test/fakes";

import { createApiSurface } from "./surface";

const SESSION = { isSignedIn: true, telegramUserId: 42, csrfToken: null, telegramBotUsername: null };

function stubServer(welcomeCredits: number | undefined) {
  const spy = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>((path) => {
    const body =
      path === "/api/auth/miniapp"
        ? {
            ...SESSION,
            channel: "miniapp",
            accessToken: "t1",
            tokenType: "Bearer",
            expiresAt: "2999-01-01T00:00:00Z",
            startParam: null,
            ...(welcomeCredits === undefined ? {} : { welcomeCredits }),
          }
        : SESSION;
    return Promise.resolve(
      new Response(JSON.stringify(body), { status: 200, headers: { "Content-Type": "application/json" } }),
    );
  });
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createApiSurface — the Mini App welcome gift (DECISIONS.md D34)", () => {
  it.each([
    [2, [2]],
    [0, []],
    [undefined, []],
  ])("welcomeCredits=%s on the initData exchange reports %j", async (credits, expected) => {
    stubServer(credits);
    const onWelcome = vi.fn<(count: number) => void>();
    const platform = { ...telegramPlatform(), initData: () => "init" };
    const { api } = createApiSurface(platform, () => null, onWelcome);

    const result = await api.getSession();

    expect(result.ok).toBe(true);
    expect(onWelcome.mock.calls.map(([count]) => count)).toEqual(expected);
  });
});
