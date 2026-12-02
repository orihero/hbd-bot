/**
 * The Mini App is ALWAYS LIGHT and always in the Bayram palette (owner, 2026-12-01: "I do not
 * like the dark color"). Telegram's `themeParams` are no longer copied into the `--color-*`
 * tokens; instead the client's own chrome — the header, the background behind the page and
 * the bottom bar with the MainButton — is painted in the palette's colours, so the app does
 * not sit in a dark Telegram frame or under a Telegram-blue button.
 *
 * The colours come from the `--tg-*` tokens of styles/tokens.css (plain hex: Telegram's
 * methods take `#RRGGBB` and nothing else), read from the computed style.
 */

/** The chrome colours, as hex, for a client that can take them. */
export interface TelegramChrome {
  readonly header: string;
  readonly background: string;
  readonly bottomBar: string;
  readonly button: string;
  readonly buttonText: string;
}

/** Only a plain `#RRGGBB` reaches a Telegram method; anything else leaves that colour alone. */
const HEX6 = /^#[0-9a-f]{6}$/i;

const CHROME_TOKENS = {
  header: "--tg-header",
  background: "--tg-background",
  bottomBar: "--tg-bottom-bar",
  button: "--tg-button",
  buttonText: "--tg-button-text",
} as const satisfies Record<keyof TelegramChrome, string>;

/** The palette's chrome colours on `root`; a token that is missing or not `#RRGGBB` is `null`. */
export function readChrome(root: HTMLElement): { [K in keyof TelegramChrome]: string | null } {
  const style = root.ownerDocument.defaultView?.getComputedStyle(root);
  const read = (token: string): string | null => {
    const value = style?.getPropertyValue(token).trim() ?? "";
    return HEX6.test(value) ? value.toLowerCase() : null;
  };
  return {
    header: read(CHROME_TOKENS.header),
    background: read(CHROME_TOKENS.background),
    bottomBar: read(CHROME_TOKENS.bottomBar),
    button: read(CHROME_TOKENS.button),
    buttonText: read(CHROME_TOKENS.buttonText),
  };
}
