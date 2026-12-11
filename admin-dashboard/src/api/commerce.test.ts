import { afterEach, describe, expect, it, vi } from "vitest";

import {
  commerceConfigSchema,
  getCommerce,
  getCommerceHistory,
  setCommerce,
  setCommerceRequestSchema,
} from "@/api/commerce";
import { CONFIG_COMMERCE_HISTORY_PATH, CONFIG_COMMERCE_PATH } from "@/api/constants";
import { NOTHING_SAVED } from "@/features/commerce/fixtures";

function respond(payload: unknown, status = 200): ReturnType<typeof vi.fn> {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(payload), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

describe("commerce API", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("parses the settings view, including unknown (null) values", async () => {
    const payload = {
      ...NOTHING_SAVED,
      envDefaultsKnown: false,
      items: NOTHING_SAVED.items.map((item) =>
        item.key === "song_price_minor" ? { ...item, value: null, envDefault: null } : item,
      ),
    };
    const fetchMock = respond(payload);

    const result = await getCommerce();

    expect(result.ok).toBe(true);
    if (!result.ok) return;
    expect(result.data.items).toHaveLength(9);
    expect(result.data.items[0]?.value).toBeNull();
    expect(fetchMock).toHaveBeenCalledWith(
      CONFIG_COMMERCE_PATH,
      expect.objectContaining({ method: "GET" }),
    );
  });

  it("keeps a switch a boolean and a price a number", () => {
    const parsed = commerceConfigSchema.parse(NOTHING_SAVED);
    expect(parsed.items.find((item) => item.key === "song_sale_enabled")?.value).toBe(true);
    expect(parsed.items.find((item) => item.key === "song_price_minor")?.value).toBe(1_500_000);
  });

  it("refuses a key this build does not know as schema drift", () => {
    const drifted = {
      ...NOTHING_SAVED,
      items: [{ ...NOTHING_SAVED.items[0], key: "mystery_price" }],
    };
    expect(commerceConfigSchema.safeParse(drifted).success).toBe(false);
  });

  it("posts baseVersion, changes and the reason", async () => {
    const fetchMock = respond({ ...NOTHING_SAVED, version: 1 });
    const body = {
      reasonCode: "routine_ops" as const,
      baseVersion: 0,
      changes: { song_price_minor: 2_000_000, welcome_credits: null },
    };
    expect(setCommerceRequestSchema.safeParse(body).success).toBe(true);

    const result = await setCommerce(body);

    expect(result.ok).toBe(true);
    const init = fetchMock.mock.calls[0]?.[1] as RequestInit;
    expect(init.method).toBe("POST");
    expect(typeof init.body).toBe("string");
    expect(JSON.parse(init.body as string)).toEqual(body);
  });

  it("reads the history with its limit", async () => {
    const fetchMock = respond({
      versions: [
        {
          version: 1,
          createdAt: "2026-12-09T10:00:00Z",
          createdByUsername: "owner",
          reasonCode: "routine_ops",
          reasonRef: null,
          changedKeys: ["song_price_minor"],
          values: { song_price_minor: 2_000_000 },
        },
      ],
    });

    const result = await getCommerceHistory();

    expect(result.ok).toBe(true);
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe(`${CONFIG_COMMERCE_HISTORY_PATH}?limit=20`);
  });
});
