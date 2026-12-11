import { screen, waitFor } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { afterLoginStore } from "@/app/storage";
import { fail, fakeApi, renderWithApp } from "@/test/fakes";

import { LoginReturn, readTelegramAuthResult } from "./LoginReturn";

function encode(value: unknown): string {
  const bytes = new TextEncoder().encode(JSON.stringify(value));
  return btoa(String.fromCharCode(...bytes)).replace(/=+$/, "");
}

const FIELDS = { id: 123456789, first_name: "Ali", auth_date: 1764400000, hash: "abc" };

describe("readTelegramAuthResult", () => {
  it("decodes the signed result, keeping only scalar fields", () => {
    expect(readTelegramAuthResult(`#tgAuthResult=${encode({ ...FIELDS, photo: { x: 1 } })}`)).toEqual(FIELDS);
  });

  it("reads unicode names", () => {
    expect(readTelegramAuthResult(`#tgAuthResult=${encode({ ...FIELDS, first_name: "Oʻgʻiloy" })}`)?.["first_name"]).toBe(
      "Oʻgʻiloy",
    );
  });

  it("is null for a cancelled, missing, malformed or unsigned result", () => {
    expect(readTelegramAuthResult("#tgAuthResult=false")).toBeNull();
    expect(readTelegramAuthResult("")).toBeNull();
    expect(readTelegramAuthResult("#tgAuthResult=%%%")).toBeNull();
    expect(readTelegramAuthResult(`#tgAuthResult=${encode({ id: 1 })}`)).toBeNull();
  });
});

describe("LoginReturn (/kirish)", () => {
  it("posts the fields, clears them from the address bar and returns where sign-in began", async () => {
    afterLoginStore.set("/tolov");
    window.history.replaceState(null, "", `/kirish#tgAuthResult=${encode(FIELDS)}`);
    const { api } = renderWithApp(<LoginReturn />);
    await waitFor(() => expect(window.location.pathname).toBe("/tolov"));
    expect(api.signIn).toHaveBeenCalledWith(FIELDS);
    expect(window.location.hash).toBe("");
    expect(afterLoginStore.get()).toBeNull();
  });

  it("explains an expired sign-in and offers it again", async () => {
    window.history.replaceState(null, "", `/kirish#tgAuthResult=${encode(FIELDS)}`);
    renderWithApp(<LoginReturn />, fakeApi({ signIn: () => fail("login_expired", 401) }));
    expect(await screen.findByRole("alert")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "✈️ Telegram orqali kirish" })).toBeInTheDocument();
    expect(window.location.pathname).toBe("/kirish");
  });

  it("a cancelled sign-in just offers the button", async () => {
    window.history.replaceState(null, "", "/kirish#tgAuthResult=false");
    const { api } = renderWithApp(<LoginReturn />);
    expect(await screen.findByRole("button", { name: "✈️ Telegram orqali kirish" })).toBeInTheDocument();
    expect(api.signIn).not.toHaveBeenCalled();
  });
});
