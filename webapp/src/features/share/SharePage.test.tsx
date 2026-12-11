import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";

import { SharePage } from "./SharePage";
import { readShareData, SHARE_DATA_ELEMENT_ID, type ShareData } from "./shareData";

const DATA: ShareData = {
  code: "k7Qp2xVa9Lmn",
  senderDisplay: "Aziz",
  audioPath: "/g/k7Qp2xVa9Lmn/audio",
  durationS: 61.5,
  lyricsPath: null,
  createUrl: "https://app.bayrambot.uz/?ref=k7Qp2xVa9Lmn",
  aboutUrl: "https://app.bayrambot.uz/",
};

function island(text: string): void {
  const element = document.createElement("script");
  element.id = SHARE_DATA_ELEMENT_ID;
  element.type = "application/json";
  element.textContent = text;
  document.body.append(element);
}

afterEach(() => {
  document.getElementById(SHARE_DATA_ELEMENT_ID)?.remove();
});

describe("readShareData", () => {
  it("reads a filled island", () => {
    island(JSON.stringify(DATA));
    expect(readShareData()).toEqual(DATA);
  });

  it("is null for an unfilled or malformed island", () => {
    island("__BAYRAM_SHARE_DATA__");
    expect(readShareData()).toBeNull();
    document.getElementById(SHARE_DATA_ELEMENT_ID)?.remove();
    island("{not json");
    expect(readShareData()).toBeNull();
  });
});

describe("SharePage", () => {
  it("shows the sender line, the player and the referral CTA", () => {
    render(<SharePage language="uz_latn" data={DATA} />);
    expect(screen.getByText("Siz uchun maxsus qoʻshiq")).toBeInTheDocument();
    expect(screen.getByText("Kimdan: Aziz")).toBeInTheDocument();
    expect(screen.getByLabelText("Qoʻshiqni tinglash")).toHaveAttribute(
      "src",
      "/g/k7Qp2xVa9Lmn/audio",
    );
    expect(screen.getByRole("link", { name: "🎂 Siz ham kimgadir yarating" })).toHaveAttribute(
      "href",
      DATA.createUrl,
    );
    expect(screen.queryByText("Soʻzlarni koʻrish")).not.toBeInTheDocument();
  });

  it("opens the lyric card only when the sender allowed it", () => {
    render(
      <SharePage
        language="uz_latn"
        data={{ ...DATA, senderDisplay: null, lyricsPath: "/g/k7Qp2xVa9Lmn/lyrics" }}
      />,
    );
    expect(screen.queryByText(/Kimdan/)).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Soʻzlarni koʻrish" }));
    expect(screen.getByRole("img", { name: "Qoʻshiq soʻzlari" })).toHaveAttribute(
      "src",
      "/g/k7Qp2xVa9Lmn/lyrics",
    );
  });
});
