import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { matchRoute } from "@/app/router";
import { DRAFT_ID, draft, fakeApi, fakeEventSource, ok, webPlatform } from "@/test/fakes";

import { App } from "./App";

describe("matchRoute", () => {
  it("maps every M1 path, and anything else to the landing", () => {
    expect(matchRoute("/yangi")).toEqual({ name: "wizard" });
    expect(matchRoute("/tolov/")).toEqual({ name: "checkout" });
    expect(matchRoute("/kirish")).toEqual({ name: "login" });
    expect(matchRoute("/qoshiqlarim")).toEqual({ name: "library" });
    expect(matchRoute("/o/abc_123")).toEqual({ name: "order", ref: "abc_123" });
    expect(matchRoute(`/qoshiq/${DRAFT_ID}`)).toEqual({ name: "song", orderId: DRAFT_ID });
    expect(matchRoute("/qoshiq/not-an-id")).toEqual({ name: "landing" });
    expect(matchRoute("/anything")).toEqual({ name: "landing" });
  });

  it("maps the New Year cards page, with or without a trailing slash (NEW_YEAR_CARDS_SPEC §6.1)", () => {
    expect(matchRoute("/tabriknomalar")).toEqual({ name: "newyear" });
    expect(matchRoute("/tabriknomalar/")).toEqual({ name: "newyear" });
    expect(matchRoute("/tabriknomalar/s07")).toEqual({ name: "landing" });
  });

  it("maps the name-video page, with or without a trailing slash (NEW_YEAR_NAME_VIDEO_SPEC §6.1)", () => {
    expect(matchRoute("/yangi-yil")).toEqual({ name: "namevideo" });
    expect(matchRoute("/yangi-yil/")).toEqual({ name: "namevideo" });
    expect(matchRoute("/yangi-yil/qorbobo")).toEqual({ name: "landing" });
  });

  it("keeps the retired /ismli-video path as its own route, for the redirect", () => {
    expect(matchRoute("/ismli-video")).toEqual({ name: "namevideoLegacy" });
    expect(matchRoute("/ismli-video/")).toEqual({ name: "namevideoLegacy" });
    expect(matchRoute("/ismli-video/qorbobo")).toEqual({ name: "landing" });
  });
});

describe("the retired /ismli-video address", () => {
  it.each([
    ["?p=7d3f0c2e-1b4a-4c55-9e2d-0a1b2c3d4e5f", "a purchase coming back from paying"],
    ["?t=qorqiz", "a preselected template"],
    ["?t=qorqiz&p=abc", "both at once"],
    ["", "no query string"],
  ])("redirects to /yangi-yil keeping %s (%s)", async (query) => {
    window.history.replaceState(null, "", `/ismli-video${query}`);
    const before = window.history.length;
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    await waitFor(() => expect(window.location.pathname).toBe("/yangi-yil"));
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

  it("switches the interface language from the header", async () => {
    render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    fireEvent.click(screen.getByRole("button", { name: "Русский" }));
    await waitFor(() => expect(document.documentElement.lang).toBe("ru"));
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
