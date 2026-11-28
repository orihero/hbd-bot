import type { ColorScheme, Platform, PrimaryAction } from "./types";

/**
 * The slice of `window.Telegram.WebApp` this adapter uses. Declared here rather than taken from
 * a types package: the SDK script is vendored under 'self' (M2), and the surface we depend on
 * should be visible in one place.
 */
export interface TelegramWebApp {
  readonly initData: string;
  readonly colorScheme: ColorScheme;
  readonly ready: () => void;
  readonly expand: () => void;
  readonly openLink: (url: string) => void;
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
  };
  readonly BackButton: {
    readonly show: () => void;
    readonly hide: () => void;
    readonly onClick: (callback: () => void) => void;
    readonly offClick: (callback: () => void) => void;
  };
}

interface TelegramHost {
  readonly Telegram?: { readonly WebApp?: TelegramWebApp };
}

/** The Mini App's WebApp object, or `null` outside Telegram (or with no initData). */
export function findTelegramWebApp(win: Window = window): TelegramWebApp | null {
  const webApp = (win as unknown as TelegramHost).Telegram?.WebApp;
  // The SDK defines WebApp in any browser that loads it; only a real launch carries initData.
  return webApp !== undefined && webApp.initData !== "" ? webApp : null;
}

/** The Mini App adapter: MainButton, BackButton, Telegram's theme, initData. */
export function createTelegramPlatform(webApp: TelegramWebApp): Platform {
  let mainHandler: (() => void) | null = null;
  let backHandler: (() => void) | null = null;
  return {
    kind: "telegram",
    ready() {
      webApp.ready();
      webApp.expand();
    },
    colorScheme() {
      return webApp.colorScheme;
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
    openExternal(url: string) {
      webApp.openLink(url);
    },
  };
}
