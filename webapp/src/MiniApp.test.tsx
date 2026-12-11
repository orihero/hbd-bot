/**
 * The Mini App surface end to end over the platform seam (WEB_AND_MINI_APP_BUILD_PLAN §11):
 * the same screens as the website, with a Telegram platform spy in place of `window.Telegram`.
 */
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { checkoutUrlStore, draftIdStore } from "@/app/storage";
import { parseStartParam } from "@/platform/launch";
import { Checkout } from "@/features/checkout/Checkout";
import { OrderPage } from "@/features/order/OrderPage";
import { PlayerPage } from "@/features/player/Player";
import { ShareSheet } from "@/features/player/ShareSheet";
import { songFileName } from "@/features/player/SongActions";
import {
  DRAFT_ID,
  NAMEVIDEO_CATALOG,
  ORDER_ID,
  SHARE_LINK,
  SIGNED_IN,
  completeDraft,
  draft,
  fail,
  fakeApi,
  fakeEventSource,
  ok,
  order,
  payment,
  renderWithApp,
  telegramPlatform,
} from "@/test/fakes";

import { App } from "./App";

const PREPARED = { preparedMessageId: "prep-1", expiresAt: "2026-12-01T00:00:00Z", url: SHARE_LINK.url };

describe("the Mini App shell", () => {
  it("opens on the MA-1 home rather than the website's landing", async () => {
    const platform = telegramPlatform();
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("button", { name: /Tugʻilgan kun/ })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Soʻzlarini koʻrish →" })).toBeNull();
  });

  it("keeps the reader's stored language at `/`, where the website's URL would say Uzbek", async () => {
    // The Mini App opens the same `/` the website prerenders in Uzbek (SEO_AND_LLM_SEO_RESEARCH
    // §5.1 step 6): inside Telegram it is MiniAppHome, in the language the reader chose.
    window.localStorage.setItem("bayram.web.language", "ru");
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    expect(await screen.findByRole("button", { name: /День рождения/ })).toBeInTheDocument();
    expect(window.localStorage.getItem("bayram.web.language")).toBe("ru");
    expect(document.documentElement.lang).toBe("ru");
    expect(document.title).toBe("Bayram — shaxsiy qoʻshiq");
  });

  it("stays on the Mini App home for a path the website would 404", async () => {
    window.history.replaceState(null, "", "/anything");
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("button", { name: /Tugʻilgan kun/ })).toBeInTheDocument();
  });

  it("routes startapp=o_<ref> (Rahmat's return) to the order page, once per tab", async () => {
    const platform = telegramPlatform({ startParam: () => ({ kind: "order", ref: "pay_ref1" }) });
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getPayment: () => ok(payment({ ref: "pay_ref1" })) });
    render(<App platform={platform} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    await waitFor(() => expect(window.location.pathname).toBe("/o/pay_ref1"));
    await waitFor(() => expect(api.getPayment).toHaveBeenCalledWith("pay_ref1"));
  });

  it("starts the wizard for startapp=new_<occasion> when the catalog offers it", async () => {
    const created = draft({ step: "name" }, { occasion: "wedding" });
    const api = fakeApi({ createDraft: () => ok(created), getDraft: () => ok(created) });
    const platform = telegramPlatform({ startParam: () => ({ kind: "new", occasion: "wedding" }) });
    render(<App platform={platform} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    await waitFor(() =>
      expect(api.createDraft).toHaveBeenCalledWith({ occasion: "wedding", uiLanguage: "uz_latn", step: "name" }),
    );
    await waitFor(() => expect(window.location.search).toBe("?step=2"));
  });

  it("ignores startapp=new_<occasion> the catalog does not offer", async () => {
    const api = fakeApi();
    const platform = telegramPlatform({ startParam: () => ({ kind: "new", occasion: "teachers_day" }) });
    render(<App platform={platform} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("button", { name: /Tugʻilgan kun/ })).toBeInTheDocument();
    expect(api.createDraft).not.toHaveBeenCalled();
    expect(window.location.pathname).toBe("/");
  });
});

describe("New Year cards in the Mini App (NEW_YEAR_CARDS_SPEC §6.1)", () => {
  const GALLERY = "2027-yil tabriknomalari";
  const FORM = "Tabriknomaga kimning ismini yozamiz?";

  it("parses ny, ny_<style> and drops a malformed style", () => {
    expect(parseStartParam("ny")).toEqual({ kind: "newyear" });
    expect(parseStartParam("ny_s07")).toEqual({ kind: "newyear", styleId: "s07" });
    expect(parseStartParam("ny_x1")).toEqual({ kind: "newyear" });
  });

  it("opens the gallery for startapp=ny", async () => {
    const platform = telegramPlatform({ startParam: () => parseStartParam("ny") });
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: GALLERY })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/tabriknomalar");
  });

  it("preselects the card for startapp=ny_s07", async () => {
    const platform = telegramPlatform({ startParam: () => parseStartParam("ny_s07") });
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: FORM })).toBeInTheDocument();
    expect(screen.getByText("Oltin yozuv")).toBeInTheDocument();
    expect(window.location.search).toBe("?style=s07");
  });

  it("opens the gallery without preselection for startapp=ny_x1", async () => {
    const platform = telegramPlatform({ startParam: () => parseStartParam("ny_x1") });
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: GALLERY })).toBeInTheDocument();
    expect(window.location.search).toBe("");
    expect(screen.queryByRole("heading", { name: FORM })).toBeNull();
  });

  it("opens the page when launched at /tabriknomalar (the bot's web_app button)", async () => {
    window.history.replaceState(null, "", "/tabriknomalar");
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: GALLERY })).toBeInTheDocument();
  });

  it("links the home tile to the page", async () => {
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    const tile = await screen.findByRole("link", { name: /Yangi yil tabriknomalari/ });
    expect(tile).toHaveAttribute("href", "/tabriknomalar");
  });

  it("hides the home tile when listNewYearCards fails", async () => {
    const api = fakeApi({ listNewYearCards: () => fail("unavailable", 503) });
    render(<App platform={telegramPlatform()} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("button", { name: /Tugʻilgan kun/ })).toBeInTheDocument();
    await waitFor(() => expect(api.listNewYearCards).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: /Yangi yil tabriknomalari/ })).toBeNull();
  });
});

describe("New Year name videos in the Mini App (NEW_YEAR_NAME_VIDEO_SPEC §6.1)", () => {
  const GALLERY = "Yangi yil tabriklari";
  const FORM = "Videoda kimning ismi boʻladi?";

  it("parses nv, nv_<template> and drops a malformed template id", () => {
    expect(parseStartParam("nv")).toEqual({ kind: "namevideo" });
    expect(parseStartParam("nv_qorbobo")).toEqual({ kind: "namevideo", templateId: "qorbobo" });
    expect(parseStartParam("nv_yarim_tun")).toEqual({ kind: "namevideo", templateId: "yarim_tun" });
    expect(parseStartParam("nv_BAD!")).toBeNull(); // not even a valid start_param
    expect(parseStartParam("nv_BAD")).toEqual({ kind: "namevideo" });
    expect(parseStartParam("nv_9x")).toEqual({ kind: "namevideo" });
  });

  it("opens the gallery for startapp=nv", async () => {
    const platform = telegramPlatform({ startParam: () => parseStartParam("nv") });
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: GALLERY })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/yangi-yil-tabriklari");
  });

  it("preselects the template for startapp=nv_qorbobo", async () => {
    const platform = telegramPlatform({ startParam: () => parseStartParam("nv_qorbobo") });
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: FORM })).toBeInTheDocument();
    expect(screen.getByText("Qorbobo tabrigi")).toBeInTheDocument();
    expect(window.location.search).toBe("?t=qorbobo");
  });

  it("opens the page without preselection for a malformed nv_ id", async () => {
    const platform = telegramPlatform({ startParam: () => parseStartParam("nv_BAD") });
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: GALLERY })).toBeInTheDocument();
    expect(window.location.search).toBe("");
    expect(screen.queryByRole("heading", { name: FORM })).toBeNull();
  });

  it("opens the page when launched at /yangi-yil-tabriklari (the bot's web_app button)", async () => {
    window.history.replaceState(null, "", "/yangi-yil-tabriklari");
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("heading", { name: GALLERY })).toBeInTheDocument();
  });

  it("links the home tile to the page, above the cards tile", async () => {
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    const tile = await screen.findByRole("link", { name: /Yangi yil tabriklari/ });
    expect(tile).toHaveAttribute("href", "/yangi-yil-tabriklari");
    const cards = await screen.findByRole("link", { name: /Yangi yil tabriknomalari/ });
    expect(tile.compareDocumentPosition(cards) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it.each([
    ["the call fails", () => fail("video_unavailable", 503)],
    ["the switch is off", () => ok({ ...NAMEVIDEO_CATALOG, enabled: false })],
  ])("hides the home tile when %s", async (_label, list) => {
    const api = fakeApi({ listNameVideoTemplates: list });
    render(<App platform={telegramPlatform()} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    expect(await screen.findByRole("button", { name: /Tugʻilgan kun/ })).toBeInTheDocument();
    await waitFor(() => expect(api.listNameVideoTemplates).toHaveBeenCalled());
    expect(screen.queryByRole("link", { name: /Yangi yil tabriklari/ })).toBeNull();
  });
});

describe("MA-5 checkout in the Mini App", () => {
  it("opens Rahmat with openLink and moves to the order page that polls, with MainButton as the CTA", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft()),
      checkout: () =>
        ok({
          intentRef: "ref123",
          checkoutUrl: "https://rhmt.example/pay/ref123",
          amountMinor: 1500000,
          currency: "UZS",
          product: "single",
          orderPath: "/o/ref123",
          willStartSong: true,
        }),
    });
    const platform = telegramPlatform();
    renderWithApp(<Checkout />, api, platform);

    await waitFor(() => expect(platform.primary()?.disabled).toBe(false));
    expect(screen.queryByRole("button", { name: /Boshqa akkaunt/i })).toBeNull();
    platform.primary()?.onPress();

    await waitFor(() => expect(platform.openExternal).toHaveBeenCalledWith("https://rhmt.example/pay/ref123"));
    expect(window.location.pathname).toBe("/o/ref123");
    platform.back();
    expect(window.location.search).toBe("?step=4");
  });
});

describe("the order page in the Mini App", () => {
  it("asks about the payment the moment the customer comes back from Rahmat", async () => {
    const answers = [payment(), payment({ state: "paid", isPaid: true, orderId: ORDER_ID, isOrderStarted: true })];
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getPayment: () => ok(answers.shift() ?? payment()),
      getOrder: () => ok(order()),
    });
    const platform = telegramPlatform();
    renderWithApp(<OrderPage paymentRef="abc123" pollMs={60_000} />, api, platform);

    await waitFor(() => expect(api.getPayment).toHaveBeenCalledTimes(1));
    platform.resume();
    expect(await screen.findByRole("heading", { name: "Malika uchun qoʻshiq" })).toBeInTheDocument();
    expect(api.getPayment).toHaveBeenCalledTimes(2);
    expect(platform.haptic).toHaveBeenCalledWith("success");
  });
});

describe("links out of the Mini App", () => {
  it("reopens Rahmat over the app, never inside its webview, from 'back to payment'", async () => {
    checkoutUrlStore.set("abc123", "https://rhmt.example/pay/abc123");
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getPayment: () => ok(payment()) });
    const platform = telegramPlatform();
    renderWithApp(<OrderPage paymentRef="abc123" pollMs={60_000} />, api, platform);

    const back = await screen.findByRole("link", { name: "Toʻlov sahifasiga qaytish" });
    const click = new MouseEvent("click", { bubbles: true, cancelable: true, button: 0 });
    back.dispatchEvent(click);
    expect(platform.openLinkNatively).toHaveBeenCalledWith("https://rhmt.example/pay/abc123");
    expect(click.defaultPrevented).toBe(true);
  });

  it("opens the bot's chat from the MA-1 help link through Telegram", async () => {
    const platform = telegramPlatform();
    render(<App platform={platform} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    const help = await screen.findByRole("link", { name: /Yordam/ });
    fireEvent.click(help);
    expect(platform.openLinkNatively).toHaveBeenCalledWith(expect.stringMatching(/^https:\/\/t\.me\//));
  });
});

describe("MA-6 progress in the Mini App", () => {
  it("locks vertical swipes while the song renders", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getOrder: () => ok(order({ state: "processing", media: {} })) });
    const platform = telegramPlatform();
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api, platform);
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
    expect(platform.setVerticalSwipes).toHaveBeenCalledWith(false);
  });
});

describe("MA-7 player actions in the Mini App", () => {
  it("sends through Telegram's chat picker with a prepared message", async () => {
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getOrder: () => ok(order()),
      prepareShareMessage: () => ok(PREPARED),
    });
    const platform = telegramPlatform();
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api, platform);

    fireEvent.click(await screen.findByRole("button", { name: "📤 Yuborish" }));
    await waitFor(() => expect(platform.shareMessage).toHaveBeenCalledWith("prep-1"));
    expect(api.prepareShareMessage).toHaveBeenCalledWith(ORDER_ID, "uz_latn");
    expect(await screen.findByText("Yuborildi ✓")).toBeInTheDocument();
  });

  it("opens the share sheet with a reason when no public link is on yet", async () => {
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getOrder: () => ok(order()),
      prepareShareMessage: () => fail("share_unavailable", 409, { reason: "no_share_link" }),
    });
    const platform = telegramPlatform();
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api, platform);

    fireEvent.click(await screen.findByRole("button", { name: "📤 Yuborish" }));
    const dialog = await screen.findByRole("dialog", { name: "Ochiq havola" });
    expect(await within(dialog).findByText("Yuborish uchun avval ochiq havolani yoqing.")).toBeInTheDocument();
    expect(platform.shareMessage).not.toHaveBeenCalled();
  });

  it("downloads with Telegram's prompt under the recipient's file name, and shows Story only with a card", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getOrder: () => ok(order()) });
    const platform = telegramPlatform();
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api, platform);

    fireEvent.click(await screen.findByRole("button", { name: "⬇️ MP3 yuklab olish" }));
    await waitFor(() =>
      expect(platform.downloadFile).toHaveBeenCalledWith({
        url: "https://app.test/m/song.mp3?sig=1&download=1",
        fileName: "Malika-uchun.mp3",
      }),
    );
    expect(screen.queryByRole("link", { name: "⬇️ MP3 yuklab olish" })).toBeNull();
    expect(screen.queryByRole("button", { name: "📸 Hikoya" })).toBeNull();
  });

  it("posts the 9:16 card to a story when the order has one", async () => {
    const story = { url: "/m/story.png", downloadUrl: "/m/story.png?dl=1", mime: "image/png", expiresInS: 3600 };
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getOrder: () => ok(order({ media: { ...order().media, storyCard: story } })),
    });
    const platform = telegramPlatform();
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api, platform);

    fireEvent.click(await screen.findByRole("button", { name: "📸 Hikoya" }));
    expect(platform.shareToStory).toHaveBeenCalledWith({
      mediaUrl: "https://app.test/m/story.png",
      text: "Har kimning oʻz bayrami bor. @bayram_uzbot",
    });
  });

  it("'make another' is the MainButton and BackButton leads to the library", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getOrder: () => ok(order()) });
    const platform = telegramPlatform();
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api, platform);
    await screen.findByRole("heading", { name: "Malika uchun qoʻshiq" });
    expect(platform.primary()?.label).toBe("🎂 Yana bittasi");
    platform.back();
    expect(window.location.pathname).toBe("/qoshiqlarim");
  });
});

describe("the owner's share sheet in the Mini App", () => {
  it("sends the live link into Telegram, and the toggle turns it off", async () => {
    const api = fakeApi({ getShare: () => ok({ link: SHARE_LINK }), prepareShareMessage: () => ok(PREPARED) });
    const platform = telegramPlatform();
    renderWithApp(<ShareSheet orderId={ORDER_ID} onClose={() => undefined} />, api, platform);

    const dialog = await screen.findByRole("dialog", { name: "Ochiq havola" });
    const toggle = await within(dialog).findByRole("button", { name: "Ochiq havola yaratish" });
    expect(toggle).toHaveAttribute("aria-pressed", "true");
    expect(within(dialog).queryByRole("link", { name: "WhatsApp" })).toBeNull();

    fireEvent.click(within(dialog).getByRole("button", { name: "📤 Yuborish" }));
    await waitFor(() => expect(platform.shareMessage).toHaveBeenCalledWith("prep-1"));

    fireEvent.click(toggle);
    await waitFor(() => expect(api.revokeShare).toHaveBeenCalledWith(ORDER_ID));
    await waitFor(() => expect(toggle).toHaveAttribute("aria-pressed", "false"));
  });
});

describe("the website keeps its own share and download", () => {
  it("offers no Telegram send on the web player", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getOrder: () => ok(order()) });
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api);
    expect(await screen.findByRole("link", { name: "⬇️ MP3 yuklab olish" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "📤 Yuborish" })).toBeNull();
  });
});

describe("songFileName", () => {
  const t = (key: string, params?: Readonly<Record<string, string>>) =>
    key === "web.player.file_name" ? `${params?.["name"] ?? ""}-uchun` : "Bayram-qoshiq";
  it("keeps letters (ʻ included) and turns the rest into dashes", () => {
    expect(songFileName(t, "Gʻayrat aka/../")).toBe("Gʻayrat-aka-uchun.mp3");
    expect(songFileName(t, null)).toBe("Bayram-qoshiq.mp3");
    expect(songFileName(t, "///")).toBe("Bayram-qoshiq.mp3");
  });
});

describe("startapp is answered once per launch", () => {
  it("does not route a reload of the same launch again, but answers a new one", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getPayment: () => ok(payment()) });
    const first = telegramPlatform({ startParam: () => ({ kind: "order", ref: "one" }) });
    const view = render(<App platform={first} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    await waitFor(() => expect(window.location.pathname).toBe("/o/one"));
    view.unmount();

    window.history.replaceState(null, "", "/");
    const reload = render(<App platform={first} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    await screen.findByRole("button", { name: /Tugʻilgan kun/ });
    expect(window.location.pathname).toBe("/");
    reload.unmount();

    const second = telegramPlatform({ startParam: () => ({ kind: "order", ref: "two" }) });
    render(<App platform={second} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    await waitFor(() => expect(window.location.pathname).toBe("/o/two"));
  });
});
