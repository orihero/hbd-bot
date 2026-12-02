import { fireEvent, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { renderWithApp } from "@/test/fakes";

import { Landing } from "./Landing";

describe("Landing (W-1)", () => {
  it("renders the exported Uzbek copy, the price from the catalog and a labelled try-it form", async () => {
    renderWithApp(<Landing />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Siz yaxshi koʻrgan odam hali birorta qoʻshiqda oʻz ismini eshitmagan.",
    );
    expect(screen.getByRole("textbox", { name: "Qoʻshiq kim uchun?" })).toBeInTheDocument();
    expect(screen.getByRole("combobox", { name: "Sabab" })).toBeInTheDocument();
    expect(await screen.findAllByText(/15 000/)).not.toHaveLength(0);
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
