import type { ApiClient, ApiResult, RequestOptions } from "@bayram/api-core";
import { describe, expect, it, vi } from "vitest";

import { fail, ok } from "@/test/fakes";

import { RENEW_EARLY_MS, createMiniAppAuth, withBearer } from "./miniapp";
import type { MiniAppSession } from "./schemas";

const NOW = Date.parse("2026-11-30T10:00:00Z");

function minted(token: string, expiresAt = "2026-11-30T11:00:00Z"): MiniAppSession {
  return {
    isSignedIn: true,
    telegramUserId: 42,
    csrfToken: null,
    telegramBotUsername: "bayram_uzbot",
    accessToken: token,
    tokenType: "Bearer",
    expiresAt,
    startParam: null,
  };
}

describe("createMiniAppAuth", () => {
  it("exchanges initData once for concurrent callers and keeps the token in memory", async () => {
    const exchange = vi.fn(() => ok(minted("t1")));
    const auth = createMiniAppAuth("init", exchange, () => NOW);
    expect(auth.token()).toBeNull();

    await Promise.all([auth.ensure(), auth.ensure(), auth.ensure()]);
    expect(exchange).toHaveBeenCalledTimes(1);
    expect(exchange).toHaveBeenCalledWith("init");
    expect(auth.token()).toBe("t1");
    await auth.ensure();
    expect(exchange).toHaveBeenCalledTimes(1);
    expect(JSON.stringify(window.localStorage)).not.toContain("t1");
    expect(window.sessionStorage.length).toBe(0);
  });

  it("renews shortly before the bearer expires", async () => {
    let now = NOW;
    const tokens = ["t1", "t2"];
    const exchange = vi.fn(() => ok(minted(tokens.shift() ?? "t?")));
    const auth = createMiniAppAuth("init", exchange, () => now);
    await auth.ensure();
    now = Date.parse("2026-11-30T11:00:00Z") - RENEW_EARLY_MS + 1;
    await auth.ensure();
    expect(exchange).toHaveBeenCalledTimes(2);
    expect(auth.token()).toBe("t2");
  });

  it("stops asking once the server refuses this initData, but retries a transport failure", async () => {
    const refused = vi.fn(() => fail("login_expired", 401));
    const stale = createMiniAppAuth("old", refused, () => NOW);
    await expect(stale.ensure()).resolves.toBe(false);
    await expect(stale.renew()).resolves.toBe(false);
    expect(refused).toHaveBeenCalledTimes(1);

    const answers: Promise<ApiResult<MiniAppSession>>[] = [fail("NETWORK_ERROR", 0), ok(minted("t1"))];
    const flaky = vi.fn(() => answers.shift() ?? ok(minted("t?")));
    const auth = createMiniAppAuth("init", flaky, () => NOW);
    await expect(auth.ensure()).resolves.toBe(false);
    await expect(auth.ensure()).resolves.toBe(true);
    expect(auth.token()).toBe("t1");
  });
});

describe("withBearer", () => {
  function recording(results: ApiResult<unknown>[]) {
    const seen: string[] = [];
    const client: ApiClient = {
      request: <T,>(options: RequestOptions<T>) => {
        seen.push(options.path);
        return Promise.resolve((results.shift() ?? { ok: true, data: null }) as ApiResult<T>);
      },
    };
    return { client, seen };
  }

  it("waits for a token, and retries once after renewing a session the server called expired", async () => {
    const tokens = ["t1", "t2"];
    const exchange = vi.fn(() => ok(minted(tokens.shift() ?? "t?")));
    const auth = createMiniAppAuth("init", exchange, () => NOW);
    const expired = await fail("session_expired", 401);
    const { client, seen } = recording([expired, { ok: true, data: { fine: true } }]);

    const result = await withBearer(client, auth).request({ endpoint: "GET /api/x", path: "/api/x" });

    expect(result).toEqual({ ok: true, data: { fine: true } });
    expect(seen).toEqual(["/api/x", "/api/x"]);
    expect(exchange).toHaveBeenCalledTimes(2);
    expect(auth.token()).toBe("t2");
  });

  it("does not retry any other failure", async () => {
    const exchange = vi.fn(() => ok(minted("t1")));
    const auth = createMiniAppAuth("init", exchange, () => NOW);
    const forbidden = await fail("miniapp_required", 403);
    const { client, seen } = recording([forbidden]);
    const result = await withBearer(client, auth).request({ endpoint: "POST /api/x", path: "/api/x" });
    expect(result.ok).toBe(false);
    expect(seen).toHaveLength(1);
  });
});
