/**
 * Telegram's `themeParams` → this SPA's `--color-*` tokens (MOCKUP_SPEC §0 "Mini App theming":
 * never hard-code a background inside Telegram). Screens keep reading the tokens they read on
 * the web; only the values change. The brand's own colours (the navy band, the gold) are left
 * alone — the spec reserves them for the progress, the selected state and the play button.
 */

/** The `themeParams` fields used here (core.telegram.org/bots/webapps#themeparams). */
export interface TelegramThemeParams {
  readonly bg_color?: string;
  readonly text_color?: string;
  readonly hint_color?: string;
  readonly link_color?: string;
  readonly button_color?: string;
  readonly button_text_color?: string;
  readonly secondary_bg_color?: string;
  readonly header_bg_color?: string;
  readonly bottom_bar_bg_color?: string;
  readonly accent_text_color?: string;
  readonly section_bg_color?: string;
  readonly section_header_text_color?: string;
  readonly section_separator_color?: string;
  readonly subtitle_text_color?: string;
  readonly destructive_text_color?: string;
}

type ThemeKey = keyof TelegramThemeParams;

/**
 * Each token and the theme fields it takes, first present wins. The page is Telegram's
 * "grouped" layout: `secondary_bg` behind, `section_bg` cards on it.
 */
export const THEME_TOKENS: readonly (readonly [string, readonly ThemeKey[]])[] = [
  ["--color-bg", ["secondary_bg_color", "bg_color"]],
  ["--color-surface", ["section_bg_color", "bg_color"]],
  ["--color-surface-soft", ["secondary_bg_color", "bg_color"]],
  ["--color-line", ["section_separator_color", "hint_color"]],
  ["--color-text", ["text_color"]],
  ["--color-text-muted", ["hint_color", "subtitle_text_color"]],
  ["--color-accent", ["button_color", "link_color"]],
  ["--color-accent-text", ["accent_text_color", "link_color"]],
  ["--color-on-accent", ["button_text_color"]],
  ["--color-focus", ["link_color", "button_color"]],
  ["--color-danger", ["destructive_text_color"]],
];

/** Only a plain hex colour crosses into a CSS value — nothing Telegram sends can add a rule. */
const HEX_COLOR = /^#(?:[0-9a-f]{3}|[0-9a-f]{6}|[0-9a-f]{8})$/i;

/** The token values for `params`; a token whose fields are all absent or invalid is omitted. */
export function themeTokens(params: TelegramThemeParams | undefined): Record<string, string> {
  const tokens: Record<string, string> = {};
  if (params === undefined) return tokens;
  for (const [token, keys] of THEME_TOKENS) {
    for (const key of keys) {
      const value = params[key];
      if (typeof value === "string" && HEX_COLOR.test(value)) {
        tokens[token] = value;
        break;
      }
    }
  }
  return tokens;
}

/** Write `tokens` onto `root`, removing any token a previous theme set that this one lacks. */
export function writeThemeTokens(root: HTMLElement, tokens: Readonly<Record<string, string>>): void {
  for (const [token] of THEME_TOKENS) {
    const value = tokens[token];
    if (value === undefined) root.style.removeProperty(token);
    else root.style.setProperty(token, value);
  }
}
