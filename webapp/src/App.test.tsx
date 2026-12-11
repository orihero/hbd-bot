import { act, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { PATHS, matchRoute, navigate } from "@/app/router";
import { APP_TITLE } from "@/seo/pages";
import { DRAFT_ID, draft, fakeApi, fakeEventSource, ok, webPlatform } from "@/test/fakes";

import { App } from "./App";

describe("matchRoute", () => {
  it("maps every app path, the registry's public pages, and anything else to notFound", () => {
    expect(matchRoute("/yangi")).toEqual({ name: "wizard" });
    expect(matchRoute("/tolov/")).toEqual({ name: "checkout" });
    expect(matchRoute("/kirish")).toEqual({ name: "login" });
    expect(matchRoute("/qoshiqlarim")).toEqual({ name: "library" });
    expect(matchRoute("/o/abc_123")).toEqual({ name: "order", ref: "abc_123" });
    expect(matchRoute(`/qoshiq/${DRAFT_ID}`)).toEqual({ name: "song", orderId: DRAFT_ID });
    expect(matchRoute("/")).toMatchObject({ name: "public", route: { page: "home", language: "uz_latn" } });
    expect(matchRoute("/ru/")).toMatchObject({ name: "public", route: { path: "/ru/", language: "ru" } });
    expect(matchRoute("/ru")).toMatchObject({ name: "public", route: { path: "/ru/", language: "ru" } });
    expect(matchRoute("/uz-cyrl/")).toMatchObject({ name: "public", route: { language: "uz_cyrl" } });
    expect(matchRoute("/qoshiq/not-an-id")).toEqual({ name: "notFound" });
    expect(matchRoute("/anything")).toEqual({ name: "notFound" });
  });

  it("maps the New Year cards page, with or without a trailing slash (NEW_YEAR_CARDS_SPEC §6.1)", () => {
    expect(matchRoute("/tabriknomalar")).toEqual({ name: "newyear" });
    expect(matchRoute("/tabriknomalar/")).toEqual({ name: "newyear" });
    expect(matchRoute("/tabriknomalar/s07")).toEqual({ name: "notFound" });
  });

  it("maps the name-video page, with or without a trailing slash (NEW_YEAR_NAME_VIDEO_SPEC §6.1)", () => {
    expect(matchRoute("/yangi-yil-tabriklari")).toEqual({ name: "namevideo" });
    expect(matchRoute("/yangi-yil-tabriklari/")).toEqual({ name: "namevideo" });
    expect(matchRoute("/yangi-yil-tabriklari/qorbobo")).toEqual({ name: "notFound" });
  });

  it("keeps the retired /ismli-video path as its own route, for the redirect", () => {
    expect(matchRoute("/ismli-video")).toEqual({ name: "namevideoLegacy" });
    expect(matchRoute("/ismli-video/")).toEqual({ name: "namevideoLegacy" });
    expect(matchRoute("/ismli-video/qorbobo")).toEqual({ name: "notFound" });
  });
});

describe("the retired /ismli-video address", () => {
  it.each([
    ["?p=7d3f0c2e-1b4a-4c55-9e2d-0a1b2c3d4e5f", "a purchase coming back from paying"],
    ["?t=qorqiz", "a preselected template"],
    ["?t=qorqiz&p=abc", "both at once"],
    ["", "no query string"],
  ])("redirects to /yangi-yil-tabriklari keeping %s (%s)", async (query) => {
    window.history.replaceState(null, "", `/ismli-video${query}`);
    const before = window.history.length;
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    await waitFor(() => expect(window.location.pathname).toBe("/yangi-yil-tabriklari"));
    expect(window.location.search).toBe(query);
    // Replaced, not pushed: Back does not return to the old address.
    expect(window.history.length).toBe(before);
  });
});

describe("App", () => {
  it("carries the landing's try-it answers into the wizard as one new draft", async () => {
    const created = draft({ step: "genre" }, { occasion: "birthday", recipientName: "Malika" });
    const api = fakeApi({ createDraft: () => ok(created), getDraft: () => ok(created) });
    render(<App platform={webPlatform()} api={api} eventSource={fakeEventSource} language="uz_latn" />);

    fireEvent.change(screen.getByRole("textbox", { name: "Qoʻshiq kim uchun?" }), {
      target: { value: "Malika" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Soʻzlarini koʻrish →" }));

    await waitFor(() => expect(window.location.search).toBe("?step=3"));
    expect(api.createDraft).toHaveBeenCalledTimes(1);
    expect(api.createDraft).toHaveBeenCalledWith({
      occasion: "birthday",
      recipientName: "Malika",
      uiLanguage: "uz_latn",
      step: "genre",
    });
    expect(await screen.findByRole("heading", { name: "Qoʻshiq qanday yangrasin?" })).toBeInTheDocument();
  });

  it("links each language to its own URL on a public page (SEO_AND_LLM_SEO_RESEARCH §5.3)", async () => {
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    const russian = screen.getByRole("link", { name: "Русский" });
    expect(russian).toHaveAttribute("href", "/ru/");
    expect(screen.getByRole("link", { name: "Ўзбекча (кирилл)" })).toHaveAttribute("href", "/uz-cyrl/");
    expect(screen.getByRole("link", { name: "Oʻzbekcha (lotin)" })).toHaveAttribute("aria-current", "page");

    fireEvent.click(russian);

    await waitFor(() => expect(document.documentElement.lang).toBe("ru"));
    expect(window.location.pathname).toBe("/ru/");
    // Following the switcher is a choice, so the app routes get it too.
    expect(window.localStorage.getItem("bayram.web.language")).toBe("ru");
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Песня с именем близкого человека");
    expect(document.title).toBe("Именная песня на заказ — в подарок, на узбекском · Bayram");
  });

  it("takes a public page's language from the URL, not storage, and leaves storage alone", async () => {
    window.localStorage.setItem("bayram.web.language", "en");
    window.history.replaceState(null, "", "/uz-cyrl/");
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("куйланган қўшиқ");
    await waitFor(() => expect(document.documentElement.lang).toBe("uz-Cyrl"));
    expect(window.localStorage.getItem("bayram.web.language")).toBe("en");
    // The logo goes home in the page's language.
    expect(document.querySelector("header a")).toHaveAttribute("href", "/uz-cyrl/");
  });

  it("keeps a returning reader's language for the app routes after a public page in another", async () => {
    window.localStorage.setItem("bayram.web.language", "ru");
    window.history.replaceState(null, "", "/");
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    await waitFor(() => expect(document.documentElement.lang).toBe("uz"));

    act(() => navigate(PATHS.library));

    await waitFor(() => expect(document.documentElement.lang).toBe("ru"));
    expect(window.localStorage.getItem("bayram.web.language")).toBe("ru");
  });

  it("adopts a public page's language on a first visit, with nothing stored", async () => {
    window.localStorage.removeItem("bayram.web.language");
    window.history.replaceState(null, "", "/ru/");
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    await waitFor(() => expect(window.localStorage.getItem("bayram.web.language")).toBe("ru"));
  });

  it("stores the page's language when the reader starts a song from it", async () => {
    window.localStorage.setItem("bayram.web.language", "uz_latn");
    window.history.replaceState(null, "", "/ru/");
    const created = draft({ step: "genre" }, { occasion: "birthday", recipientName: "Malika" });
    const api = fakeApi({ createDraft: () => ok(created), getDraft: () => ok(created) });
    render(<App platform={webPlatform()} api={api} eventSource={fakeEventSource} />);
    expect(window.localStorage.getItem("bayram.web.language")).toBe("uz_latn");

    fireEvent.change(screen.getByRole("textbox", { name: "Для кого песня?" }), {
      target: { value: "Malika" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Посмотреть слова →" }));

    await waitFor(() => expect(window.localStorage.getItem("bayram.web.language")).toBe("ru"));
    await waitFor(() => expect(api.createDraft).toHaveBeenCalledWith(expect.objectContaining({ uiLanguage: "ru" })));
  });

  it("gives the legal pages their own tab title on the website", async () => {
    window.localStorage.setItem("bayram.web.language", "ru");
    window.history.replaceState(null, "", "/maxfiylik");
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    await waitFor(() => expect(document.title).toMatch(/ · Bayram$/));
    expect(document.title).not.toBe(APP_TITLE);
    expect(document.title).toBe(`${screen.getByRole("heading", { level: 1 }).textContent ?? ""} · Bayram`);
  });

  it("keeps the stored preference on an app route, where the switcher sets it", async () => {
    window.localStorage.setItem("bayram.web.language", "ru");
    window.history.replaceState(null, "", "/shartlar");
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    await waitFor(() => expect(document.documentElement.lang).toBe("ru"));

    fireEvent.click(screen.getByRole("button", { name: "English" }));

    await waitFor(() => expect(document.documentElement.lang).toBe("en"));
    expect(window.localStorage.getItem("bayram.web.language")).toBe("en");
    expect(window.location.pathname).toBe("/shartlar");
  });

  it("answers an unknown path with the 404 page, linking home in every language", () => {
    window.history.replaceState(null, "", "/tugilgan-kun-eski");
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Bu sahifa topilmadi");
    expect(screen.getByRole("link", { name: "На главную →" })).toHaveAttribute("href", "/ru/");
  });
});

describe("App seed refusal", () => {
  it("keeps a refused name in the field, on step 2, with the reason", async () => {
    const { fail } = await import("@/test/fakes");
    const created = draft({ step: "name" }, { occasion: "birthday" });
    const api = fakeApi({
      createDraft: (answers) =>
        answers.recipientName === undefined
          ? ok(created)
          : fail("draft_invalid", 422, { field: "recipientName", reason: "unresolved" }),
      getDraft: () => ok(created),
    });
    render(<App platform={webPlatform()} api={api} eventSource={fakeEventSource} language="uz_latn" />);
    fireEvent.change(screen.getByRole("textbox", { name: "Qoʻshiq kim uchun?" }), {
      target: { value: "X1" },
    });
    fireEvent.click(screen.getByRole("button", { name: "Soʻzlarini koʻrish →" }));
    await waitFor(() => expect(window.location.search).toBe("?step=2"));
    await waitFor(() => expect(api.createDraft).toHaveBeenCalledTimes(2));
    expect(await screen.findByRole("textbox", { name: "Qoʻshiq kim uchun?" })).toHaveValue("X1");
    expect(screen.getByRole("alert")).toBeInTheDocument();
  });
});
