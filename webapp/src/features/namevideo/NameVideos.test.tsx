/**
 * `/yangi-yil-tabriklari` (NEW_YEAR_NAME_VIDEO_SPEC §6, tests §7.5): gallery → form → rendering → result
 * on the website and in the Mini App, against fakes shaped like the §5.2–§5.6 JSON.
 */
import { act, cleanup, fireEvent, screen, waitFor, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiFailure } from "@/api/client";
import type { NameVideoPurchase } from "@/api/schemas";
import {
  NAMEVIDEO_CATALOG,
  NAMEVIDEO_ID,
  fail,
  fakeApi,
  nameVideoRender,
  ok,
  renderWithApp,
  telegramPlatform,
} from "@/test/fakes";

import { NameVideos } from "./NameVideos";
import { defaultLang, failureMessage, preparePhoto, startProblem } from "./namevideo";

const FORM_TITLE = "Videoda kimning ismi boʻladi?";
const NAME = "Ism";
const SUBMIT = "Videoni yaratish";
const RENDERING = "Video tayyorlanmoqda…";
const RESULT = "Video tayyor";
const TICKET = { id: NAMEVIDEO_ID, status: "queued", cached: false, statusPath: `/api/namevideo/renders/${NAMEVIDEO_ID}` };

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
/** The canvas the last prepared photo was drawn on. */
let drawn: { width: number; height: number } | null = null;

/**
 * jsdom decodes no images and has no canvas: stand in for `createImageBitmap` (a `width` ×
 * `height` image, or a refusal) and for the canvas JPEG encode (a blob of `jpegBytes`).
 */
function stubImageCodec({
  width = 1200,
  height = 1600,
  decodes = true,
  jpegBytes = 4096,
}: { width?: number; height?: number; decodes?: boolean; jpegBytes?: number } = {}): void {
  vi.stubGlobal(
    "createImageBitmap",
    vi.fn(() => (decodes ? Promise.resolve({ width, height, close: () => undefined }) : Promise.reject(new Error("x")))),
  );
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockImplementation(function (this: HTMLCanvasElement) {
    drawn = { width: this.width, height: this.height };
    return { drawImage: () => undefined } as unknown as CanvasRenderingContext2D;
  });
  vi.spyOn(HTMLCanvasElement.prototype, "toBlob").mockImplementation((callback: BlobCallback) => {
    callback(new Blob([new Uint8Array(jpegBytes).fill(7)], { type: "image/jpeg" }));
  });
}

beforeEach(() => {
  observers = [];
  drawn = null;
  play = vi.fn(() => Promise.resolve());
  pause = vi.fn();
  vi.spyOn(HTMLMediaElement.prototype, "play").mockImplementation(play as () => Promise<void>);
  vi.spyOn(HTMLMediaElement.prototype, "pause").mockImplementation(pause as () => void);
  vi.stubGlobal("IntersectionObserver", FakeIntersectionObserver);
});

afterEach(() => {
  cleanup(); // unmount while play/pause are still stubbed, before the spies are restored
  vi.useRealTimers();
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  window.history.replaceState(null, "", "/");
});

/** Fake the poll timers from here on; after this a test uses only {@link advance} and sync queries. */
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

async function openForm(title = "Qorbobo tabrigi"): Promise<void> {
  fireEvent.click(await screen.findByRole("button", { name: `Tanlash: ${title}` }));
  expect(await screen.findByRole("heading", { name: FORM_TITLE })).toBeInTheDocument();
}

function typeName(value: string): void {
  fireEvent.change(screen.getByRole("textbox", { name: NAME }), { target: { value } });
}

function photoFile(size?: number, type = "image/jpeg"): File {
  const file = new File([new Uint8Array(2048)], "me.jpg", { type });
  if (size !== undefined) Object.defineProperty(file, "size", { value: size });
  return file;
}

async function pickPhoto(file: File): Promise<void> {
  fireEvent.change(screen.getByTestId("namevideo-photo-input"), { target: { files: [file] } });
  // decode → encode → FileReader: a few macrotasks
  await act(async () => {
    await new Promise((resolve) => setTimeout(resolve, 20));
  });
}

describe("the name-video gallery", () => {
  it("renders every offered template, previews in the default video language, playing only while visible", async () => {
    renderWithApp(<NameVideos />);
    expect(await screen.findByRole("heading", { name: "Yangi yil tabriklari" })).toBeInTheDocument();
    const videos = screen.getAllByTestId("namevideo-preview");
    expect(videos).toHaveLength(6);
    for (const video of videos) {
      expect(video).toHaveProperty("muted", true);
      expect(video).toHaveAttribute("loop");
      expect(video).toHaveAttribute("playsinline");
      expect(video).toHaveAttribute("preload", "metadata");
      // The ATTRIBUTE, which React never sets and Safari's autoplay policy reads.
      expect(video).toHaveAttribute("muted");
      expect(video).toHaveProperty("defaultMuted", true);
    }
    // Uzbek UI → the Uzbek preview; `mahalla` has only Russian, so its Russian preview.
    expect(videos[0]).toHaveAttribute("src", "/api/namevideo/previews/qorbobo-v1-uz-1a2b3c4d.mp4");
    expect(videos[0]).toHaveAttribute("poster", "/api/namevideo/previews/qorbobo-v1-uz-1a2b3c4d.jpg");
    expect(videos[5]).toHaveAttribute("src", "/api/namevideo/previews/mahalla-v1-ru-1a2b3c4d.mp4");
    expect(screen.getAllByText("Bepul")).toHaveLength(6);
    expect(screen.getAllByText("🔊 Ismni aytadi")).toHaveLength(5); // not yarim_tun
    expect(screen.getAllByText("📷 Rasm — ixtiyoriy")).toHaveLength(5); // not chaqqon
    expect(screen.getByText("Bugun yana 1 ta bepul video")).toBeInTheDocument();

    expect(play).not.toHaveBeenCalled();
    setVisible(1);
    expect(play).toHaveBeenCalledTimes(6);
    setVisible(0.2);
    expect(pause).toHaveBeenCalled();
  });

  it("plays from a quarter visible, and on hover", async () => {
    renderWithApp(<NameVideos />);
    const [first] = await screen.findAllByTestId("namevideo-preview");
    setVisible(0.3);
    expect(play).toHaveBeenCalledTimes(6);
    setVisible(0);
    play.mockClear();
    fireEvent.mouseEnter(screen.getByRole("button", { name: "Tanlash: Qorbobo tabrigi" }));
    expect(play).toHaveBeenCalledTimes(1);
    expect(play.mock.contexts[0]).toBe(first);
  });

  it("shows ▶ when autoplay is refused, and retries on the first tap anywhere", async () => {
    const refused = Object.assign(new Error("autoplay refused"), { name: "NotAllowedError" });
    play.mockImplementation(() => Promise.reject(refused));
    renderWithApp(<NameVideos />);
    await screen.findAllByTestId("namevideo-preview");
    setVisible(1);
    expect(await screen.findAllByTestId("preview-play-hint")).toHaveLength(6);

    play.mockImplementation(() => Promise.resolve());
    play.mockClear();
    fireEvent.pointerDown(document.body);
    expect(play).toHaveBeenCalledTimes(6);
    await waitFor(() => expect(screen.queryAllByTestId("preview-play-hint")).toHaveLength(0));
    // One-shot: a second tap does not replay everything.
    fireEvent.pointerDown(document.body);
    expect(play).toHaveBeenCalledTimes(6);
  });

  it.each([
    ["the switch is off", () => ok({ ...NAMEVIDEO_CATALOG, enabled: false })],
    ["nothing is offered", () => ok({ ...NAMEVIDEO_CATALOG, templates: [] })],
    ["the call fails", () => fail("video_unavailable", 503)],
  ])("shows the unavailable copy when %s", async (_label, list) => {
    renderWithApp(<NameVideos />, fakeApi({ listNameVideoTemplates: list }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Yangi yil tabriklari hozir mavjud emas.");
    expect(screen.queryAllByTestId("namevideo-preview")).toHaveLength(0);
  });

  it("opens the form for a picked tile with a selection haptic, the preview with controls and sound", async () => {
    const platform = telegramPlatform();
    renderWithApp(<NameVideos />, fakeApi(), platform);
    await openForm();
    expect(platform.haptic).toHaveBeenCalledWith("selection");
    const preview = screen.getByTestId("namevideo-form-preview");
    expect(preview).toHaveAttribute("controls");
    expect(preview).toHaveProperty("muted", false);
    expect(screen.getByRole("textbox", { name: NAME })).toHaveAttribute("maxlength", "24");
    const group = screen.getByRole("group", { name: "Video tili" });
    expect(within(group).getByRole("button", { name: "Oʻzbekcha" })).toHaveAttribute("aria-pressed", "true");
    expect(within(group).getByRole("button", { name: "Ruscha" })).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByRole("button", { name: "📷 Rasm qoʻshish" })).toBeInTheDocument();
    expect(screen.queryByText(/darhol oʻchiriladi/)).not.toBeInTheDocument();
  });

  it("hides the language control for a one-language template", async () => {
    renderWithApp(<NameVideos />);
    await openForm("Bugʻujon");
    expect(screen.queryByRole("group", { name: "Video tili" })).toBeNull();
  });

  it("hides the photo picker for a template that takes no photo", async () => {
    renderWithApp(<NameVideos />);
    await openForm("Chaqqon elf");
    expect(screen.queryByRole("button", { name: "📷 Rasm qoʻshish" })).toBeNull();
    expect(screen.queryByTestId("namevideo-photo-input")).toBeNull();
  });

  it("preselects the template named by ?t=", async () => {
    window.history.replaceState(null, "", "/yangi-yil-tabriklari?t=qorqiz");
    renderWithApp(<NameVideos />);
    expect(await screen.findByRole("heading", { name: FORM_TITLE })).toBeInTheDocument();
    expect(screen.getByText("Qorqiz tabrigi")).toBeInTheDocument();
  });

  it.each(["BAD!", "nosuch"])("opens the gallery for ?t=%s", async (value) => {
    window.history.replaceState(null, "", `/yangi-yil-tabriklari?t=${encodeURIComponent(value)}`);
    renderWithApp(<NameVideos />);
    expect(await screen.findByRole("heading", { name: "Yangi yil tabriklari" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: FORM_TITLE })).toBeNull();
  });
});

describe("the name-video form", () => {
  it("makes no API call for an empty name", async () => {
    const { api } = renderWithApp(<NameVideos />);
    await openForm();
    typeName("   ");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Ismni yozing.");
    expect(api.startNameVideo).not.toHaveBeenCalled();
  });

  it("starts the Telegram sign-in instead of rendering when the catalogue says signInRequired", async () => {
    const api = fakeApi({
      listNameVideoTemplates: () =>
        ok({ ...NAMEVIDEO_CATALOG, signInRequired: true, remainingToday: null, resetsAt: null }),
    });
    const { platform } = renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: "Telegram orqali kirish" }));
    await waitFor(() => expect(platform.openExternal).toHaveBeenCalledWith("https://oauth.telegram.org/auth?bot_id=1"));
    expect(api.startNameVideo).not.toHaveBeenCalled();
  });

  it("submits without a photo, polls every 2 s until done and shows the video with sound and actions", async () => {
    const answers = [nameVideoRender({ status: "queued", media: null }), nameVideoRender()];
    const api = fakeApi({
      startNameVideo: () => ok(TICKET),
      getNameVideo: () => ok(answers.shift() ?? nameVideoRender()),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("  Gʻuncha ");
    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await advance(0);

    expect(screen.getByRole("heading", { name: RENDERING })).toBeInTheDocument();
    expect(api.startNameVideo).toHaveBeenCalledWith({ templateId: "qorbobo", lang: "uz", recipientName: "Gʻuncha", locale: "uz_latn" });
    expect(api.getNameVideo).toHaveBeenCalledTimes(1);
    await advance(1999);
    expect(api.getNameVideo).toHaveBeenCalledTimes(1);
    await advance(1);
    expect(api.getNameVideo).toHaveBeenCalledTimes(2);

    expect(screen.getByRole("heading", { name: RESULT })).toBeInTheDocument();
    const video = screen.getByTestId("namevideo-result-video");
    expect(video).toHaveAttribute("src", `/m/sig/namevideos/${NAMEVIDEO_ID}/video.mp4`);
    expect(video).toHaveAttribute("poster", `/m/sig/namevideos/${NAMEVIDEO_ID}/poster.jpg`);
    expect(video).toHaveAttribute("controls");
    expect(video).not.toHaveAttribute("autoplay");
    expect(video).toHaveProperty("muted", false);
    const download = screen.getByRole("link", { name: "Videoni yuklab olish" });
    expect(download).toHaveAttribute("href", `/m/sig/namevideos/${NAMEVIDEO_ID}/video.mp4?dl=1`);
    expect(download).toHaveAttribute("download", "bayram-yangi-yil-tabrik.mp4");
    // No Web Share with files in jsdom: the fallback shares the page, never the signed link.
    const whatsapp = screen.getByRole("link", { name: "WhatsApp" }).getAttribute("href") ?? "";
    expect(decodeURIComponent(whatsapp)).toContain("/yangi-yil-tabriklari");
    expect(whatsapp).not.toContain("/m/");
    const telegram = screen.getByRole("link", { name: "Telegram" }).getAttribute("href") ?? "";
    expect(telegram).not.toContain("%2Fm%2F");
    expect(api.listNameVideoTemplates).toHaveBeenCalledTimes(2); // refreshed for the remaining count
  });

  it("sends the chosen video language and switches the preview to it", async () => {
    const api = fakeApi({ startNameVideo: () => ok(TICKET), getNameVideo: () => ok(nameVideoRender()) });
    renderWithApp(<NameVideos />, api);
    await openForm();
    fireEvent.click(screen.getByRole("button", { name: "Ruscha" }));
    expect(screen.getByTestId("namevideo-form-preview")).toHaveAttribute(
      "src",
      "/api/namevideo/previews/qorbobo-v1-ru-1a2b3c4d.mp4",
    );
    typeName("Камила");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await waitFor(() =>
      expect(api.startNameVideo).toHaveBeenCalledWith({ templateId: "qorbobo", lang: "ru", recipientName: "Камила", locale: "uz_latn" }),
    );
  });

  it("re-encodes a picked photo, shows it, sends it, and can remove it", async () => {
    stubImageCodec({ width: 3200, height: 2400 });
    const api = fakeApi({ startNameVideo: () => ok(TICKET), getNameVideo: () => ok(nameVideoRender()) });
    renderWithApp(<NameVideos />, api);
    await openForm();
    await pickPhoto(photoFile());
    expect(drawn).toEqual({ width: 1600, height: 1200 }); // the long side scaled to 1600
    const thumb = screen.getByRole("img", { name: "Rasm (ixtiyoriy)" });
    expect(thumb.getAttribute("src")).toMatch(/^data:image\/jpeg;base64,/);

    fireEvent.click(screen.getByRole("button", { name: "Rasmni olib tashlash" }));
    expect(screen.queryByRole("img", { name: "Rasm (ixtiyoriy)" })).toBeNull();
    await pickPhoto(photoFile());

    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await waitFor(() => expect(api.startNameVideo).toHaveBeenCalledTimes(1));
    const [body] = api.startNameVideo.mock.calls[0] ?? [];
    expect(body?.photo?.mime).toBe("image/jpeg");
    expect(body?.photo?.data).toMatch(/^[A-Za-z0-9+/]+=*$/);
    expect(atob(body?.photo?.data ?? "")).toHaveLength(4096);
  });

  it.each([
    ["is over 20 MB", () => stubImageCodec(), photoFile(21 * 1024 * 1024), "Rasm juda katta. Kichikroq rasm tanlang."],
    ["cannot be decoded", () => stubImageCodec({ decodes: false }), photoFile(), "Bu rasmni ochib boʻlmadi. JPG, PNG yoki WEBP tanlang."],
    ["is tiny", () => stubImageCodec({ width: 120, height: 400 }), photoFile(), "Rasm juda kichik. Kattaroq rasm tanlang."],
    ["re-encodes over the server's limit", () => stubImageCodec({ jpegBytes: 6_291_457 }), photoFile(), "Rasm juda katta. Kichikroq rasm tanlang."],
  ])("refuses a photo that %s and blocks the submit", async (_label, stub, file, copy) => {
    stub();
    const api = fakeApi({ startNameVideo: () => ok(TICKET) });
    renderWithApp(<NameVideos />, api);
    await openForm();
    await pickPhoto(file);
    expect(screen.getByRole("alert")).toHaveTextContent(copy);
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(screen.getAllByRole("alert")[0]).toHaveTextContent(copy);
    expect(api.startNameVideo).not.toHaveBeenCalled();
  });

  it.each<[string, () => Promise<ApiFailure>, RegExp]>([
    [
      "video_daily_limit",
      () => fail("video_daily_limit", 429, { limit: 1, resetsAt: "2026-12-10T00:00:00Z" }),
      /^Bugungi 1 ta bepul video tugadi\. Yangisi soat \d{2}:\d{2} dan\.$/,
    ],
    ["video_queue_full", () => fail("video_queue_full", 503), /^Hozir navbatda videolar koʻp\./],
    ["video_unavailable", () => fail("video_unavailable", 503), /^Yangi yil tabriklari hozir mavjud emas\.$/],
    ["video_name_refused", () => fail("video_name_refused", 422, { reason: "link" }), /^Videoga havola yozib boʻlmaydi\.$/],
    [
      "video_photo_refused",
      () => fail("video_photo_refused", 422, { reason: "not_an_image" }),
      /^Bu rasm emas\. JPG, PNG yoki WEBP tanlang\.$/,
    ],
    ["payload_too_large", () => fail("payload_too_large", 413), /^Rasm juda katta\./],
  ])("shows the copy for %s", async (_code, start, copy) => {
    const api = fakeApi({ startNameVideo: start });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("malika.uz");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent(copy);
    expect(screen.getByRole("textbox", { name: NAME })).toHaveValue("malika.uz");
  });

  it("marks the name field invalid on video_name_refused", async () => {
    const api = fakeApi({ startNameVideo: () => fail("video_name_refused", 422, { reason: "mixed_script" }) });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malikа");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await screen.findByRole("alert");
    expect(screen.getByRole("textbox", { name: NAME })).toHaveAttribute("aria-invalid", "true");
    typeName("Malika");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("resumes polling the video already in flight on video_busy", async () => {
    const api = fakeApi({
      startNameVideo: () => fail("video_busy", 409, { id: "busy-video" }),
      getNameVideo: () => ok(nameVideoRender({ id: "busy-video", status: "rendering", media: null })),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("heading", { name: RENDERING })).toBeInTheDocument();
    expect(api.getNameVideo).toHaveBeenCalledWith("busy-video");
  });

  it.each([
    [{ code: "name", reason: "too_long_for_template" }, "Bu ism ushbu videoga sigʻmadi."],
    [{ code: "photo", reason: "expired" }, "Rasm muddati oʻtdi."],
    [{ code: "photo", reason: "no_face" }, "Bu rasmdan foydalanib boʻlmadi."],
    [{ code: "render", reason: null }, "Videoni tayyorlab boʻlmadi."],
  ])("explains a failed render %j and retries with the name kept", async (failure, copy) => {
    const api = fakeApi({
      startNameVideo: () => ok(TICKET),
      getNameVideo: () => ok(nameVideoRender({ status: "failed", failure, media: null })),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Gʻuncha");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("alert")).toHaveTextContent(copy);
    fireEvent.click(screen.getByRole("button", { name: "Qayta urinish" }));
    expect(screen.getByRole("heading", { name: FORM_TITLE })).toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: NAME })).toHaveValue("Gʻuncha");
  });

  it("keeps polling a healthy render past 300 s and shows it when it lands", async () => {
    let polls = 0;
    const api = fakeApi({
      startNameVideo: () => ok(TICKET),
      // Waited for the shared slot: still rendering at 320 s, done after.
      getNameVideo: () => {
        polls += 1;
        return ok(polls <= 161 ? nameVideoRender({ status: "rendering", media: null }) : nameVideoRender());
      },
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await advance(0);
    await advance(330_000);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.queryByRole("heading", { name: RENDERING })).toBeNull();
  });

  it("gives up after the catalogue's maxWaitS of polling and offers a retry", async () => {
    const api = fakeApi({
      listNameVideoTemplates: () => ok({ ...NAMEVIDEO_CATALOG, maxWaitS: 300 }),
      startNameVideo: () => ok(TICKET),
      getNameVideo: () => ok(nameVideoRender({ status: "queued", media: null })),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    await advance(0);
    expect(screen.getByRole("heading", { name: RENDERING })).toBeInTheDocument();
    await advance(298_000);
    expect(screen.queryByRole("alert")).toBeNull();
    await advance(4_000);
    expect(screen.getByRole("alert")).toHaveTextContent("Video juda uzoq tayyorlanmoqda. Qayta urinib koʻring.");
    fireEvent.click(screen.getByRole("button", { name: "Qayta urinish" }));
    expect(screen.getByRole("heading", { name: FORM_TITLE })).toBeInTheDocument();
  });
});

describe("sharing the finished video on the web", () => {
  it("shares the MP4 as a file where the browser can", async () => {
    const share = vi.fn(() => Promise.resolve());
    vi.stubGlobal("fetch", vi.fn(() => Promise.resolve(new Response(new Blob(["mp4"]), { status: 200 }))));
    Object.defineProperty(navigator, "canShare", { configurable: true, value: () => true });
    Object.defineProperty(navigator, "share", { configurable: true, value: share });
    try {
      const api = fakeApi({
        startNameVideo: () => ok({ ...TICKET, status: "done", cached: true }),
        getNameVideo: () => ok(nameVideoRender()),
      });
      renderWithApp(<NameVideos />, api);
      await openForm();
      typeName("Malika");
      fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
      fireEvent.click(await screen.findByRole("button", { name: "Ulashish" }));
      await waitFor(() => expect(share).toHaveBeenCalledTimes(1));
      const [data] = share.mock.calls[0] as unknown as [ShareData];
      expect(data.files?.[0]?.name).toBe("bayram-yangi-yil-tabrik.mp4");
      expect(screen.queryByRole("link", { name: "WhatsApp" })).toBeNull();
    } finally {
      Reflect.deleteProperty(navigator, "canShare");
      Reflect.deleteProperty(navigator, "share");
    }
  });
});

describe("the name-video result in the Mini App", () => {
  it("downloads through Telegram, shares to a story, sends to the chat and points to the bot when blocked", async () => {
    const answers = [nameVideoRender(), nameVideoRender({ delivery: { deliveredAt: null, error: "chat_not_found" } })];
    const api = fakeApi({
      startNameVideo: () => ok({ ...TICKET, status: "done", cached: true }),
      getNameVideo: () => ok(answers.shift() ?? nameVideoRender()),
    });
    const platform = telegramPlatform();
    renderWithApp(<NameVideos />, api, platform);
    await openForm();
    typeName("Malika");
    act(() => platform.primary()?.onPress());

    expect(await screen.findByRole("heading", { name: RESULT })).toBeInTheDocument();
    expect(platform.haptic).toHaveBeenCalledWith("success");
    expect(screen.queryByRole("link", { name: "Videoni yuklab olish" })).toBeNull();
    expect(screen.queryByRole("link", { name: "WhatsApp" })).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Videoni yuklab olish" }));
    await waitFor(() =>
      expect(platform.downloadFile).toHaveBeenCalledWith({
        url: `${window.location.origin}/m/sig/namevideos/${NAMEVIDEO_ID}/video.mp4?dl=1`,
        fileName: "bayram-yangi-yil-tabrik.mp4",
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Storyga joylash" }));
    expect(platform.shareToStory).toHaveBeenCalledWith({
      mediaUrl: `${window.location.origin}/m/sig/namevideos/${NAMEVIDEO_ID}/video.mp4`,
      text: "Yangi yil tabriklari",
    });

    fakePollTimers();
    fireEvent.click(screen.getByRole("button", { name: "Telegram chatimga yuborish" }));
    await advance(0);
    expect(api.sendNameVideoToChat).toHaveBeenCalledWith(NAMEVIDEO_ID);
    expect(screen.getByText("Yuborildi — bot bilan chatni tekshiring.")).toBeInTheDocument();
    await advance(3000);
    expect(within(screen.getByRole("alert")).getByText(/Botni oching/)).toBeInTheDocument();
  });
});

describe("the finished video survives the catalogue refresh", () => {
  it.each([
    ["the refresh fails", () => fail("video_unavailable", 503)],
    ["the switch went off meanwhile", () => ok({ ...NAMEVIDEO_CATALOG, enabled: false })],
  ])("keeps showing the video when %s", async (_label, refresh) => {
    const catalogs = [() => ok(NAMEVIDEO_CATALOG), refresh];
    const api = fakeApi({
      listNameVideoTemplates: () => (catalogs.shift() ?? refresh)(),
      startNameVideo: () => ok({ ...TICKET, status: "done", cached: true }),
      getNameVideo: () => ok(nameVideoRender()),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    expect(await screen.findByRole("heading", { name: RESULT })).toBeInTheDocument();
    await waitFor(() => expect(api.listNameVideoTemplates).toHaveBeenCalledTimes(2));
    expect(screen.getByTestId("namevideo-result-video")).toBeInTheDocument();
  });
});

describe("namevideo helpers", () => {
  it("defaults the video language from the UI language and what the template offers", () => {
    expect(defaultLang(["uz", "ru"], "ru")).toBe("ru");
    expect(defaultLang(["uz", "ru"], "uz_latn")).toBe("uz");
    expect(defaultLang(["uz", "ru"], "en")).toBe("uz");
    expect(defaultLang(["uz"], "ru")).toBe("uz");
    expect(defaultLang(["ru"], "uz_cyrl")).toBe("ru");
  });

  it("refuses an oversize file before decoding anything", async () => {
    const decode = vi.fn();
    vi.stubGlobal("createImageBitmap", decode);
    expect(await preparePhoto(photoFile(20 * 1024 * 1024 + 1), 6_291_456)).toBe("too_large");
    expect(decode).not.toHaveBeenCalled();
  });

  it("calls an image the browser cannot decode unsupported (HEIC on most browsers)", async () => {
    vi.stubGlobal("createImageBitmap", undefined);
    expect(await preparePhoto(photoFile(undefined, "image/heic"), 6_291_456)).toBe("unsupported_type");
  });

  it("maps an unknown start failure to the generic copy and a 401 to sign-in", () => {
    const t = (key: string) => key;
    const base: ApiFailure = {
      ok: false,
      code: "x",
      message: "x",
      status: 500,
      endpoint: "TEST",
      correlationId: null,
      issues: null,
      details: null,
      retryAfterS: null,
    };
    expect(startProblem(t, "uz_latn", base)).toEqual({ kind: "message", message: "web.common.error" });
    expect(startProblem(t, "uz_latn", { ...base, status: 401 })).toEqual({ kind: "sign_in" });
    expect(startProblem(t, "uz_latn", { ...base, code: "video_busy" })).toEqual({
      kind: "message",
      message: "web.namevideo.error.busy",
    });
    expect(failureMessage(t, { code: "unavailable" })).toBe("web.namevideo.error.unavailable");
    expect(failureMessage(t, null)).toBe("web.namevideo.error.failed");
  });
});

describe("a paid extra video (NEW_YEAR_NAME_VIDEO_SPEC §10.6)", () => {
  const PURCHASE = "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d";
  const PRICE = "5 000 soʻm";
  const offerDetails = {
    purchaseId: PURCHASE,
    amountMinor: 500_000,
    amount: "5 000",
    currency: "UZS",
    resetsAt: "2026-12-10T00:00:00Z",
    validUntil: "2026-12-09T13:00:00Z",
  };
  const purchase = (state: NameVideoPurchase["state"], videoId: string | null = null) =>
    ok({ id: PURCHASE, state, videoId, amountMinor: 500_000, amount: "5 000", currency: "UZS", validUntil: "x" });

  it("offers the next video for its price and opens the Rahmat page on the website", async () => {
    const api = fakeApi({
      startNameVideo: () => fail("video_payment_required", 402, offerDetails),
      payNameVideo: () =>
        ok({
          id: PURCHASE,
          state: "awaiting",
          videoId: null,
          amountMinor: 500_000,
          amount: "5 000",
          currency: "UZS",
          validUntil: "x",
          checkoutUrl: "https://checkout.rhmt.test/inv-1",
          intentRef: "ref123",
          returnPath: `/yangi-yil-tabriklari?p=${PURCHASE}`,
          devPaid: false,
        }),
    });
    const { platform } = renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));

    expect(await screen.findByRole("heading", { name: "Bugungi bepul video ishlatildi" })).toBeInTheDocument();
    expect(screen.getByText(/Keyingi video: 5\s000 soʻm/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: `${PRICE} toʻlash` }));

    await waitFor(() => expect(platform.openExternal).toHaveBeenCalledWith("https://checkout.rhmt.test/inv-1"));
    expect(api.payNameVideo).toHaveBeenCalledWith(PURCHASE);
    expect(api.getNameVideo).not.toHaveBeenCalled();
  });

  it("follows a settled payment to the render", async () => {
    const api = fakeApi({
      startNameVideo: () => fail("video_payment_required", 402, offerDetails),
      payNameVideo: () =>
        ok({
          id: PURCHASE,
          state: "paid",
          videoId: null,
          amountMinor: 500_000,
          amount: "5 000",
          currency: "UZS",
          validUntil: "x",
          checkoutUrl: null,
        }),
      getNameVideoPurchase: () => purchase("used", NAMEVIDEO_ID),
      getNameVideo: () => ok(nameVideoRender({ status: "rendering", media: null })),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    fireEvent.click(await screen.findByRole("button", { name: `${PRICE} toʻlash` }));

    expect(await screen.findByRole("heading", { name: RENDERING })).toBeInTheDocument();
    expect(api.getNameVideo).toHaveBeenCalledWith(NAMEVIDEO_ID);
  });

  it("back from paying with ?p= says a payment it could not use is kept", async () => {
    window.history.replaceState(null, "", `/yangi-yil-tabriklari?p=${PURCHASE}`);
    const api = fakeApi({ getNameVideoPurchase: () => purchase("credit") });
    renderWithApp(<NameVideos />, api);

    expect(await screen.findByRole("alert")).toHaveTextContent("keyingi videongiz allaqachon toʻlangan");
  });

  it("an offer that lapsed before it was paid asks to make the video again", async () => {
    const api = fakeApi({
      startNameVideo: () => fail("video_payment_required", 402, offerDetails),
      payNameVideo: () => fail("video_offer_expired", 410),
    });
    renderWithApp(<NameVideos />, api);
    await openForm();
    typeName("Malika");
    fireEvent.click(screen.getByRole("button", { name: SUBMIT }));
    fireEvent.click(await screen.findByRole("button", { name: `${PRICE} toʻlash` }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Bu taklifning muddati tugadi");
  });

  it("maps 402 to an offer only when the details carry a purchase", () => {
    const t = (key: string) => key;
    const failure = (details: Record<string, unknown>): ApiFailure => ({
      ok: false,
      code: "video_payment_required",
      message: "",
      status: 402,
      endpoint: "TEST",
      correlationId: null,
      issues: null,
      retryAfterS: null,
      details,
    });
    expect(startProblem(t, "uz_latn", failure(offerDetails)).kind).toBe("offer");
    expect(startProblem(t, "uz_latn", failure({ purchaseId: "x" })).kind).toBe("message");
  });
});
