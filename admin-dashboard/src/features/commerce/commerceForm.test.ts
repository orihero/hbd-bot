import { describe, expect, it } from "vitest";

import type { CommerceItem } from "@/api/commerce";

import {
  REVERT,
  buildChanges,
  parseEdit,
  worstCaseDailyLiabilityMinor,
} from "./commerceForm";
import { NOTHING_SAVED } from "./fixtures";

function item(key: CommerceItem["key"]): CommerceItem {
  const found = NOTHING_SAVED.items.find((entry) => entry.key === key);
  if (found === undefined) throw new Error(key);
  return found;
}

describe("parseEdit", () => {
  it("reads a price in whole soʻm and sends tiyin", () => {
    expect(parseEdit(item("song_price_minor"), "20000")).toBe(2_000_000);
  });

  it("refuses a price outside 1 000 .. 1 000 000 soʻm, or not a whole number", () => {
    const price = item("song_price_minor");
    expect(parseEdit(price, "999")).toBeUndefined();
    expect(parseEdit(price, "1000001")).toBeUndefined();
    expect(parseEdit(price, "15000.5")).toBeUndefined();
    expect(parseEdit(price, "")).toBeUndefined();
    expect(parseEdit(price, "-5")).toBeUndefined();
  });

  it("bounds credits and the cap", () => {
    expect(parseEdit(item("welcome_credits"), "5")).toBe(5);
    expect(parseEdit(item("welcome_credits"), "6")).toBeUndefined();
    expect(parseEdit(item("welcome_daily_cap"), "0")).toBeUndefined();
  });

  it("treats a revert as null and a switch as a boolean", () => {
    expect(parseEdit(item("song_price_minor"), REVERT)).toBeNull();
    expect(parseEdit(item("song_sale_enabled"), false)).toBe(false);
    expect(parseEdit(item("song_sale_enabled"), "1")).toBeUndefined();
  });
});

describe("buildChanges", () => {
  it("keeps only the keys whose stored override would change", () => {
    const built = buildChanges(NOTHING_SAVED, {
      song_price_minor: "20000",
      // A revert of a key with no override changes nothing.
      welcome_credits: REVERT,
      song_sale_enabled: false,
    });
    expect(built.changes).toEqual({ song_price_minor: 2_000_000, song_sale_enabled: false });
    expect(built.invalid).toEqual([]);
  });

  it("reports an illegal value instead of sending it", () => {
    const built = buildChanges(NOTHING_SAVED, { welcome_daily_cap: "0" });
    expect(built.changes).toEqual({});
    expect(built.invalid).toEqual(["welcome_daily_cap"]);
  });

  it("sends null for a revert of a key that has an override", () => {
    const config = {
      ...NOTHING_SAVED,
      items: NOTHING_SAVED.items.map((entry) =>
        entry.key === "song_price_minor" ? { ...entry, override: 2_000_000, value: 2_000_000 } : entry,
      ),
    };
    expect(buildChanges(config, { song_price_minor: REVERT }).changes).toEqual({
      song_price_minor: null,
    });
  });
});

describe("worstCaseDailyLiabilityMinor", () => {
  it("is cap × credits × the song price", () => {
    expect(worstCaseDailyLiabilityMinor(NOTHING_SAVED)).toBe(300 * 1 * 1_500_000);
  });

  it("is unknown when the price is", () => {
    const config = {
      ...NOTHING_SAVED,
      items: NOTHING_SAVED.items.map((entry) =>
        entry.key === "song_price_minor" ? { ...entry, value: null } : entry,
      ),
    };
    expect(worstCaseDailyLiabilityMinor(config)).toBeNull();
  });
});
