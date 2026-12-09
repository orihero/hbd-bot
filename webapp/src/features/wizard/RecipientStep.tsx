import { useId, useRef } from "react";

import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";
import { useShake } from "@/components/useShake";

import styles from "./Wizard.module.css";

export interface RecipientStepProps {
  readonly name: string;
  readonly note: string;
  readonly onName: (name: string) => void;
  readonly onNote: (note: string) => void;
  readonly nameError: string | null;
  readonly noteError: string | null;
  readonly titleId: string;
  /** The customer pressed on with no name: outline and shake the field (nameError says why). */
  readonly isNameMissing?: boolean;
  readonly attempt?: number;
}

const EXAMPLE_CHIPS = ["chip_mum", "chip_friend", "chip_laughs"] as const;

/** W-2 step 2 (MA-2): the name as it should be sung, and the optional story, on one screen. */
export function RecipientStep({
  name,
  note,
  onName,
  onNote,
  nameError,
  noteError,
  titleId,
  isNameMissing = false,
  attempt = 0,
}: RecipientStepProps) {
  const { t, catalog } = useApp();
  const nameId = useId();
  const nameHelpId = useId();
  const nameErrorId = useId();
  const noteId = useId();
  const noteMetaId = useId();
  const noteErrorId = useId();
  const nameMax = catalog?.limits.recipientNameMaxChars ?? 40;
  const noteMax = catalog?.limits.noteMaxChars ?? 600;
  const trimmed = name.trim();
  const nameInput = useRef<HTMLInputElement>(null);
  useShake(nameInput, attempt, isNameMissing);

  const insert = (text: string) => {
    const joined = note.trim() === "" ? text : `${note.trimEnd()} ${text}`;
    onNote(joined.slice(0, noteMax));
  };

  return (
    <section className={ui["stack"]}>
      <div className={ui["field"]}>
        <label id={titleId} htmlFor={nameId} className={styles["question"]}>
          {t("web.wizard.name.label")}
        </label>
        <input
          ref={nameInput}
          id={nameId}
          className={`${ui["input"] ?? ""} ${isNameMissing ? (ui["invalidGroup"] ?? "") : ""}`}
          data-missing={isNameMissing}
          value={name}
          maxLength={nameMax}
          autoComplete="off"
          autoCapitalize="words"
          placeholder={t("web.wizard.name.placeholder")}
          aria-invalid={nameError !== null}
          aria-describedby={`${nameHelpId}${nameError === null ? "" : ` ${nameErrorId}`}`}
          onChange={(event) => onName(event.target.value)}
        />
        <div className={ui["fieldMeta"]}>
          <span id={nameHelpId}>{t("web.wizard.name.help")}</span>
          <span className={ui["counter"]} aria-hidden="true">
            {t("web.wizard.counter", { count: name.length, limit: nameMax })}
          </span>
        </div>
        {nameError === null ? null : (
          <p id={nameErrorId} className={ui["error"]} role="alert">
            {nameError}
          </p>
        )}
      </div>

      <div className={`${ui["card"] ?? ""} ${ui["field"] ?? ""}`}>
        <label htmlFor={noteId} className={ui["label"]}>
          {trimmed === ""
            ? t("web.wizard.note.label_noname")
            : t("web.wizard.note.label", { name: trimmed })}
        </label>
        <textarea
          id={noteId}
          className={ui["textarea"]}
          rows={5}
          value={note}
          maxLength={noteMax}
          placeholder={t("web.wizard.note.placeholder")}
          aria-invalid={noteError !== null}
          aria-describedby={`${noteMetaId}${noteError === null ? "" : ` ${noteErrorId}`}`}
          onChange={(event) => onNote(event.target.value)}
        />
        <div id={noteMetaId} className={ui["fieldMeta"]}>
          <span>{t("web.wizard.note.optional")}</span>
          <span className={ui["counter"]}>
            {t("web.wizard.counter", { count: note.length, limit: noteMax })}
          </span>
        </div>
        {noteError === null ? null : (
          <p id={noteErrorId} className={ui["error"]} role="alert">
            {noteError}
          </p>
        )}
        <div className={ui["row"]} role="group" aria-label={t("web.wizard.note.examples")}>
          {EXAMPLE_CHIPS.map((chip) => (
            <button
              key={chip}
              type="button"
              className={styles["example"]}
              onClick={() => insert(t(`web.wizard.note.${chip}`))}
            >
              + {t(`web.wizard.note.${chip}`)}
            </button>
          ))}
        </div>
      </div>
    </section>
  );
}
