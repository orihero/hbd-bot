import { type FormEvent, useId, useState } from "react";

import type { NameVideoCatalog, NameVideoTemplate } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { PrimaryBar } from "@/components/PrimaryBar";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import { type PreparedPhoto, defaultLang, previewFor, templateTitle } from "./namevideo";
import styles from "./NameVideos.module.css";
import { PhotoPicker } from "./PhotoPicker";

export interface VideoFormValues {
  readonly recipientName: string;
  readonly lang: string;
  readonly photo: PreparedPhoto | null;
}

/** A refusal to show under one field, or above the form. */
export interface VideoFormProblem {
  readonly field: "recipientName" | "photo" | null;
  readonly message: string;
}

export interface VideoFormProps {
  readonly template: NameVideoTemplate;
  readonly catalog: NameVideoCatalog;
  readonly busy: boolean;
  readonly problem: VideoFormProblem | null;
  readonly initial: VideoFormValues | null;
  readonly onSubmit: (values: VideoFormValues) => void;
  readonly onSignIn: () => void;
  readonly onBack: () => void;
}

/**
 * The picked template (§6.3): its preview with sound on tap, the recipient's name, the video
 * language when the template has more than one, the optional photo when it takes one, and
 * the remaining-today hint. A caller with no Telegram identity sees "Sign in" instead.
 */
export function VideoForm({ template, catalog, busy, problem, initial, onSubmit, onSignIn, onBack }: VideoFormProps) {
  const { t, language } = useApp();
  const nameId = useId();
  const hintId = useId();
  const errorId = useId();
  const langId = useId();
  const [name, setName] = useState(initial?.recipientName ?? "");
  const startLang =
    initial !== null && template.languages.includes(initial.lang)
      ? initial.lang
      : defaultLang(template.languages, language);
  const [lang, setLang] = useState(startLang);
  const [photo, setPhoto] = useState<PreparedPhoto | null>(template.takesPhoto ? (initial?.photo ?? null) : null);
  const [photoProblem, setPhotoProblem] = useState<string | null>(null);
  const [preparing, setPreparing] = useState(false);
  const [localProblem, setLocalProblem] = useState<VideoFormProblem | null>(null);
  // The server's refusal stays up until the customer edits something, then the next submit
  // shows whatever the server says next.
  const [edited, setEdited] = useState(false);
  useBackAction(onBack);

  const shown = localProblem ?? (edited ? null : problem);
  const nameError = shown?.field === "recipientName" ? shown.message : null;
  const serverPhotoError = shown?.field === "photo" ? shown.message : null;
  const formError = shown !== null && shown.field === null ? shown.message : null;
  const photoError = photoProblem ?? serverPhotoError;

  const submit = () => {
    if (busy || preparing) return;
    if (catalog.signInRequired) {
      onSignIn();
      return;
    }
    const recipientName = name.trim();
    if (recipientName === "") {
      setLocalProblem({ field: "recipientName", message: t("web.namevideo.error.name.empty") });
      return;
    }
    // A photo the browser refused blocks the render until it is replaced or removed (§6.4):
    // the customer asked for a face, so a video without one would be a surprise.
    if (photoProblem !== null) {
      setLocalProblem({ field: "photo", message: photoProblem });
      return;
    }
    setLocalProblem(null);
    setEdited(false);
    onSubmit({ recipientName, lang, photo: template.takesPhoto ? photo : null });
  };

  const onFormSubmit = (event: FormEvent) => {
    event.preventDefault();
    submit();
  };

  const remaining = catalog.remainingToday;
  const title = templateTitle(template, language);
  const preview = previewFor(template, lang, language);

  return (
    <section className={styles["formPage"]} aria-labelledby="namevideo-form-title">
      <div className={styles["formPreview"]}>
        <span className={styles["frame"]}>
          {preview === null ? null : (
            <video
              key={preview.videoUrl}
              className={styles["media"]}
              src={preview.videoUrl}
              poster={preview.posterUrl}
              controls
              playsInline
              preload="none"
              aria-label={title}
              data-testid="namevideo-form-preview"
            />
          )}
        </span>
        <p className={styles["tileTitle"]}>{title}</p>
      </div>
      <form className={ui["stack"]} onSubmit={onFormSubmit} noValidate>
        <h1 id="namevideo-form-title" className={styles["title"]}>
          {t("web.namevideo.form.title")}
        </h1>
        <div className={ui["field"]}>
          <label htmlFor={nameId} className={ui["label"]}>
            {t("web.namevideo.form.name_label")}
          </label>
          <input
            id={nameId}
            className={ui["input"]}
            value={name}
            maxLength={catalog.limits.nameMaxChars}
            autoComplete="off"
            placeholder={t("web.namevideo.form.name_placeholder")}
            aria-invalid={nameError !== null}
            aria-describedby={nameError === null ? hintId : `${errorId} ${hintId}`}
            onChange={(event) => {
              setName(event.target.value);
              setLocalProblem(null);
              setEdited(true);
            }}
          />
          {nameError === null ? null : (
            <p id={errorId} className={ui["error"]} role="alert">
              {nameError}
            </p>
          )}
          <p id={hintId} className={ui["muted"]}>
            {t("web.namevideo.form.name_hint", { limit: catalog.limits.nameMaxChars })}
          </p>
        </div>
        {template.languages.length > 1 ? (
          <div className={ui["field"]}>
            <span id={langId} className={ui["label"]}>
              {t("web.namevideo.form.lang_label")}
            </span>
            <div role="group" aria-labelledby={langId} className={ui["segmented"]}>
              {template.languages.map((value) => (
                <button
                  key={value}
                  type="button"
                  lang={value}
                  aria-pressed={lang === value}
                  className={ui["chip"]}
                  onClick={() => setLang(value)}
                >
                  {t(`web.namevideo.lang.${value}`)}
                </button>
              ))}
            </div>
          </div>
        ) : null}
        {template.takesPhoto ? (
          <PhotoPicker
            photo={photo}
            problem={photoError}
            maxBytes={catalog.limits.photoMaxBytes}
            onPreparing={setPreparing}
            onChange={(next, nextProblem) => {
              setPhoto(next);
              setPhotoProblem(nextProblem);
              setLocalProblem(null);
              setEdited(true);
            }}
          />
        ) : null}
        {remaining === null ? null : (
          <p className={ui["muted"]}>{t("web.namevideo.remaining", { count: remaining })}</p>
        )}
        {catalog.paidCredits > 0 ? (
          <p className={ui["muted"]}>{t("web.namevideo.paid_credits", { count: catalog.paidCredits })}</p>
        ) : remaining === 0 && catalog.extraPrice !== null ? (
          <p className={ui["muted"]}>
            {t("web.namevideo.next_price", { price: t("web.common.price", { price: catalog.extraPrice.amount }) })}
          </p>
        ) : null}
        {formError === null ? null : (
          <p className={ui["notice"]} role="alert">
            {formError}
          </p>
        )}
        <button type="button" className={ui["link"]} onClick={onBack}>
          {t("web.namevideo.form.back")}
        </button>
      </form>
      <PrimaryBar
        label={catalog.signInRequired ? t("web.namevideo.form.sign_in") : t("web.namevideo.form.submit")}
        onPress={submit}
        busy={busy || preparing}
      />
    </section>
  );
}
