import { afterEach, describe, expect, it, vi } from "vitest";

import { followOrderEvents } from "./events";
import { fetchEventSource } from "./stream";

const encoder = new TextEncoder();

/** A streaming 200 whose body arrives in the given chunks, then ends. */
function streamed(chunks: readonly string[]): Response {
  const body = new ReadableStream<Uint8Array>({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
  return new Response(body, { status: 200, headers: { "Content-Type": "text/event-stream" } });
}

const PROGRESS = JSON.stringify({ stage: "composing_song", status: "started", progress: 0.4 });
const END = JSON.stringify({ reason: "delivered", final: true, messageKey: null });

afterEach(() => {
  vi.useRealTimers();
});

describe("fetchEventSource", () => {
  it("carries the bearer, parses split frames, resumes from the last id and stops on a final end", async () => {
    const calls: { url: string; headers: Record<string, string> }[] = [];
    const responses = [
      // A frame split across chunks, CRLF endings, a comment and a retry hint.
      streamed([": hello\r\nretry: 5\r\nid: 1-0\r\nevent: prog", `ress\r\ndata: ${PROGRESS}\r\n\r\n`]),
      streamed([`id: 2-0\nevent: end\ndata: ${END}\n\n`]),
    ];
    const fetchImpl = vi.fn((url: RequestInfo | URL, init?: RequestInit) => {
      calls.push({ url: url instanceof Request ? url.url : url.toString(), headers: init?.headers as Record<string, string> });
      return Promise.resolve(responses.shift() ?? new Response(null, { status: 204 }));
    });
    const factory = fetchEventSource({
      headers: () => Promise.resolve({ Authorization: "Bearer tok" }),
      fetchImpl: fetchImpl,
    });
    const onProgress = vi.fn();
    const onEnd = vi.fn();
    const onInterrupted = vi.fn();

    followOrderEvents("/api/orders/o1/events", { onProgress, onEnd, onInterrupted }, factory);

    await vi.waitFor(() => expect(onEnd).toHaveBeenCalled(), { timeout: 2_000 });
    expect(onProgress).toHaveBeenCalledWith(expect.objectContaining({ stage: "composing_song", progress: 0.4 }));
    expect(onEnd).toHaveBeenCalledWith(expect.objectContaining({ reason: "delivered", final: true }));
    expect(calls[0]?.headers["Authorization"]).toBe("Bearer tok");
    expect(calls[0]?.headers["Accept"]).toBe("text/event-stream");
    expect(calls[0]?.headers["Last-Event-ID"]).toBeUndefined();
    // The first stream ended without a final end: it reconnected with the id it had seen.
    expect(onInterrupted).toHaveBeenCalledTimes(1);
    expect(calls[1]?.headers["Last-Event-ID"]).toBe("1-0");
    // The final end closed the source: no third connection.
    await new Promise((resolve) => setTimeout(resolve, 20));
    expect(fetchImpl).toHaveBeenCalledTimes(2);
  });

  it("renews the bearer once on a 401 and reconnects at once", async () => {
    const responses = [new Response(null, { status: 401 }), streamed([`event: end\ndata: ${END}\n\n`])];
    const fetchImpl = vi.fn(() => Promise.resolve(responses.shift() ?? new Response(null, { status: 204 })));
    const renew = vi.fn(() => Promise.resolve(true));
    const onEnd = vi.fn();
    followOrderEvents(
      "/api/orders/o1/events",
      { onProgress: vi.fn(), onEnd },
      fetchEventSource({ headers: () => Promise.resolve({}), renew, fetchImpl: fetchImpl }),
    );
    await vi.waitFor(() => expect(onEnd).toHaveBeenCalled(), { timeout: 2_000 });
    expect(renew).toHaveBeenCalledTimes(1);
  });

  it("stops after a 401 that comes back right after a renewal, instead of renewing forever", async () => {
    const fetchImpl = vi.fn(() => Promise.resolve(new Response(null, { status: 401 })));
    const renew = vi.fn(() => Promise.resolve(true));
    const onerror = vi.fn();
    const source = fetchEventSource({
      headers: () => Promise.resolve({}),
      renew,
      fetchImpl: fetchImpl,
      retryMs: 5,
    })("/api/orders/o1/events");
    source.onerror = onerror;
    await vi.waitFor(() => expect(onerror).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 40));
    expect(renew).toHaveBeenCalledTimes(1);
    expect(fetchImpl).toHaveBeenCalledTimes(2);
    expect(onerror).toHaveBeenCalledTimes(1);
  });

  it("gives up on a 404, as EventSource does, and close() stops a pending retry", async () => {
    const fetchImpl = vi.fn(() => Promise.resolve(new Response(null, { status: 404 })));
    const onerror = vi.fn();
    const source = fetchEventSource({
      headers: () => Promise.resolve({}),
      fetchImpl: fetchImpl,
      retryMs: 5,
    })("/api/orders/o1/events");
    source.onerror = onerror;
    await vi.waitFor(() => expect(onerror).toHaveBeenCalled());
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(fetchImpl).toHaveBeenCalledTimes(1);

    const failing = vi.fn(() => Promise.resolve(new Response(null, { status: 503 })));
    const retrying = fetchEventSource({
      headers: () => Promise.resolve({}),
      fetchImpl: failing,
      retryMs: 5,
    })("/api/orders/o1/events");
    await vi.waitFor(() => expect(failing.mock.calls.length).toBeGreaterThanOrEqual(2));
    retrying.close();
    const calls = failing.mock.calls.length;
    await new Promise((resolve) => setTimeout(resolve, 30));
    expect(failing.mock.calls.length).toBe(calls);
  });
});
