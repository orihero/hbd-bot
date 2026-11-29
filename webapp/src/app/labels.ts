/**
 * Display helpers for the catalog's values. The words come from the exported locale files
 * (`occasion.*`, `genre.*`, `voice.*`, `language.*`); the emoji are the bot keyboard's and are
 * not translated. A value this build does not know falls back to its locale key — never a
 * blank chip.
 */
import type { Translate } from "./AppContext";

export const OCCASION_EMOJI: Readonly<Record<string, string>> = {
  birthday: "🎂",
  love: "❤️",
  support: "💪",
  prank: "😂",
  holiday: "🎉",
  wedding: "💒",
  anniversary: "💍",
  kids: "👶",
  no_occasion: "🎶",
  custom: "✨",
};

export const GENRE_EMOJI: Readonly<Record<string, string>> = {
  pop: "🎤",
  retro_estrada: "📻",
  hip_hop: "🎧",
  rock: "🤘",
  acoustic_ballad: "🎸",
  dance_electronic: "🕺",
  uzbek_pop: "🌟",
  uzbek_folk: "🪕",
  shashmaqom: "🎻",
  jazz_lounge: "🎷",
};

export const VOICE_EMOJI: Readonly<Record<string, string>> = {
  female: "👩",
  male: "👨",
  duet: "👫",
  any: "🎲",
};

/** The occasion that is the escape hatch, drawn as a full-width row under the grid. */
export const CUSTOM_OCCASION = "custom";

/** Shown before the catalog answers, and if it never does: the bot's own lists. */
export const FALLBACK_OCCASIONS = [
  "birthday",
  "love",
  "support",
  "prank",
  "holiday",
  "wedding",
  "anniversary",
  "kids",
  "no_occasion",
  "custom",
] as const;
export const FALLBACK_GENRES = Object.keys(GENRE_EMOJI);
export const FALLBACK_VOICES = ["female", "male", "duet", "any"] as const;

export function occasionLabel(t: Translate, value: string): string {
  return t(`occasion.${value}`);
}

export function genreLabel(t: Translate, value: string): string {
  return t(`genre.${value}`);
}

export function voiceLabel(t: Translate, value: string): string {
  return t(`voice.${value}`);
}

export function languageLabel(t: Translate, value: string): string {
  return t(`language.${value}`);
}

/** `m:ss` for a player readout. */
export function formatTime(seconds: number): string {
  const whole = Number.isFinite(seconds) && seconds > 0 ? Math.floor(seconds) : 0;
  const minutes = Math.floor(whole / 60);
  return `${String(minutes)}:${String(whole % 60).padStart(2, "0")}`;
}
