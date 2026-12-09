import { afterEach, describe, expect, it, vi } from "vitest";

import { CATALOG, DRAFT_ID, completeDraft, payment } from "@/test/fakes";

import { IDEMPOTENCY_HEADER, createBayramApi, newIdempotencyKey } from "./bayram";
import { WEB_CSRF_HEADER_NAME, createWebApiClient } from "./client";

function stubFetch(body: unknown, status = 200) {
  const spy = vi.fn<(path: string, init?: RequestInit) => Promise<Response>>(() =>
    Promise.resolve(
      new Response(body === null ? null : JSON.stringify(body), {
        status,
        headers: { "Content-Type": "application/json" },
      }),
    ),
  );
  vi.stubGlobal("fetch", spy);
  return spy;
}

function bodyOf(init: RequestInit | undefined): unknown {
  return typeof init?.body === "string" ? JSON.parse(init.body) : null;
}

function api() {
  return createBayramApi(createWebApiClient("web", { getCsrfToken: () => "csrf-1" }));
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("createBayramApi", () => {
  it("parses the catalog against its schema", async () => {
    const spy = stubFetch(CATALOG);
    const result = await api().getCatalog();
    expect(spy.mock.calls[0]?.[0]).toBe("/api/catalog");
    expect(result).toEqual({ ok: true, data: CATALOG });
  });

  it("accepts a language this build does not know yet (open enumeration)", async () => {
    const languages = { ui: ["uz_latn", "es"], output: ["uz_latn", "pt"] };
    stubFetch({ ...CATALOG, languages });
    const result = await api().getCatalog();
    expect(result.ok).toBe(true);
    if (result.ok) expect(result.data.languages).toEqual(languages);
  });

  it("reads a catalog price without forSale as on sale, and keeps an explicit false", async () => {
    stubFetch(CATALOG);
    const plain = await api().getCatalog();
    expect(plain.ok && plain.data.price.forSale).toBeUndefined();
    stubFetch({ ...CATALOG, price: { ...CATALOG.price, forSale: false } });
    const off = await api().getCatalog();
    expect(off.ok && off.data.price.forSale).toBe(false);
  });

  it("parses a sign-in with and without welcomeCredits, and refuses a negative one", async () => {
    const session = { isSignedIn: true, telegramUserId: 1, csrfToken: "c", telegramBotUsername: null };
    stubFetch({ ...session, claimedDrafts: 0, welcomeCredits: 2 });
    const granted = await api().signIn({ id: 1, hash: "h" });
    expect(granted.ok && granted.data.welcomeCredits).toBe(2);
    stubFetch(session);
    const older = await api().signIn({ id: 1, hash: "h" });
    expect(older.ok && older.data.welcomeCredits).toBeUndefined();
    stubFetch({ ...session, welcomeCredits: -1 });
    expect((await api().signIn({ id: 1, hash: "h" })).ok).toBe(false);
  });

  it("reports drift when a body breaks the schema", async () => {
    stubFetch({ ...CATALOG, price: { amount: 15000 } });
    const result = await api().getCatalog();
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe("SCHEMA_DRIFT");
  });

  it("patches a draft with its version in the body and the CSRF header", async () => {
    const spy = stubFetch(completeDraft());
    await api().patchDraft(DRAFT_ID, 4, { recipientName: "Malika", step: "genre" });
    const [path, init] = spy.mock.calls[0] ?? [];
    expect(path).toBe(`/api/drafts/${DRAFT_ID}`);
    expect(init?.method).toBe("PATCH");
    expect(bodyOf(init)).toEqual({ recipientName: "Malika", step: "genre", version: 4 });
    expect((init?.headers as Record<string, string>)[WEB_CSRF_HEADER_NAME]).toBe("csrf-1");
  });

  it("sends a Turnstile token only when there is one", async () => {
    const spy = stubFetch(completeDraft());
    await api().writeLyrics(DRAFT_ID, 2, null);
    await api().writeLyrics(DRAFT_ID, 3, "tok");
    expect(bodyOf(spy.mock.calls[0]?.[1])).toEqual({ version: 2 });
    expect(bodyOf(spy.mock.calls[1]?.[1])).toEqual({ version: 3, turnstileToken: "tok" });
  });

  it("names the purchase with the Idempotency-Key header", async () => {
    const spy = stubFetch({
      intentRef: "r1",
      checkoutUrl: "https://rhmt.example/pay/r1",
      amountMinor: 1500000,
      currency: "UZS",
      product: "single",
      orderPath: "/o/r1",
      willStartSong: true,
    });
    const result = await api().checkout(DRAFT_ID, "key-12345678");
    const init = spy.mock.calls[0]?.[1];
    expect((init?.headers as Record<string, string>)[IDEMPOTENCY_HEADER]).toBe("key-12345678");
    expect(bodyOf(init)).toEqual({ draftId: DRAFT_ID, product: "single" });
    expect(result.ok).toBe(true);
  });

  it("reads the account's own balance", async () => {
    const spy = stubFetch({ songs: 1, planSongsLeft: 0, canSpend: true });
    const result = await api().getBalance();
    const [path, init] = spy.mock.calls[0] ?? [];
    expect(path).toBe("/api/balance");
    expect(init?.method ?? "GET").toBe("GET");
    expect(result).toEqual({ ok: true, data: { songs: 1, planSongsLeft: 0, canSpend: true } });
  });

  it("spends a song from the balance for a draft, with the CSRF header", async () => {
    const orderId = "6a1e2c9d-3b4f-4a8e-8c7d-1f2e3d4c5b6a";
    const spy = stubFetch({ orderId, songPath: `/qoshiq/${orderId}`, isReplay: false });
    const result = await api().spendCredit(DRAFT_ID);
    const [path, init] = spy.mock.calls[0] ?? [];
    expect(path).toBe("/api/checkout/credit");
    expect(init?.method).toBe("POST");
    expect(bodyOf(init)).toEqual({ draftId: DRAFT_ID });
    expect((init?.headers as Record<string, string>)[WEB_CSRF_HEADER_NAME]).toBe("csrf-1");
    expect(result.ok).toBe(true);
  });

  it("refuses a spend answer that names no song page", async () => {
    stubFetch({ orderId: "not-a-uuid", songPath: "/o/x", isReplay: false });
    const result = await api().spendCredit(DRAFT_ID);
    expect(result.ok).toBe(false);
    if (!result.ok) expect(result.code).toBe("SCHEMA_DRIFT");
  });

  it("encodes path parameters and the library cursor", async () => {
    const spy = stubFetch(payment());
    await api().getPayment("a/b");
    expect(spy.mock.calls[0]?.[0]).toBe("/api/payments/a%2Fb");
    stubFetch({ orders: [], next: null });
    await api().listOrders("2026-11-20T10:00:00Z|x");
    const second = vi.mocked(fetch).mock.calls[0]?.[0];
    expect(second).toBe("/api/orders?before=2026-11-20T10%3A00%3A00Z%7Cx");
  });

  it("surfaces the server's error envelope", async () => {
    stubFetch({ error: { code: "checkout_paused", message: "paused", correlationId: "c1" } }, 503);
    const result = await api().checkout(DRAFT_ID, "key-12345678");
    expect(result).toMatchObject({ ok: false, code: "checkout_paused", status: 503 });
  });
});

describe("newIdempotencyKey", () => {
  it("fits the server's key shape and is fresh each time", () => {
    const key = newIdempotencyKey();
    expect(key).toMatch(/^[A-Za-z0-9_-]{8,40}$/);
    expect(newIdempotencyKey()).not.toBe(key);
  });
});
