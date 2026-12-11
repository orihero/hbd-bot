import { fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { afterLoginStore, checkoutUrlStore, draftIdStore, idempotencyStore } from "@/app/storage";
import {
  CATALOG,
  DRAFT_ID,
  ORDER_ID,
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

describe("Checkout — a song from the balance", () => {
  const CAN_SPEND = { songs: 1, planSongsLeft: 0, canSpend: true };
  const STARTED_SONG = { orderId: ORDER_ID, songPath: `/qoshiq/${ORDER_ID}`, isReplay: false };
  const USE = /Balansdan 1 ta qoʻshiqni ishlatish/;

  function signedInWith(overrides: Parameters<typeof fakeApi>[0] = {}) {
    draftIdStore.set(DRAFT_ID);
    return fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft()),
      getBalance: () => ok(CAN_SPEND),
      ...overrides,
    });
  }

  it("signed out: no balance card, and the balance is not even asked for", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({ getDraft: () => ok(completeDraft()), getBalance: () => ok(CAN_SPEND) });
    renderWithApp(<Checkout />, api);

    await screen.findByRole("button", { name: /15 000 soʻm/ });
    expect(screen.queryByRole("button", { name: USE })).toBeNull();
    expect(api.getBalance).not.toHaveBeenCalled();
  });

  it.each([
    ["nothing to spend", () => ok({ songs: 0, planSongsLeft: 0, canSpend: false })],
    ["a balance that failed to load", () => fail("service_unavailable", 503)],
  ])("is exactly the card checkout with %s", async (_label, getBalance) => {
    const api = signedInWith({ getBalance });
    renderWithApp(<Checkout />, api);

    const pay = await screen.findByRole("button", { name: /15 000 soʻm/ });
    await waitFor(() => expect(pay).toHaveAttribute("aria-disabled", "false"));
    await waitFor(() => expect(api.getBalance).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: USE })).toBeNull();
    expect(screen.queryByText(/Balansingizda/)).toBeNull();
  });

  it("an already-ordered draft offers no balance spend", async () => {
    const api = signedInWith({ getDraft: () => ok(completeDraft({ isOrdered: true })) });
    renderWithApp(<Checkout />, api);

    expect(await screen.findByRole("alert")).toBeInTheDocument();
    await waitFor(() => expect(api.getBalance).toHaveBeenCalled());
    expect(screen.queryByRole("button", { name: USE })).toBeNull();
  });

  it("shows the balance above the card rail, which stays available", async () => {
    renderWithApp(<Checkout />, signedInWith());

    expect(await screen.findByRole("button", { name: USE })).toBeEnabled();
    expect(screen.getByText("Balansingizda: 1 ta qoʻshiq")).toBeInTheDocument();
    expect(screen.getByText("Yoki karta orqali toʻlang")).toBeInTheDocument();
    const pay = screen.getByRole("button", { name: /15 000 soʻm/ });
    expect(pay).toHaveAttribute("aria-disabled", "false");
  });

  it("starts the song once, even on a double tap, and opens its page", async () => {
    let finish: (value: Awaited<ReturnType<typeof ok<typeof STARTED_SONG>>>) => void = () => undefined;
    const api = signedInWith({
      spendCredit: () =>
        new Promise((resolve) => {
          finish = resolve;
        }),
    });
    renderWithApp(<Checkout />, api);

    const use = await screen.findByRole("button", { name: USE });
    fireEvent.click(use);
    fireEvent.click(use);
    // While it starts, neither action can be pressed again.
    await waitFor(() => expect(screen.getByRole("button", { name: /boshlanmoqda/ })).toBeDisabled());
    expect(screen.getByRole("button", { name: /15 000 soʻm/ })).toHaveAttribute("aria-disabled", "true");
    finish({ ok: true, data: STARTED_SONG });

    await waitFor(() => expect(window.location.pathname).toBe(`/qoshiq/${ORDER_ID}`));
    expect(api.spendCredit).toHaveBeenCalledTimes(1);
    expect(api.spendCredit).toHaveBeenCalledWith(DRAFT_ID);
    expect(api.checkout).not.toHaveBeenCalled();
  });

  it("an empty balance says so, hides the card and leaves the card checkout", async () => {
    const api = signedInWith({ spendCredit: () => fail("no_balance", 409) });
    renderWithApp(<Checkout />, api);

    fireEvent.click(await screen.findByRole("button", { name: USE }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Balansingizda qoʻshiq qolmagan");
    expect(screen.queryByRole("button", { name: USE })).toBeNull();
    expect(screen.getByRole("button", { name: /15 000 soʻm/ })).toHaveAttribute("aria-disabled", "false");
  });

  it("explains a song already being made", async () => {
    const api = signedInWith({ spendCredit: () => fail("render_in_flight", 409) });
    renderWithApp(<Checkout />, api);

    fireEvent.click(await screen.findByRole("button", { name: USE }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Bitta qoʻshiq hozir tayyorlanmoqda");
  });

  it("a start still in the queue says so, and a second press joins it and opens the song", async () => {
    let calls = 0;
    const api = signedInWith({
      spendCredit: () => {
        calls += 1;
        return calls === 1 ? fail("still_starting", 503) : ok(STARTED_SONG);
      },
    });
    renderWithApp(<Checkout />, api);

    fireEvent.click(await screen.findByRole("button", { name: USE }));

    expect(await screen.findByRole("alert")).toHaveTextContent("Qoʻshiq navbatda");
    const again = screen.getByRole("button", { name: USE });
    expect(again).toBeEnabled();
    expect(screen.getByRole("button", { name: /15 000 soʻm/ })).toHaveAttribute("aria-disabled", "false");
    fireEvent.click(again);

    await waitFor(() => expect(window.location.pathname).toBe(`/qoshiq/${ORDER_ID}`));
    expect(api.spendCredit).toHaveBeenCalledTimes(2);
    expect(api.spendCredit).toHaveBeenLastCalledWith(DRAFT_ID);
  });

  it("an unavailable start can be pressed again", async () => {
    const api = signedInWith({ spendCredit: () => fail("service_unavailable", 503) });
    renderWithApp(<Checkout />, api);

    const use = await screen.findByRole("button", { name: USE });
    fireEvent.click(use);

    expect(await screen.findByRole("alert")).toHaveTextContent("balansdan hech narsa yechilmadi");
    const again = screen.getByRole("button", { name: USE });
    expect(again).toBeEnabled();
    fireEvent.click(again);
    await waitFor(() => expect(api.spendCredit).toHaveBeenCalledTimes(2));
  });
});

describe("Checkout — the song taken off sale (DECISIONS.md D34)", () => {
  const OFF_SALE = { ...CATALOG, price: { ...CATALOG.price, forSale: false } };
  const USE = /Balansdan 1 ta qoʻshiqni ishlatish/;

  it("shows the unavailable notice in place of the pay button and keeps the balance spend", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getCatalog: () => ok(OFF_SALE),
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft()),
      getBalance: () => ok({ songs: 1, planSongsLeft: 0, canSpend: true }),
    });
    renderWithApp(<Checkout />, api);

    expect(await screen.findByRole("button", { name: USE })).toBeEnabled();
    expect(screen.getByRole("alert")).toHaveTextContent("Hozir toʻlovni qabul qila olmayman");
    expect(screen.queryByRole("button", { name: /15 000 soʻm/ })).toBeNull();
    expect(screen.queryByText("Yoki karta orqali toʻlang")).toBeNull();
  });

  it("a checkout refused as not_for_sale says it is unavailable", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getDraft: () => ok(completeDraft()),
      checkout: () => fail("not_for_sale", 503),
    });
    renderWithApp(<Checkout />, api);

    const pay = await screen.findByRole("button", { name: /15 000 soʻm/ });
    await waitFor(() => expect(pay).toHaveAttribute("aria-disabled", "false"));
    fireEvent.click(pay);
    expect(await screen.findByRole("alert")).toHaveTextContent("Hozir toʻlovni qabul qila olmayman");
  });

  it("a catalog without forSale is on sale", async () => {
    draftIdStore.set(DRAFT_ID);
    renderWithApp(<Checkout />, fakeApi({ getDraft: () => ok(completeDraft()) }));
    expect(await screen.findByRole("button", { name: /15 000 soʻm/ })).toBeInTheDocument();
    expect(screen.queryByRole("alert")).toBeNull();
  });
});

describe("Checkout — the welcome gift (DECISIONS.md D34)", () => {
  it("announces the gift a sign-in granted, once, until dismissed", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getSession: () => ok({ ...SIGNED_IN, welcomeCredits: 2 }),
      getDraft: () => ok(completeDraft()),
    });
    renderWithApp(<Checkout />, api);

    const banner = await screen.findByText(/Tanishuv sovgʻasi: balansingizda 2 ta bepul qoʻshiq bor/);
    expect(banner).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Tayyor" }));
    expect(screen.queryByText(/Tanishuv sovgʻasi/)).toBeNull();
  });

  it("no gift, no banner", async () => {
    draftIdStore.set(DRAFT_ID);
    const api = fakeApi({
      getSession: () => ok({ ...SIGNED_IN, welcomeCredits: 0 }),
      getDraft: () => ok(completeDraft()),
    });
    renderWithApp(<Checkout />, api);
    await screen.findByRole("button", { name: /15 000 soʻm/ });
    expect(screen.queryByText(/Tanishuv sovgʻasi/)).toBeNull();
  });
});
