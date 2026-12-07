import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { STAGE_KINDS, Stage, pickStage } from "./Stage";

describe("pickStage", () => {
  it("draws every scene across the random range", () => {
    const seen = new Set([0, 0.26, 0.51, 0.76, 0.999].map((r) => pickStage(true, () => r)));
    expect([...seen].sort()).toEqual([...STAGE_KINDS].sort());
  });

  it("never picks the name scene for an order without a name", () => {
    for (const r of [0, 0.3, 0.5, 0.7, 0.999]) expect(pickStage(false, () => r)).not.toBe("name");
  });

  it("stays in range when random() returns its upper edge", () => {
    expect(STAGE_KINDS).toContain(pickStage(true, () => 1));
  });
});

describe("Stage", () => {
  it.each(STAGE_KINDS)("draws the %s scene as decoration only", (kind) => {
    const { container } = render(<Stage kind={kind} percent={40} name="Malika" />);
    const root = container.querySelector(`[data-stage="${kind}"]`);
    expect(root).not.toBeNull();
    expect(root).toHaveAttribute("aria-hidden", "true");
  });

  it("lights the name's letters in proportion to progress", () => {
    const { container } = render(<Stage kind="name" percent={50} name="Malika" />);
    const letters = [...container.querySelectorAll("[data-stage='name'] span")].filter(
      (el) => el.textContent?.length === 1,
    );
    expect(letters.map((el) => el.textContent).join("")).toBe("Malika");
    const lit = letters.filter((el) => el.className.includes("letterLit"));
    expect(lit).toHaveLength(3);
  });

  it("labels the record with the brand when the order has no name", () => {
    const { container } = render(<Stage kind="vinyl" percent={10} name={null} />);
    expect(container.querySelector("[data-stage='vinyl'] text")).toHaveTextContent("Bayram");
  });
});
