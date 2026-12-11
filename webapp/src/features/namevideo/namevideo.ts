/**
 * Shared helpers for the New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §6.3, §6.4): titles,
 * order, the default video language, the poster list the Landing and MiniAppHome entry points
 * use, the copy for a refused or failed render, and the client-side photo preparation.
 */
import { useEffect, useState } from "react";

import type { ApiFailure } from "@/api/client";
import type { NameVideoPreview, NameVideoRender, NameVideoTemplate } from "@/api/schemas";
import { type Translate, useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { LOCALE_TAGS, type Language } from "@/i18n";

/** `bayram.namevideo.catalogue` template ids; anything else in `?t=` opens the gallery unselected. */
export const TEMPLATE_ID = /^[a-z][a-z0-9_]{1,23}$/;

/** A template's title in `language`, falling back to Uzbek Latin, then the id. */
export function templateTitle(template: NameVideoTemplate, language: Language): string {
  return template.titles[language] ?? template.titles["uz_latn"] ?? template.id;
}

/** Templates in catalogue order. */
export function byOrder(templates: readonly NameVideoTemplate[]): NameVideoTemplate[] {
  return [...templates].sort((a, b) => a.order - b.order);
}

/**
 * The video language a form starts on (§6.3): Russian for a Russian UI when the template has
 * it, otherwise Uzbek when it has it, otherwise its first language.
 */
export function defaultLang(languages: readonly string[], language: Language): string {
  if (language === "ru" && languages.includes("ru")) return "ru";
  if (languages.includes("uz")) return "uz";
  return languages[0] ?? "uz";
}

/** The preview for `lang`, else for the default language, else any preview the template has. */
export function previewFor(
  template: NameVideoTemplate,
  lang: string,
  language: Language,
): NameVideoPreview | null {
  return (
    template.previews[lang] ??
    template.previews[defaultLang(template.languages, language)] ??
    Object.values(template.previews)[0] ??
    null
  );
}

/** An entry-point preview: the template, its poster and its muted preview video, in the
 * reader's default video language. */
export interface NameVideoPoster {
  readonly template: NameVideoTemplate;
  readonly posterUrl: string;
  readonly videoUrl: string;
}

/**
 * EVERY offered template that has a preview, in gallery order, loaded after first paint (the
 * landing shows them all as playing previews; the Mini App home tile uses the first).
 * `null` while loading, and also when the call fails, the feature is off or nothing is
 * offered: the entry point hides itself then (§6.1).
 */
export function useNameVideoPosters(): readonly NameVideoPoster[] | null {
  const { api, language } = useApp();
  const [posters, setPosters] = useState<readonly NameVideoPoster[] | null>(null);
  useEffect(() => {
    let live = true;
    void api.listNameVideoTemplates().then((result) => {
      if (!live) return;
      if (!result.ok || !result.data.enabled) {
        setPosters(null);
        return;
      }
      const found: NameVideoPoster[] = [];
      for (const template of byOrder(result.data.templates)) {
        const preview = previewFor(template, defaultLang(template.languages, language), language);
        if (preview !== null) {
          found.push({ template, posterUrl: preview.posterUrl, videoUrl: preview.videoUrl });
        }
      }
      setPosters(found.length === 0 ? null : found);
    });
    return () => {
      live = false;
    };
  }, [api, language]);
  return posters;
}

/** "00:00" in the reader's zone, for `error.daily_limit`'s `{time}`. */
export function resetTime(iso: unknown, language: Language): string | null {
  if (typeof iso !== "string") return null;
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return null;
  return new Intl.DateTimeFormat(LOCALE_TAGS[language], { hour: "2-digit", minute: "2-digit" }).format(date);
}

/** `bayram.cards.text.NameRefusal` (the eight wire values). */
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

/** Every photo problem this build has copy for: the server's three plus the client's own. */
export const PHOTO_PROBLEMS = ["too_large", "not_an_image", "unsupported_type", "too_small", "expired"] as const;
export type PhotoProblem = (typeof PHOTO_PROBLEMS)[number];

function photoMessage(t: Translate, reason: unknown): string {
  const known = PHOTO_PROBLEMS.find((value) => value === reason);
  return t(`web.namevideo.error.photo.${known ?? "not_an_image"}`);
}

/** Today's free video is used and the next one may be bought (NEW_YEAR_NAME_VIDEO_SPEC §10.6). */
export interface NameVideoOffer {
  readonly purchaseId: string;
  /** Major units, already formatted by the server (`5 000`). */
  readonly amount: string;
  /** When the next FREE video opens, in the reader's zone; `null` when unknown. */
  readonly resetsAt: string | null;
}

/** A purchase id the server minted (a UUID), for `?p=` and the 402 details. */
export const PURCHASE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** What a refused `POST /api/namevideo/renders` means for the screen. */
export type StartProblem =
  | { readonly kind: "sign_in" }
  | { readonly kind: "offer"; readonly offer: NameVideoOffer }
  | { readonly kind: "busy"; readonly id: string }
  | { readonly kind: "field"; readonly field: "recipientName" | "photo"; readonly message: string }
  | { readonly kind: "message"; readonly message: string };

/** Screen-specific codes first (§5.4), everything else through `describeFailure`. */
export function startProblem(t: Translate, language: Language, failure: ApiFailure): StartProblem {
  const details = failure.details ?? {};
  switch (failure.code) {
    case "auth_required":
      return { kind: "sign_in" };
    case "video_busy": {
      const id = details["id"];
      if (typeof id === "string" && id !== "") return { kind: "busy", id };
      return { kind: "message", message: t("web.namevideo.error.busy") };
    }
    case "video_name_refused": {
      const reason = details["reason"];
      const message =
        typeof reason === "string" && NAME_REASONS.has(reason)
          ? t(`web.namevideo.error.name.${reason}`)
          : t("web.namevideo.error.name.not_allowed");
      return { kind: "field", field: "recipientName", message };
    }
    case "video_photo_refused":
      return { kind: "field", field: "photo", message: photoMessage(t, details["reason"]) };
    case "payload_too_large":
      return { kind: "field", field: "photo", message: t("web.namevideo.error.photo.too_large") };
    case "video_daily_limit": {
      const limit = typeof details["limit"] === "number" ? details["limit"] : "";
      const time = resetTime(details["resetsAt"], language) ?? "00:00";
      return { kind: "message", message: t("web.namevideo.error.daily_limit", { limit, time }) };
    }
    case "video_payment_required": {
      const purchaseId = details["purchaseId"];
      const amount = details["amount"];
      if (typeof purchaseId === "string" && PURCHASE_ID.test(purchaseId) && typeof amount === "string") {
        return {
          kind: "offer",
          offer: { purchaseId, amount, resetsAt: resetTime(details["resetsAt"], language) },
        };
      }
      return { kind: "message", message: t("web.namevideo.error.unavailable") };
    }
    case "video_queue_full":
      return { kind: "message", message: t("web.namevideo.error.queue_full") };
    case "video_unavailable":
      return { kind: "message", message: t("web.namevideo.error.unavailable") };
    default:
      if (failure.status === 401) return { kind: "sign_in" };
      return { kind: "message", message: describeFailure(t, failure) };
  }
}

/**
 * The copy for a render that ended `failed` (§5.5 `failure`), or `null` for a forgotten one
 * (404). A name the template could not fit and a photo the engine could not use get their own
 * lines, because the customer can fix both.
 */
export function failureMessage(t: Translate, failure: NameVideoRender["failure"] | "timeout" | null): string {
  if (failure === "timeout") return t("web.namevideo.error.timeout");
  if (failure === null) return t("web.namevideo.error.failed");
  switch (failure.code) {
    case "name":
      return t("web.namevideo.error.name_template");
    case "photo":
      return failure.reason === "expired"
        ? t("web.namevideo.error.photo.expired")
        : t("web.namevideo.error.photo_render");
    case "timeout":
      return t("web.namevideo.error.timeout");
    case "disabled":
    case "unavailable":
      return t("web.namevideo.error.unavailable");
    default:
      return t("web.namevideo.error.failed");
  }
}

/** §6.4 step 1: refuse before decoding anything. */
export const PHOTO_MAX_INPUT_BYTES = 20 * 1024 * 1024;
/** §6.4 step 3: the engine's `bayram.newyear.photo.MIN_SIDE`. */
export const PHOTO_MIN_SIDE = 160;
/** §6.4 step 4: the long side after scaling. */
export const PHOTO_MAX_SIDE = 1600;
export const PHOTO_JPEG_QUALITY = 0.88;

/** A photo ready for `POST /api/namevideo/renders`: always a re-encoded JPEG without EXIF. */
export interface PreparedPhoto {
  readonly mime: "image/jpeg";
  /** Base64, no `data:` prefix. */
  readonly data: string;
}

function readBase64(blob: Blob): Promise<string | null> {
  return new Promise((resolve) => {
    const reader = new FileReader();
    reader.onload = () => {
      const url = typeof reader.result === "string" ? reader.result : "";
      const comma = url.indexOf(",");
      resolve(comma < 0 ? null : url.slice(comma + 1));
    };
    reader.onerror = () => resolve(null);
    reader.readAsDataURL(blob);
  });
}

function toJpeg(canvas: HTMLCanvasElement): Promise<Blob | null> {
  return new Promise((resolve) => {
    try {
      canvas.toBlob((blob) => resolve(blob), "image/jpeg", PHOTO_JPEG_QUALITY);
    } catch {
      resolve(null);
    }
  });
}

/**
 * §6.4: size-check, decode (EXIF orientation applied), refuse a tiny image, scale the long
 * side to ≤ {@link PHOTO_MAX_SIDE}, re-encode as JPEG (which also strips EXIF, GPS included),
 * check the result against the server's `limits.photoMaxBytes`, and base64 it. Never throws:
 * every failure is a {@link PhotoProblem}. The server re-checks everything.
 */
export async function preparePhoto(file: Blob, maxBytes: number): Promise<PreparedPhoto | PhotoProblem> {
  if (file.size > PHOTO_MAX_INPUT_BYTES) return "too_large";
  if (typeof createImageBitmap !== "function") return "unsupported_type";
  let bitmap: ImageBitmap;
  try {
    bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  } catch {
    return "unsupported_type";
  }
  try {
    const { width, height } = bitmap;
    if (Math.min(width, height) < PHOTO_MIN_SIDE) return "too_small";
    const scale = Math.min(1, PHOTO_MAX_SIDE / Math.max(width, height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(width * scale));
    canvas.height = Math.max(1, Math.round(height * scale));
    const context = canvas.getContext("2d");
    if (context === null) return "unsupported_type";
    context.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
    const blob = await toJpeg(canvas);
    if (blob === null) return "unsupported_type";
    if (blob.size > maxBytes) return "too_large";
    const data = await readBase64(blob);
    if (data === null || data === "") return "unsupported_type";
    return { mime: "image/jpeg", data };
  } finally {
    bitmap.close();
  }
}
