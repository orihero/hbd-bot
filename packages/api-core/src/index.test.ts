import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

import { CLIENT_ERROR_CODES, codeForStatus, createClient, parseRetryAfter } from "./index";

function stubFetch(impl: (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>) {
  const spy = vi.fn(impl);
  vi.stubGlobal("fetch", spy);
  return spy;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createClient().request", () => {
  it("returns parsed data on a 2xx body that matches the schema", async () => {
    stubFetch(() => Promise.resolve(Response.json({ id: 7 })));
    const { request } = createClient();
    const result = await request({
      endpoint: "GET /api/x",
      path: "/api/x",
      schema: z.object({ id: z.number() }),
    });
    expect(result).toEqual({ ok: true, data: { id: 7 } });
  });

  it("reports schema drift with the failing path instead of throwing", async () => {
    stubFetch(() => Promise.resolve(Response.json({ id: "seven" })));
    const { request } = createClient();
    const result = await request({
      endpoint: "GET /api/x",
      path: "/api/x",
      schema: z.object({ id: z.number() }),
    });
    expect(result.ok).toBe(false);
    if (result.ok) return;
    expect(result.code).toBe(CLIENT_ERROR_CODES.schemaDrift);
    expect(result.issues?.[0]?.path).toBe("id");
  });

  it("turns a transport failure into NETWORK_ERROR with status 0", async () => {
    stubFetch(() => Promise.reject(new TypeError("offline")));
    const { request } = createClient();
    const result = await request({ endpoint: "GET /api/x", path: "/api/x" });
    expect(result).toMatchObject({ ok: false, code: CLIENT_ERROR_CODES.network, status: 0 });
  });

  it("turns an abort into REQUEST_ABORTED", async () => {
    stubFetch(() => Promise.reject(new DOMException("stop", "AbortError")));
    const { request } = createClient();
    const result = await request({ endpoint: "GET /api/x", path: "/api/x" });
    expect(result).toMatchObject({ ok: false, code: CLIENT_ERROR_CODES.aborted });
  });

  it("reads the error envelope, the correlation id and Retry-After", async () => {
    stubFetch(() =>
      Promise.resolve(
        Response.json(
          { error: { code: "RATE_LIMITED", message: "slow down", correlationId: "c-1" } },
          { status: 429, headers: { "Retry-After": "12" } },
        ),
      ),
    );
    const { request } = createClient();
    const result = await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    expect(result).toMatchObject({
      ok: false,
      code: "RATE_LIMITED",
      message: "slow down",
      status: 429,
      correlationId: "c-1",
      retryAfterS: 12,
    });
  });

  it("falls back to the status table when the error body is not an envelope", async () => {
    stubFetch(() => Promise.resolve(new Response("<html>bad gateway</html>", { status: 502 })));
    const { request } = createClient();
    const result = await request({ endpoint: "GET /api/x", path: "/api/x" });
    expect(result).toMatchObject({ ok: false, code: "INTERNAL_ERROR", status: 502 });
  });

  it("sends a bearer token in bearer mode, and none when the token is absent", async () => {
    const spy = stubFetch(() => Promise.resolve(new Response(null, { status: 204 })));
    let token: string | null = "tok";
    const { request } = createClient({ auth: { kind: "bearer", getToken: () => token } });
    await request({ endpoint: "GET /api/x", path: "/api/x" });
    token = null;
    await request({ endpoint: "GET /api/x", path: "/api/x" });
    const first = spy.mock.calls[0]?.[1]?.headers as Record<string, string>;
    const second = spy.mock.calls[1]?.[1]?.headers as Record<string, string>;
    expect(first["Authorization"]).toBe("Bearer tok");
    expect(second["Authorization"]).toBeUndefined();
  });

  it("echoes an in-memory CSRF token on a non-GET only, and a throwing getter sends none", async () => {
    const spy = stubFetch(() => Promise.resolve(new Response(null, { status: 204 })));
    let token: () => string | null = () => "from-memory";
    const { request } = createClient({
      auth: {
        kind: "cookie",
        csrfCookieName: "csrf_cookie",
        csrfHeaderName: "X-CSRF-Token",
        getCsrfToken: () => token(),
      },
    });
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    await request({ endpoint: "GET /api/x", path: "/api/x" });
    token = () => {
      throw new Error("no session");
    };
    await request({ endpoint: "POST /api/x", path: "/api/x", method: "POST" });
    const headers = spy.mock.calls.map((call) => call[1]?.headers as Record<string, string>);
    expect(headers[0]?.["X-CSRF-Token"]).toBe("from-memory");
    expect(headers[1]?.["X-CSRF-Token"]).toBeUndefined();
    expect(headers[2]?.["X-CSRF-Token"]).toBeUndefined();
    expect(spy.mock.calls[0]?.[1]?.credentials).toBe("include");
  });

  it("never follows a redirect", async () => {
    const spy = stubFetch(() => Promise.resolve(new Response(null, { status: 204 })));
    const { request } = createClient();
    await request({ endpoint: "GET /api/x", path: "/api/x" });
    expect(spy.mock.calls[0]?.[1]?.redirect).toBe("error");
  });
});

describe("helpers", () => {
  it("maps 405 to CONFLICT and unknown 5xx to INTERNAL_ERROR", () => {
    expect(codeForStatus(405)).toBe("CONFLICT");
    expect(codeForStatus(599)).toBe("INTERNAL_ERROR");
    expect(codeForStatus(418)).toBe("UNKNOWN");
  });

  it("parses Retry-After seconds and refuses garbage", () => {
    expect(parseRetryAfter("3")).toBe(3);
    expect(parseRetryAfter("soon")).toBeNull();
    expect(parseRetryAfter(null)).toBeNull();
  });
});
