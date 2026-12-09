import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { App } from "@/App";
import { findPublicRoute } from "@/seo/registry";
import { draft, fakeApi, fakeEventSource, ok, renderWithApp, telegramPlatform, webPlatform } from "@/test/fakes";

import { HubPage } from "./HubPage";

function route(path: string) {
  const found = findPublicRoute(path);
  if (found === null) throw new Error(`no route ${path}`);
  return found;
}

describe("HubPage (SEO_AND_LLM_SEO_RESEARCH §6.1)", () => {
  it("opens the wizard on the hub's occasion, with the day's name as the first words of the note", () => {
    const onStart = vi.fn();
    renderWithApp(<HubPage route={route("/yangi-yil")} onStart={onStart} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Yangi yil qoʻshigʻi 2027 — yaqiningiz ismi bilan");
    // The occasion is the page's: no picker.
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    fireEvent.change(screen.getByRole("textbox", { name: "Qoʻshiq kim uchun?" }), { target: { value: " Aziza " } });
    fireEvent.click(screen.getByRole("button", { name: "Soʻzlarini koʻrish →" }));
    expect(onStart).toHaveBeenCalledWith({ recipientName: "Aziza", occasion: "holiday", note: "Yangi yil." });
  });

  it("asks for the occasion on a recipient hub that has none of its own", () => {
    const onStart = vi.fn();
    renderWithApp(<HubPage route={route("/onamga")} onStart={onStart} />);
    fireEvent.change(screen.getByRole("combobox", { name: "Sabab" }), { target: { value: "anniversary" } });
    fireEvent.click(screen.getByRole("button", { name: "Soʻzlarini koʻrish →" }));
    expect(onStart).toHaveBeenCalledWith({ recipientName: "", occasion: "anniversary" });
    fireEvent.click(screen.getByRole("button", { name: "Qoʻshiq yaratish" }));
    expect(onStart).toHaveBeenLastCalledWith(null);
  });

  it("says the Telegram wall up front and offers the bot as an equal way in, tagged with the page", () => {
    renderWithApp(<HubPage route={route("/toy")} onStart={vi.fn()} />);
    expect(
      screen.getByText("Soʻzlarni koʻrish bepul. Toʻlov — Telegram orqali kirib, bank kartasi bilan."),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Telegram botda ochish" })).toHaveAttribute(
      "href",
      "https://t.me/bayram_uzbot?start=web_toy_uz",
    );
  });

  it("shows the FAQ with the price filled, and links across only to hubs in its own language", async () => {
    renderWithApp(<HubPage route={route("/en/wedding-song")} onStart={vi.fn()} />);
    expect(screen.getByRole("heading", { level: 3, name: "How much does a wedding song cost?" })).toBeInTheDocument();
    expect(await screen.findByText(/^One song is 15 000 UZS\./)).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: /Birthday song/ })[0]).toHaveAttribute("href", "/en/birthday-song");
    expect(screen.queryByRole("link", { name: /New Year/ })).not.toBeInTheDocument();
  });
});

describe("a hub in the app", () => {
  it("carries the hub's occasion and note into one new draft and stops where the note is", async () => {
    window.history.replaceState(null, "", "/ru/pesnya-na-8-marta");
    const created = draft(
      { step: "name" },
      { occasion: "holiday", recipientName: "Лола", note: "8 Марта." },
    );
    const api = fakeApi({ createDraft: () => ok(created), getDraft: () => ok(created) });
    render(<App platform={webPlatform()} api={api} eventSource={fakeEventSource} />);

    fireEvent.change(screen.getByRole("textbox", { name: "Для кого песня?" }), { target: { value: "Лола" } });
    fireEvent.click(screen.getByRole("button", { name: "Посмотреть слова →" }));

    await waitFor(() => expect(window.location.search).toBe("?step=2"));
    expect(api.createDraft).toHaveBeenCalledTimes(1);
    expect(api.createDraft).toHaveBeenCalledWith({
      occasion: "holiday",
      recipientName: "Лола",
      note: "8 Марта.",
      uiLanguage: "ru",
      step: "name",
    });
    expect(await screen.findByDisplayValue("8 Марта.")).toBeInTheDocument();
  });

  it("starts the Uzbek-language page's song in Uzbek, whatever the page's language (KEYWORD_RESEARCH_2026-12 §4 W3)", async () => {
    window.history.replaceState(null, "", "/ru/pesnya-na-uzbekskom");
    const created = draft(
      { step: "genre" },
      { occasion: "birthday", recipientName: "Лола", outputLanguage: "uz_latn" },
    );
    const api = fakeApi({ createDraft: () => ok(created), getDraft: () => ok(created) });
    render(<App platform={webPlatform()} api={api} eventSource={fakeEventSource} />);

    fireEvent.change(screen.getByRole("textbox", { name: "Для кого песня?" }), { target: { value: "Лола" } });
    fireEvent.click(screen.getByRole("button", { name: "Посмотреть слова →" }));

    await waitFor(() => expect(api.createDraft).toHaveBeenCalledTimes(1));
    expect(api.createDraft).toHaveBeenCalledWith({
      occasion: "birthday",
      recipientName: "Лола",
      outputLanguage: "uz_latn",
      uiLanguage: "ru",
      step: "genre",
    });
  });

  it("links the hubs from the website's footer, never from the Mini App's", () => {
    window.history.replaceState(null, "", "/ru/");
    const { unmount } = render(<App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />);
    const footer = document.querySelector("footer");
    expect(footer?.querySelector('a[href="/ru/pesnya-na-novyj-god"]')).not.toBeNull();
    unmount();

    window.history.replaceState(null, "", "/");
    render(<App platform={telegramPlatform()} api={fakeApi()} eventSource={fakeEventSource} language="uz_latn" />);
    expect(document.querySelector('footer a[href="/yangi-yil"]')).toBeNull();
  });
});
