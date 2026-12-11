/**
 * Test doubles for the screens: a fake BayramApi whose every method is a `vi.fn`, fixtures
 * shaped exactly like the server's bodies, a scripted EventSource and a platform spy.
 */
import { render } from "@testing-library/react";
import type { ReactNode } from "react";
import { vi } from "vitest";

import type { BayramApi } from "@/api/bayram";
import type { ApiFailure, ApiResult } from "@/api/client";
import type { EventSourceFactory, EventSourceLike } from "@/api/events";
import type {
  Catalog,
  Draft,
  NameVideoCatalog,
  NameVideoRender,
  NameVideoTemplate,
  NewYearCatalog,
  NewYearRender,
  NewYearStyle,
  Order,
  Payment,
  Session,
  ShareLink,
} from "@/api/schemas";
import { AppProvider } from "@/app/AppContext";
import type { Platform } from "@/platform";

export const DRAFT_ID = "0b8f3a52-4f7e-4c1a-9d1b-2b7c9a1e5f10";
export const ORDER_ID = "6a1e2c9d-3b4f-4a8e-8c7d-1f2e3d4c5b6a";

export function ok<T>(data: T): Promise<ApiResult<T>> {
  return Promise.resolve({ ok: true, data });
}

export function fail(
  code: string,
  status: number,
  details: Record<string, unknown> | null = null,
): Promise<ApiFailure> {
  return Promise.resolve({
    ok: false,
    code,
    message: code,
    status,
    endpoint: "TEST",
    correlationId: null,
    issues: null,
    details,
    retryAfterS: null,
  });
}

export const CATALOG: Catalog = {
  occasions: ["birthday", "wedding", "anniversary", "custom"],
  genres: ["pop", "uzbek_pop", "rock"],
  voices: ["female", "male"],
  languages: { ui: ["uz_latn", "uz_cyrl", "ru", "en"], output: ["uz_latn", "uz_cyrl", "ru", "en"] },
  price: { product: "single", amountMinor: 1500000, amount: "15 000", currency: "UZS" },
  rails: ["rhmt"],
  limits: { recipientNameMaxChars: 40, noteMaxChars: 600, lyricWritesPerDraft: 5 },
  client: { telegramBotUsername: "bayram_uzbot", turnstileSiteKey: null },
  features: { newyearCards: true, nameVideos: true },
};

export const SIGNED_OUT: Session = {
  isSignedIn: false,
  telegramUserId: null,
  csrfToken: null,
  telegramBotUsername: "bayram_uzbot",
};

export const SIGNED_IN: Session = {
  isSignedIn: true,
  telegramUserId: 123456789,
  csrfToken: "csrf-token",
  telegramBotUsername: "bayram_uzbot",
};

export function draft(overrides: Partial<Draft> = {}, answers: Partial<Draft["answers"]> = {}): Draft {
  return {
    id: DRAFT_ID,
    version: 1,
    step: "occasion",
    expiresAt: "2026-12-01T00:00:00Z",
    isComplete: false,
    isOrdered: false,
    missing: [],
    lyrics: null,
    lyricWritesLeft: 5,
    ...overrides,
    answers: {
      occasion: null,
      genre: null,
      vocalGender: null,
      recipientName: null,
      note: null,
      outputLanguage: null,
      uiLanguage: "uz_latn",
      ...answers,
    },
  };
}

export const LYRICS: NonNullable<Draft["lyrics"]> = {
  title: "Malika uchun",
  language: "uz_latn",
  sections: [
    { label: "Kuplet 1", lines: ["Bugun bayram, Malika", "Quyosh kulib turibdi"], isNameHook: false },
    { label: "Naqarot", lines: ["Tugʻilgan kuning muborak, Malika!"], isNameHook: true },
  ],
};

export function completeDraft(overrides: Partial<Draft> = {}): Draft {
  return draft(
    { step: "confirm", isComplete: true, lyrics: LYRICS, lyricWritesLeft: 4, version: 5, ...overrides },
    {
      occasion: "birthday",
      recipientName: "Malika",
      genre: "pop",
      vocalGender: "female",
      outputLanguage: "uz_latn",
    },
  );
}

export function order(overrides: Partial<Order> = {}): Order {
  return {
    id: ORDER_ID,
    state: "delivered",
    channel: "web",
    createdAt: "2026-11-20T10:00:00Z",
    deliveredAt: "2026-11-20T10:04:00Z",
    occasion: "birthday",
    genre: "pop",
    recipientName: "Malika",
    media: {
      song: {
        url: "/m/song.mp3?sig=1",
        downloadUrl: "/m/song.mp3?sig=1&download=1",
        mime: "audio/mpeg",
        expiresInS: 3600,
        durationS: 150,
      },
    },
    eventsPath: `/api/orders/${ORDER_ID}/events`,
    ...overrides,
  };
}

export function payment(overrides: Partial<Payment> = {}): Payment {
  return {
    ref: "abc123",
    state: "pending",
    isPaid: false,
    product: "single",
    amountMinor: 1500000,
    currency: "UZS",
    validUntil: "2026-11-29T12:00:00Z",
    orderId: null,
    isOrderStarted: false,
    ...overrides,
  };
}

export const SHARE_LINK: ShareLink = {
  code: "k3y",
  url: "https://bayram.example/s/k3y",
  showLyrics: false,
  senderDisplay: null,
  expiresAt: "2027-01-01T00:00:00Z",
  createdAt: "2026-11-20T10:05:00Z",
  views: 3,
  plays: 2,
};

/** The 26 New Year styles in catalogue order (NEW_YEAR_CARDS_SPEC §2.2), uz_latn/en titles only. */
const NEWYEAR_STYLE_ROWS: readonly (readonly [string, string, string])[] = [
  ["s01", "Bayram dasturxoni", "Festive table"],
  ["s02", "Qishki oqshom", "Winter evening"],
  ["s03", "Retro Toshkent", "Retro Tashkent"],
  ["s04", "Oltin mushak", "Golden fireworks"],
  ["s05", "Qora va oltin", "Black and gold"],
  ["s06", "Yil almashuvi", "Year rollover"],
  ["s07", "Oltin yozuv", "Golden script"],
  ["s08", "Disko", "Disco"],
  ["s09", "Archa va mandarin", "Fir and tangerines"],
  ["s10", "2027-yil rejalari", "Plans for 2027"],
  ["s11", "1-yanvar rejasi", "January 1st plan"],
  ["s13", "2026 / 2027", "2026 / 2027"],
  ["s14", "Ayozli 2027", "Frosted 2027"],
  ["s15", "Echki yili", "Year of the Goat"],
  ["s16", "Harakatdagi yozuv", "Kinetic type"],
  ["s17", "Olovli echki", "Fire Goat"],
  ["s18", "Iliq deraza", "Cozy window"],
  ["s19", "Qirov", "Frost"],
  ["s20", "Choy ustida tilak", "Tea toast"],
  ["s21", "Shisha oʻyinchoq", "Glass ornament"],
  ["s23", "Qoʻlda chizilgan", "Hand-drawn"],
  ["s24", "Pochta markasi", "Postage stamp"],
  ["s25", "Ar-deko", "Art deco"],
  ["s27", "Bengal olovi", "Sparkler"],
  ["s28", "Qorli shar", "Snow globe"],
  ["s29", "2027 sizniki", "2027 is yours"],
];

export const NEWYEAR_STYLES: readonly NewYearStyle[] = NEWYEAR_STYLE_ROWS.map(([id, uz, en], index) => ({
  id,
  order: index + 1,
  titles: { uz_latn: uz, en },
  previewUrl: `/api/newyear/previews/${id}-v1.mp4`,
  posterUrl: `/api/newyear/previews/${id}-v1.jpg`,
}));

/** `GET /api/newyear/cards` for a signed-in caller with 3 of 5 left today (§5.2). */
export const NEWYEAR_CATALOG: NewYearCatalog = {
  enabled: true,
  free: true,
  priceCredits: 0,
  dailyLimit: 5,
  remainingToday: 3,
  resetsAt: "2026-12-08T00:00:00Z",
  signInRequired: false,
  previewVersion: 1,
  styles: [...NEWYEAR_STYLES],
};

export const CARD_ID = "3c2b1a09-8f7e-4d6c-9b5a-4e3d2c1b0a99";

/** A `GET /api/newyear/renders/{id}` body (§5.5); `done` carries media. */
export function newYearRender(overrides: Partial<NewYearRender> = {}): NewYearRender {
  return {
    id: CARD_ID,
    styleId: "s07",
    status: "done",
    failure: null,
    media: {
      video: {
        url: `/m/sig/cards/${CARD_ID}/card.mp4`,
        downloadUrl: `/m/sig/cards/${CARD_ID}/card.mp4?dl=1`,
        mime: "video/mp4",
        expiresInS: 3600,
      },
      still: {
        url: `/m/sig/cards/${CARD_ID}/card.jpg`,
        downloadUrl: `/m/sig/cards/${CARD_ID}/card.jpg?dl=1`,
        mime: "image/jpeg",
        expiresInS: 3600,
      },
      gif: null,
    },
    delivery: { deliveredAt: null, error: null },
    expiresAt: "2027-01-06T10:00:00Z",
    ...overrides,
  };
}

/** The six name-video templates (NEW_YEAR_NAME_VIDEO_SPEC §2.3) as `GET /api/namevideo/templates` lists them. */
const NAMEVIDEO_ROWS: readonly (readonly [string, string, string, readonly string[], boolean, boolean])[] = [
  ["qorbobo", "Qorbobo tabrigi", "Grandfather Frost's greeting", ["uz", "ru"], true, true],
  ["qorqiz", "Qorqiz tabrigi", "Snow Maiden's greeting", ["uz", "ru"], true, true],
  ["chaqqon", "Chaqqon elf", "The nimble elf", ["uz", "ru"], false, true],
  ["bughujon", "Bugʻujon", "Bughujon the reindeer", ["uz"], true, true],
  ["yarim_tun", "Yarim tun", "Midnight", ["uz", "ru"], true, false],
  ["mahalla", "Mahalla bayrami", "Mahalla party", ["ru"], true, true],
];

export const NAMEVIDEO_TEMPLATES: readonly NameVideoTemplate[] = NAMEVIDEO_ROWS.map(
  ([id, uz, en, languages, takesPhoto, speaksName], index) => ({
    id,
    order: index + 1,
    titles: { uz_latn: uz, en },
    languages: [...languages],
    takesPhoto,
    speaksName,
    previews: Object.fromEntries(
      languages.map((lang) => [
        lang,
        {
          videoUrl: `/api/namevideo/previews/${id}-v1-${lang}-1a2b3c4d.mp4`,
          posterUrl: `/api/namevideo/previews/${id}-v1-${lang}-1a2b3c4d.jpg`,
        },
      ]),
    ),
  }),
);

/** `GET /api/namevideo/templates` for a signed-in caller with today's one free video left (§5.2). */
export const NAMEVIDEO_CATALOG: NameVideoCatalog = {
  enabled: true,
  free: true,
  priceCredits: 0,
  dailyLimit: 1,
  remainingToday: 1,
  resetsAt: "2026-12-10T00:00:00Z",
  signInRequired: false,
  maxWaitS: 600,
  limits: {
    nameMaxChars: 24,
    photoMaxBytes: 6_291_456,
    photoTypes: ["image/jpeg", "image/png", "image/webp"],
  },
  templates: [...NAMEVIDEO_TEMPLATES],
  extraPrice: { amountMinor: 500_000, amount: "5\u00a0000", currency: "UZS" },
  paidCredits: 0,
};

export const NAMEVIDEO_ID = "7d6c5b4a-3e2f-4a1b-8c9d-0e1f2a3b4c5d";

/** A `GET /api/namevideo/renders/{id}` body (§5.5); `done` carries media. */
export function nameVideoRender(overrides: Partial<NameVideoRender> = {}): NameVideoRender {
  return {
    id: NAMEVIDEO_ID,
    templateId: "qorbobo",
    lang: "uz",
    status: "done",
    failure: null,
    media: {
      video: {
        url: `/m/sig/namevideos/${NAMEVIDEO_ID}/video.mp4`,
        downloadUrl: `/m/sig/namevideos/${NAMEVIDEO_ID}/video.mp4?dl=1`,
        mime: "video/mp4",
        expiresInS: 3600,
      },
      poster: {
        url: `/m/sig/namevideos/${NAMEVIDEO_ID}/poster.jpg`,
        downloadUrl: `/m/sig/namevideos/${NAMEVIDEO_ID}/poster.jpg?dl=1`,
        mime: "image/jpeg",
        expiresInS: 3600,
      },
      durationS: 27,
      width: 720,
      height: 1280,
    },
    delivery: { deliveredAt: null, error: null },
    expiresAt: "2026-12-16T10:00:00Z",
    ...overrides,
  };
}

export type FakeApi = { [K in keyof BayramApi]: ReturnType<typeof vi.fn<BayramApi[K]>> };

export function fakeApi(overrides: Partial<BayramApi> = {}): FakeApi {
  const never = () => new Promise<never>(() => undefined);
  const base: BayramApi = {
    getCatalog: () => ok(CATALOG),
    getSession: () => ok(SIGNED_OUT),
    getLoginStart: () => ok({ url: "https://oauth.telegram.org/auth?bot_id=1" }),
    signIn: () => ok(SIGNED_IN),
    signOut: () => ok(undefined),
    createDraft: never,
    getDraft: never,
    patchDraft: never,
    writeLyrics: never,
    checkout: never,
    getBalance: () => ok({ songs: 0, planSongsLeft: 0, canSpend: false }),
    spendCredit: never,
    getPayment: never,
    listOrders: never,
    getOrder: never,
    getShare: () => ok({ link: null }),
    enableShare: () => ok({ link: SHARE_LINK }),
    revokeShare: () => ok(undefined),
    signInMiniApp: never,
    prepareShareMessage: never,
    listNewYearCards: () => ok(NEWYEAR_CATALOG),
    startNewYearCard: never,
    getNewYearCard: never,
    sendNewYearCardToChat: () => ok({ sent: true }),
    listNameVideoTemplates: () => ok(NAMEVIDEO_CATALOG),
    startNameVideo: never,
    getNameVideo: never,
    sendNameVideoToChat: () => ok({ sent: true }),
    getNameVideoPurchase: never,
    payNameVideo: never,
    ...overrides,
  };
  const api = {} as Record<string, unknown>;
  for (const [key, impl] of Object.entries(base)) api[key] = vi.fn(impl as (...args: unknown[]) => unknown);
  return api as FakeApi;
}

export interface PlatformSpy extends Platform {
  readonly openExternal: ReturnType<typeof vi.fn<(url: string) => void>>;
  readonly openLinkNatively: ReturnType<typeof vi.fn<(url: string) => boolean>>;
}

export function webPlatform(): PlatformSpy {
  return {
    kind: "web",
    ready: () => undefined,
    colorScheme: () => "light",
    applyTheme: () => () => undefined,
    setPrimaryAction: () => undefined,
    rendersPrimaryActionNatively: () => false,
    setBackAction: () => undefined,
    initData: () => null,
    startParam: () => null,
    openExternal: vi.fn<(url: string) => void>(),
    staysOpenAfterExternal: () => false,
    openLinkNatively: vi.fn<(url: string) => boolean>(() => false),
    onResume: () => () => undefined,
    haptic: () => undefined,
    setVerticalSwipes: () => undefined,
    canShareMessage: () => false,
    shareMessage: () => Promise.resolve(false),
    canShareToStory: () => false,
    shareToStory: () => undefined,
    canDownloadFile: () => false,
    downloadFile: () => Promise.resolve(false),
  };
}

/** A Mini App platform whose every Telegram call is a spy; `resume()` fires onResume. */
export interface TelegramPlatformSpy extends PlatformSpy {
  readonly setPrimaryAction: ReturnType<typeof vi.fn<Platform["setPrimaryAction"]>>;
  readonly setBackAction: ReturnType<typeof vi.fn<Platform["setBackAction"]>>;
  readonly haptic: ReturnType<typeof vi.fn<Platform["haptic"]>>;
  readonly setVerticalSwipes: ReturnType<typeof vi.fn<Platform["setVerticalSwipes"]>>;
  readonly shareMessage: ReturnType<typeof vi.fn<Platform["shareMessage"]>>;
  readonly shareToStory: ReturnType<typeof vi.fn<Platform["shareToStory"]>>;
  readonly downloadFile: ReturnType<typeof vi.fn<Platform["downloadFile"]>>;
  /** The primary action the screen last set, or `null`. */
  primary(): Parameters<Platform["setPrimaryAction"]>[0];
  /** Press Telegram's BackButton. */
  back(): void;
  /** Bring the app back to the foreground. */
  resume(): void;
}

export function telegramPlatform(
  overrides: { readonly startParam?: Platform["startParam"] } = {},
): TelegramPlatformSpy {
  let primary: Parameters<Platform["setPrimaryAction"]>[0] = null;
  let back: (() => void) | null = null;
  const resumers = new Set<() => void>();
  return {
    ...webPlatform(),
    kind: "telegram",
    initData: () => "query_id=1&hash=abc",
    startParam: overrides.startParam ?? (() => null),
    rendersPrimaryActionNatively: () => true,
    staysOpenAfterExternal: () => true,
    openLinkNatively: vi.fn<(url: string) => boolean>(() => true),
    setPrimaryAction: vi.fn((action) => {
      primary = action;
    }),
    setBackAction: vi.fn((onBack) => {
      back = onBack;
    }),
    onResume: (listener) => {
      resumers.add(listener);
      return () => resumers.delete(listener);
    },
    haptic: vi.fn(),
    setVerticalSwipes: vi.fn(),
    canShareMessage: () => true,
    shareMessage: vi.fn(() => Promise.resolve(true)),
    canShareToStory: () => true,
    shareToStory: vi.fn(),
    canDownloadFile: () => true,
    downloadFile: vi.fn(() => Promise.resolve(true)),
    primary: () => primary,
    back: () => back?.(),
    resume: () => {
      for (const listener of resumers) listener();
    },
  };
}

/** A scripted EventSource: the test pushes frames with `emit`. */
export class FakeEventSource implements EventSourceLike {
  static last: FakeEventSource | null = null;
  readonly url: string;
  closed = false;
  onerror: ((event: Event) => void) | null = null;
  onopen: ((event: Event) => void) | null = null;
  private readonly listeners = new Map<string, ((event: MessageEvent<string>) => void)[]>();

  /** The source the screen under test opened last. */
  static latest(): FakeEventSource {
    if (FakeEventSource.last === null) throw new Error("no EventSource was opened");
    return FakeEventSource.last;
  }

  constructor(url: string) {
    this.url = url;
    FakeEventSource.last = this;
  }

  addEventListener(type: string, listener: (event: MessageEvent<string>) => void): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close(): void {
    this.closed = true;
  }

  emit(type: string, data: unknown): void {
    const event = new MessageEvent<string>(type, { data: JSON.stringify(data) });
    for (const listener of this.listeners.get(type) ?? []) listener(event);
  }
}

export const fakeEventSource: EventSourceFactory = (url) => new FakeEventSource(url);

export interface Rendered {
  readonly api: FakeApi;
  readonly platform: PlatformSpy;
}

/** Render `ui` inside the app's provider with a fake API, in Uzbek Latin. */
export function renderWithApp(ui: ReactNode, api: FakeApi = fakeApi(), platform = webPlatform()): Rendered {
  render(
    <AppProvider platform={platform} api={api} eventSource={fakeEventSource} language="uz_latn">
      {ui}
    </AppProvider>,
  );
  return { api, platform };
}
