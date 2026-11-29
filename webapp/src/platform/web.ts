import type { ColorScheme, Platform } from "./types";

/** Fire `listener` when the tab becomes visible again. Shared by both adapters. */
export function onVisible(doc: Document, listener: () => void): () => void {
  const handler = () => {
    if (doc.visibilityState === "visible") listener();
  };
  doc.addEventListener("visibilitychange", handler);
  return () => doc.removeEventListener("visibilitychange", handler);
}

/** The website adapter: the app draws its own CTA, history is the back stack. */
export function createWebPlatform(win: Window = window): Platform {
  let backListener: (() => void) | null = null;
  const colorScheme = (): ColorScheme =>
    typeof win.matchMedia === "function" &&
    win.matchMedia("(prefers-color-scheme: light)").matches
      ? "light"
      : "dark";
  return {
    kind: "web",
    ready() {
      /* Nothing to signal: the browser shows the page as soon as it paints. */
    },
    colorScheme,
    applyTheme(root) {
      root.dataset["theme"] = colorScheme();
      return () => undefined;
    },
    setPrimaryAction() {
      /* Rendered in-page by the screen; see rendersPrimaryActionNatively(). */
    },
    rendersPrimaryActionNatively() {
      return false;
    },
    setBackAction(onBack) {
      if (backListener !== null) win.removeEventListener("popstate", backListener);
      backListener = onBack;
      if (onBack !== null) win.addEventListener("popstate", onBack);
    },
    initData() {
      return null;
    },
    startParam() {
      // `?ref=` attribution on the website is M3 (WEB_AND_MINI_APP_BUILD_PLAN §5).
      return null;
    },
    openExternal(url: string) {
      win.location.assign(url);
    },
    staysOpenAfterExternal() {
      return false;
    },
    openLinkNatively() {
      // The anchor's own navigation (and its `target`) is the website's behaviour.
      return false;
    },
    onResume(listener) {
      return onVisible(win.document, listener);
    },
    haptic() {
      /* No haptics on the web: navigator.vibrate is Android-only and reads as a fault. */
    },
    setVerticalSwipes() {
      /* A browser tab is not closed by a swipe. */
    },
    canShareMessage() {
      return false;
    },
    shareMessage() {
      return Promise.resolve(false);
    },
    canShareToStory() {
      return false;
    },
    shareToStory() {
      /* Telegram only. */
    },
    canDownloadFile() {
      // The page's own `<a download>` is the web's download.
      return false;
    },
    downloadFile() {
      return Promise.resolve(false);
    },
  };
}
