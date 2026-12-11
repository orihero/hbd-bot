import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { Payment } from "@/api/schemas";
import { checkoutUrlStore } from "@/app/storage";
import { ORDER_ID, SIGNED_IN, fail, fakeApi, ok, order, payment, renderWithApp } from "@/test/fakes";

import { OrderPage } from "./OrderPage";

describe("OrderPage (W-4c, /o/<ref>)", () => {
  it("asks a signed-out visitor to sign in and does not poll", async () => {
    const { api } = renderWithApp(<OrderPage paymentRef="abc123" />);
    expect(await screen.findByText("Toʻlovni koʻrish uchun Telegram orqali kiring.")).toBeInTheDocument();
    expect(api.getPayment).not.toHaveBeenCalled();
  });

  it("polls until paid and started, then shows the song", async () => {
    checkoutUrlStore.set("abc123", "https://rhmt.example/pay/abc123");
    const answers: Payment[] = [
      payment(),
      payment({ state: "paid", isPaid: true, orderId: ORDER_ID, isOrderStarted: true }),
    ];
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getPayment: () => ok(answers.length > 1 ? (answers.shift() ?? payment()) : (answers[0] ?? payment())),
      getOrder: () => ok(order()),
    });
    renderWithApp(<OrderPage paymentRef="abc123" pollMs={10} />, api);

    expect(await screen.findByRole("heading", { name: "Toʻlov tekshirilmoqda…" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Toʻlov sahifasiga qaytish" })).toHaveAttribute(
      "href",
      "https://rhmt.example/pay/abc123",
    );
    expect(await screen.findByRole("heading", { name: "Malika uchun qoʻshiq" })).toBeInTheDocument();
    expect(api.getPayment).toHaveBeenCalledTimes(2);
    expect(api.getOrder).toHaveBeenCalledWith(ORDER_ID);
  });

  it("an expired link offers a new one from checkout", async () => {
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getPayment: () => ok(payment({ state: "expired" })),
    });
    renderWithApp(<OrderPage paymentRef="abc123" />, api);
    fireEvent.click(await screen.findByRole("button", { name: "Yangi havola" }));
    expect(window.location.pathname).toBe("/tolov");
  });

  it("an unknown reference says so", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getPayment: () => fail("not_found", 404) });
    renderWithApp(<OrderPage paymentRef="nope" />, api);
    expect(await screen.findByRole("alert")).toHaveTextContent("Bunday toʻlov topilmadi.");
  });

  it("a session that expired before the return offers sign-in and stops polling", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getPayment: () => fail("auth_required", 401) });
    renderWithApp(<OrderPage paymentRef="abc123" pollMs={10} />, api);
    expect(await screen.findByText("Toʻlovni koʻrish uchun Telegram orqali kiring.")).toBeInTheDocument();
    const calls = api.getPayment.mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(api.getPayment.mock.calls.length).toBe(calls);
  });

  it("stops polling when the page goes away", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), getPayment: () => ok(payment()) });
    renderWithApp(<OrderPage paymentRef="abc123" pollMs={10} />, api);
    await waitFor(() => expect(api.getPayment).toHaveBeenCalled());
    const { cleanup } = await import("@testing-library/react");
    act(() => cleanup());
    const calls = api.getPayment.mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 50));
    expect(api.getPayment.mock.calls.length).toBe(calls);
  });

  it("sends the payer of an extra name video back to that video's page", async () => {
    const purchaseId = "0b1c2d3e-4f50-4a6b-8c7d-9e0f1a2b3c4d";
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getPayment: () => ok(payment({ product: "namevideo", nameVideoPurchaseId: purchaseId })),
    });
    renderWithApp(<OrderPage paymentRef="abc123" pollMs={10} />, api);

    await waitFor(() => expect(window.location.pathname + window.location.search).toBe(`/yangi-yil-tabriklari?p=${purchaseId}`));
    expect(api.getPayment).toHaveBeenCalledTimes(1);
    window.history.replaceState(null, "", "/");
  });
});
