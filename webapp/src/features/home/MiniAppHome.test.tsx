import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { ORDER_ID, SIGNED_IN, fakeApi, ok, order, renderWithApp, telegramPlatform } from "@/test/fakes";

import { MiniAppHome } from "./MiniAppHome";

describe("MiniAppHome (MA-1)", () => {
  it("starts the wizard from a tile in one tap, with a selection haptic, and hides BackButton", async () => {
    const onStart = vi.fn();
    const platform = telegramPlatform();
    renderWithApp(<MiniAppHome onStart={onStart} />, fakeApi(), platform);

    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Bitta odam uchun maxsus qoʻshiq");
    fireEvent.click(await screen.findByRole("button", { name: /Toʻy/ }));

    expect(onStart).toHaveBeenCalledWith({ occasion: "wedding", recipientName: "" });
    expect(platform.haptic).toHaveBeenCalledWith("selection");
    expect(platform.setBackAction).toHaveBeenLastCalledWith(null);
    expect(platform.primary()).toBeNull();
  });

  it("shows the latest two songs with their status and a banner for one still in the studio", async () => {
    const second = "7b2f3d0e-4c5a-4b9f-9d8e-2a3b4c5d6e7f";
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      listOrders: () =>
        ok({
          orders: [
            order({ id: second, state: "processing", recipientName: "Aziz", media: {} }),
            order(),
            order({ id: "8c3a4e1f-5d6b-4cae-8e9f-3b4c5d6e7f80", recipientName: "Third" }),
          ],
          next: null,
        }),
    });
    renderWithApp(<MiniAppHome onStart={vi.fn()} />, api, telegramPlatform());

    expect(await screen.findByRole("link", { name: /Aziz uchun/ })).toHaveAttribute("href", `/qoshiq/${second}`);
    expect(screen.getByRole("link", { name: /Malika uchun/ })).toHaveAttribute("href", `/qoshiq/${ORDER_ID}`);
    expect(screen.queryByText("Third uchun")).toBeNull();
    expect(screen.getByText("Studiyada")).toBeInTheDocument();
    expect(screen.getByText("Tayyor")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Hamon studiyada/ })).toHaveAttribute("href", `/qoshiq/${second}`);
    fireEvent.click(screen.getByRole("link", { name: "Hammasi ›" }));
    await waitFor(() => expect(window.location.pathname).toBe("/qoshiqlarim"));
  });

  it("announces a welcome gift from the Mini App sign-in, dismissible (DECISIONS.md D34)", async () => {
    const api = fakeApi({
      getSession: () => ok({ ...SIGNED_IN, welcomeCredits: 1 }),
      listOrders: () => ok({ orders: [], next: null }),
    });
    renderWithApp(<MiniAppHome onStart={vi.fn()} />, api, telegramPlatform());

    expect(await screen.findByRole("status")).toHaveTextContent(
      "Tanishuv sovgʻasi: balansingizda 1 ta bepul qoʻshiq bor",
    );
    fireEvent.click(screen.getByRole("button", { name: "Tayyor" }));
    expect(screen.queryByText(/Tanishuv sovgʻasi/)).toBeNull();
  });
});
