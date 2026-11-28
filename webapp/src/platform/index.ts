import { createTelegramPlatform, findTelegramWebApp } from "./telegram";
import type { Platform } from "./types";
import { createWebPlatform } from "./web";

export type { ColorScheme, Platform, PlatformKind, PrimaryAction } from "./types";

/** Pick the adapter once, at boot. */
export function detectPlatform(win: Window = window): Platform {
  const webApp = findTelegramWebApp(win);
  return webApp === null ? createWebPlatform(win) : createTelegramPlatform(webApp);
}
