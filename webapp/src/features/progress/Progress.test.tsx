import { act, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { FakeEventSource, order, renderWithApp } from "@/test/fakes";

import { INITIAL_PROGRESS, Progress, progressReducer } from "./Progress";

const frame = (stage: string, stepIndex: number, progress: number, attempt = 1) => ({
  stage,
  status: "started",
  attempt,
  stepIndex,
  stepCount: 11,
  progress,
});

describe("progressReducer", () => {
  it("never moves backwards on a replayed earlier stage", () => {
    let view = progressReducer(INITIAL_PROGRESS, { type: "progress", frame: frame("composing_song", 5, 0.5) });
    view = progressReducer(view, { type: "progress", frame: frame("writing_lyrics", 3, 0.3) });
    expect(view.percent).toBe(50);
    expect(view.stage).toBe("composing_song");
  });

  it("holds at 99 until delivered, then 100", () => {
    let view = progressReducer(INITIAL_PROGRESS, { type: "progress", frame: frame("delivering", 10, 1) });
    expect(view.percent).toBe(99);
    view = progressReducer(view, {
      type: "end",
      frame: { reason: "delivered", final: true, messageKey: null },
    });
    expect(view).toMatchObject({ percent: 100, outcome: "delivered" });
  });

  it("a non-final time-out is not a failure", () => {
    const view = progressReducer(INITIAL_PROGRESS, {
      type: "end",
      frame: { reason: "timed_out", final: false, messageKey: null },
    });
    expect(view.outcome).toBe("timed_out");
  });
});

describe("Progress", () => {
  it("follows the order's stream: stage headline, percentage, retry suffix, delivery", () => {
    const onDelivered = vi.fn();
    renderWithApp(<Progress order={order({ state: "processing", media: {} })} onDelivered={onDelivered} />);
    const source = FakeEventSource.latest();
    expect(source.url).toBe(order().eventsPath);

    act(() => source.emit("progress", frame("writing_lyrics", 3, 0.25)));
    expect(screen.getByRole("status")).toHaveTextContent("Qoʻshiq matnini yozayapman");
    expect(screen.getByRole("progressbar", { name: "Tayyorlik" })).toHaveAttribute("aria-valuenow", "25");

    act(() => source.emit("progress", frame("composing_song", 5, 0.5, 2)));
    expect(screen.getByRole("status").textContent).toMatch(/bastalayapman.+2/);

    act(() => source.emit("end", { reason: "delivered", final: true, messageKey: null }));
    expect(onDelivered).toHaveBeenCalledTimes(1);
    expect(source.closed).toBe(true);
  });

  it("a failed song offers a fresh start", () => {
    renderWithApp(<Progress order={order({ state: "processing", media: {} })} onDelivered={() => undefined} />);
    act(() => FakeEventSource.latest().emit("end", { reason: "failed", final: true, messageKey: null }));
    expect(screen.getByRole("status")).toHaveTextContent("Bu qoʻshiq yigʻilmadi");
    expect(screen.getByRole("link", { name: "↩️ Qaytadan boshlash" })).toHaveAttribute("href", "/yangi?step=1&new=1");
  });

  it("closes the stream when unmounted", async () => {
    renderWithApp(<Progress order={order({ state: "processing", media: {} })} onDelivered={() => undefined} />);
    const source = FakeEventSource.latest();
    const { cleanup } = await import("@testing-library/react");
    act(() => cleanup());
    expect(source.closed).toBe(true);
  });
});
