import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { CATALOG, fakeApi, ok, renderWithApp } from "@/test/fakes";

import { Landing } from "./Landing";

describe("Landing (W-1)", () => {
  it("renders the exported Uzbek copy, the price from the catalog and a labelled try-it form", async () => {
    renderWithApp(<Landing />);
    // The H1 carries the query (SEO_AND_LLM_SEO_RESEARCH §5.4) and stands alone: no lead under it.
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Yaqiningiz ismi kuylangan qoʻshiq — tugʻilgan kun, toʻy va har qanday sana uchun",
    );
    expect(
      screen.queryByText("Siz yaxshi koʻrgan odam hali birorta qoʻshiqda oʻz ismini eshitmagan."),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("textbox", { name: "Qoʻshiq kim uchun?" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Sabab" })).toBeInTheDocument();
    expect(await screen.findAllByText(/15 000/)).not.toHaveLength(0);
  });

  it("shows the baked price, not a dash, before the catalog answers", () => {
    renderWithApp(<Landing />, fakeApi({ getCatalog: () => new Promise(() => undefined) }));
    expect(screen.getByText("15 000 soʻm")).toBeInTheDocument();
    expect(screen.queryByText("—")).not.toBeInTheDocument();
  });

  it("says the song is not on sale, with no price or card rail, when the owner turned it off (D34)", async () => {
    const offSale = { ...CATALOG, price: { ...CATALOG.price, forSale: false } };
    renderWithApp(<Landing />, fakeApi({ getCatalog: () => ok(offSale) }));
    expect(await screen.findByText(/Hozircha qoʻshiq sotilmayapti/)).toBeInTheDocument();
    expect(screen.queryByText("15 000 soʻm")).not.toBeInTheDocument();
    expect(screen.queryByText(/Rahmat orqali/)).not.toBeInTheDocument();
  });

  it("hands the try-it answers to the wizard, trimmed", () => {
    const onStart = vi.fn();
    renderWithApp(<Landing onStart={onStart} />);
    fireEvent.change(screen.getByRole("textbox", { name: "Qoʻshiq kim uchun?" }), {
      target: { value: "  Malika " },
    });
    fireEvent.click(screen.getByRole("button", { name: "Soʻzlarini koʻrish →" }));
    expect(onStart).toHaveBeenCalledWith({ recipientName: "Malika", occasion: "birthday" });
  });

  it("does not offer the custom occasion in the hero picker", async () => {
    renderWithApp(<Landing />);
    const select = screen.getByRole("combobox", { name: "Sabab" });
    await screen.findAllByText(/15 000/);
    const values = Array.from(select.querySelectorAll("option")).map((option) => option.value);
    expect(values).not.toContain("custom");
    expect(values).toContain("wedding");
  });
});
