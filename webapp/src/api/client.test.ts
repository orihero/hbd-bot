import { afterEach, describe, expect, it, vi } from "vitest";

import { WEB_CSRF_HEADER_NAME, createWebApiClient } from "./client";

function stubFetch() {
  const spy = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(new Response(null, { status: 204 })),
  );
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createWebApiClient", () => {
  it("binds the website to the session cookie and echoes the in-memory CSRF token", async () => {
    const spy = stubFetch();
    const { request } = createWebApiClient("web", { getCsrfToken: () => "csrf-1" });
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    const init = spy.mock.calls[0]?.[1];
    const headers = init?.headers as Record<string, string>;
    expect(init?.credentials).toBe("include");
    expect(headers[WEB_CSRF_HEADER_NAME]).toBe("csrf-1");
    expect(headers["Authorization"]).toBeUndefined();
  });

  it("sends no CSRF header while signed out", async () => {
    const spy = stubFetch();
    const { request } = createWebApiClient("web", { getCsrfToken: () => null });
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    const headers = spy.mock.calls[0]?.[1]?.headers as Record<string, string>;
    expect(headers[WEB_CSRF_HEADER_NAME]).toBeUndefined();
  });

  it("binds the Mini App to a bearer token and sends no CSRF header", async () => {
    const spy = stubFetch();
    const { request } = createWebApiClient("telegram", {
      getBearerToken: () => "tok",
      getCsrfToken: () => "csrf-1",
    });
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    const init = spy.mock.calls[0]?.[1];
    const headers = init?.headers as Record<string, string>;
    expect(init?.credentials).toBe("same-origin");
    expect(headers["Authorization"]).toBe("Bearer tok");
    expect(headers[WEB_CSRF_HEADER_NAME]).toBeUndefined();
  });
});
