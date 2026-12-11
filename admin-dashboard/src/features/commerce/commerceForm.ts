/**
 * The Sales & promotions form, as pure functions (DECISIONS.md D34).
 *
 * An EDIT is what the owner has typed or toggled and not yet saved: a string for a number
 * field (in the unit the owner thinks in — whole soʻm for a price, a plain integer for credits
 * and counts), a boolean for a switch, or `REVERT` (`null`) for "go back to the env default".
 * Nothing here touches React, so the rules a save depends on are tested without a DOM.
 *
 * Prices are stored in tiyin (minor units) and typed in whole soʻm, so the conversion is
 * exactly ×100 and the server's "multiple of 100" rule cannot be broken from this form.
 */

import type {
  CommerceChanges,
  CommerceConfig,
  CommerceItem,
  CommerceKey,
  SettingValue,
} from "@/api/commerce";

/** "Revert this key to its env default" — sent to the server as `null`, and held as `null`. */
export const REVERT = null;

/** A pending edit: typed text, a toggled switch, or a revert (`null`). */
export type Edit = string | boolean | null;
export type Edits = Readonly<Partial<Record<CommerceKey, Edit>>>;

const MINOR_PER_SOM = 100;

/** Minor units -> the number the owner types. Whole soʻm for a price, as-is otherwise. */
export function toDisplay(item: CommerceItem, value: number): number {
  return item.kind === "price_minor" ? Math.trunc(value / MINOR_PER_SOM) : value;
}

/** The typed text for a number field, before any edit: the value in force, or empty. */
export function initialText(item: CommerceItem): string {
  return typeof item.value === "number" ? String(toDisplay(item, item.value)) : "";
}

/** The bounds in the unit the owner types, for the input's `min`/`max` and the hint. */
export function displayBounds(item: CommerceItem): {
  readonly min: number | null;
  readonly max: number | null;
} {
  return {
    min: item.min === null ? null : toDisplay(item, item.min),
    max: item.max === null ? null : toDisplay(item, item.max),
  };
}

/**
 * The value an edit stands for, in wire units, or `undefined` when the text is not a legal
 * value. `null` is a revert.
 */
export function parseEdit(item: CommerceItem, edit: Edit): SettingValue | null | undefined {
  if (edit === REVERT) return null;
  if (typeof edit === "boolean") return item.kind === "bool" ? edit : undefined;
  if (item.kind === "bool") return undefined;
  const trimmed = edit.trim();
  if (!/^\d+$/.test(trimmed)) return undefined;
  const typed = Number.parseInt(trimmed, 10);
  const value = item.kind === "price_minor" ? typed * MINOR_PER_SOM : typed;
  if (!Number.isSafeInteger(value)) return undefined;
  if (item.min !== null && value < item.min) return undefined;
  if (item.max !== null && value > item.max) return undefined;
  if (item.step !== null && value % item.step !== 0) return undefined;
  return value;
}

export interface BuiltChanges {
  /** Only the keys whose stored override would actually change. */
  readonly changes: CommerceChanges;
  /** Keys whose edit is not a legal value; a save is withheld while any remain. */
  readonly invalid: readonly CommerceKey[];
}

/**
 * The request's `changes` from the pending edits.
 *
 * An edit that lands on the override already stored is dropped, and a revert of a key that has
 * no override is dropped: neither would change a row, and the server would answer "nothing to
 * save" for a press the owner believes did something. Typing the env default into a key that
 * tracks env IS kept — it pins the value, so a later env change no longer moves it.
 */
export function buildChanges(config: CommerceConfig, edits: Edits): BuiltChanges {
  const changes: Partial<Record<CommerceKey, SettingValue | null>> = {};
  const invalid: CommerceKey[] = [];
  for (const item of config.items) {
    const edit = edits[item.key];
    if (edit === undefined) continue;
    const parsed = parseEdit(item, edit);
    if (parsed === undefined) {
      invalid.push(item.key);
      continue;
    }
    if (parsed === item.override) continue;
    changes[item.key] = parsed;
  }
  return { changes, invalid };
}

export function changeCount(built: BuiltChanges): number {
  return Object.keys(built.changes).length;
}

/** An item by key. The server always lists all nine; `undefined` only on drift. */
export function itemOf(config: CommerceConfig, key: CommerceKey): CommerceItem | undefined {
  return config.items.find((item) => item.key === key);
}

function numberOf(config: CommerceConfig, key: CommerceKey): number | null {
  const value = itemOf(config, key)?.value;
  return typeof value === "number" ? value : null;
}

/**
 * The most the welcome gift can cost in one UTC day, in minor units: cap × credits × the song
 * price in force. `null` when any of the three is unknown. A ceiling, not a forecast: the cap
 * is soft, so concurrent claims can overshoot it by the number in flight.
 */
export function worstCaseDailyLiabilityMinor(config: CommerceConfig): number | null {
  const cap = numberOf(config, "welcome_daily_cap");
  const credits = numberOf(config, "welcome_credits");
  const price = numberOf(config, "song_price_minor");
  if (cap === null || credits === null || price === null) return null;
  return cap * credits * price;
}
