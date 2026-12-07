import { parseStartParam } from "./launch";
import { readChrome } from "./theme";
import type { ColorScheme, HapticKind, Platform, PrimaryAction } from "./types";
import { onVisible } from "./web";

/**
 * The slice of `window.Telegram.WebApp` this adapter uses (core.telegram.org/bots/webapps).
 * Declared here rather than taken from a types package so the surface we depend on is visible
 * in one place. Everything a client older than the first Mini App release lacks is optional,
 * and every optional call is gated by {@link TelegramWebApp.isVersionAtLeast}: the SDK defines
 * the newer methods on every client and THROWS `WebAppMethodUnsupported` on an old one.
 */
export interface TelegramWebApp {
  readonly initData: string;
  readonly initDataUnsafe?: { readonly start_param?: string };
  readonly version?: string;
  /** The client: "ios", "android", "android_x", "tdesktop", "macos", "web", "weba", … */
  readonly platform?: string;
  readonly colorScheme: ColorScheme;
  readonly isVersionAtLeast?: (version: string) => boolean;
  readonly ready: () => void;
  readonly expand: () => void;
  readonly requestFullscreen?: () => void;
  readonly setHeaderColor?: (color: string) => void;
  readonly setBackgroundColor?: (color: string) => void;
  readonly setBottomBarColor?: (color: string) => void;
  readonly openLink: (url: string, options?: { readonly try_instant_view?: boolean }) => void;
  readonly openTelegramLink?: (url: string) => void;
  readonly onEvent?: (eventType: string, handler: () => void) => void;
  readonly offEvent?: (eventType: string, handler: () => void) => void;
  readonly MainButton: {
    readonly setText: (text: string) => void;
    readonly show: () => void;
    readonly hide: () => void;
    readonly enable: () => void;
    readonly disable: () => void;
    readonly showProgress: (leaveActive?: boolean) => void;
    readonly hideProgress: () => void;
    readonly onClick: (callback: () => void) => void;
    readonly offClick: (callback: () => void) => void;
    readonly setParams?: (params: { readonly color?: string; readonly text_color?: string }) => void;
  };
  readonly BackButton: {
    readonly show: () => void;
    readonly hide: () => void;
    readonly onClick: (callback: () => void) => void;
    readonly offClick: (callback: () => void) => void;
  };
  readonly HapticFeedback?: {
    readonly impactOccurred: (style: "light" | "medium" | "heavy" | "rigid" | "soft") => void;
    readonly notificationOccurred: (type: "error" | "success" | "warning") => void;
    readonly selectionChanged: () => void;
  };
  readonly disableVerticalSwipes?: () => void;
  readonly enableVerticalSwipes?: () => void;
  readonly shareMessage?: (preparedMessageId: string, callback?: (sent: boolean) => void) => void;
  readonly shareToStory?: (mediaUrl: string, params?: { readonly text?: string }) => void;
  readonly downloadFile?: (
    params: { readonly url: string; readonly file_name: string },
    callback?: (accepted: boolean) => void,
  ) => void;
}

interface TelegramHost {
  readonly Telegram?: { readonly WebApp?: TelegramWebApp };
}

/**
 * The client version each optional capability arrived in (the Bot API changelog). A client
 * below it gets the web fallback, never the call.
 */
export const MIN_VERSION = {
  chromeColors: "6.1",
  bottomBarColor: "7.10",
  haptics: "6.1",
  verticalSwipes: "7.7",
  shareToStory: "7.8",
  shareMessage: "8.0",
  downloadFile: "8.0",
  fullscreen: "8.0",
} as const;

/**
 * The clients that open fullscreen. A phone's Mini App takes the whole screen; on Telegram
 * Desktop, macOS and the web clients fullscreen would take the whole MONITOR, so those keep
 * the ordinary expanded window.
 */
const FULLSCREEN_PLATFORMS: ReadonlySet<string> = new Set(["ios", "android", "android_x"]);

/** A story caption's bound for an account without Premium. */
export const STORY_TEXT_MAX = 200;

/** The Mini App's WebApp object, or `null` outside Telegram (or with no initData). */
export function findTelegramWebApp(win: Window = window): TelegramWebApp | null {
  const webApp = (win as unknown as TelegramHost).Telegram?.WebApp;
  // The SDK defines WebApp in any browser that loads it; only a real launch carries initData.
  return webApp !== undefined && webApp.initData !== "" ? webApp : null;
}

/** The Mini App adapter: MainButton, BackButton, Telegram's theme, initData and the rest. */
export function createTelegramPlatform(webApp: TelegramWebApp, doc: Document = document): Platform {
  let mainHandler: (() => void) | null = null;
  let backHandler: (() => void) | null = null;
  const startParam = parseStartParam(webApp.initDataUnsafe?.start_param);

  const atLeast = (version: string): boolean => {
    try {
      return webApp.isVersionAtLeast?.(version) ?? false;
    } catch {
      return false;
    }
  };
  const has = (name: keyof TelegramWebApp, version: string): boolean =>
    webApp[name] !== undefined && atLeast(version);

  return {
    kind: "telegram",
    ready() {
      webApp.ready();
      webApp.expand();
      // Fullscreen on phones (Bot API 8.0). Telegram then draws the status bar and its own
      // close/menu buttons over the page; styles/index.css keeps content below them using the
      // SDK's --tg-safe-area-inset-* / --tg-content-safe-area-inset-* variables.
      if (
        FULLSCREEN_PLATFORMS.has(webApp.platform ?? "") &&
        has("requestFullscreen", MIN_VERSION.fullscreen)
      ) {
        try {
          webApp.requestFullscreen?.();
        } catch {
          /* A refusal (fullscreenFailed) leaves the expanded window, which works the same. */
        }
      }
    },
    colorScheme() {
      return "light";
    },
    applyTheme(root) {
      // Always light, whatever Telegram's own theme is (platform/theme.ts): paint the client's
      // chrome in the palette instead of following themeParams.
      root.dataset["theme"] = "light";
      // styles/index.css reserves Telegram's safe areas only inside the Mini App.
      root.dataset["platform"] = "telegram";
      const chrome = readChrome(root);
      const call = (fn: ((color: string) => void) | undefined, color: string | null) => {
        if (fn === undefined || color === null) return;
        try {
          fn(color);
        } catch {
          /* An old client throws WebAppMethodUnsupported; its default colours stay. */
        }
      };
      if (atLeast(MIN_VERSION.chromeColors)) {
        call(webApp.setHeaderColor, chrome.header);
        call(webApp.setBackgroundColor, chrome.background);
      }
      if (atLeast(MIN_VERSION.bottomBarColor)) call(webApp.setBottomBarColor, chrome.bottomBar);
      if (chrome.button !== null && chrome.buttonText !== null) {
        try {
          webApp.MainButton.setParams?.({ color: chrome.button, text_color: chrome.buttonText });
        } catch {
          /* Telegram's own button colour stays. */
        }
      }
      return () => undefined;
    },
    setPrimaryAction(action: PrimaryAction | null) {
      const button = webApp.MainButton;
      if (mainHandler !== null) button.offClick(mainHandler);
      mainHandler = null;
      if (action === null) {
        button.hide();
        return;
      }
      mainHandler = action.onPress;
      button.setText(action.label);
      button.onClick(mainHandler);
      if (action.disabled === true) button.disable();
      else button.enable();
      if (action.busy === true) button.showProgress(false);
      else button.hideProgress();
      button.show();
    },
    rendersPrimaryActionNatively() {
      return true;
    },
    setBackAction(onBack) {
      const button = webApp.BackButton;
      if (backHandler !== null) button.offClick(backHandler);
      backHandler = onBack;
      if (onBack === null) {
        button.hide();
        return;
      }
      button.onClick(onBack);
      button.show();
    },
    initData() {
      return webApp.initData;
    },
    startParam() {
      return startParam;
    },
    openExternal(url: string) {
      // Rahmat's page in the browser over the Mini App (never Instant View: that is the
      // default); the order page polls meanwhile.
      webApp.openLink(url);
    },
    staysOpenAfterExternal() {
      return true;
    },
    openLinkNatively(url: string) {
      let parsed: URL;
      try {
        parsed = new URL(url, doc.baseURI);
      } catch {
        return false;
      }
      if (parsed.protocol !== "https:" && parsed.protocol !== "http:") return false;
      try {
        if (parsed.hostname === "t.me" && webApp.openTelegramLink !== undefined) {
          webApp.openTelegramLink(parsed.href);
        } else {
          webApp.openLink(parsed.href);
        }
        return true;
      } catch {
        // A client that refuses the call: let the anchor navigate rather than do nothing.
        return false;
      }
    },
    onResume(listener) {
      // `activated` (8.0) fires when the Mini App is brought back from a minimised state; the
      // visibility change covers older clients and returning from the browser. Both firing for
      // one return costs one extra poll, so they are not deduplicated.
      const stopVisible = onVisible(doc, listener);
      webApp.onEvent?.("activated", listener);
      return () => {
        stopVisible();
        webApp.offEvent?.("activated", listener);
      };
    },
    haptic(kind: HapticKind) {
      const feedback = webApp.HapticFeedback;
      if (feedback === undefined || !atLeast(MIN_VERSION.haptics)) return;
      try {
        if (kind === "selection") feedback.selectionChanged();
        else if (kind === "impact") feedback.impactOccurred("light");
        else feedback.notificationOccurred(kind);
      } catch {
        /* Haptics are a garnish; a client that refuses them changes nothing. */
      }
    },
    setVerticalSwipes(allowed: boolean) {
      if (!atLeast(MIN_VERSION.verticalSwipes)) return;
      if (allowed) webApp.enableVerticalSwipes?.();
      else webApp.disableVerticalSwipes?.();
    },
    canShareMessage() {
      return has("shareMessage", MIN_VERSION.shareMessage);
    },
    shareMessage(preparedMessageId: string) {
      const share = webApp.shareMessage;
      if (share === undefined || !atLeast(MIN_VERSION.shareMessage)) return Promise.resolve(false);
      return new Promise<boolean>((resolve) => {
        try {
          share(preparedMessageId, (sent) => resolve(sent));
        } catch {
          resolve(false);
        }
      });
    },
    canShareToStory() {
      return has("shareToStory", MIN_VERSION.shareToStory);
    },
    shareToStory({ mediaUrl, text }) {
      if (!atLeast(MIN_VERSION.shareToStory)) return;
      webApp.shareToStory?.(mediaUrl, { text: text.slice(0, STORY_TEXT_MAX) });
    },
    canDownloadFile() {
      return has("downloadFile", MIN_VERSION.downloadFile);
    },
    downloadFile({ url, fileName }) {
      const download = webApp.downloadFile;
      if (download === undefined || !atLeast(MIN_VERSION.downloadFile)) return Promise.resolve(false);
      return new Promise<boolean>((resolve) => {
        try {
          download({ url, file_name: fileName }, (accepted) => resolve(accepted));
        } catch {
          resolve(false);
        }
      });
    },
  };
}
