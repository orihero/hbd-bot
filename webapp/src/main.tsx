import { StrictMode } from "react";
import { createRoot, hydrateRoot } from "react-dom/client";

import { App } from "./App";
import { draftIdStore } from "./app/storage";
import { detectPlatform, isTelegramLaunch, loadTelegramSdk, scrubLaunchHash } from "./platform";
import "./styles/index.css";

/** Set on `#root` by the prerender (entry-server.tsx PRERENDERED_ATTRIBUTE). */
const PRERENDERED = "data-prerendered";
/** Set on `<html>` by the Mini App guard (public/assets/boot/tg-launch-v1.js). */
const TELEGRAM_LAUNCH_CLASS = "tg-launch";

/**
 * Boot: inside a Mini App launch, load Telegram's SDK first (platform/sdk.ts) so the adapter
 * is chosen with `window.Telegram.WebApp` in place; everywhere else render at once. A script
 * that fails to load leaves the website adapter — the app still works, signed out.
 *
 * A prerendered public page (SEO_AND_LLM_SEO_RESEARCH §5.1) is **hydrated** on the website:
 * React adopts the HTML the server sent instead of repainting it. Everything else — an app
 * route's empty shell, and any page opened as the Mini App — is rendered afresh: inside
 * Telegram `/` is MiniAppHome, not the prerendered landing, so that markup is dropped (it was
 * never shown: the guard hid it before the first paint).
 */
async function boot(): Promise<void> {
  if (isTelegramLaunch(window)) {
    await loadTelegramSdk(document);
  }
  const platform = detectPlatform(window);
  // Every opening of the Mini App starts a new song from scratch: a fresh launch forgets the
  // last draft's id (its answers stay on the server, unreachable). A reload inside the same
  // launch has no launch fragment left, so it still resumes the draft being filled in.
  if (platform.kind === "telegram" && scrubLaunchHash(window)) draftIdStore.set(null);
  const root = document.getElementById("root");
  if (root === null) return;
  const app = (
    <StrictMode>
      <App platform={platform} />
    </StrictMode>
  );
  if (platform.kind === "web" && root.hasAttribute(PRERENDERED)) {
    hydrateRoot(root, app);
  } else {
    root.removeAttribute(PRERENDERED);
    root.replaceChildren();
    createRoot(root).render(app);
  }
  document.documentElement.classList.remove(TELEGRAM_LAUNCH_CLASS);
}

void boot();
