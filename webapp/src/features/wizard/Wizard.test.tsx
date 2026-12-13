import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { draftIdStore } from "@/app/storage";
import {
  DRAFT_ID,
  LYRICS,
  SIGNED_IN,
  completeDraft,
  draft,
  fail,
  fakeApi,
  ok,
  renderWithApp,
} from "@/test/fakes";

import { LyricsStep, highlightName, visibleSections } from "./LyricsStep";
import { Wizard, furthestStep, stepFromSearch } from "./Wizard";

function at(path: string) {
  window.history.replaceState(null, "", path);
}

function primary(name: RegExp | string) {
  return screen.getByRole("button", { name });
}

describe("wizard routing helpers", () => {
  it("reads only steps 1-4 from the URL", () => {
    expect(stepFromSearch(new URLSearchParams("step=3"))).toBe(3);
    expect(stepFromSearch(new URLSearchParams("step=9"))).toBe(1);
    expect(stepFromSearch(new URLSearchParams(""))).toBe(1);
  });

  it("knows how far a draft can be shown", () => {
    expect(furthestStep(null)).toBe(1);
    expect(furthestStep(draft({}, { occasion: "birthday" }))).toBe(2);
    expect(furthestStep(draft({}, { occasion: "birthday", recipientName: "Ali" }))).toBe(3);
    expect(furthestStep(completeDraft())).toBe(4);
  });
});

describe("Wizard (W-2)", () => {
  it("step 1 creates the draft with the chosen occasion and moves to step 2", async () => {
    at("/yangi?step=1");
    const created = draft({ step: "name" }, { occasion: "wedding" });
    const api = fakeApi({ createDraft: () => ok(created), getDraft: () => ok(created) });
    renderWithApp(<Wizard />, api);

    const group = screen.getByRole("group", { name: "Nimani nishonlayapmiz?" });
    const wedding = within(group).getByRole("button", { name: /Toʻy|wedding/i });
    fireEvent.click(wedding);
    expect(wedding).toHaveAttribute("aria-pressed", "true");
    fireEvent.click(primary("Davom etish"));

    await waitFor(() => expect(window.location.search).toBe("?step=2"));
    expect(api.createDraft).toHaveBeenCalledWith({ occasion: "wedding", uiLanguage: "uz_latn", step: "name" });
    expect(draftIdStore.get()).toBe(DRAFT_ID);
    expect(await screen.findByRole("textbox", { name: "Qoʻshiq kim uchun?" })).toBeInTheDocument();
  });

  it("asks for an occasion before moving on, marking the group, and clears it once one is picked", () => {
    at("/yangi");
    renderWithApp(<Wizard />);
    fireEvent.click(primary("Davom etish"));
    expect(screen.getByRole("alert")).toHaveTextContent("Avval sababni tanlang.");
    const group = screen.getByRole("group", { name: "Nimani nishonlayapmiz?" });
    expect(group).toHaveAttribute("data-missing", "true");

    fireEvent.click(within(group).getByRole("button", { name: /Toʻy|wedding/i }));
    expect(group).toHaveAttribute("data-missing", "false");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("moves on with ONE press: the step it saved is not sent back by the stale draft", async () => {
    // Owner report 2026-12-02: every step needed two presses. The URL went to the next step
    // while the old draft was still in state, and the "ahead of the draft" guard undid it.
    at("/yangi?step=2");
    draftIdStore.set(DRAFT_ID);
    const before = draft({ version: 2, step: "name" }, { occasion: "birthday" });
    const after = draft({ version: 3, step: "genre" }, { occasion: "birthday", recipientName: "Malika" });
    const api = fakeApi({ getDraft: () => ok(before), patchDraft: () => ok(after) });
    renderWithApp(<Wizard />, api);

    fireEvent.change(await screen.findByRole("textbox", { name: "Qoʻshiq kim uchun?" }), {
      target: { value: "Malika" },
    });
    fireEvent.click(primary("Davom etish"));

    expect(await screen.findByRole("group", { name: "Qoʻshiq qanday yangrasin?" })).toBeInTheDocument();
    // Let every pending effect run: the page must still be on step 3.
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(window.location.search).toBe("?step=3");
    expect(screen.getByRole("group", { name: "Qoʻshiq qanday yangrasin?" })).toBeInTheDocument();
    expect(api.patchDraft).toHaveBeenCalledTimes(1);
  });

  it("names each missing part of step 3 on its own, and clears each as it is chosen", async () => {
    at("/yangi?step=3");
    draftIdStore.set(DRAFT_ID);
    const before = draft({ version: 3, step: "genre" }, { occasion: "birthday", recipientName: "Malika" });
    const api = fakeApi({ getDraft: () => ok(before) });
    renderWithApp(<Wizard />, api);

    const genres = await screen.findByRole("group", { name: "Qoʻshiq qanday yangrasin?" });
    const voices = screen.getByRole("group", { name: "Kim kuylasin?" });
    fireEvent.click(primary("✍️ Soʻzlarni yozish"));

    const alerts = screen.getAllByRole("alert").map((alert) => alert.textContent);
    expect(alerts).toEqual(["Uslubni tanlang.", "Ovozni tanlang."]);
    expect(genres).toHaveAttribute("data-missing", "true");
    expect(voices).toHaveAttribute("data-missing", "true");
    expect(api.patchDraft).not.toHaveBeenCalled();

    fireEvent.click(within(genres).getByRole("button", { name: /Pop/ }));
    expect(genres).toHaveAttribute("data-missing", "false");
    expect(screen.getAllByRole("alert").map((alert) => alert.textContent)).toEqual(["Ovozni tanlang."]);
  });

  it("step 2 patches name and note at the version it read, and shows the server's refusal inline", async () => {
    at("/yangi?step=2");
    draftIdStore.set(DRAFT_ID);
    const current = draft({ version: 2, step: "name" }, { occasion: "birthday" });
    const api = fakeApi({
      getDraft: () => ok(current),
      patchDraft: () =>
        fail("draft_invalid", 422, {
          field: "recipientName",
          reason: "too_long",
          messageKey: "wizard.name.too_long",
          limit: 40,
        }),
    });
    renderWithApp(<Wizard />, api);

    const name = await screen.findByRole("textbox", { name: "Qoʻshiq kim uchun?" });
    // An empty name does not continue — but the press says why instead of doing nothing.
    expect(primary("Davom etish")).not.toHaveAttribute("aria-disabled", "true");
    fireEvent.click(primary("Davom etish"));
    expect(screen.getByRole("alert")).toHaveTextContent("Ismni yozing.");
    expect(name).toHaveAttribute("data-missing", "true");
    expect(name).toHaveAttribute("aria-invalid", "true");
    expect(api.patchDraft).not.toHaveBeenCalled();
    fireEvent.change(name, { target: { value: "Malika" } });
    fireEvent.change(screen.getByRole("textbox", { name: /Malika/ }), {
      target: { value: "U gullarni yaxshi koʻradi" },
    });
    fireEvent.click(primary("Davom etish"));

    await waitFor(() =>
      expect(api.patchDraft).toHaveBeenCalledWith(DRAFT_ID, 2, {
        recipientName: "Malika",
        note: "U gullarni yaxshi koʻradi",
        step: "genre",
      }),
    );
    const error = await screen.findByRole("alert");
    expect(error.textContent).toMatch(/40/);
    expect(name).toHaveAttribute("aria-invalid", "true");
    expect(window.location.search).toBe("?step=2");
  });

  it("sends a URL that is ahead of the draft back to the step it can show", async () => {
    at("/yangi?step=4");
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({ getDraft: () => ok(draft({ step: "name" }, { occasion: "birthday" })) });
    renderWithApp(<Wizard />, api);
    await waitFor(() => expect(window.location.search).toBe("?step=2"));
  });

  it("step 3 saves the sound, writes the lyric once and shows it with the name marked; approving opens checkout", async () => {
    at("/yangi?step=3");
    draftIdStore.set(DRAFT_ID);
    const before = draft({ version: 3, step: "genre" }, { occasion: "birthday", recipientName: "Malika" });
    const saved = draft(
      { version: 4, step: "lyrics" },
      { occasion: "birthday", recipientName: "Malika", genre: "pop", vocalGender: "female", outputLanguage: "uz_latn" },
    );
    const written = completeDraft({ step: "lyrics", version: 5 });
    const confirmed = completeDraft({ step: "confirm", version: 6 });
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(before),
      patchDraft: (_id, _version, answers) => ok(answers.step === "confirm" ? confirmed : saved),
      writeLyrics: () => ok(written),
    });
    renderWithApp(<Wizard />, api);

    const genres = await screen.findByRole("group", { name: "Qoʻshiq qanday yangrasin?" });
    fireEvent.click(within(genres).getByRole("button", { name: /Pop/ }));
    fireEvent.click(within(screen.getByRole("group", { name: "Kim kuylasin?" })).getByRole("button", { name: /Ayol ovozi/ }));
    fireEvent.click(primary("✍️ Soʻzlarni yozish"));

    await waitFor(() => expect(api.writeLyrics).toHaveBeenCalledTimes(1));
    expect(api.patchDraft).toHaveBeenCalledWith(DRAFT_ID, 3, {
      genre: "pop",
      vocalGender: "female",
      outputLanguage: "uz_latn",
      step: "lyrics",
    });
    // Signed in: no Turnstile token is needed.
    expect(api.writeLyrics).toHaveBeenCalledWith(DRAFT_ID, 4, null);
    expect(await screen.findByRole("heading", { name: "«Malika uchun»" })).toBeInTheDocument();
    expect(screen.getAllByText("Malika", { selector: "mark" }).length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: /Boshqa matn yozilsin/ })).toHaveTextContent("Yana 4 ta urinish");

    fireEvent.click(primary("✅ Shu matn qolsin"));
    await waitFor(() => expect(window.location.pathname).toBe("/tolov"));
    expect(api.patchDraft).toHaveBeenLastCalledWith(DRAFT_ID, 5, { step: "confirm" });
  });

  it("explains a failed lyric write and re-reads the draft, whose version moved", async () => {
    at("/yangi?step=4");
    draftIdStore.set(DRAFT_ID);
    const ready = completeDraft({ step: "lyrics", lyrics: null, lyricWritesLeft: 3 });
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(ready),
      writeLyrics: () => fail("lyrics_failed", 502, { version: 6 }),
    });
    renderWithApp(<Wizard />, api);

    fireEvent.click(await screen.findByRole("button", { name: "✍️ Soʻzlarni yozish" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Bu safar soʻzlar chiqmadi");
    await waitFor(() => expect(api.getDraft).toHaveBeenCalledTimes(2));
  });
});

describe("LyricsStep", () => {
  it("marks every occurrence of the name, whatever its case", () => {
    const parts = highlightName("malika, Malika!", "Malika");
    expect(Array.isArray(parts)).toBe(true);
    expect(highlightName("no name here", "Malika")).toBe("no name here");
    expect(highlightName("a.b", ".")).not.toBe("a.b");
  });

  it("hides the intro and the outro and shows the rest in one card", () => {
    const withEnds = {
      ...LYRICS,
      sections: [
        { label: "intro", lines: ["Kirish satri"], isNameHook: false },
        ...LYRICS.sections,
        { label: "outro", lines: ["Yakun satri"], isNameHook: false },
      ],
    };
    renderWithApp(
      <LyricsStep
        lyrics={withEnds}
        recipientName="Malika"
        writing={false}
        writesLeft={3}
        error={null}
        onWrite={() => undefined}
        titleId="t"
      />,
    );
    expect(screen.queryByText("Kirish satri")).toBeNull();
    expect(screen.queryByText("Yakun satri")).toBeNull();
    expect(screen.getByText("Quyosh kulib turibdi")).toBeInTheDocument();
    const cards = document.querySelectorAll("article");
    expect(cards).toHaveLength(2);
    expect(cards[0]?.parentElement).toBe(cards[1]?.parentElement);
  });

  it("drops native intro/outro tags too, and never empties the card", () => {
    const part = (label: string) => ({ label, lines: [label], isNameHook: false });
    const native = [part("Kirish"), part("verse-1"), part("Вступление"), part("Концовка")];
    expect(visibleSections({ ...LYRICS, sections: native }).map((s) => s.label)).toEqual([
      "verse-1",
    ]);
    expect(visibleSections({ ...LYRICS, sections: [part("intro"), part("outro")] })).toHaveLength(2);
  });

  it("disables 'write different lyrics' once the tries are spent", () => {
    renderWithApp(
      <LyricsStep
        lyrics={LYRICS}
        recipientName="Malika"
        writing={false}
        writesLeft={0}
        error={null}
        onWrite={() => undefined}
        titleId="t"
      />,
    );
    expect(screen.getByRole("button", { name: /Boshqa matn yozilsin/ })).toBeDisabled();
  });

  it("announces the writer at work", () => {
    renderWithApp(
      <LyricsStep
        lyrics={null}
        recipientName="Malika"
        writing
        writesLeft={5}
        error={null}
        onWrite={() => undefined}
        titleId="t"
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Malika");
  });
});
