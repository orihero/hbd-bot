import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { afterLoginStore, checkoutUrlStore, draftIdStore, idempotencyStore } from "@/app/storage";
import {
  DRAFT_ID,
  SIGNED_IN,
  completeDraft,
  fail,
  fakeApi,
  ok,
  renderWithApp,
} from "@/test/fakes";

import { Checkout } from "./Checkout";

const STARTED = {
  intentRef: "ref123",
  checkoutUrl: "https://rhmt.example/pay/ref123",
  amountMinor: 1500000,
  currency: "UZS",
  product: "single",
  orderPath: "/o/ref123",
  willStartSong: true,
};

describe("Checkout (W-4)", () => {
  it("says so when there is no draft to pay for", async () => {
    renderWithApp(<Checkout />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Qoralama topilmadi");
  });

  it("signed out: the pay button is inert and sign-in leaves for Telegram, coming back here", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({ getDraft: () => ok(completeDraft()) });
    const { platform } = renderWithApp(<Checkout />, api);

    const pay = await screen.findByRole("button", { name: /15 000 soʻm/ });
    expect(pay).toHaveAttribute("aria-disabled", "true");
    fireEvent.click(pay);
    expect(api.checkout).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "✈️ Telegram orqali kirish" }));
    await waitFor(() =>
      expect(platform.openExternal).toHaveBeenCalledWith("https://oauth.telegram.org/auth?bot_id=1"),
    );
    expect(afterLoginStore.get()).toBe("/tolov");
  });

  it("signed in: pays once with a stored idempotency key and leaves for Rahmat", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft()),
      checkout: () => ok(STARTED),
    });
    const { platform } = renderWithApp(<Checkout />, api);

    expect(await screen.findAllByText(/Malika/, { selector: "strong" })).not.toHaveLength(0);
    const pay = await screen.findByRole("button", { name: /15 000 soʻm/ });
    await waitFor(() => expect(pay).toHaveAttribute("aria-disabled", "false"));
    fireEvent.click(pay);

    await waitFor(() => expect(platform.openExternal).toHaveBeenCalledWith(STARTED.checkoutUrl));
    expect(api.checkout).toHaveBeenCalledTimes(1);
    const key = api.checkout.mock.calls[0]?.[1];
    expect(key).toMatch(/^[A-Za-z0-9_-]{8,40}$/);
    expect(checkoutUrlStore.get("ref123")).toBe(STARTED.checkoutUrl);
  });

  it("reuses the key of an earlier attempt and explains a pause", async () => {
    draftIdStore.set(DRAFT_ID);
    idempotencyStore.set(DRAFT_ID, "earlier-key-123");
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft()),
      checkout: () => fail("checkout_paused", 503),
    });
    renderWithApp(<Checkout />, api);

    const pay = await screen.findByRole("button", { name: /15 000 soʻm/ });
    await waitFor(() => expect(pay).toHaveAttribute("aria-disabled", "false"));
    fireEvent.click(pay);
    expect(await screen.findByRole("alert")).toHaveTextContent("Toʻlovlar bir necha daqiqaga");
    expect(api.checkout).toHaveBeenCalledWith(DRAFT_ID, "earlier-key-123");
    // A pause is the same purchase when retried.
    expect(idempotencyStore.get(DRAFT_ID)).toBe("earlier-key-123");
  });

  it("an already-ordered draft cannot be paid again", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft({ isOrdered: true })),
    });
    renderWithApp(<Checkout />, api);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /15 000 soʻm/ })).toHaveAttribute("aria-disabled", "true");
  });
});
