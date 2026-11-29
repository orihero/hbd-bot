import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./App";
import { detectPlatform, isTelegramLaunch, loadTelegramSdk, scrubLaunchHash } from "./platform";
import "./styles/index.css";

/**
 * Boot: inside a Mini App launch, load Telegram's SDK first (platform/sdk.ts) so the adapter
 * is chosen with `window.Telegram.WebApp` in place; everywhere else render at once. A script
 * that fails to load leaves the website adapter — the app still works, signed out.
 */
async function boot(): Promise<void> {
  if (isTelegramLaunch(window)) {
    await loadTelegramSdk(document);
  }
  const platform = detectPlatform(window);
  if (platform.kind === "telegram") scrubLaunchHash(window);
  const root = document.getElementById("root");
  if (root === null) return;
  createRoot(root).render(
    <StrictMode>
      <App platform={platform} />
    </StrictMode>,
  );
}

void boot();
