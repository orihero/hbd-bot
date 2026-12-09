/**
 * The web API's response shapes, one zod schema per body (WEB_AND_MINI_APP_BUILD_PLAN §4.4
 * "M1 backend" parts 1–3). Each mirrors the Python dict the router returns, field for field:
 *
 * | schema               | router                                  |
 * | -------------------- | --------------------------------------- |
 * | `catalogSchema`      | `webapi/routers/catalog.py` catalog_body |
 * | `sessionSchema`      | `webapi/routers/auth.py` _session_body   |
 * | `draftSchema`        | `webapi/routers/drafts.py` draft_view    |
 * | `checkoutSchema`     | `webapi/routers/checkout.py` _answer     |
 * | `balanceSchema`      | `webapi/routers/checkout.py` balance     |
 * | `songStartedSchema`  | `webapi/routers/checkout.py` _song_started |
 * | `paymentSchema`      | `webapi/routers/payments.py`             |
 * | `orderSchema`        | `webapi/routers/orders.py` order_view    |
 * | `shareLinkSchema`    | `webapi/routers/share.py` _link_view     |
 *
 * Enumerations are open strings on purpose where the server may add a member (a new genre, a
 * new order state): a value this build does not know renders as its key, it is not a
 * SCHEMA_DRIFT that blanks the screen. Shapes are strict where the page acts on them.
 */
import { z } from "zod";

/**
 * The languages this build has copy for — the fallback list when the catalog has not loaded.
 * The schema itself is an open string: the server's SUPPORTED_LANGUAGES may grow (a new song
 * language) and a member this build does not know must not fail the catalog or a draft parse.
 */
export const LANGUAGES = ["uz_latn", "uz_cyrl", "ru", "en"] as const;
export const languageSchema = z.string().min(1);

export const catalogSchema = z.object({
  occasions: z.array(z.string()),
  genres: z.array(z.string()),
  voices: z.array(z.string()),
  languages: z.object({ ui: z.array(languageSchema), output: z.array(languageSchema) }),
  price: z.object({
    product: z.literal("single"),
    amountMinor: z.number().int().nonnegative(),
    /** Already grouped for display ("15 000"). */
    amount: z.string(),
    currency: z.string(),
    /**
     * `false` when the operator has taken the song off sale in the panel (DECISIONS.md D34):
     * no pay button, a balance can still be spent. Absent from an older server reads as `true`.
     */
    forSale: z.boolean().optional(),
  }),
  rails: z.array(z.string()),
  limits: z.object({
    recipientNameMaxChars: z.number().int().positive(),
    noteMaxChars: z.number().int().positive(),
    lyricWritesPerDraft: z.number().int().positive(),
  }),
  client: z.object({
    telegramBotUsername: z.string().nullable(),
    turnstileSiteKey: z.string().nullable(),
  }),
});
export type Catalog = z.infer<typeof catalogSchema>;

export const sessionSchema = z.object({
  isSignedIn: z.boolean(),
  telegramUserId: z.number().int().nullable(),
  csrfToken: z.string().nullable(),
  telegramBotUsername: z.string().nullable(),
  claimedDrafts: z.number().int().optional(),
  /**
   * Sign-in answers only: the welcome credits THIS sign-in granted (DECISIONS.md D34). Above 0
   * exactly once per account, so the banner it opens is one-time by construction. Absent = 0.
   */
  welcomeCredits: z.number().int().nonnegative().optional(),
});
export type Session = z.infer<typeof sessionSchema>;

export const loginStartSchema = z.object({ url: z.string().url().nullable() });

/**
 * `POST /api/auth/miniapp` (auth.py `sign_in_miniapp`): the session body plus a one-hour
 * bearer. The token is held in memory only (api/miniapp.ts) and never written to storage.
 */
export const miniAppSessionSchema = sessionSchema.extend({
  accessToken: z.string().min(1),
  tokenType: z.literal("Bearer"),
  expiresAt: z.string(),
  startParam: z.string().nullable(),
});
export type MiniAppSession = z.infer<typeof miniAppSessionSchema>;

export const lyricsSchema = z.object({
  title: z.string(),
  language: z.string(),
  sections: z.array(
    z.object({ label: z.string(), lines: z.array(z.string()), isNameHook: z.boolean() }),
  ),
});
export type Lyrics = z.infer<typeof lyricsSchema>;

/** The server's `WizardStep` values a web draft can be on. */
export const SERVER_STEPS = [
  "ui_language",
  "occasion",
  "genre",
  "vocal_gender",
  "note",
  "name",
  "name_confirm",
  "output_language",
  "lyrics",
  "confirm",
] as const;
export type ServerStep = (typeof SERVER_STEPS)[number];

export const draftSchema = z.object({
  id: z.string().uuid(),
  version: z.number().int().positive(),
  step: z.enum(SERVER_STEPS),
  expiresAt: z.string(),
  isComplete: z.boolean(),
  isOrdered: z.boolean(),
  missing: z.array(z.string()),
  answers: z.object({
    occasion: z.string().nullable(),
    genre: z.string().nullable(),
    vocalGender: z.string().nullable(),
    recipientName: z.string().nullable(),
    note: z.string().nullable(),
    outputLanguage: languageSchema.nullable(),
    uiLanguage: languageSchema,
  }),
  lyrics: lyricsSchema.nullable(),
  lyricWritesLeft: z.number().int().nonnegative(),
});
export type Draft = z.infer<typeof draftSchema>;

/** What a create or a patch may carry; an omitted field is left as it is. */
export interface DraftAnswers {
  readonly occasion?: string | null;
  readonly genre?: string | null;
  readonly vocalGender?: string | null;
  readonly recipientName?: string | null;
  readonly note?: string | null;
  readonly outputLanguage?: string | null;
  readonly uiLanguage?: string | null;
  readonly step?: ServerStep;
}

export const checkoutSchema = z.object({
  intentRef: z.string(),
  checkoutUrl: z.string().url(),
  amountMinor: z.number().int(),
  currency: z.string(),
  product: z.string(),
  orderPath: z.string().startsWith("/o/"),
  willStartSong: z.boolean(),
  /** DEV ONLY: the server settled the payment itself (BAYRAM_WEBAPI_DEV_FREE_CHECKOUT). */
  devPaid: z.boolean().optional(),
});
export type CheckoutStarted = z.infer<typeof checkoutSchema>;

/**
 * `GET /api/balance`: the signed-in account's own songs. `songs` already counts an active
 * plan's songs and any allowance that is due; `canSpend` is the bot's paywall rule
 * (not blocked and at least one song), so the screen never re-derives it.
 */
export const balanceSchema = z.object({
  songs: z.number().int(),
  planSongsLeft: z.number().int().nonnegative(),
  canSpend: z.boolean(),
});
export type Balance = z.infer<typeof balanceSchema>;

/** `POST /api/checkout/credit`: the song started from the balance, and the page to watch it on. */
export const songStartedSchema = z.object({
  orderId: z.string().uuid(),
  songPath: z.string().startsWith("/qoshiq/"),
  /** The draft's song had already been started (a retry, another tab): this is that song. */
  isReplay: z.boolean(),
});
export type SongStarted = z.infer<typeof songStartedSchema>;

export const PAYMENT_STATES = ["pending", "awaiting", "paid", "cancelled", "expired"] as const;

export const paymentSchema = z.object({
  ref: z.string(),
  state: z.enum(PAYMENT_STATES),
  isPaid: z.boolean(),
  product: z.string(),
  amountMinor: z.number().int(),
  currency: z.string(),
  validUntil: z.string(),
  orderId: z.string().nullable(),
  isOrderStarted: z.boolean(),
});
export type Payment = z.infer<typeof paymentSchema>;

const mediaSchema = z.object({
  url: z.string(),
  downloadUrl: z.string(),
  mime: z.string(),
  expiresInS: z.number(),
  durationS: z.number().optional(),
});
export type Media = z.infer<typeof mediaSchema>;

export const orderSchema = z.object({
  id: z.string().uuid(),
  state: z.string(),
  channel: z.string(),
  createdAt: z.string(),
  deliveredAt: z.string().nullable(),
  occasion: z.string(),
  genre: z.string(),
  recipientName: z.string().nullable(),
  media: z.object({
    song: mediaSchema.optional(),
    lyricCard: mediaSchema.optional(),
    /**
     * The 1080×1920 story card (MA-7 "Hikoya"). The server does not render one yet
     * (orders.py `_MEDIA_NAMES` has no such kind), so the Story action stays hidden until it
     * does; declared here so the screen needs no change when it arrives.
     */
    storyCard: mediaSchema.optional(),
  }),
  eventsPath: z.string().startsWith("/api/orders/"),
});
export type Order = z.infer<typeof orderSchema>;

export const ordersPageSchema = z.object({
  orders: z.array(orderSchema),
  next: z.string().nullable(),
});
export type OrdersPage = z.infer<typeof ordersPageSchema>;

export const shareLinkSchema = z.object({
  code: z.string(),
  url: z.string().url(),
  showLyrics: z.boolean(),
  senderDisplay: z.string().nullable(),
  expiresAt: z.string(),
  createdAt: z.string(),
  views: z.number().int(),
  plays: z.number().int(),
});
export type ShareLink = z.infer<typeof shareLinkSchema>;

export const shareStateSchema = z.object({ link: shareLinkSchema.nullable() });

/** `POST /api/orders/{id}/share/prepared` (share.py `prepare_share`), Mini App only. */
export const preparedShareSchema = z.object({
  preparedMessageId: z.string().min(1),
  expiresAt: z.string(),
  url: z.string().url(),
});
export type PreparedShare = z.infer<typeof preparedShareSchema>;

/** `event: progress` on `/api/orders/{id}/events` (orders.py `_progress_data`). */
export const progressEventSchema = z.object({
  stage: z.string().nullable(),
  status: z.string().nullable(),
  at: z.string().nullable().optional(),
  attempt: z.number().int().nullable().optional(),
  detailKey: z.string().nullable().optional(),
  errorCode: z.string().nullable().optional(),
  stepIndex: z.number().int().optional(),
  stepCount: z.number().int().optional(),
  progress: z.number().min(0).max(1).optional(),
});
export type ProgressFrame = z.infer<typeof progressEventSchema>;

/** `event: end` (orders.py `_end_data`, or the synthesised `source: "order"` end). */
export const endEventSchema = z.object({
  reason: z.string(),
  final: z.boolean(),
  messageKey: z.string().nullable(),
  source: z.string().optional(),
});
export type EndFrame = z.infer<typeof endEventSchema>;
