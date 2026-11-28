/**
 * The ONE seam between the SPA and where it runs (WEB_AND_MINI_APP_BUILD_PLAN §3, §4.7).
 *
 * A screen never asks "am I in Telegram?". It asks the adapter for the primary action, back
 * navigation, the theme and the identity proof, and the adapter answers for its surface:
 *
 * | concern        | Telegram Mini App            | website                          |
 * | -------------- | ---------------------------- | -------------------------------- |
 * | primary action | MainButton                   | a sticky CTA rendered by the app |
 * | back           | BackButton                   | browser history                  |
 * | theme          | themeParams + colorScheme    | prefers-color-scheme             |
 * | identity       | initData (→ bearer token)    | Telegram login at the pay step   |
 * | external pay   | openLink                     | location.assign                  |
 */

export type PlatformKind = "telegram" | "web";

export type ColorScheme = "light" | "dark";

export interface PrimaryAction {
  readonly label: string;
  readonly onPress: () => void;
  readonly disabled?: boolean;
  readonly busy?: boolean;
}

export interface Platform {
  readonly kind: PlatformKind;
  /** Signal that the first screen is drawn (Telegram: `ready()` + `expand()`). */
  ready(): void;
  colorScheme(): ColorScheme;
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
  /** Leave for an external page (Rahmat checkout). */
  openExternal(url: string): void;
}
