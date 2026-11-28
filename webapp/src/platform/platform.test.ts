import { describe, expect, it, vi } from "vitest";

import { detectPlatform } from "./index";
import type { TelegramWebApp } from "./telegram";

function fakeWebApp(initData: string): TelegramWebApp {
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
  });
  return {
    initData,
    colorScheme: "light",
    ready: vi.fn(),
    expand: vi.fn(),
    openLink: vi.fn(),
    MainButton: button(),
    BackButton: button(),
  };
}

function windowWith(webApp: TelegramWebApp | undefined): Window {
  return Object.assign(Object.create(window) as Window, {
    Telegram: webApp === undefined ? undefined : { WebApp: webApp },
  });
}

describe("detectPlatform", () => {
  it("is the web adapter outside Telegram", () => {
    const platform = detectPlatform(windowWith(undefined));
    expect(platform.kind).toBe("web");
    expect(platform.initData()).toBeNull();
    expect(platform.rendersPrimaryActionNatively()).toBe(false);
  });

  it("is the web adapter when the SDK is loaded but there is no launch initData", () => {
    expect(detectPlatform(windowWith(fakeWebApp(""))).kind).toBe("web");
  });

  it("is the Telegram adapter inside a Mini App launch, carrying initData", () => {
    const webApp = fakeWebApp("query_id=1&hash=abc");
    const platform = detectPlatform(windowWith(webApp));
    expect(platform.kind).toBe("telegram");
    expect(platform.initData()).toBe("query_id=1&hash=abc");
    expect(platform.colorScheme()).toBe("light");
  });
});

describe("the Telegram adapter", () => {
  it("drives MainButton and swaps the click handler instead of stacking them", () => {
    const webApp = fakeWebApp("x");
    const platform = detectPlatform(windowWith(webApp));
    const first = vi.fn();
    const second = vi.fn();
    platform.setPrimaryAction({ label: "Pay", onPress: first });
    platform.setPrimaryAction({ label: "Pay", onPress: second, disabled: true });
    expect(webApp.MainButton.offClick).toHaveBeenCalledWith(first);
    expect(webApp.MainButton.onClick).toHaveBeenLastCalledWith(second);
    expect(webApp.MainButton.disable).toHaveBeenCalled();
    platform.setPrimaryAction(null);
    expect(webApp.MainButton.hide).toHaveBeenCalled();
  });

  it("opens external pages through openLink, and signals ready + expand", () => {
    const webApp = fakeWebApp("x");
    const platform = detectPlatform(windowWith(webApp));
    platform.openExternal("https://pay.example/checkout");
    platform.ready();
    expect(webApp.openLink).toHaveBeenCalledWith("https://pay.example/checkout");
    expect(webApp.ready).toHaveBeenCalled();
    expect(webApp.expand).toHaveBeenCalled();
  });
});
