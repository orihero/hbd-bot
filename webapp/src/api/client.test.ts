import { afterEach, describe, expect, it, vi } from "vitest";

import {
  WEB_CSRF_COOKIE_NAME,
  WEB_CSRF_HEADER_NAME,
  createWebApiClient,
} from "./client";

function stubFetch() {
  const spy = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(
    () => Promise.resolve(new Response(null, { status: 204 })),
  );
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = `${WEB_CSRF_COOKIE_NAME}=; expires=Thu, 01 Jan 1970 00:00:00 GMT; path=/; Secure`;
});

describe("createWebApiClient", () => {
  it("binds the website to the session cookie and echoes the CSRF cookie on a non-GET", async () => {
    const spy = stubFetch();
    document.cookie = `${WEB_CSRF_COOKIE_NAME}=csrf-1; path=/; Secure`;
    const { request } = createWebApiClient("web");
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    const init = spy.mock.calls[0]?.[1];
    const headers = init?.headers as Record<string, string>;
    expect(init?.credentials).toBe("include");
    expect(headers[WEB_CSRF_HEADER_NAME]).toBe("csrf-1");
    expect(headers["Authorization"]).toBeUndefined();
  });

  it("binds the Mini App to a bearer token and sends no CSRF header", async () => {
    const spy = stubFetch();
    document.cookie = `${WEB_CSRF_COOKIE_NAME}=csrf-1; path=/; Secure`;
    const { request } = createWebApiClient("telegram", () => "tok");
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    const init = spy.mock.calls[0]?.[1];
    const headers = init?.headers as Record<string, string>;
    expect(init?.credentials).toBe("same-origin");
    expect(headers["Authorization"]).toBe("Bearer tok");
    expect(headers[WEB_CSRF_HEADER_NAME]).toBeUndefined();
  });
});
