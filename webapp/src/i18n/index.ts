/**
 * The SPA's copy. `generated/<lang>.json` is written by `python -m bayram.i18n.export` from the
 * Python catalogues (WEB_AND_MINI_APP_BUILD_PLAN §4.7) — never edit it by hand; CI re-runs the
 * export and fails on a diff.
 */
import en from "./generated/en.json";
import ru from "./generated/ru.json";
import uzCyrl from "./generated/uz_cyrl.json";
import uzLatn from "./generated/uz_latn.json";

export type Language = "uz_latn" | "uz_cyrl" | "ru" | "en";

type PluralForms = Readonly<Partial<Record<Intl.LDMLPluralRule, string>>>;
type Entry = string | PluralForms;
type Messages = Readonly<Record<string, Entry>>;

const CATALOGS: Readonly<Record<Language, Messages>> = {
  uz_latn: uzLatn,
  uz_cyrl: uzCyrl,
  ru,
  en,
};

/** BCP 47 tags for `Intl` (plural rules, number formatting). */
export const LOCALE_TAGS: Readonly<Record<Language, string>> = {
  uz_latn: "uz-Latn",
  uz_cyrl: "uz-Cyrl",
  ru: "ru",
  en: "en",
};

export const DEFAULT_LANGUAGE: Language = "uz_latn";

type Params = Readonly<Record<string, string | number>>;

function fill(template: string, params: Params): string {
  return template.replace(/\{(\w+)\}/g, (whole, name: string) => {
    const value = params[name];
    return value === undefined ? whole : String(value);
  });
}

/**
 * Translate `key`. A missing key degrades to the key itself, as the bot's translator does —
 * a hole in one string must not blank a screen.
 */
export function translate(language: Language, key: string, params: Params = {}): string {
  const entry = CATALOGS[language][key] ?? CATALOGS[DEFAULT_LANGUAGE][key];
  if (entry === undefined) return key;
  if (typeof entry === "string") return fill(entry, params);
  const count = typeof params["count"] === "number" ? params["count"] : 0;
  const category = new Intl.PluralRules(LOCALE_TAGS[language]).select(count);
  const template = entry[category] ?? entry.other ?? Object.values(entry)[0] ?? key;
  return fill(template, params);
}
