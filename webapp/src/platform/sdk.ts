/**
 * Loading Telegram's `telegram-web-app.js` — only for a Mini App launch.
 *
 * Telegram requires the script from its own origin (it is updated with every client release,
 * so a vendored copy goes stale and a pinned SRI hash breaks on Telegram's schedule). The web
 * API's CSP therefore allows `https://telegram.org` in `script-src` (`bayram.webapi.csp`). A
 * website visitor never fetches it: the script is injected only when the URL carries
 * Telegram's launch parameters (`#tgWebAppData=…`), or when this tab already holds the ones
 * the SDK saved on a previous load (a reload inside Telegram).
 */

export const TELEGRAM_SDK_URL = "https://telegram.org/js/telegram-web-app.js";

/** The SDK's own sessionStorage key for the launch parameters (`__telegram__` + `initParams`). */
const SDK_STORED_PARAMS = "__telegram__initParams";
const LAUNCH_HASH = /(?:^#|&)tgWebApp(?:Data|Version|Platform)=/;

/** Give up on the script after this long and run as the website. */
export const SDK_TIMEOUT_MS = 5_000;

export function isTelegramLaunch(win: Window = window): boolean {
  if (LAUNCH_HASH.test(win.location.hash)) return true;
  try {
    return win.sessionStorage.getItem(SDK_STORED_PARAMS) !== null;
  } catch {
    return false;
  }
}

/** Inject the SDK once. Resolves `true` when it loaded, `false` on an error or a timeout. */
export function loadTelegramSdk(doc: Document = document, timeoutMs = SDK_TIMEOUT_MS): Promise<boolean> {
  return new Promise((resolve) => {
    const script = doc.createElement("script");
    let settled = false;
    const settle = (loaded: boolean) => {
      if (settled) return;
      settled = true;
      clearTimeout(timer);
      resolve(loaded);
    };
    const timer = setTimeout(() => settle(false), timeoutMs);
    script.src = TELEGRAM_SDK_URL;
    script.async = true;
    script.referrerPolicy = "no-referrer";
    script.addEventListener("load", () => settle(true));
    script.addEventListener("error", () => settle(false));
    doc.head.appendChild(script);
  });
}

/**
 * Drop Telegram's launch parameters from the address once the SDK has read them: the
 * fragment carries `initData`, a credential for 24 hours, and the SDK keeps its own copy in
 * sessionStorage for a reload. Our router's paths never need the fragment.
 *
 * Returns `true` when there was a fragment to drop — i.e. this load is a NEW launch of the
 * Mini App. A reload inside the same launch finds the address already scrubbed: `false`.
 */
export function scrubLaunchHash(win: Window = window): boolean {
  if (!LAUNCH_HASH.test(win.location.hash)) return false;
  win.history.replaceState(win.history.state, "", win.location.pathname + win.location.search);
  return true;
}
