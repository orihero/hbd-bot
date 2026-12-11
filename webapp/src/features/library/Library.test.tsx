import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { SIGNED_IN, fakeApi, ok, order, renderWithApp } from "@/test/fakes";

import { Library, matchesFilter, statusOf } from "./Library";

const READY = order({ id: "11111111-1111-4111-8111-111111111111", recipientName: "Malika" });
const STUDIO = order({ id: "22222222-2222-4222-8222-222222222222", state: "processing", recipientName: "Aziz", media: {} });
const FAILED = order({ id: "33333333-3333-4333-8333-333333333333", state: "failed", recipientName: "Laylo", media: {} });

describe("library status", () => {
  it("maps order states onto the three pills and filters", () => {
    expect(statusOf(READY)).toBe("ready");
    expect(statusOf(STUDIO)).toBe("studio");
    expect(statusOf(FAILED)).toBe("failed");
    expect(matchesFilter(STUDIO, "progress")).toBe(true);
    expect(matchesFilter(READY, "progress")).toBe(false);
  });
});

describe("Library (/qoshiqlarim)", () => {
  it("lists the account's songs with status pills, filters them and links each to its page", async () => {
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      listOrders: () => ok({ orders: [READY, STUDIO, FAILED], next: null }),
    });
    renderWithApp(<Library />, api);

    const list = await screen.findByRole("list", { name: "Qoʻshiqlarim" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(3);
    expect(within(list).getByRole("link", { name: /Tinglash: .*Malika/ })).toHaveAttribute("href", `/qoshiq/${READY.id}`);
    expect(within(list).getByText("Studiyada")).toBeInTheDocument();

    const filters = screen.getByRole("group", { name: "Qaysilarini koʻrsatish" });
    fireEvent.click(within(filters).getByRole("button", { name: "Jarayonda" }));
    expect(within(list).getAllByRole("listitem")).toHaveLength(1);
    expect(within(filters).getByRole("button", { name: "Jarayonda" })).toHaveAttribute("aria-pressed", "true");
  });

  it("pages with 'show more' while full pages keep coming", async () => {
    const page = Array.from({ length: 50 }, (_, index) =>
      order({ id: `00000000-0000-4000-8000-${String(index).padStart(12, "0")}` }),
    );
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      listOrders: (before) => ok(before === undefined ? { orders: page, next: "cursor" } : { orders: [READY], next: null }),
    });
    renderWithApp(<Library />, api);
    fireEvent.click(await screen.findByRole("button", { name: "Yana koʻrsatish" }));
    await waitFor(() => expect(api.listOrders).toHaveBeenLastCalledWith("cursor"));
    await waitFor(() => expect(screen.getAllByRole("listitem")).toHaveLength(51));
    expect(screen.queryByRole("button", { name: "Yana koʻrsatish" })).toBeNull();
  });

  it("an empty library invites the first song", async () => {
    const api = fakeApi({ getSession: () => ok(SIGNED_IN), listOrders: () => ok({ orders: [], next: null }) });
    renderWithApp(<Library />, api);
    expect(await screen.findByText(/Hali qoʻshiq yoʻq/)).toBeInTheDocument();
  });

  it("asks a signed-out visitor to sign in", async () => {
    const { api } = renderWithApp(<Library />);
    expect(await screen.findByText("Qoʻshiqlaringizni koʻrish uchun Telegram orqali kiring.")).toBeInTheDocument();
    expect(api.listOrders).not.toHaveBeenCalled();
  });
});
