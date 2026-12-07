/**
 * The prerendered HTML hydrates without a mismatch (SEO_AND_LLM_SEO_RESEARCH §5.1 step 4): the
 * server's markup (entry-server.tsx) and the browser's first render must be the same tree, or
 * React throws the prerender away and repaints — the flash and the wasted work this exists to
 * avoid. The Mini App, by contrast, never hydrates (main.tsx).
 */
import { act, screen, waitFor } from "@testing-library/react";
import { type ReactNode, StrictMode } from "react";
import { type Root, hydrateRoot } from "react-dom/client";
import { describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { renderBody } from "./entry-server";
import type { Language } from "./i18n";
import { CATALOG, SIGNED_IN, fakeApi, fakeEventSource, ok, webPlatform } from "./test/fakes";

/** Hydrate inside `act`, so the effects that follow hydration (the catalog, the session) run. */
function hydrateIn(container: HTMLElement, app: ReactNode): Root {
  const held: { root?: Root } = {};
  act(() => {
    held.root = hydrateRoot(container, app);
  });
  if (held.root === undefined) throw new Error("hydrateRoot returned nothing");
  return held.root;
}

function hydrate(path: string, language: Language) {
  window.history.replaceState(null, "", path);
  const container = document.createElement("div");
  container.innerHTML = renderBody(path, language);
  document.body.appendChild(container);
  const errors = vi.spyOn(console, "error");
  const api = fakeApi({ getCatalog: () => ok(CATALOG), getSession: () => ok(SIGNED_IN) });
  const root = hydrateIn(
    container,
    <StrictMode>
      <App platform={webPlatform()} api={api} eventSource={fakeEventSource} />
    </StrictMode>,
  );
  return { container, errors, root };
}

describe("hydrating the prerender", () => {
  it.each([
    ["/", "uz_latn"],
    ["/ru/", "ru"],
    ["/en/", "en"],
    ["/uz-cyrl/", "uz_cyrl"],
    ["/yangi-yil", "uz_latn"],
    ["/ru/pesnya-na-novyj-god", "ru"],
    ["/en/birthday-song", "en"],
    ["/uz-cyrl/tugilgan-kun", "uz_cyrl"],
    ["/onamga", "uz_latn"],
    ["/no-such-page", "uz_latn"],
  ] as const)("%s hydrates with no mismatch, even with another language stored", async (path, language) => {
    const stored = language === "en" ? "ru" : "en";
    window.localStorage.setItem("bayram.web.language", stored);
    const { errors, root } = hydrate(path, language);
    // The catalog and the session land after hydration, as in a browser.
    await waitFor(() => expect(screen.queryAllByRole("heading", { level: 1 })).not.toHaveLength(0));
    expect(errors).not.toHaveBeenCalled();
    // Reading the page is not choosing its language: the app routes keep the stored one.
    expect(window.localStorage.getItem("bayram.web.language")).toBe(stored);
    root.unmount();
  });

  it("keeps the prerendered nodes rather than repainting them", () => {
    window.history.replaceState(null, "", "/ru/");
    const container = document.createElement("div");
    container.innerHTML = renderBody("/ru/", "ru");
    document.body.appendChild(container);
    const heading = container.querySelector("h1");
    const root = hydrateIn(
      container,
      <App platform={webPlatform()} api={fakeApi()} eventSource={fakeEventSource} />,
    );
    expect(container.querySelector("h1")).toBe(heading);
    root.unmount();
  });
});
