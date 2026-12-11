/**
 * The website's New Year entry point on the landing (NEW_YEAR_CARDS_SPEC §6.1, tests §7.4):
 * 4 posters from the catalogue and a CTA, hidden when the call fails or cards are off.
 */
import { screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { Landing } from "@/features/landing/Landing";
import { NEWYEAR_CATALOG, fail, fakeApi, ok, renderWithApp } from "@/test/fakes";

const SECTION = "Yangi yil tabriknomalari";

describe("the landing's New Year section", () => {
  it("shows every style as a playing preview linking to its own tile, and links to the page", async () => {
    renderWithApp(<Landing />);
    const section = await screen.findByRole("region", { name: SECTION });
    const videos = within(section).getAllByTestId("landing-newyear-preview");
    expect(videos).toHaveLength(26);
    expect(videos[0]).toHaveAttribute("poster", "/api/newyear/previews/s01-v1.jpg");
    expect(videos[0]).toHaveAttribute("muted");
    expect(within(section).getAllByRole("link")[0]).toHaveAttribute("href", "/tabriknomalar?style=s01");
    expect(within(section).getByRole("link", { name: "Tabriknoma tanlash" })).toHaveAttribute(
      "href",
      "/tabriknomalar",
    );
  });

  it("is hidden when the catalogue call fails", async () => {
    const { api } = renderWithApp(<Landing />, fakeApi({ listNewYearCards: () => fail("unavailable", 503) }));
    await waitFor(() => expect(api.listNewYearCards).toHaveBeenCalled());
    await screen.findAllByText(/15 000/);
    expect(screen.queryByRole("region", { name: SECTION })).toBeNull();
  });

  it("is hidden when cards are switched off", async () => {
    const { api } = renderWithApp(
      <Landing />,
      fakeApi({ listNewYearCards: () => ok({ ...NEWYEAR_CATALOG, enabled: false }) }),
    );
    await waitFor(() => expect(api.listNewYearCards).toHaveBeenCalled());
    await screen.findAllByText(/15 000/);
    expect(screen.queryByRole("region", { name: SECTION })).toBeNull();
  });
});
