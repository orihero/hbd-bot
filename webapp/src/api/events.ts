/**
 * The order's progress stream: `GET /api/orders/{id}/events` as server-sent events
 * (WEB_AND_MINI_APP_BUILD_PLAN §4.3 item 2; `webapi/routers/orders.py`).
 *
 * `EventSource` reconnects by itself and sends `Last-Event-ID`, so the server replays exactly
 * what was missed — nothing here keeps a cursor. A frame whose JSON does not match the schema
 * is dropped (a newer server's extra event must not crash an older page). A `final` end closes
 * the source; a non-final one (`timed_out`: the job is re-run) keeps it open.
 *
 * Same-origin and cookie-authenticated, like every other call: `withCredentials` stays off
 * because the stream is on our own origin.
 */
import {
  type EndFrame,
  type ProgressFrame,
  endEventSchema,
  progressEventSchema,
} from "./schemas";

/** The slice of `EventSource` used here, so a test can hand in a fake. */
export interface EventSourceLike {
  addEventListener(type: string, listener: (event: MessageEvent<string>) => void): void;
  close(): void;
  onerror: ((event: Event) => void) | null;
  onopen: ((event: Event) => void) | null;
}

export type EventSourceFactory = (url: string) => EventSourceLike;

export const browserEventSource: EventSourceFactory = (url) =>
  new EventSource(url);

export interface OrderEventHandlers {
  readonly onProgress: (frame: ProgressFrame) => void;
  readonly onEnd: (frame: EndFrame) => void;
  /** The connection dropped; the browser is retrying. */
  readonly onInterrupted?: () => void;
  /** The connection is (re)open. */
  readonly onOpen?: () => void;
}

function parse<T>(
  schema: { safeParse(input: unknown): { success: true; data: T } | { success: false } },
  raw: string,
): T | null {
  try {
    const parsed = schema.safeParse(JSON.parse(raw));
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}

/** Follow one order's stream. Returns the function that stops following it. */
export function followOrderEvents(
  eventsPath: string,
  handlers: OrderEventHandlers,
  factory: EventSourceFactory = browserEventSource,
): () => void {
  const source = factory(eventsPath);
  let closed = false;
  const close = () => {
    if (closed) return;
    closed = true;
    source.close();
  };
  source.addEventListener("progress", (event) => {
    const frame = parse(progressEventSchema, event.data);
    if (frame !== null) handlers.onProgress(frame);
  });
  source.addEventListener("end", (event) => {
    const frame = parse(endEventSchema, event.data);
    if (frame === null) return;
    if (frame.final) close();
    handlers.onEnd(frame);
  });
  source.onerror = () => {
    if (!closed) handlers.onInterrupted?.();
  };
  source.onopen = () => {
    if (!closed) handlers.onOpen?.();
  };
  return close;
}
