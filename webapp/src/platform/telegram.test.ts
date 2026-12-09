import { afterEach, describe, expect, it, vi } from "vitest";

import { detectPlatform } from "./index";
import { parseStartParam } from "./launch";
import { isTelegramLaunch, loadTelegramSdk, scrubLaunchHash, TELEGRAM_SDK_URL } from "./sdk";
import { STORY_TEXT_MAX, type TelegramWebApp } from "./telegram";
import { readChrome } from "./theme";
import type { ColorScheme } from "./types";

type Mutable<T> = { -readonly [K in keyof T]: T[K] };

/** A `window.Telegram.WebApp` double of a client at `version`, every call a spy. */
function webAppAt(version: string, overrides: Partial<TelegramWebApp> = {}) {
  const handlers = new Map<string, Set<() => void>>();
  const button = () => ({
    setText: vi.fn(),
    show: vi.fn(),
    hide: vi.fn(),
    enable: vi.fn(),
    disable: vi.fn(),
    showProgress: vi.fn(),
    hideProgress: vi.fn(),
    onClick: vi.fn(),
    offClick: vi.fn(),
    setParams: vi.fn(),
  });
  const webApp = {
    initData: "query_id=1&user=%7B%7D&hash=abc",
    initDataUnsafe: { start_param: "o_pay_Ref-1" },
    version,
    colorScheme: "dark" as ColorScheme,
    setHeaderColor: vi.fn(),
    setBackgroundColor: vi.fn(),
    setBottomBarColor: vi.fn(),
    isVersionAtLeast: (wanted: string) => {
      const [a = 0, b = 0] = version.split(".").map(Number);
      const [c = 0, d = 0] = wanted.split(".").map(Number);
      return a > c || (a === c && b >= d);
    },
    ready: vi.fn(),
    expand: vi.fn(),
    openLink: vi.fn(),
    onEvent: vi.fn((type: string, handler: () => void) => {
      handlers.set(type, new Set([...(handlers.get(type) ?? []), handler]));
    }),
    offEvent: vi.fn((type: string, handler: () => void) => {
      handlers.get(type)?.delete(handler);
    }),
    MainButton: button(),
    BackButton: button(),
    HapticFeedback: { impactOccurred: vi.fn(), notificationOccurred: vi.fn(), selectionChanged: vi.fn() },
    disableVerticalSwipes: vi.fn(),
    enableVerticalSwipes: vi.fn(),
    shareMessage: vi.fn((_id: string, callback?: (sent: boolean) => void) => callback?.(true)),
    shareToStory: vi.fn(),
    downloadFile: vi.fn((_params: unknown, callback?: (accepted: boolean) => void) => callback?.(true)),
    ...overrides,
  } satisfies TelegramWebApp;
  const fire = (type: string) => {
    for (const handler of handlers.get(type) ?? []) handler();
  };
  return { webApp: webApp as Mutable<typeof webApp>, fire };
}

/** The palette's chrome tokens, inline (jsdom does not apply styles/tokens.css). */
function setChromeTokens(root: HTMLElement): void {
  root.style.setProperty("--tg-header", "#0B63CE");
  root.style.setProperty("--tg-background", "#f5f9ff");
  root.style.setProperty("--tg-bottom-bar", "#ffffff");
  root.style.setProperty("--tg-button", "#ffd87a");
  root.style.setProperty("--tg-button-text", "#00163a");
}

function telegramWindow(webApp: TelegramWebApp): Window {
  return Object.assign(Object.create(window) as Window, { Telegram: { WebApp: webApp } });
}

afterEach(() => {
  document.documentElement.removeAttribute("style");
  delete document.documentElement.dataset["theme"];
});

describe("the Telegram adapter on a current client", () => {
  it("stays light in a dark Telegram and paints the client's chrome in the palette", () => {
    const { webApp } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    const root = document.documentElement;
    setChromeTokens(root);

    platform.applyTheme(root);
    expect(webApp.colorScheme).toBe("dark");
    expect(platform.colorScheme()).toBe("light");
    expect(root.dataset["theme"]).toBe("light");
    expect(root.style.getPropertyValue("--color-bg")).toBe("");
    expect(webApp.setHeaderColor).toHaveBeenCalledWith("#0b63ce");
    expect(webApp.setBackgroundColor).toHaveBeenCalledWith("#f5f9ff");
    expect(webApp.setBottomBarColor).toHaveBeenCalledWith("#ffffff");
    expect(webApp.MainButton.setParams).toHaveBeenCalledWith({ color: "#ffd87a", text_color: "#00163a" });
    expect(webApp.onEvent).not.toHaveBeenCalledWith("themeChanged", expect.any(Function));
  });

  it("leaves the chrome alone on a client too old to take colours", () => {
    const { webApp } = webAppAt("6.0");
    const platform = detectPlatform(telegramWindow(webApp));
    const root = document.documentElement;
    setChromeTokens(root);

    platform.applyTheme(root);
    expect(root.dataset["theme"]).toBe("light");
    expect(webApp.setHeaderColor).not.toHaveBeenCalled();
    expect(webApp.setBackgroundColor).not.toHaveBeenCalled();
    expect(webApp.setBottomBarColor).not.toHaveBeenCalled();
  });

  it("parses the launch's startapp parameter", () => {
    const { webApp } = webAppAt("8.0");
    expect(detectPlatform(telegramWindow(webApp)).startParam()).toEqual({ kind: "order", ref: "pay_Ref-1" });
  });

  it("plays haptics by kind", () => {
    const { webApp } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    platform.haptic("selection");
    platform.haptic("success");
    platform.haptic("impact");
    expect(webApp.HapticFeedback.selectionChanged).toHaveBeenCalledTimes(1);
    expect(webApp.HapticFeedback.notificationOccurred).toHaveBeenCalledWith("success");
    expect(webApp.HapticFeedback.impactOccurred).toHaveBeenCalledWith("light");
  });

  it("shares a prepared message and resolves with Telegram's answer", async () => {
    const { webApp } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    expect(platform.canShareMessage()).toBe(true);
    await expect(platform.shareMessage("prep-1")).resolves.toBe(true);
    expect(webApp.shareMessage).toHaveBeenCalledWith("prep-1", expect.any(Function));

    webApp.shareMessage = vi.fn((_id: string, callback?: (sent: boolean) => void) => callback?.(false));
    await expect(platform.shareMessage("prep-2")).resolves.toBe(false);
  });

  it("downloads through Telegram's prompt with the file name, and posts a story with a bounded caption", async () => {
    const { webApp } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    await expect(
      platform.downloadFile({ url: "https://app.test/m/1/s/k?dl=1", fileName: "Dilnoza-uchun.mp3" }),
    ).resolves.toBe(true);
    expect(webApp.downloadFile).toHaveBeenCalledWith(
      { url: "https://app.test/m/1/s/k?dl=1", file_name: "Dilnoza-uchun.mp3" },
      expect.any(Function),
    );

    platform.shareToStory({ mediaUrl: "https://app.test/m/story.png", text: "x".repeat(300) });
    expect(webApp.shareToStory).toHaveBeenCalledWith("https://app.test/m/story.png", {
      text: "x".repeat(STORY_TEXT_MAX),
    });
  });

  it("locks and releases vertical swipes", () => {
    const { webApp } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    platform.setVerticalSwipes(false);
    platform.setVerticalSwipes(true);
    expect(webApp.disableVerticalSwipes).toHaveBeenCalledTimes(1);
    expect(webApp.enableVerticalSwipes).toHaveBeenCalledTimes(1);
  });

  it("reports a resume on `activated` and when the page becomes visible, until unsubscribed", () => {
    const { webApp, fire } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    const listener = vi.fn();
    const stop = platform.onResume(listener);

    fire("activated");
    document.dispatchEvent(new Event("visibilitychange"));
    expect(listener).toHaveBeenCalledTimes(2);

    stop();
    fire("activated");
    document.dispatchEvent(new Event("visibilitychange"));
    expect(listener).toHaveBeenCalledTimes(2);
  });

  it("keeps the app open after opening Rahmat's page", () => {
    const { webApp } = webAppAt("8.0");
    const platform = detectPlatform(telegramWindow(webApp));
    platform.openExternal("https://checkout.rhmt.uz/i/1");
    expect(webApp.openLink).toHaveBeenCalledWith("https://checkout.rhmt.uz/i/1");
    expect(platform.staysOpenAfterExternal()).toBe(true);
  });

  it("opens a t.me link in Telegram and any other link over the app, never in its webview", () => {
    const openTelegramLink = vi.fn();
    const { webApp } = webAppAt("8.0", { openTelegramLink });
    const platform = detectPlatform(telegramWindow(webApp));
    expect(platform.openLinkNatively("https://t.me/bayram_uzbot")).toBe(true);
    expect(openTelegramLink).toHaveBeenCalledWith("https://t.me/bayram_uzbot");
    expect(platform.openLinkNatively("https://wa.me/?text=hi")).toBe(true);
    expect(webApp.openLink).toHaveBeenCalledWith("https://wa.me/?text=hi");
    // Not a web link: left to the anchor.
    expect(platform.openLinkNatively("mailto:a@b.test")).toBe(false);
  });
});

describe("fullscreen", () => {
  it.each(["ios", "android", "android_x"])("opens fullscreen on a %s phone", (client) => {
    const { webApp } = webAppAt("8.0", { platform: client, requestFullscreen: vi.fn() });
    detectPlatform(telegramWindow(webApp)).ready();
    expect(webApp.ready).toHaveBeenCalled();
    expect(webApp.expand).toHaveBeenCalled();
    expect(webApp.requestFullscreen).toHaveBeenCalledOnce();
  });

  it.each(["tdesktop", "macos", "web", "weba", "unknown"])(
    "keeps the expanded window on %s, where fullscreen would take the whole monitor",
    (client) => {
      const { webApp } = webAppAt("8.0", { platform: client, requestFullscreen: vi.fn() });
      detectPlatform(telegramWindow(webApp)).ready();
      expect(webApp.expand).toHaveBeenCalled();
      expect(webApp.requestFullscreen).not.toHaveBeenCalled();
    },
  );

  it("never asks a client older than Bot API 8.0", () => {
    const { webApp } = webAppAt("7.10", { platform: "ios", requestFullscreen: vi.fn() });
    detectPlatform(telegramWindow(webApp)).ready();
    expect(webApp.requestFullscreen).not.toHaveBeenCalled();
  });

  it("survives a client that refuses", () => {
    const requestFullscreen = vi.fn(() => {
      throw new Error("WebAppMethodUnsupported");
    });
    const { webApp } = webAppAt("8.0", { platform: "android", requestFullscreen });
    expect(() => detectPlatform(telegramWindow(webApp)).ready()).not.toThrow();
    expect(webApp.expand).toHaveBeenCalled();
  });

  it("marks the page as the Mini App so the safe areas apply", () => {
    const { webApp } = webAppAt("8.0", { platform: "ios" });
    const root = document.documentElement;
    setChromeTokens(root);
    detectPlatform(telegramWindow(webApp)).applyTheme(root);
    expect(root.dataset["platform"]).toBe("telegram");
  });
});

describe("the Telegram adapter on an old client", () => {
  it("offers none of the newer calls and never makes them (the SDK would throw)", async () => {
    const throwing = () => {
      throw new Error("WebAppMethodUnsupported");
    };
    const { webApp } = webAppAt("6.0", {
      shareMessage: vi.fn(throwing),
      downloadFile: vi.fn(throwing),
      shareToStory: vi.fn(throwing),
      disableVerticalSwipes: vi.fn(throwing),
    });
    const platform = detectPlatform(telegramWindow(webApp));

    expect(platform.canShareMessage()).toBe(false);
    expect(platform.canShareToStory()).toBe(false);
    expect(platform.canDownloadFile()).toBe(false);
    await expect(platform.shareMessage("x")).resolves.toBe(false);
    await expect(platform.downloadFile({ url: "https://a.test/x", fileName: "x.mp3" })).resolves.toBe(false);
    platform.shareToStory({ mediaUrl: "https://a.test/x.png", text: "t" });
    platform.setVerticalSwipes(false);
    platform.haptic("success");

    expect(webApp.shareMessage).not.toHaveBeenCalled();
    expect(webApp.downloadFile).not.toHaveBeenCalled();
    expect(webApp.shareToStory).not.toHaveBeenCalled();
    expect(webApp.disableVerticalSwipes).not.toHaveBeenCalled();
    expect(webApp.HapticFeedback.notificationOccurred).not.toHaveBeenCalled();
  });
});

describe("the web adapter", () => {
  it("has no Telegram capabilities and leaves the page for an external URL", async () => {
    const platform = detectPlatform(Object.create(window) as Window);
    expect(platform.kind).toBe("web");
    expect(platform.startParam()).toBeNull();
    expect(platform.staysOpenAfterExternal()).toBe(false);
    expect(platform.openLinkNatively("https://t.me/bayram_uzbot")).toBe(false);
    expect(platform.canShareMessage() || platform.canShareToStory() || platform.canDownloadFile()).toBe(false);
    await expect(platform.shareMessage("x")).resolves.toBe(false);
  });
});

describe("parseStartParam", () => {
  it.each([
    ["ref_abc123", { kind: "ref", code: "abc123" }],
    // The 2026-12 promo broadcast's button: attribution only, the app opens on home.
    ["ref_promo202612", { kind: "ref", code: "promo202612" }],
    ["o_X1_y-2", { kind: "order", ref: "X1_y-2" }],
    ["new_birthday", { kind: "new", occasion: "birthday" }],
    ["new_no_occasion", { kind: "new", occasion: "no_occasion" }],
  ])("reads %s", (raw, expected) => {
    expect(parseStartParam(raw)).toEqual(expected);
  });

  it.each([null, undefined, "", "o_", "x_1", "new_Birthday", "o_a/b", "ref_a b", `o_${"a".repeat(63)}`])(
    "refuses %s",
    (raw) => {
      expect(parseStartParam(raw)).toBeNull();
    },
  );
});

describe("readChrome", () => {
  it("passes only a plain #RRGGBB to Telegram", () => {
    const root = document.documentElement;
    setChromeTokens(root);
    root.style.setProperty("--tg-header", "red;}body{display:none");
    root.style.setProperty("--tg-background", "#abc");
    expect(readChrome(root)).toEqual({
      header: null,
      background: null,
      bottomBar: "#ffffff",
      button: "#ffd87a",
      buttonText: "#00163a",
    });
  });
});

describe("the SDK loader", () => {
  it("recognises a launch by Telegram's fragment or by the SDK's saved parameters", () => {
    window.history.replaceState(null, "", "/#tgWebAppData=query_id%3D1&tgWebAppVersion=8.0");
    expect(isTelegramLaunch(window)).toBe(true);
    window.history.replaceState(null, "", "/");
    expect(isTelegramLaunch(window)).toBe(false);
    window.sessionStorage.setItem("__telegram__initParams", "{}");
    expect(isTelegramLaunch(window)).toBe(true);
  });

  it("injects telegram.org's script and resolves when it loads", async () => {
    const loading = loadTelegramSdk(document, 1_000);
    const script = document.head.querySelector<HTMLScriptElement>(`script[src="${TELEGRAM_SDK_URL}"]`);
    expect(script).not.toBeNull();
    script?.dispatchEvent(new Event("load"));
    await expect(loading).resolves.toBe(true);
    script?.remove();
  });

  it("gives up on a script that never loads", async () => {
    vi.useFakeTimers();
    try {
      const loading = loadTelegramSdk(document, 50);
      vi.advanceTimersByTime(60);
      await expect(loading).resolves.toBe(false);
    } finally {
      vi.useRealTimers();
      document.head.querySelector(`script[src="${TELEGRAM_SDK_URL}"]`)?.remove();
    }
  });

  it("scrubs the initData fragment from the address, keeping the path", () => {
    window.history.replaceState(null, "", "/qoshiqlarim?x=1#tgWebAppData=secret&tgWebAppVersion=8.0");
    expect(scrubLaunchHash(window)).toBe(true);
    expect(window.location.href).toBe("https://app.test/qoshiqlarim?x=1");
  });

  it("reports a reload inside the same launch (nothing left to scrub) as not a new launch", () => {
    window.history.replaceState(null, "", "/yangi?step=2");
    expect(scrubLaunchHash(window)).toBe(false);
    expect(window.location.href).toBe("https://app.test/yangi?step=2");
  });
});
