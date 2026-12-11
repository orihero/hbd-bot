import { type FormEvent, useId, useState } from "react";

import type { NewYearCatalog, NewYearStyle } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { PrimaryBar } from "@/components/PrimaryBar";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { useInViewPlayback } from "@/components/useInViewPlayback";
import type { Language } from "@/i18n";

import { CARD_LANGUAGES, styleTitle } from "./cards";
import styles from "./NewYearCards.module.css";

/** `bayram.cards.text.MAX_NAME_CHARS`; the server is the authority (§2.5). */
export const NAME_MAX_CHARS = 24;

export interface CardFormValues {
  readonly recipientName: string;
  readonly senderName: string;
  readonly locale: Language;
}

/** A refusal to show under one field, or above the form. */
export interface CardFormProblem {
  readonly field: "recipientName" | "senderName" | null;
  readonly message: string;
}

export interface CardFormProps {
  readonly style: NewYearStyle;
  readonly catalog: NewYearCatalog;
  readonly busy: boolean;
  readonly problem: CardFormProblem | null;
  readonly initial: CardFormValues | null;
  readonly onSubmit: (values: CardFormValues) => void;
  readonly onSignIn: () => void;
  readonly onBack: () => void;
}

/**
 * The picked card, the recipient's name, an optional signature and the card's language
 * (§6.3). A caller with no Telegram identity sees "Sign in" instead of "Make the card".
 */
export function CardForm({ style, catalog, busy, problem, initial, onSubmit, onSignIn, onBack }: CardFormProps) {
  const { t, language } = useApp();
  const recipientId = useId();
  const recipientHintId = useId();
  const recipientErrorId = useId();
  const senderId = useId();
  const senderErrorId = useId();
  const localeId = useId();
  const [recipient, setRecipient] = useState(initial?.recipientName ?? "");
  const [sender, setSender] = useState(initial?.senderName ?? "");
  const [locale, setLocale] = useState<Language>(initial?.locale ?? language);
  const [localProblem, setLocalProblem] = useState<CardFormProblem | null>(null);
  const playback = useInViewPlayback();
  useBackAction(onBack);

  const shown = localProblem ?? problem;
  const recipientError = shown?.field === "recipientName" ? shown.message : null;
  const senderError = shown?.field === "senderName" ? shown.message : null;
  const formError = shown !== null && shown.field === null ? shown.message : null;

  const submit = () => {
    if (catalog.signInRequired) {
      onSignIn();
      return;
    }
    const recipientName = recipient.trim();
    if (recipientName === "") {
      setLocalProblem({ field: "recipientName", message: t("web.newyear.error.name.empty") });
      return;
    }
    setLocalProblem(null);
    onSubmit({ recipientName, senderName: sender.trim(), locale });
  };

  const onFormSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!busy) submit();
  };

  const remaining = catalog.remainingToday;
  const title = styleTitle(style, language);

  return (
    <section className={styles["formPage"]} aria-labelledby="newyear-form-title">
      <div className={styles["formPreview"]}>
        <span className={styles["frame"]}>
          <video
            ref={playback.ref}
            className={styles["media"]}
            src={style.previewUrl}
            poster={style.posterUrl}
            autoPlay
            muted
            loop
            playsInline
            preload="metadata"
            aria-label={title}
          />
          {playback.blocked ? (
            <span className={styles["playHint"]} aria-hidden="true">
              ▶
            </span>
          ) : null}
        </span>
        <p className={styles["tileTitle"]}>{title}</p>
      </div>
      <form className={ui["stack"]} onSubmit={onFormSubmit} noValidate>
        <h1 id="newyear-form-title" className={styles["title"]}>
          {t("web.newyear.form.title")}
        </h1>
        <div className={ui["field"]}>
          <label htmlFor={recipientId} className={ui["label"]}>
            {t("web.newyear.form.recipient_label")}
          </label>
          <input
            id={recipientId}
            className={ui["input"]}
            value={recipient}
            maxLength={NAME_MAX_CHARS}
            autoComplete="off"
            placeholder={t("web.newyear.form.recipient_placeholder")}
            aria-invalid={recipientError !== null}
            aria-describedby={recipientError === null ? recipientHintId : `${recipientErrorId} ${recipientHintId}`}
            onChange={(event) => {
              setRecipient(event.target.value);
              setLocalProblem(null);
            }}
          />
          {recipientError === null ? null : (
            <p id={recipientErrorId} className={ui["error"]} role="alert">
              {recipientError}
            </p>
          )}
          <p id={recipientHintId} className={ui["muted"]}>
            {t("web.newyear.form.recipient_hint")}
          </p>
        </div>
        <div className={ui["field"]}>
          <label htmlFor={senderId} className={ui["label"]}>
            {t("web.newyear.form.sender_label")}
          </label>
          <input
            id={senderId}
            className={ui["input"]}
            value={sender}
            maxLength={NAME_MAX_CHARS}
            autoComplete="nickname"
            placeholder={t("web.newyear.form.sender_placeholder")}
            aria-invalid={senderError !== null}
            {...(senderError === null ? {} : { "aria-describedby": senderErrorId })}
            onChange={(event) => setSender(event.target.value)}
          />
          {senderError === null ? null : (
            <p id={senderErrorId} className={ui["error"]} role="alert">
              {senderError}
            </p>
          )}
        </div>
        <div className={ui["field"]}>
          <label htmlFor={localeId} className={ui["label"]}>
            {t("web.newyear.form.locale_label")}
          </label>
          <select
            id={localeId}
            className={ui["input"]}
            value={locale}
            onChange={(event) => {
              const next = CARD_LANGUAGES.find((value) => value === event.target.value);
              if (next !== undefined) setLocale(next);
            }}
          >
            {CARD_LANGUAGES.map((value) => (
              <option key={value} value={value}>
                {t(`language.${value}`)}
              </option>
            ))}
          </select>
        </div>
        {remaining === null ? null : (
          <p className={ui["muted"]}>{t("web.newyear.remaining", { count: remaining })}</p>
        )}
        {formError === null ? null : (
          <p className={ui["notice"]} role="alert">
            {formError}
          </p>
        )}
        <button type="button" className={ui["link"]} onClick={onBack}>
          {t("web.newyear.form.back")}
        </button>
      </form>
      <PrimaryBar
        label={catalog.signInRequired ? t("web.newyear.form.sign_in") : t("web.newyear.form.submit")}
        onPress={submit}
        busy={busy}
      />
    </section>
  );
}
