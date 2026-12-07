/**
 * Per-browser conveniences only: which draft this tab was filling in, the purchase attempt's
 * idempotency key, the Rahmat page to go back to, where to land after sign-in. The server is
 * the record for every one of them — losing this storage (a private window, cleared site data)
 * costs a click, never a draft or a payment. Every access is guarded: storage can throw.
 */

const PREFIX = "bayram.web.";

function store(kind: "local" | "session"): Storage | null {
  try {
    return kind === "local" ? window.localStorage : window.sessionStorage;
  } catch {
    return null;
  }
}

function read(kind: "local" | "session", key: string): string | null {
  try {
    return store(kind)?.getItem(PREFIX + key) ?? null;
  } catch {
    return null;
  }
}

function write(kind: "local" | "session", key: string, value: string | null): void {
  try {
    const target = store(kind);
    if (target === null) return;
    if (value === null) target.removeItem(PREFIX + key);
    else target.setItem(PREFIX + key, value);
  } catch {
    /* Storage is a convenience; a refusal changes nothing the server holds. */
  }
}

export const draftIdStore = {
  get: () => read("local", "draftId"),
  set: (id: string | null) => write("local", "draftId", id),
};

export const languageStore = {
  get: () => read("local", "language"),
  set: (language: string) => write("local", "language", language),
};

/** One key per draft, so a retried press (or a reload) is the same purchase. */
export const idempotencyStore = {
  get: (draftId: string) => read("session", `idem.${draftId}`),
  set: (draftId: string, key: string | null) => write("session", `idem.${draftId}`, key),
};

/** The Rahmat page an intent opened, for the return page's "back to the payment page". */
export const checkoutUrlStore = {
  get: (ref: string) => read("session", `pay.${ref}`),
  set: (ref: string, url: string) => write("session", `pay.${ref}`, url),
};

/** Where the Telegram sign-in round trip should land. Same-origin paths only. */
export const afterLoginStore = {
  get: (): string | null => {
    const path = read("session", "afterLogin");
    return path !== null && path.startsWith("/") && !path.startsWith("//") ? path : null;
  },
  set: (path: string | null) => write("session", "afterLogin", path),
};

/**
 * The Mini App's `startapp` is answered once per launch: the SDK keeps the launch parameters
 * in sessionStorage, so without this a reload would route to the launch's page again. The
 * value itself is kept, so a NEW launch in the same webview (Rahmat's return,
 * `startapp=o_<ref>`, after an earlier `new_…`) is still answered.
 */
export const launchHandledStore = {
  get: () => read("session", "launchHandled"),
  set: (launch: string) => write("session", "launchHandled", launch),
};

/**
 * A `startapp=ref_<code>` attribution code, kept for this tab only. Nothing sends it yet:
 * recording attribution is M3 (WEB_AND_MINI_APP_BUILD_PLAN §5).
 */
export const referralStore = {
  get: () => read("session", "ref"),
  set: (code: string) => write("session", "ref", code),
};

/**
 * Who signed in on this browser, for the header's avatar only: the first name and Telegram's
 * photo URL from the signed login. Display only — the server's session is the identity.
 */
export interface StoredProfile {
  readonly firstName: string | null;
  readonly photoUrl: string | null;
}

export const profileStore = {
  get: (): StoredProfile | null => {
    const raw = read("local", "profile");
    if (raw === null) return null;
    try {
      const parsed = JSON.parse(raw) as Partial<StoredProfile>;
      return {
        firstName: typeof parsed.firstName === "string" ? parsed.firstName : null,
        photoUrl:
          typeof parsed.photoUrl === "string" && parsed.photoUrl.startsWith("https://")
            ? parsed.photoUrl
            : null,
      };
    } catch {
      return null;
    }
  },
  set: (profile: StoredProfile | null) =>
    write("local", "profile", profile === null ? null : JSON.stringify(profile)),
};
