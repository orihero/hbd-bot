import { type FormEvent, useId, useState } from "react";

import { useApp } from "@/app/AppContext";
import { CUSTOM_OCCASION, FALLBACK_OCCASIONS, OCCASION_EMOJI, occasionLabel } from "@/app/labels";

import type { LandingStart } from "./Landing";
import styles from "./Landing.module.css";

export interface TryItFormProps {
  /** The occasion a hub opens on; the picker is drawn only when there is none. */
  readonly occasion?: string | null;
  readonly onSubmit: (start: LandingStart) => void;
  /** The line under the form; it also describes the form to a screen reader. */
  readonly hint: string;
}

/**
 * MOCKUP_SPEC W-1's try-it widget: who the song is for and, unless the page already decided,
 * the occasion. Shared by the landing and the occasion hubs (SEO_AND_LLM_SEO_RESEARCH §6.1).
 */
export function TryItForm({ occasion: fixed = null, onSubmit, hint }: TryItFormProps) {
  const { t, catalog } = useApp();
  const nameId = useId();
  const occasionId = useId();
  const hintId = useId();
  const occasions = (catalog?.occasions ?? [...FALLBACK_OCCASIONS]).filter(
    (value) => value !== CUSTOM_OCCASION,
  );
  const [name, setName] = useState("");
  const [picked, setPicked] = useState(occasions[0] ?? "birthday");

  const submit = (event: FormEvent) => {
    event.preventDefault();
    onSubmit({ recipientName: name.trim(), occasion: fixed ?? picked });
  };

  return (
    <>
      <form className={styles["tryIt"]} onSubmit={submit} aria-describedby={hintId}>
        <label htmlFor={nameId} className={styles["tryField"]}>
          {t("web.landing.try.name_label")}
          <input
            id={nameId}
            className={styles["tryInput"]}
            value={name}
            maxLength={catalog?.limits.recipientNameMaxChars ?? 40}
            autoComplete="off"
            placeholder={t("web.wizard.name.placeholder")}
            onChange={(event) => setName(event.target.value)}
          />
        </label>
        {fixed === null ? (
          <label htmlFor={occasionId} className={`${styles["tryField"] ?? ""} ${styles["trySelectField"] ?? ""}`}>
            {t("web.landing.try.occasion_label")}
            <select
              id={occasionId}
              className={styles["trySelect"]}
              value={picked}
              onChange={(event) => setPicked(event.target.value)}
            >
              {occasions.map((value) => (
                <option key={value} value={value}>
                  {`${OCCASION_EMOJI[value] ?? ""} ${occasionLabel(t, value)}`.trim()}
                </option>
              ))}
            </select>
          </label>
        ) : null}
        <button type="submit" className={styles["trySubmit"]}>
          {t("web.landing.try.submit")}
        </button>
      </form>
      <p id={hintId} className={styles["tryHint"]}>
        {hint}
      </p>
    </>
  );
}
