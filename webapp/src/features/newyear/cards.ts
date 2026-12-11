/**
 * Shared helpers for the New Year cards (NEW_YEAR_CARDS_SPEC §6): the style title in the
 * current language, the poster list the Landing and MiniAppHome tiles use, and the error
 * copy for a refused render.
 */
import { useEffect, useState } from "react";

import type { ApiFailure } from "@/api/client";
import type { NewYearStyle } from "@/api/schemas";
import { type Translate, useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { LOCALE_TAGS, type Language } from "@/i18n";

/** The card languages, in the same order as the header's switcher. */
export const CARD_LANGUAGES: readonly Language[] = ["uz_latn", "uz_cyrl", "ru", "en"];

/** `bayram.cards.catalogue.STYLE_ID_PATTERN`. */
export const STYLE_ID = /^s[0-9]{2}$/;

/** A style's title in `language`, falling back to Uzbek Latin, then the id. */
export function styleTitle(style: NewYearStyle, language: Language): string {
  return style.titles[language] ?? style.titles["uz_latn"] ?? style.id;
}

/** Styles in catalogue order. */
export function byOrder(styles: readonly NewYearStyle[]): NewYearStyle[] {
  return [...styles].sort((a, b) => a.order - b.order);
}

/**
 * Every style for an entry point, in gallery order, loaded after first paint.
 * `null` while loading, and also when the call fails or cards are switched off: the entry
 * point hides itself then (§6.1).
 */
export function useNewYearPosters(): readonly NewYearStyle[] | null {
  const { api } = useApp();
  const [posters, setPosters] = useState<readonly NewYearStyle[] | null>(null);
  useEffect(() => {
    let live = true;
    void api.listNewYearCards().then((result) => {
      if (!live) return;
      if (!result.ok || !result.data.enabled || result.data.styles.length === 0) {
        setPosters(null);
        return;
      }
      setPosters(byOrder(result.data.styles));
    });
    return () => {
      live = false;
    };
  }, [api]);
  return posters;
}

/** "00:00" in the reader's zone, for `error.daily_limit`'s `{time}`. */
export function resetTime(iso: unknown, language: Language): string | null {
  if (typeof iso !== "string") return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat(LOCALE_TAGS[language], { hour: "2-digit", minute: "2-digit" }).format(date);
}

/** What a refused `POST /api/newyear/renders` means for the screen. */
export type StartProblem =
  | { readonly kind: "sign_in" }
  | { readonly kind: "busy"; readonly id: string }
  | { readonly kind: "field"; readonly field: "recipientName" | "senderName"; readonly message: string }
  | { readonly kind: "message"; readonly message: string };

const NAME_REASONS = new Set([
  "empty",
  "too_short",
  "too_long",
  "too_many_words",
  "bad_chars",
  "mixed_script",
  "link",
  "not_allowed",
]);

/** Screen-specific codes first (§6.3), everything else through `describeFailure`. */
export function startProblem(t: Translate, language: Language, failure: ApiFailure): StartProblem {
  const details = failure.details ?? {};
  switch (failure.code) {
    case "auth_required":
      return { kind: "sign_in" };
    case "card_busy": {
      const id = details["id"];
      if (typeof id === "string" && id !== "") return { kind: "busy", id };
      return { kind: "message", message: t("web.newyear.error.busy") };
    }
    case "card_name_refused": {
      const reason = details["reason"];
      const field = details["field"] === "senderName" ? "senderName" : "recipientName";
      const message =
        typeof reason === "string" && NAME_REASONS.has(reason)
          ? t(`web.newyear.error.name.${reason}`)
          : t("web.newyear.error.name.not_allowed");
      return { kind: "field", field, message };
    }
    case "card_daily_limit": {
      const limit = typeof details["limit"] === "number" ? details["limit"] : "";
      const time = resetTime(details["resetsAt"], language) ?? "00:00";
      return { kind: "message", message: t("web.newyear.error.daily_limit", { limit, time }) };
    }
    case "card_queue_full":
      return { kind: "message", message: t("web.newyear.error.queue_full") };
    case "card_unavailable":
      return { kind: "message", message: t("web.newyear.error.unavailable") };
    default:
      if (failure.status === 401) return { kind: "sign_in" };
      return { kind: "message", message: describeFailure(t, failure) };
  }
}
