/** A commerce view as the server answers it with nothing saved: every key at its default. */

import type { CommerceConfig, CommerceItem } from "@/api/commerce";

function item(partial: Partial<CommerceItem> & Pick<CommerceItem, "key" | "product" | "kind">): CommerceItem {
  return {
    value: null,
    override: null,
    envDefault: null,
    min: null,
    max: null,
    step: null,
    isPrepared: false,
    ...partial,
  };
}

export const NOTHING_SAVED: CommerceConfig = {
  version: 0,
  updatedAt: null,
  updatedBy: null,
  ttlSeconds: 10,
  currency: "UZS",
  envDefaultsKnown: true,
  welcomeSince: null,
  welcomeGrantedToday: 0,
  items: [
    item({
      key: "song_price_minor",
      product: "song",
      kind: "price_minor",
      value: 1_500_000,
      envDefault: 1_500_000,
      min: 100_000,
      max: 100_000_000,
      step: 100,
    }),
    item({ key: "song_sale_enabled", product: "song", kind: "bool", value: true, envDefault: true }),
    item({
      key: "postcard_price_minor",
      product: "postcard",
      kind: "price_minor",
      value: 1_500_000,
      envDefault: 1_500_000,
      min: 100_000,
      max: 100_000_000,
      step: 100,
      isPrepared: true,
    }),
    item({
      key: "postcard_sale_enabled",
      product: "postcard",
      kind: "bool",
      value: false,
      envDefault: false,
      isPrepared: true,
    }),
    item({
      key: "namevideo_enabled",
      product: "namevideo",
      kind: "bool",
      value: false,
      envDefault: false,
      isPrepared: true,
    }),
    item({
      key: "namevideo_price_credits",
      product: "namevideo",
      kind: "credits",
      value: 0,
      envDefault: 0,
      min: 0,
      max: 5,
      isPrepared: true,
    }),
    item({
      key: "welcome_credits_enabled",
      product: "welcome",
      kind: "bool",
      value: false,
      envDefault: false,
    }),
    item({
      key: "welcome_credits",
      product: "welcome",
      kind: "credits",
      value: 1,
      envDefault: 1,
      min: 0,
      max: 5,
    }),
    item({
      key: "welcome_daily_cap",
      product: "welcome",
      kind: "count",
      value: 300,
      envDefault: 300,
      min: 1,
      max: 10_000,
    }),
  ],
};
