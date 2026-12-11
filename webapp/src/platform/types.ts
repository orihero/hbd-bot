/**
 * The ONE seam between the SPA and where it runs (WEB_AND_MINI_APP_BUILD_PLAN §3, §4.7).
 *
 * A screen never asks "am I in Telegram?". It asks the adapter for the primary action, back
 * navigation, the theme and the identity proof, and the adapter answers for its surface:
 *
 * | concern        | Telegram Mini App                     | website                           |
 * | -------------- | ------------------------------------- | --------------------------------- |
 * | primary action | MainButton                            | a sticky CTA rendered by the app  |
 * | back           | BackButton                            | browser history                   |
 * | theme          | always light; chrome painted (theme)  | always light                      |
 * | identity       | initData (→ bearer token)             | Telegram login at the pay step    |
 * | external pay   | openLink (the app stays open)         | location.assign (the page leaves) |
 * | resume         | `activated` + visibilitychange        | visibilitychange                  |
 * | share          | shareMessage / shareToStory           | the share sheet (Web Share API)   |
 * | download       | downloadFile                          | `<a download>`                    |
 * | haptics        | HapticFeedback                        | nothing                           |
 * | launch         | `startapp` (start_param)              | nothing                           |
 *
 * A capability Telegram added in a later client version is asked for with `can…()`; a screen
 * that gets `false` shows the web's fallback (or nothing), so an old client never throws
 * `WebAppMethodUnsupported`.
 */

export type PlatformKind = "telegram" | "web";

export type ColorScheme = "light" | "dark";

export interface PrimaryAction {
  readonly label: string;
  readonly onPress: () => void;
  readonly disabled?: boolean;
  readonly busy?: boolean;
}

/** `selection`: a chip or tile picked; the rest are outcomes (paid, delivered, refused). */
export type HapticKind = "selection" | "impact" | "success" | "warning" | "error";

/**
 * What the Mini App was launched for (`t.me/<bot>/app?startapp=…`, MOCKUP_SPEC §A "Global
 * behaviour"): `ref_<code>` attribution, `o_<paymentRef>` the order page (the Rahmat return,
 * `return_url_for(MINIAPP)`), `new_<occasion>` the wizard with the occasion chosen, `ny` or
 * `ny_<style>` the New Year cards (NEW_YEAR_CARDS_SPEC §6.1), with that card preselected, `nv`
 * or `nv_<template>` the New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §6.1).
 */
export type StartParam =
  | { readonly kind: "ref"; readonly code: string }
  | { readonly kind: "order"; readonly ref: string }
  | { readonly kind: "new"; readonly occasion: string }
  | { readonly kind: "newyear"; readonly styleId?: string }
  | { readonly kind: "namevideo"; readonly templateId?: string };

export interface DownloadRequest {
  /** Absolute `https://` URL (a signed `/m/…?dl=1` link made absolute). */
  readonly url: string;
  readonly fileName: string;
}

export interface StoryRequest {
  /** Absolute `https://` URL of a 9:16 image or video. */
  readonly mediaUrl: string;
  /** The caption, at most 200 characters for a non-Premium account. */
  readonly text: string;
}

export interface Platform {
  readonly kind: PlatformKind;
  /** Signal that the first screen is drawn (Telegram: `ready()` + `expand()`). */
  ready(): void;
  colorScheme(): ColorScheme;
  /**
   * Put the surface's theme on `root`: always `data-theme="light"`, and in the Mini App the
   * client's header, background and MainButton painted in the palette (platform/theme.ts).
   * Returns a cleanup function.
   */
  applyTheme(root: HTMLElement): () => void;
  /**
   * Show the screen's primary action; `null` hides it. On the web
   * {@link Platform.rendersPrimaryActionNatively} is `false` and the app draws its own sticky
   * button instead.
   */
  setPrimaryAction(action: PrimaryAction | null): void;
  rendersPrimaryActionNatively(): boolean;
  /** Show a back affordance wired to `onBack`; `null` hides it. */
  setBackAction(onBack: (() => void) | null): void;
  /**
   * The identity proof the web API exchanges for a session: Telegram's raw `initData` string in
   * the Mini App, `null` on the web (the website signs in with the Telegram login widget at the
   * pay step instead — WEB_AND_MINI_APP_PLAN §0).
   */
  initData(): string | null;
  /** The parsed `startapp` parameter of this launch, or `null`. */
  startParam(): StartParam | null;
  /** Leave for an external page (Rahmat checkout). */
  openExternal(url: string): void;
  /**
   * `true` when {@link Platform.openExternal} leaves this app running (Telegram opens the
   * page in a browser over it), so the screen must move on by itself — to the order page that
   * polls the payment. `false` on the web, where the page is replaced.
   */
  staysOpenAfterExternal(): boolean;
  /**
   * Open a link a screen renders as a plain `<a>` (help, a share fallback) the surface's own
   * way. In the Mini App a `t.me` link goes through `openTelegramLink` (the chat opens in
   * Telegram) and anything else through `openLink` (the browser over the app), because
   * following the anchor would navigate the Mini App's own webview away from the app. Returns
   * `true` when it opened the link, so the caller cancels the anchor's default; `false` on the
   * web, where the anchor's own navigation is the right one.
   */
  openLinkNatively(url: string): boolean;
  /** Call `listener` whenever the app comes back to the foreground. Returns the unsubscriber. */
  onResume(listener: () => void): () => void;
  haptic(kind: HapticKind): void;
  /** `false` stops a vertical swipe from closing the Mini App (MA-6). No-op on the web. */
  setVerticalSwipes(allowed: boolean): void;
  canShareMessage(): boolean;
  /** Telegram's chat picker for a prepared inline message. Resolves `true` once it was sent. */
  shareMessage(preparedMessageId: string): Promise<boolean>;
  canShareToStory(): boolean;
  shareToStory(request: StoryRequest): void;
  canDownloadFile(): boolean;
  /** Telegram's native download prompt. Resolves `true` when the customer accepted it. */
  downloadFile(request: DownloadRequest): Promise<boolean>;
}
