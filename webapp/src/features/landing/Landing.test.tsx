import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { createWebPlatform } from "@/platform/web";

import { Landing } from "./Landing";

describe("Landing", () => {
  it("renders the exported Uzbek copy and its own CTA on the web", () => {
    render(<Landing language="uz_latn" platform={createWebPlatform()} />);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Yaqinlaringiz uchun shaxsiy qoʻshiq",
    );
    expect(screen.getByRole("button", { name: "Qoʻshiq yaratish" })).toBeInTheDocument();
  });
});
