import type { ColorScheme, Platform } from "./types";

/** The website adapter: the app draws its own CTA, history is the back stack. */
export function createWebPlatform(win: Window = window): Platform {
  let backListener: (() => void) | null = null;
  return {
    kind: "web",
    ready() {
      /* Nothing to signal: the browser shows the page as soon as it paints. */
    },
    colorScheme(): ColorScheme {
      return typeof win.matchMedia === "function" &&
        win.matchMedia("(prefers-color-scheme: light)").matches
        ? "light"
        : "dark";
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
    openExternal(url: string) {
      win.location.assign(url);
    },
  };
}
