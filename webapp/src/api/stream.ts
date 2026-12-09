/**
 * Server-sent events over `fetch`, for the Mini App (WEB_AND_MINI_APP_BUILD_PLAN §11).
 *
 * `EventSource` cannot send a header, and the Mini App's identity is an `Authorization:
 * Bearer` token held in memory (api/miniapp.ts) — there is no cookie to ride on. This is the
 * slice of `EventSource` that api/events.ts uses ({@link EventSourceLike}), rebuilt on
 * `fetch` with the same promises the browser's gives:
 *
 * * **resume**: the last `id:` seen is sent back as `Last-Event-ID` on every reconnect, so the
 *   server replays exactly what was missed (`webapi/routers/orders.py`);
 * * **retry**: a dropped or failed connection reconnects after `retry:` (default 3 s), and
 *   `onerror` fires each time, as `EventSource`'s does;
 * * **give up** on an answer that cannot change by retrying (a 4xx other than 401/408/429,
 *   or a 204), as `EventSource` closes itself on a non-200;
 * * a 401 renews the bearer once and reconnects at once; a 401 straight after that renewal
 *   (or a refused renewal) is final.
 *
 * Parsing follows the HTML spec's event-stream rules: lines end in CR, LF or CRLF; `:` starts a
 * comment; one optional space after the colon is dropped; a blank line dispatches.
 */
import type { EventSourceFactory, EventSourceLike } from "./events";

export const DEFAULT_RETRY_MS = 3_000;

export interface FetchEventSourceOptions {
  /** The auth headers for one connection attempt (waits for a token). */
  readonly headers: () => Promise<Readonly<Record<string, string>>>;
  /** Renew the credential after a 401. `false` → treat it as final. */
  readonly renew?: () => Promise<boolean>;
  readonly fetchImpl?: typeof fetch;
  readonly retryMs?: number;
}

type Listener = (event: MessageEvent<string>) => void;

class FetchEventSource implements EventSourceLike {
  onerror: ((event: Event) => void) | null = null;
  onopen: ((event: Event) => void) | null = null;
  private readonly listeners = new Map<string, Listener[]>();
  private closed = false;
  private lastEventId: string | null = null;
  private retryMs: number;
  private controller: AbortController | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;

  constructor(
    private readonly url: string,
    private readonly options: FetchEventSourceOptions,
  ) {
    this.retryMs = options.retryMs ?? DEFAULT_RETRY_MS;
    // Connect after the caller has attached its listeners (followOrderEvents does so at once).
    this.timer = setTimeout(() => void this.connect(false), 0);
  }

  addEventListener(type: string, listener: Listener): void {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  close(): void {
    this.closed = true;
    clearTimeout(this.timer);
    this.controller?.abort();
  }

  /** A method, not the field: `close()` may run while an `await` below is pending. */
  private isClosed(): boolean {
    return this.closed;
  }

  private async connect(renewed: boolean): Promise<void> {
    if (this.closed) return;
    const controller = new AbortController();
    this.controller = controller;
    const fetchImpl = this.options.fetchImpl ?? fetch;
    let final = false;
    try {
      const headers: Record<string, string> = {
        Accept: "text/event-stream",
        ...(await this.options.headers()),
      };
      if (this.lastEventId !== null) headers["Last-Event-ID"] = this.lastEventId;
      if (this.isClosed()) return;
      const response = await fetchImpl(this.url, {
        headers,
        signal: controller.signal,
        credentials: "same-origin",
        cache: "no-store",
      });
      if (response.status === 401 && !renewed && this.options.renew !== undefined) {
        if (await this.options.renew()) {
          void this.connect(true);
          return;
        }
        final = true;
      } else if (response.status === 401 && renewed) {
        // A fresh bearer refused as well: renewing again would mint a session per retry.
        final = true;
      } else if (response.status === 204) {
        final = true;
      } else if (!response.ok) {
        final = ![401, 408, 429].includes(response.status) && response.status < 500;
      } else if (response.body !== null) {
        this.onopen?.(new Event("open"));
        await this.read(response.body);
      }
    } catch {
      /* A transport failure or an abort; the abort is ours only after close(). */
    }
    if (this.isClosed()) return;
    this.onerror?.(new Event("error"));
    if (final) {
      this.closed = true;
      return;
    }
    this.timer = setTimeout(() => void this.connect(false), this.retryMs);
  }

  private async read(body: ReadableStream<Uint8Array>): Promise<void> {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    let type = "";
    let data: string[] = [];
    let id: string | null = null;
    const dispatch = () => {
      if (id !== null) this.lastEventId = id;
      id = null;
      if (data.length > 0) {
        const event = new MessageEvent<string>(type || "message", {
          data: data.join("\n"),
          lastEventId: this.lastEventId ?? "",
        });
        for (const listener of this.listeners.get(type || "message") ?? []) listener(event);
      }
      type = "";
      data = [];
    };
    const line = (text: string) => {
      if (text === "") {
        dispatch();
        return;
      }
      if (text.startsWith(":")) return;
      const colon = text.indexOf(":");
      const field = colon === -1 ? text : text.slice(0, colon);
      let value = colon === -1 ? "" : text.slice(colon + 1);
      if (value.startsWith(" ")) value = value.slice(1);
      if (field === "event") type = value;
      else if (field === "data") data.push(value);
      else if (field === "id" && !value.includes("\0")) id = value;
      else if (field === "retry" && /^\d+$/.test(value)) this.retryMs = Number(value);
    };
    for (;;) {
      const { done, value } = await reader.read();
      if (this.isClosed()) return;
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      // A lone CR at the very end may be the first half of a CRLF; keep it for the next chunk.
      const lines = buffer.split(/\r\n|\r(?!$)|\n/);
      buffer = lines.pop() ?? "";
      for (const text of lines) line(text);
      if (done) return;
    }
  }
}

/** An {@link EventSourceFactory} whose sources carry the Mini App's bearer. */
export function fetchEventSource(options: FetchEventSourceOptions): EventSourceFactory {
  return (url) => new FetchEventSource(url, options);
}
