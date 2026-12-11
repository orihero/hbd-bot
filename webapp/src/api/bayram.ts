/**
 * Every web API call the SPA makes, typed end to end. Each function names its route template
 * (the `endpoint` a failure reports) and the schema its 2xx body must satisfy; none throws.
 *
 * Routes: WEB_AND_MINI_APP_BUILD_PLAN §2 and §4.4 "M1 backend" parts 1–3.
 */
import type { ApiClient, ApiResult } from "./client";
import {
  type Balance,
  type Catalog,
  type CheckoutStarted,
  type Draft,
  type DraftAnswers,
  type MiniAppSession,
  type Order,
  type OrdersPage,
  type Payment,
  type PreparedShare,
  type Session,
  type ShareLink,
  type SongStarted,
  balanceSchema,
  catalogSchema,
  checkoutSchema,
  draftSchema,
  loginStartSchema,
  miniAppSessionSchema,
  orderSchema,
  ordersPageSchema,
  paymentSchema,
  preparedShareSchema,
  sessionSchema,
  shareStateSchema,
  songStartedSchema,
} from "./schemas";

/** `bayram.webapi.routers.checkout.IDEMPOTENCY_HEADER`. */
export const IDEMPOTENCY_HEADER = "Idempotency-Key";

/** The Telegram Login Widget's signed result, posted as Telegram returned it. */
export type TelegramLoginFields = Readonly<Record<string, string | number>>;

export interface ShareOptions {
  readonly showLyrics: boolean;
  readonly senderDisplay: string | null;
}

export interface BayramApi {
  getCatalog(): Promise<ApiResult<Catalog>>;
  getSession(): Promise<ApiResult<Session>>;
  getLoginStart(): Promise<ApiResult<{ url: string | null }>>;
  signIn(fields: TelegramLoginFields): Promise<ApiResult<Session>>;
  /** The Mini App's exchange of `initData` for a bearer (sent with no credential). */
  signInMiniApp(initData: string): Promise<ApiResult<MiniAppSession>>;
  signOut(): Promise<ApiResult<void>>;
  createDraft(answers: DraftAnswers): Promise<ApiResult<Draft>>;
  getDraft(id: string): Promise<ApiResult<Draft>>;
  patchDraft(id: string, version: number, answers: DraftAnswers): Promise<ApiResult<Draft>>;
  writeLyrics(id: string, version: number, turnstileToken: string | null): Promise<ApiResult<Draft>>;
  checkout(draftId: string, idempotencyKey: string): Promise<ApiResult<CheckoutStarted>>;
  /** The signed-in account's own balance (401 when signed out). */
  getBalance(): Promise<ApiResult<Balance>>;
  /**
   * Start the draft's song from the balance instead of paying. Idempotent per draft: a second
   * press, another tab or a retry answers the same order. Not `useCredit`: that reads as a hook.
   */
  spendCredit(draftId: string): Promise<ApiResult<SongStarted>>;
  getPayment(ref: string): Promise<ApiResult<Payment>>;
  listOrders(before?: string): Promise<ApiResult<OrdersPage>>;
  getOrder(id: string): Promise<ApiResult<Order>>;
  getShare(orderId: string): Promise<ApiResult<{ link: ShareLink | null }>>;
  enableShare(orderId: string, options: ShareOptions): Promise<ApiResult<{ link: ShareLink | null }>>;
  revokeShare(orderId: string): Promise<ApiResult<void>>;
  /** A Telegram-prepared message carrying the live share link, for `shareMessage`. */
  prepareShareMessage(orderId: string, language: string): Promise<ApiResult<PreparedShare>>;
}

const enc = encodeURIComponent;

export function createBayramApi({ request }: ApiClient): BayramApi {
  return {
    getCatalog: () =>
      request({ endpoint: "GET /api/catalog", path: "/api/catalog", schema: catalogSchema }),
    getSession: () =>
      request({
        endpoint: "GET /api/auth/session",
        path: "/api/auth/session",
        schema: sessionSchema,
      }),
    getLoginStart: () =>
      request({
        endpoint: "GET /api/auth/telegram/start",
        path: "/api/auth/telegram/start",
        schema: loginStartSchema,
      }),
    signIn: (fields) =>
      request({
        endpoint: "POST /api/auth/telegram",
        path: "/api/auth/telegram",
        method: "POST",
        body: fields,
        schema: sessionSchema,
      }),
    signInMiniApp: (initData) =>
      request({
        endpoint: "POST /api/auth/miniapp",
        path: "/api/auth/miniapp",
        method: "POST",
        body: { initData },
        schema: miniAppSessionSchema,
      }),
    signOut: () =>
      request({ endpoint: "POST /api/auth/logout", path: "/api/auth/logout", method: "POST" }),
    createDraft: (answers) =>
      request({
        endpoint: "POST /api/drafts",
        path: "/api/drafts",
        method: "POST",
        body: answers,
        schema: draftSchema,
      }),
    getDraft: (id) =>
      request({
        endpoint: "GET /api/drafts/{id}",
        path: `/api/drafts/${enc(id)}`,
        schema: draftSchema,
      }),
    patchDraft: (id, version, answers) =>
      request({
        endpoint: "PATCH /api/drafts/{id}",
        path: `/api/drafts/${enc(id)}`,
        method: "PATCH",
        body: { ...answers, version },
        schema: draftSchema,
      }),
    writeLyrics: (id, version, turnstileToken) =>
      request({
        endpoint: "POST /api/drafts/{id}/lyrics",
        path: `/api/drafts/${enc(id)}/lyrics`,
        method: "POST",
        body: turnstileToken === null ? { version } : { version, turnstileToken },
        schema: draftSchema,
      }),
    checkout: (draftId, idempotencyKey) =>
      request({
        endpoint: "POST /api/checkout",
        path: "/api/checkout",
        method: "POST",
        body: { draftId, product: "single" },
        headers: { [IDEMPOTENCY_HEADER]: idempotencyKey },
        schema: checkoutSchema,
      }),
    getBalance: () =>
      request({ endpoint: "GET /api/balance", path: "/api/balance", schema: balanceSchema }),
    spendCredit: (draftId) =>
      request({
        endpoint: "POST /api/checkout/credit",
        path: "/api/checkout/credit",
        method: "POST",
        body: { draftId },
        schema: songStartedSchema,
      }),
    getPayment: (ref) =>
      request({
        endpoint: "GET /api/payments/{ref}",
        path: `/api/payments/${enc(ref)}`,
        schema: paymentSchema,
      }),
    listOrders: (before) =>
      request({
        endpoint: "GET /api/orders",
        path: before === undefined ? "/api/orders" : `/api/orders?before=${enc(before)}`,
        schema: ordersPageSchema,
      }),
    getOrder: (id) =>
      request({
        endpoint: "GET /api/orders/{id}",
        path: `/api/orders/${enc(id)}`,
        schema: orderSchema,
      }),
    getShare: (orderId) =>
      request({
        endpoint: "GET /api/orders/{id}/share",
        path: `/api/orders/${enc(orderId)}/share`,
        schema: shareStateSchema,
      }),
    enableShare: (orderId, options) =>
      request({
        endpoint: "POST /api/orders/{id}/share",
        path: `/api/orders/${enc(orderId)}/share`,
        method: "POST",
        body: options,
        schema: shareStateSchema,
      }),
    revokeShare: (orderId) =>
      request({
        endpoint: "DELETE /api/orders/{id}/share",
        path: `/api/orders/${enc(orderId)}/share`,
        method: "DELETE",
      }),
    prepareShareMessage: (orderId, language) =>
      request({
        endpoint: "POST /api/orders/{id}/share/prepared",
        path: `/api/orders/${enc(orderId)}/share/prepared`,
        method: "POST",
        body: { language },
        schema: preparedShareSchema,
      }),
  };
}

/** A fresh `Idempotency-Key`: 32 of `[0-9a-f]`, inside the server's 8–40 `[A-Za-z0-9_-]`. */
export function newIdempotencyKey(): string {
  return crypto.randomUUID().replace(/-/g, "");
}
