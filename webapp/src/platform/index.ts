import { createTelegramPlatform, findTelegramWebApp } from "./telegram";
import type { Platform } from "./types";
import { createWebPlatform } from "./web";

export type {
  ColorScheme,
  DownloadRequest,
  HapticKind,
  Platform,
  PlatformKind,
  PrimaryAction,
  StartParam,
  StoryRequest,
} from "./types";
export { parseStartParam } from "./launch";
export { isTelegramLaunch, loadTelegramSdk, scrubLaunchHash } from "./sdk";

/** Pick the adapter once, at boot. */
export function detectPlatform(win: Window = window): Platform {
  const webApp = findTelegramWebApp(win);
  return webApp === null ? createWebPlatform(win) : createTelegramPlatform(webApp, win.document);
}
