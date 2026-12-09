import { fireEvent, screen, waitFor, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ORDER_ID, SHARE_LINK, SIGNED_IN, fakeApi, ok, order, renderWithApp } from "@/test/fakes";

import { PlayerPage } from "./Player";
import { ShareSheet } from "./ShareSheet";

describe("PlayerPage (/qoshiq/<id>)", () => {
  it("plays the delivered song with accessible controls, a download link and the lyric card", async () => {
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getOrder: () =>
        ok(
          order({
            media: {
              ...order().media,
              lyricCard: { url: "/m/card.png", downloadUrl: "/m/card.png", mime: "image/png", expiresInS: 3600 },
            },
          }),
        ),
    });
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api);

    expect(await screen.findByRole("heading", { name: "Malika uchun qoʻshiq" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Tinglash" })).toBeInTheDocument();
    const seek = screen.getByRole("slider");
    expect(seek).toHaveAttribute("max", "150");
    expect(screen.getByRole("link", { name: "⬇️ MP3 yuklab olish" })).toHaveAttribute(
      "href",
      "/m/song.mp3?sig=1&download=1",
    );
    // Scoped to the page: the header's account menu is a collapsed button too.
    const toggle = within(screen.getByRole("main")).getByRole("button", { expanded: false });
    fireEvent.click(toggle);
    expect(toggle).toHaveAttribute("aria-expanded", "true");
    expect(screen.getByRole("img", { name: /./ })).toHaveAttribute("src", "/m/card.png");
  });

  it("shows progress while the song is still in the studio", async () => {
    const api = fakeApi({
      getSession: () => ok(SIGNED_IN),
      getOrder: () => ok(order({ state: "processing", media: {} })),
    });
    renderWithApp(<PlayerPage orderId={ORDER_ID} />, api);
    expect(await screen.findByRole("progressbar")).toBeInTheDocument();
  });

  it("asks a signed-out visitor to sign in", async () => {
    const { api } = renderWithApp(<PlayerPage orderId={ORDER_ID} />);
    expect(await screen.findByRole("button", { name: "✈️ Telegram orqali kirish" })).toBeInTheDocument();
    expect(api.getOrder).not.toHaveBeenCalled();
  });

  it("'make another' starts the wizard", async () => {
    renderWithApp(<PlayerPage orderId={ORDER_ID} />);
    fireEvent.click(await screen.findByRole("button", { name: "🎂 Yana bittasi" }));
    expect(window.location.pathname + window.location.search).toBe("/yangi?step=1&new=1");
  });
});

describe("ShareSheet", () => {
  it("is off until turned on, sends the owner's choices, then shows the link and can revoke it", async () => {
    const { api } = renderWithApp(<ShareSheet orderId={ORDER_ID} onClose={() => undefined} />);
    const dialog = await screen.findByRole("dialog", { name: "Ochiq havola" });
    const lyrics = await within(dialog).findByRole("checkbox");
    expect(lyrics).not.toBeChecked();
    fireEvent.click(lyrics);
    fireEvent.change(within(dialog).getByRole("textbox"), { target: { value: " Ona " } });
    fireEvent.click(within(dialog).getByRole("button", { name: "Ochiq havola yaratish" }));

    await waitFor(() =>
      expect(api.enableShare).toHaveBeenCalledWith(ORDER_ID, { showLyrics: true, senderDisplay: "Ona" }),
    );
    expect(await within(dialog).findByText(SHARE_LINK.url)).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole("button", { name: "Oʻchirish" }));
    await waitFor(() => expect(api.revokeShare).toHaveBeenCalledWith(ORDER_ID));
    expect(await within(dialog).findByRole("button", { name: "Ochiq havola yaratish" })).toBeInTheDocument();
  });
});
