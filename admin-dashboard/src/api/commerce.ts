/**
 * The commerce settings (DECISIONS.md D34):
 *   - GET  /api/config/commerce          every role
 *   - POST /api/config/commerce          owner, step-up `commerce.write` on `commerce`
 *   - GET  /api/config/commerce/history  every role
 *
 * Keys stay snake_case on the wire: they are the payload keys the server stores and the field
 * names its audit row records, so the panel, the history and the log spell each one once.
 */

import { z } from "zod";

import { request, type ApiResult } from "./client";
import { CONFIG_COMMERCE_HISTORY_PATH, CONFIG_COMMERCE_PATH } from "./constants";
import { reasonedRequestSchema } from "./reveal";

/** `bayram.commerce.settings.CommerceKey`, in the order the server lists them. */
export const COMMERCE_KEYS = [
  "song_price_minor",
  "song_sale_enabled",
  "postcard_price_minor",
  "postcard_sale_enabled",
  "namevideo_enabled",
  "namevideo_price_credits",
  "welcome_credits_enabled",
  "welcome_credits",
  "welcome_daily_cap",
] as const;
export const commerceKeySchema = z.enum(COMMERCE_KEYS);
export type CommerceKey = z.infer<typeof commerceKeySchema>;

export const COMMERCE_PRODUCTS = ["song", "postcard", "namevideo", "welcome"] as const;
export const commerceProductSchema = z.enum(COMMERCE_PRODUCTS);
export type CommerceProduct = z.infer<typeof commerceProductSchema>;

export const COMMERCE_KINDS = ["price_minor", "credits", "bool", "count"] as const;
export const commerceKindSchema = z.enum(COMMERCE_KINDS);
export type CommerceKind = z.infer<typeof commerceKindSchema>;

/** A setting's value: a whole number (tiyin, credits, a count) or a switch. */
export const settingValueSchema = z.union([z.boolean(), z.number().int()]);
export type SettingValue = z.infer<typeof settingValueSchema>;

/**
 * One key. `value` is what is IN FORCE, `override` what the owner saved (`null`: tracking
 * env), `envDefault` what a revert falls back to (`null`: the bot has not published it). A
 * `null` value means "unknown", never zero.
 */
export const commerceItemSchema = z.object({
  key: commerceKeySchema,
  product: commerceProductSchema,
  kind: commerceKindSchema,
  value: settingValueSchema.nullable(),
  override: settingValueSchema.nullable(),
  envDefault: settingValueSchema.nullable(),
  min: z.number().int().nullable(),
  max: z.number().int().nullable(),
  step: z.number().int().nullable(),
  isPrepared: z.boolean(),
});
export type CommerceItem = z.infer<typeof commerceItemSchema>;

export const commerceConfigSchema = z.object({
  /** The version in force; a save sends it back as `baseVersion`, and a stale one is a 409. */
  version: z.number().int().nonnegative(),
  updatedAt: z.string().nullable(),
  updatedBy: z.string().nullable(),
  ttlSeconds: z.number().int().positive(),
  currency: z.string(),
  envDefaultsKnown: z.boolean(),
  welcomeSince: z.string().nullable(),
  welcomeGrantedToday: z.number().int().nonnegative(),
  items: z.array(commerceItemSchema),
});
export type CommerceConfig = z.infer<typeof commerceConfigSchema>;

/** `changes`: a key to its new value, or to `null` to revert it to the env default. */
export const setCommerceRequestSchema = reasonedRequestSchema.extend({
  baseVersion: z.number().int().nonnegative(),
  changes: z.record(commerceKeySchema, settingValueSchema.nullable()),
});
export type SetCommerceRequest = z.infer<typeof setCommerceRequestSchema>;
export type CommerceChanges = SetCommerceRequest["changes"];

export const commerceVersionSchema = z.object({
  version: z.number().int().positive(),
  createdAt: z.string(),
  createdByUsername: z.string(),
  reasonCode: z.string(),
  reasonRef: z.string().nullable(),
  changedKeys: z.array(z.string()),
  values: z.record(z.string(), z.unknown()),
});
export type CommerceVersion = z.infer<typeof commerceVersionSchema>;

export const commerceHistorySchema = z.object({
  versions: z.array(commerceVersionSchema),
});
export type CommerceHistory = z.infer<typeof commerceHistorySchema>;

export const COMMERCE_ENDPOINT = {
  get: "GET /api/config/commerce",
  set: "POST /api/config/commerce",
  history: "GET /api/config/commerce/history",
} as const;

export const COMMERCE_HISTORY_LIMIT = 20;

/** The settings in force, read fresh from the database by the server. */
export function getCommerce(signal?: AbortSignal): Promise<ApiResult<CommerceConfig>> {
  return request({
    endpoint: COMMERCE_ENDPOINT.get,
    path: CONFIG_COMMERCE_PATH,
    schema: commerceConfigSchema,
    ...(signal === undefined ? {} : { signal }),
  });
}

/**
 * Save one version. The response is the whole view RE-READ after the commit, so the screen
 * draws what is stored rather than what was asked for.
 */
export function setCommerce(
  payload: SetCommerceRequest,
  signal?: AbortSignal,
): Promise<ApiResult<CommerceConfig>> {
  return request({
    endpoint: COMMERCE_ENDPOINT.set,
    path: CONFIG_COMMERCE_PATH,
    method: "POST",
    body: payload,
    schema: commerceConfigSchema,
    ...(signal === undefined ? {} : { signal }),
  });
}

/** The newest saves, newest first. */
export function getCommerceHistory(signal?: AbortSignal): Promise<ApiResult<CommerceHistory>> {
  return request({
    endpoint: COMMERCE_ENDPOINT.history,
    path: `${CONFIG_COMMERCE_HISTORY_PATH}?limit=${String(COMMERCE_HISTORY_LIMIT)}`,
    schema: commerceHistorySchema,
    ...(signal === undefined ? {} : { signal }),
  });
}
