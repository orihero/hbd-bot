import { describe, expect, it, vi } from "vitest";

import { FakeEventSource } from "@/test/fakes";

import { followOrderEvents } from "./events";

function follow() {
  const handlers = { onProgress: vi.fn(), onEnd: vi.fn(), onInterrupted: vi.fn(), onOpen: vi.fn() };
  const stop = followOrderEvents("/api/orders/x/events", handlers, (url) => new FakeEventSource(url));
  return { handlers, stop, source: FakeEventSource.latest() };
}

describe("followOrderEvents", () => {
  it("parses progress frames and ignores malformed ones", () => {
    const { handlers, source } = follow();
    source.emit("progress", { stage: "composing_song", status: "started", stepIndex: 5, progress: 0.5 });
    source.emit("progress", { stage: 1 });
    expect(handlers.onProgress).toHaveBeenCalledTimes(1);
    expect(handlers.onProgress.mock.calls[0]?.[0]).toMatchObject({ stage: "composing_song", progress: 0.5 });
  });

  it("closes on a final end and keeps listening after a non-final one", () => {
    const { handlers, source } = follow();
    source.emit("end", { reason: "timed_out", final: false, messageKey: null });
    expect(source.closed).toBe(false);
    source.emit("end", { reason: "delivered", final: true, messageKey: null });
    expect(source.closed).toBe(true);
    expect(handlers.onEnd).toHaveBeenCalledTimes(2);
  });

  it("reports a dropped connection, but not after it was stopped", () => {
    const { handlers, source, stop } = follow();
    source.onerror?.(new Event("error"));
    expect(handlers.onInterrupted).toHaveBeenCalledTimes(1);
    stop();
    source.onerror?.(new Event("error"));
    expect(handlers.onInterrupted).toHaveBeenCalledTimes(1);
    expect(source.closed).toBe(true);
  });
});
