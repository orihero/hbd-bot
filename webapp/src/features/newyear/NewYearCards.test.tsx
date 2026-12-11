/**
 * `/tabriknomalar` (NEW_YEAR_CARDS_SPEC §6, tests §7.4): gallery → form → rendering → result on
 * the website and in the Mini App, against fakes shaped like the §5.2–§5.6 JSON.
 */
import { act, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  CARD_ID,
  NEWYEAR_CATALOG,
  fail,
  fakeApi,
  newYearRender,
  ok,
  renderWithApp,
  telegramPlatform,
} from "@/test/fakes";

import { NewYearCards } from "./NewYearCards";

const FORM_TITLE = "Tabriknomaga kimning ismini yozamiz?";
const RECIPIENT = "Kim uchun";
const SENDER = "Kimdan (ixtiyoriy)";
const SUBMIT = "Tabriknomani yaratish";

type Observed = { callback: IntersectionObserverCallback; targets: Element[] };
let observers: Observed[] = [];

/** jsdom has no IntersectionObserver; this one lets a test say what is on screen. */
class FakeIntersectionObserver {
  private readonly entry: Observed;
  constructor(callback: IntersectionObserverCallback) {
    this.entry = { callback, targets: [] };
    observers.push(this.entry);
  }
  observe(target: Element): void {
    this.entry.targets.push(target);
  }
  unobserve(): void {}
  disconnect(): void {}
  takeRecords(): IntersectionObserverEntry[] {
    return [];
  }
}

function setVisible(ratio: number): void {
  for (const { callback, targets } of observers) {
    const entries = targets.map(
      (target) => ({ target, isIntersecting: ratio > 0, intersectionRatio: ratio }) as IntersectionObserverEntry,
    );
    act(() => callback(entries, {} as IntersectionObserver));
  }
}

let play: ReturnType<typeof vi.fn>;
let pause: ReturnType<typeof vi.fn>;

beforeEach(() => {
  observers = [];
  play = vi.fn(() => Promise.resolve());
  pause = vi.fn();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(play as () => Promise<void>);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(pause as () => void);
  vi.stubGlobal("IntersectionObserver", FakeIntersectionObserver);
});

afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});

/**
 * Fake the poll timers from here on. RTL's async helpers wait on a real `setTimeout`, so after
 * this a test uses only {@link advance} and the synchronous queries.
 */
function fakePollTimers(): void {
  vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
}

async function advance(ms: number): Promise<void> {
  await act(async () => {
    await vi.advanceTimersByTimeAsync(ms);
  });
  for (let i = 0; i < 5; i += 1) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

async function openForm(title = "Bayram dasturxoni"): Promise<void> {
  fireEvent.click(await screen.findByRole("button", { name: `Tanlash: ${title}` }));
  expect(await screen.findByRole("heading", { name: FORM_TITLE })).toBeInTheDocument();
}

function typeName(value: string, label = RECIPIENT): void {
  fireEvent.change(screen.getByRole("textbox", { name: label }), { target: { value } });
}

describe("the New Year gallery", () => {
  it("renders all 26 tiles, each playing muted only while at least half visible", async () => {
    renderWithApp(<NewYearCards />);
    expect(await screen.findByRole("heading", { name: "2027-yil tabriknomalari" })).toBeInTheDocument();
    const videos = screen.getAllByTestId("newyear-preview");
    expect(videos).toHaveLength(26);
    for (const video of videos) {
      expect(video).toHaveProperty("muted", true);
      expect(video).toHaveAttribute("loop");
      expect(video).toHaveAttribute("preload", "metadata");
      // The ATTRIBUTE, which React never sets and Safari's autoplay policy reads.
      expect(video).toHaveAttribute("muted");
      expect(video).toHaveProperty("defaultMuted", true);
      expect(video.getAttribute("poster")).toMatch(/^\/api\/newyear\/previews\/s\d\d-v1\.jpg$/);
    }
    expect(screen.getAllByText("Bepul")).toHaveLength(26);
    expect(screen.getByText("Bugun yana 3 ta bepul tabriknoma")).toBeInTheDocument();

    setVisible(1);
    expect(play).toHaveBeenCalledTimes(26);
    setVisible(0.2);
    expect(pause).toHaveBeenCalled();
  });

  it("shows the unavailable copy instead of the gallery when cards are off", async () => {
    renderWithApp(<NewYearCards />, fakeApi({ listNewYearCards: () => ok({ ...NEWYEAR_CATALOG, enabled: false }) }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Yangi yil tabriknomalari hozir mavjud emas.");
    expect(screen.queryAllByTestId("newyear-preview")).toHaveLength(0);
  });

  it("opens the form for a picked tile, with a selection haptic", async () => {
    const platform = telegramPlatform();
    renderWithApp(<NewYearCards />, fakeApi(), platform);
    await openForm();
    expect(platform.haptic).toHaveBeenCalledWith("selection");
    expect(screen.getByRole("combobox", { name: "Tabriknoma tili" })).toHaveValue("uz_latn");
  });
});

describe("the New Year form", () => {
  it("makes no API call for an empty recipient", async () => {
    const { api } = renderWithApp(<NewYearCards />);
    await openForm();
    typeName("   ");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ismni yozing.");
    expect(api.startNewYearCard).not.toHaveBeenCalled();
  });

  it("starts the Telegram sign-in instead of rendering when the catalogue says signInRequired", async () => {
    const api = fakeApi({
      listNewYearCards: () =>
        ok({ ...NEWYEAR_CATALOG, signInRequired: true, remainingToday: null, resetsAt: null }),
    });
    const { platform } = renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: "Telegram orqali kirish" }));
    await waitFor(() => expect(platform.openExternal).toHaveBeenCalledWith("https://oauth.telegram.org/auth?bot_id=1"));
    expect(api.startNewYearCard).not.toHaveBeenCalled();
  });

  it("submits, polls until done and shows the card with download and share", async () => {
    const answers = [newYearRender({ status: "queued", media: null }), newYearRender()];
    const api = fakeApi({
      startNewYearCard: () => ok({ id: CARD_ID, status: "queued", cached: false, statusPath: "/x" }),
      getNewYearCard: () => ok(answers.shift() ?? newYearRender()),
    });
    renderWithApp(<NewYearCards />, api);
    await openForm("Oltin yozuv");
    typeName("  Gʻayrat aka ");
    typeName("Aziz", SENDER);
    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await advance(0);

    expect(screen.getByRole("heading", { name: "Tabriknoma tayyorlanmoqda…" })).toBeInTheDocument();
    expect(api.startNewYearCard).toHaveBeenCalledWith({
      styleId: "s07",
      recipientName: "Gʻayrat aka",
      senderName: "Aziz",
      locale: "uz_latn",
    });
    expect(api.getNewYearCard).toHaveBeenCalledTimes(1);
    await advance(1500);
    expect(api.getNewYearCard).toHaveBeenCalledTimes(2);

    expect(screen.getByRole("heading", { name: "Tabriknoma tayyor" })).toBeInTheDocument();
    const video = screen.getByTestId("newyear-result-video");
    expect(video).toHaveAttribute("src", `/m/sig/cards/${CARD_ID}/card.mp4`);
    expect(video).toHaveAttribute("poster", `/m/sig/cards/${CARD_ID}/card.jpg`);
    const downloadVideo = screen.getByRole("link", { name: "Videoni yuklab olish" });
    expect(downloadVideo).toHaveAttribute("href", `/m/sig/cards/${CARD_ID}/card.mp4?dl=1`);
    expect(downloadVideo).toHaveAttribute("download", "bayram-yangi-yil.mp4");
    expect(screen.getByRole("link", { name: "Rasmni yuklab olish" })).toHaveAttribute(
      "download",
      "bayram-yangi-yil.jpg",
    );
    // No Web Share with files in jsdom: the fallback shares the site page, never the signed link.
    const whatsapp = screen.getByRole("link", { name: "WhatsApp" }).getAttribute("href") ?? "";
    expect(decodeURIComponent(whatsapp)).toContain("/tabriknomalar");
    expect(whatsapp).not.toContain("/m/");
    expect(screen.getByRole("link", { name: "Telegram" })).toBeInTheDocument();
  });

  it("explains the daily limit with the reset time", async () => {
    const api = fakeApi({
      startNewYearCard: () => fail("card_daily_limit", 429, { limit: 5, resetsAt: "2026-12-08T00:00:00Z" }),
    });
    renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /^Bugungi 5 ta bepul tabriknoma tugadi\. Yangilari soat \d{2}:\d{2} dan\.$/,
    );
  });

  it("shows the refusal reason under the refused name", async () => {
    const api = fakeApi({
      startNewYearCard: () => fail("card_name_refused", 422, { field: "recipientName", reason: "link" }),
    });
    renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("malika.uz");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Tabriknomaga havola yozib boʻlmaydi.");
    expect(screen.getByRole("textbox", { name: RECIPIENT })).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByRole("textbox", { name: RECIPIENT })).toHaveValue("malika.uz");
  });

  it("resumes polling the card already in flight on card_busy", async () => {
    const api = fakeApi({
      startNewYearCard: () => fail("card_busy", 409, { id: "busy-card" }),
      getNewYearCard: () => ok(newYearRender({ id: "busy-card", status: "rendering", media: null })),
    });
    renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("heading", { name: "Tabriknoma tayyorlanmoqda…" })).toBeInTheDocument();
    expect(api.getNewYearCard).toHaveBeenCalledWith("busy-card");
  });

  it("says the queue is full", async () => {
    const api = fakeApi({ startNewYearCard: () => fail("card_queue_full", 503) });
    renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Hozir navbatda tabriknomalar koʻp. Bir daqiqadan soʻng qayta urinib koʻring.",
    );
  });

  it("gives up after 120 s of polling and offers a retry", async () => {
    const api = fakeApi({
      startNewYearCard: () => ok({ id: CARD_ID, status: "queued", cached: false, statusPath: "/x" }),
      getNewYearCard: () => ok(newYearRender({ status: "queued", media: null })),
    });
    renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("Malika");
    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await advance(0);
    expect(screen.getByRole("heading", { name: "Tabriknoma tayyorlanmoqda…" })).toBeInTheDocument();
    await advance(118_000);
    expect(screen.queryByRole("alert")).toBeNull();
    await advance(3_000);
    expect(screen.getByRole("alert")).toHaveTextContent(
      "Tabriknoma juda uzoq tayyorlanmoqda. Qayta urinib koʻring.",
    );
    fireEvent.click(screen.getByRole("button", { name: "Qayta urinish" }));
    expect(screen.getByRole("heading", { name: FORM_TITLE })).toBeInTheDocument();
  });
});

describe("sharing the finished card on the web", () => {
  it("shares the MP4 as a file where the browser can", async () => {
    const share = vi.fn(() => Promise.resolve());
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(new Blob(["mp4"]), { status: 200 }))));
    Object.defineProperty(navigator, "canShare", { configurable: true, value: () => true });
    Object.defineProperty(navigator, "share", { configurable: true, value: share });
    try {
      const api = fakeApi({
        startNewYearCard: () => ok({ id: CARD_ID, status: "done", cached: true, statusPath: "/x" }),
        getNewYearCard: () => ok(newYearRender()),
      });
      renderWithApp(<NewYearCards />, api);
      await openForm();
      typeName("Malika");
      fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
      fireEvent.click(await screen.findByRole("button", { name: "Ulashish" }));
      await waitFor(() => expect(share).toHaveBeenCalledTimes(1));
      const [data] = share.mock.calls[0] as unknown as [ShareData];
      expect(data.files?.[0]?.name).toBe("bayram-yangi-yil.mp4");
      expect(screen.queryByRole("link", { name: "WhatsApp" })).toBeNull();
    } finally {
      Reflect.deleteProperty(navigator, "canShare");
      Reflect.deleteProperty(navigator, "share");
    }
  });
});

describe("the New Year result in the Mini App", () => {
  it("downloads through Telegram, sends to the chat and points to the bot when it is blocked", async () => {
    const answers = [newYearRender(), newYearRender({ delivery: { deliveredAt: null, error: "blocked" } })];
    const api = fakeApi({
      startNewYearCard: () => ok({ id: CARD_ID, status: "done", cached: true, statusPath: "/x" }),
      getNewYearCard: () => ok(answers.shift() ?? newYearRender()),
    });
    const platform = telegramPlatform();
    renderWithApp(<NewYearCards />, api, platform);
    await openForm();
    typeName("Malika");
    act(() => platform.primary()?.onPress());

    expect(await screen.findByRole("heading", { name: "Tabriknoma tayyor" })).toBeInTheDocument();
    expect(platform.haptic).toHaveBeenCalledWith("success");
    expect(screen.queryByRole("link", { name: "Videoni yuklab olish" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Videoni yuklab olish" }));
    await waitFor(() =>
      expect(platform.downloadFile).toHaveBeenCalledWith({
        url: `${window.location.origin}/m/sig/cards/${CARD_ID}/card.mp4?dl=1`,
        fileName: "bayram-yangi-yil.mp4",
      }),
    );

    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: "Telegram chatimga yuborish" }));
    await advance(0);
    expect(api.sendNewYearCardToChat).toHaveBeenCalledWith(CARD_ID);
    expect(screen.getByText("Yuborildi — bot bilan chatni tekshiring.")).toBeInTheDocument();
    await advance(3000);
    const alert = screen.getByRole("alert");
    expect(within(alert).getByText(/Botni oching/)).toBeInTheDocument();
  });
});

describe("the finished card survives the catalogue refresh", () => {
  it.each([
    ["the refresh fails", () => fail("card_unavailable", 503)],
    ["the switch went off meanwhile", () => ok({ ...NEWYEAR_CATALOG, enabled: false })],
  ])("keeps showing the card when %s", async (_label, refresh) => {
    const catalogs = [() => ok(NEWYEAR_CATALOG), refresh];
    const api = fakeApi({
      listNewYearCards: () => (catalogs.shift() ?? refresh)(),
      startNewYearCard: () => ok({ id: CARD_ID, status: "done", cached: true, statusPath: "/x" }),
      getNewYearCard: () => ok(newYearRender()),
    });
    renderWithApp(<NewYearCards />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));

    expect(await screen.findByRole("heading", { name: "Tabriknoma tayyor" })).toBeInTheDocument();
    await waitFor(() => expect(api.listNewYearCards).toHaveBeenCalledTimes(2));
    expect(screen.getByRole("heading", { name: "Tabriknoma tayyor" })).toBeInTheDocument();
    expect(screen.getByTestId("newyear-result-video")).toBeInTheDocument();
  });
});
