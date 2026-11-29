/**
 * The never-throw HTTP core both SPAs build their API clients on.
 *
 * Taken from admin-dashboard/src/api/client.ts (WEB_AND_MINI_APP_BUILD_PLAN §4.7), with the
 * admin-only parts — the CSRF cookie names, the admin status table's wording — turned into
 * configuration. The admin console still carries its own copy; moving it onto this package is a
 * later, separate change.
 *
 * The three load-bearing properties are unchanged:
 *
 * **It never throws.** Every path out of `request()` returns an `ApiResult`. Offline, an abort,
 * a 500, a non-JSON body and a JSON body of the wrong shape all arrive as `{ok: false, code, …}`.
 *
 * **Every response is `safeParse`d.** A mismatch is `SCHEMA_DRIFT`, naming the endpoint and the
 * failing field paths.
 *
 * **Same origin, always.** Paths are relative. There is no CORS in this system by design.
 *
 * Two authentication shapes: `cookie` (the website: a session cookie plus an echoed CSRF token)
 * and `bearer` (the Mini App: a short-lived token minted from initData).
 */

import type { z } from "zod";

/** One zod issue, flattened to something an error banner can print. */
export interface SchemaIssue {
  /** Dotted path into the response body; `""` at the root. */
  readonly path: string;
  readonly message: string;
}

export interface ApiOk<T> {
  readonly ok: true;
  readonly data: T;
}

export interface ApiFailure {
  readonly ok: false;
  /** A server code or one of {@link CLIENT_ERROR_CODES}. */
  readonly code: string;
  /** Server messages are already redacted. Safe to render verbatim. */
  readonly message: string;
  /** The HTTP status. `0` when the request never reached the server. */
  readonly status: number;
  /** The route template that failed, e.g. `POST /api/drafts`. */
  readonly endpoint: string;
  /** From the correlation header or the envelope. `null` when there was no response. */
  readonly correlationId: string | null;
  /** Populated for `SCHEMA_DRIFT` only, and never empty when it is. */
  readonly issues: readonly SchemaIssue[] | null;
  /** `error.details` verbatim, or `null`. */
  readonly details: Record<string, unknown> | null;
  /** Parsed from `Retry-After`, in seconds. */
  readonly retryAfterS: number | null;
}

export type ApiResult<T> = ApiOk<T> | ApiFailure;

/** Codes this client invents. None of them ever appears on the wire. */
export const CLIENT_ERROR_CODES = {
  schemaDrift: "SCHEMA_DRIFT",
  network: "NETWORK_ERROR",
  aborted: "REQUEST_ABORTED",
  malformedBody: "MALFORMED_ERROR_BODY",
} as const;

export const DEFAULT_CORRELATION_HEADER = "X-Correlation-ID";
export const DEFAULT_RETRY_AFTER_HEADER = "Retry-After";

export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

/** How a request proves who sent it. */
export type AuthMode =
  | { readonly kind: "none" }
  | {
      /**
       * Website: the session cookie travels; non-GETs echo the CSRF token — read from
       * `getCsrfToken` when given (a token the server answered in a body, kept in memory),
       * otherwise from the readable cookie `csrfCookieName`.
       */
      readonly kind: "cookie";
      readonly csrfCookieName: string;
      readonly csrfHeaderName: string;
      readonly getCsrfToken?: () => string | null;
    }
  | {
      /** Mini App: `Authorization: Bearer <token>`. `null` sends no header. */
      readonly kind: "bearer";
      readonly getToken: () => string | null;
    };

export interface ClientConfig {
  readonly auth?: AuthMode;
  readonly correlationHeader?: string;
  readonly retryAfterHeader?: string;
  /** The message a transport failure carries. */
  readonly unreachableMessage?: (endpoint: string) => string;
}

export interface RequestOptions<T> {
  /** The route template a failure names, e.g. `GET /api/catalog`. */
  readonly endpoint: string;
  /** The concrete path. Relative and same-origin, never an absolute URL. */
  readonly path: string;
  readonly method?: HttpMethod;
  readonly body?: unknown;
  /** The schema a 2xx body must satisfy. Omit for a 204 / empty-body response. */
  readonly schema?: z.ZodType<T, z.ZodTypeDef, unknown>;
  readonly signal?: AbortSignal;
  /** Extra request headers (an idempotency key, say). */
  readonly headers?: Readonly<Record<string, string>>;
}

export interface ApiClient {
  /* A property, not a method: `const { request } = createClient()` must be safe to detach. */
  readonly request: <T>(options: RequestOptions<T>) => Promise<ApiResult<T>>;
}

/**
 * Read one cookie by name. `null` when absent, outside a browser, or when reading it throws —
 * `document.cookie` raises in a sandboxed frame and `decodeURIComponent` on a stray `%`.
 */
export function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  try {
    const prefix = `${name}=`;
    for (const chunk of document.cookie.split("; ")) {
      if (chunk.startsWith(prefix)) return decodeURIComponent(chunk.slice(prefix.length));
    }
  } catch {
    return null;
  }
  return null;
}

function authHeaders(auth: AuthMode, method: HttpMethod): Record<string, string> {
  switch (auth.kind) {
    case "none":
      return {};
    case "cookie": {
      if (method === "GET") return {};
      const csrf = auth.getCsrfToken === undefined ? readCookie(auth.csrfCookieName) : safeGet(auth.getCsrfToken);
      // Sent only when we have one: an absent header is a clean 403.
      return csrf === null ? {} : { [auth.csrfHeaderName]: csrf };
    }
    case "bearer": {
      const token = safeGet(auth.getToken);
      return token === null || token === "" ? {} : { Authorization: `Bearer ${token}` };
    }
  }
}

/** A token getter that throws is a missing token, never a thrown request. */
function safeGet(getter: () => string | null): string | null {
  try {
    const value = getter();
    return value === "" ? null : value;
  } catch {
    return null;
  }
}

/** Build a client. The returned `request` never throws. */
export function createClient(config: ClientConfig = {}): ApiClient {
  const auth: AuthMode = config.auth ?? { kind: "none" };
  const correlationHeader = config.correlationHeader ?? DEFAULT_CORRELATION_HEADER;
  const retryAfterHeader = config.retryAfterHeader ?? DEFAULT_RETRY_AFTER_HEADER;
  const unreachable =
    config.unreachableMessage ?? ((endpoint: string) => `${endpoint} could not be reached.`);

  async function request<T>(options: RequestOptions<T>): Promise<ApiResult<T>> {
    const { endpoint, path, method = "GET", body, schema, signal } = options;

    const headers: Record<string, string> = {
      ...(options.headers ?? {}),
      Accept: "application/json",
      ...authHeaders(auth, method),
    };
    if (body !== undefined) headers["Content-Type"] = "application/json";

    let response: Response;
    try {
      response = await fetch(path, {
        method,
        headers,
        credentials: auth.kind === "cookie" ? "include" : "same-origin",
        // The API never redirects; following one would send credentials somewhere nobody chose.
        redirect: "error",
        cache: "no-store",
        ...(body === undefined ? {} : { body: JSON.stringify(body) }),
        ...(signal === undefined ? {} : { signal }),
      });
    } catch (error: unknown) {
      const isAbort = error instanceof DOMException && error.name === "AbortError";
      return {
        ok: false,
        code: isAbort ? CLIENT_ERROR_CODES.aborted : CLIENT_ERROR_CODES.network,
        message: isAbort ? `${endpoint} was cancelled.` : unreachable(endpoint),
        status: 0,
        endpoint,
        correlationId: null,
        issues: null,
        details: null,
        retryAfterS: null,
      };
    }

    const correlationId = response.headers.get(correlationHeader);
    const retryAfterS = parseRetryAfter(response.headers.get(retryAfterHeader));

    if (!response.ok) {
      return await errorFailure(response, endpoint, correlationId, retryAfterS);
    }

    if (schema === undefined) {
      return { ok: true, data: undefined as T };
    }

    let payload: unknown;
    try {
      payload = await response.json();
    } catch {
      return {
        ok: false,
        code: CLIENT_ERROR_CODES.malformedBody,
        message: `${endpoint} answered ${String(response.status)} with a body that is not JSON.`,
        status: response.status,
        endpoint,
        correlationId,
        issues: null,
        details: null,
        retryAfterS,
      };
    }

    const parsed = schema.safeParse(payload);
    if (parsed.success) return { ok: true, data: parsed.data };

    const issues: SchemaIssue[] = parsed.error.issues.map((issue) => ({
      path: issue.path.join("."),
      message: issue.message,
    }));
    const first = issues[0];
    return {
      ok: false,
      code: CLIENT_ERROR_CODES.schemaDrift,
      message:
        `${endpoint} returned a body this build does not understand: ` +
        `${first === undefined ? "the response body" : `\`${first.path || "(root)"}\``} — ` +
        (first?.message ?? "no issue reported") +
        (issues.length > 1 ? ` (and ${String(issues.length - 1)} more)` : ""),
      status: response.status,
      endpoint,
      correlationId,
      issues,
      details: null,
      retryAfterS,
    };
  }

  return { request };
}

interface ErrorEnvelope {
  readonly code: string;
  readonly message: string;
  readonly correlationId: string;
  readonly details?: Record<string, unknown>;
}

async function errorFailure(
  response: Response,
  endpoint: string,
  correlationId: string | null,
  retryAfterS: number | null,
): Promise<ApiFailure> {
  let payload: unknown = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }

  const envelope = readEnvelope(payload);
  if (envelope !== null) {
    return {
      ok: false,
      code: envelope.code,
      message: envelope.message,
      status: response.status,
      endpoint,
      correlationId: envelope.correlationId || correlationId,
      issues: null,
      details: envelope.details ?? null,
      retryAfterS,
    };
  }

  return {
    ok: false,
    code: codeForStatus(response.status),
    message: `${endpoint} failed with HTTP ${String(response.status)}.`,
    status: response.status,
    endpoint,
    correlationId,
    issues: null,
    details: null,
    retryAfterS,
  };
}

/** `{error: {code, message, correlationId, details?}}`, hand-read so a bad body is not a second error. */
export function readEnvelope(payload: unknown): ErrorEnvelope | null {
  if (typeof payload !== "object" || payload === null) return null;
  const error: unknown = (payload as Record<string, unknown>)["error"];
  if (typeof error !== "object" || error === null) return null;
  const { code, message, correlationId, details } = error as Record<string, unknown>;
  if (typeof code !== "string" || typeof message !== "string") return null;
  return {
    code,
    message,
    correlationId: typeof correlationId === "string" ? correlationId : "",
    ...(typeof details === "object" && details !== null
      ? { details: details as Record<string, unknown> }
      : {}),
  };
}

/** Only for a body that never went through the envelope renderer. 405 is `CONFLICT`. */
export function codeForStatus(status: number): string {
  switch (status) {
    case 401:
      return "UNAUTHENTICATED";
    case 403:
      return "FORBIDDEN";
    case 404:
      return "NOT_FOUND";
    case 405:
      return "CONFLICT";
    case 415:
      return "UNSUPPORTED_MEDIA_TYPE";
    case 422:
      return "INVALID_INPUT";
    case 429:
      return "RATE_LIMITED";
    case 503:
      return "SERVICE_UNAVAILABLE";
    default:
      return status >= 500 ? "INTERNAL_ERROR" : "UNKNOWN";
  }
}

/** Seconds as a decimal string. */
export function parseRetryAfter(header: string | null): number | null {
  if (header === null) return null;
  const seconds = Number(header);
  return Number.isFinite(seconds) && seconds >= 0 ? seconds : null;
}
