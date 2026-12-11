/**
 * The always-visible entry points (NEW_YEAR_NAME_VIDEO_SPEC §2.13, §6.1, tests §7.5): the
 * header's seasonal links follow `catalog.features` (hidden when it is absent), and the
 * landing's name-video section hides when the call fails, the switch is off or nothing is offered.
 */
import { act, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { type Catalog, catalogSchema } from "@/api/schemas";
import { Header } from "@/components/Header";
import { Landing } from "@/features/landing/Landing";
import { CATALOG, NAMEVIDEO_CATALOG, fail, fakeApi, ok, renderWithApp } from "@/test/fakes";

const SECTION = "Yangi yil tabriklari";
const VIDEO_NAV = "Yangi yil tabriklari";
const CARDS_NAV = "Yangi yil tabriknomalari";

/** Let the provider's catalog promise land before asserting that something is absent. */
async function settle(): Promise<void> {
  for (let i = 0; i < 5; i += 1) {
    await act(async () => {
      await Promise.resolve();
    });
  }
}

function withFeatures(features: Catalog["features"]): Catalog {
  return { ...CATALOG, features };
}

describe("the header's seasonal links", () => {
  it("shows both links when both features are on", async () => {
    renderWithApp(<Header />);
    expect(await screen.findByRole("link", { name: VIDEO_NAV })).toHaveAttribute("href", "/yangi-yil-tabriklari");
    expect(screen.getByRole("link", { name: CARDS_NAV })).toHaveAttribute("href", "/tabriknomalar");
  });

  it.each([
    [{ newyearCards: true, nameVideos: false }, [CARDS_NAV], [VIDEO_NAV]],
    [{ newyearCards: false, nameVideos: true }, [VIDEO_NAV], [CARDS_NAV]],
    [{ newyearCards: false, nameVideos: false }, [], [VIDEO_NAV, CARDS_NAV]],
  ])("follows features %j", async (features, shown, hidden) => {
    const { api } = renderWithApp(<Header />, fakeApi({ getCatalog: () => ok(withFeatures(features)) }));
    await waitFor(() => expect(api.getCatalog).toHaveBeenCalled());
    await settle();
    for (const name of shown) expect(await screen.findByRole("link", { name })).toBeInTheDocument();
    for (const name of hidden) expect(screen.queryByRole("link", { name })).toBeNull();
  });

  it("hides both links for an older API whose catalog has no features", async () => {
    const legacy: Record<string, unknown> = { ...CATALOG };
    delete legacy["features"];
    const parsed = catalogSchema.parse(legacy);
    expect(parsed.features).toEqual({ newyearCards: false, nameVideos: false });
    const { api } = renderWithApp(<Header />, fakeApi({ getCatalog: () => ok(parsed) }));
    await waitFor(() => expect(api.getCatalog).toHaveBeenCalled());
    await settle();
    expect(screen.queryByRole("link", { name: VIDEO_NAV })).toBeNull();
    expect(screen.queryByRole("link", { name: CARDS_NAV })).toBeNull();
  });

  it("hides both links while the catalog has not loaded or failed", async () => {
    const { api } = renderWithApp(<Header />, fakeApi({ getCatalog: () => fail("unavailable", 503) }));
    await waitFor(() => expect(api.getCatalog).toHaveBeenCalled());
    await settle();
    expect(screen.queryByRole("link", { name: VIDEO_NAV })).toBeNull();
    expect(screen.queryByRole("link", { name: CARDS_NAV })).toBeNull();
  });
});

describe("the landing's name-video section", () => {
  it("shows EVERY template as a playing preview linking to its own gallery tile, above the cards", async () => {
    renderWithApp(<Landing />);
    const section = await screen.findByRole("region", { name: SECTION });
    const videos = within(section).getAllByTestId("landing-namevideo-preview");
    // All six offered templates (not a slice), each muted by ATTRIBUTE so Safari autoplays it.
    expect(videos).toHaveLength(6);
    for (const video of videos) {
      expect(video).toHaveAttribute("muted");
      expect(video).toHaveAttribute("loop");
      expect(video).toHaveAttribute("playsinline");
      expect(video).toHaveAttribute("preload", "metadata");
    }
    expect(videos[0]).toHaveAttribute("src", "/api/namevideo/previews/qorbobo-v1-uz-1a2b3c4d.mp4");
    expect(videos[0]).toHaveAttribute("poster", "/api/namevideo/previews/qorbobo-v1-uz-1a2b3c4d.jpg");
    expect(within(section).getByRole("link", { name: "Qorbobo tabrigi" })).toHaveAttribute(
      "href",
      "/yangi-yil-tabriklari?t=qorbobo",
    );
    expect(within(section).getByRole("link", { name: "Video tanlash" })).toHaveAttribute("href", "/yangi-yil-tabriklari");
    const cards = await screen.findByRole("region", { name: "Yangi yil tabriknomalari" });
    expect(section.compareDocumentPosition(cards) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });

  it.each([
    ["the call fails", () => fail("video_unavailable", 503)],
    ["the switch is off", () => ok({ ...NAMEVIDEO_CATALOG, enabled: false })],
    ["nothing is offered", () => ok({ ...NAMEVIDEO_CATALOG, templates: [] })],
  ])("is hidden when %s", async (_label, list) => {
    const { api } = renderWithApp(<Landing />, fakeApi({ listNameVideoTemplates: list }));
    await waitFor(() => expect(api.listNameVideoTemplates).toHaveBeenCalled());
    await screen.findAllByText(/15 000/);
    expect(screen.queryByRole("region", { name: SECTION })).toBeNull();
  });
});
