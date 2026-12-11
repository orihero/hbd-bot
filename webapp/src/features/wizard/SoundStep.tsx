import { useId, useRef } from "react";

import { LANGUAGES } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import {
  FALLBACK_GENRES,
  FALLBACK_VOICES,
  GENRE_EMOJI,
  VOICE_EMOJI,
  genreLabel,
  languageLabel,
  voiceLabel,
} from "@/app/labels";
import ui from "@/components/ui.module.css";
import { useShake } from "@/components/useShake";

import styles from "./Wizard.module.css";

export interface SoundChoice {
  readonly genre: string | null;
  readonly vocalGender: string | null;
  readonly outputLanguage: string | null;
}

export interface SoundStepProps {
  readonly value: SoundChoice;
  readonly onChange: (next: SoundChoice) => void;
  readonly recipientName: string | null;
  readonly titleId: string;
  readonly isGenreMissing?: boolean;
  readonly isVoiceMissing?: boolean;
  /** Bumped on every press that found a part missing, so each one shakes again. */
  readonly attempt?: number;
}

/** W-2 step 3 (MA-3): the ten genres, whose voice, and the song's language — one scroll. */
export function SoundStep({
  value,
  onChange,
  recipientName,
  titleId,
  isGenreMissing = false,
  isVoiceMissing = false,
  attempt = 0,
}: SoundStepProps) {
  const { t, catalog } = useApp();
  const voiceTitle = useId();
  const languageTitle = useId();
  const genres = catalog?.genres ?? FALLBACK_GENRES;
  const voices = catalog?.voices ?? [...FALLBACK_VOICES];
  const languages = catalog?.languages.output ?? [...LANGUAGES];
  const genreGroup = useRef<HTMLDivElement>(null);
  const voiceGroup = useRef<HTMLDivElement>(null);
  useShake(genreGroup, attempt, isGenreMissing);
  useShake(voiceGroup, attempt, isVoiceMissing);
  const invalid = (isMissing: boolean) => (isMissing ? (ui["invalidGroup"] ?? "") : "");

  return (
    <div className={ui["stack"]}>
      <section className={ui["stack"]}>
        <h1 id={titleId} className={ui["title"]}>
          {t("web.wizard.sound.genre_title")}
        </h1>
        <div
          ref={genreGroup}
          role="group"
          aria-labelledby={titleId}
          className={`${ui["chipGrid"] ?? ""} ${invalid(isGenreMissing)}`}
          data-missing={isGenreMissing}
        >
          {genres.map((genre) => (
            <button
              key={genre}
              type="button"
              aria-pressed={value.genre === genre}
              className={ui["chip"]}
              onClick={() => onChange({ ...value, genre })}
            >
              <span className={ui["chipEmoji"]} aria-hidden="true">
                {GENRE_EMOJI[genre] ?? "🎵"}
              </span>
              {genreLabel(t, genre)}
            </button>
          ))}
        </div>
        {isGenreMissing ? (
          <p className={ui["error"]} role="alert">
            {t("web.wizard.sound.genre_required")}
          </p>
        ) : null}
      </section>

      <section className={ui["stack"]}>
        <h2 id={voiceTitle} className={styles["question"]}>
          {t("web.wizard.sound.voice_title")}
        </h2>
        <div
          ref={voiceGroup}
          role="group"
          aria-labelledby={voiceTitle}
          className={`${ui["segmented"] ?? ""} ${invalid(isVoiceMissing)}`}
          data-missing={isVoiceMissing}
        >
          {voices.map((voice) => (
            <button
              key={voice}
              type="button"
              aria-pressed={value.vocalGender === voice}
              className={ui["chip"]}
              onClick={() => onChange({ ...value, vocalGender: voice })}
            >
              <span aria-hidden="true">{VOICE_EMOJI[voice] ?? "🎤"}</span>
              {voiceLabel(t, voice)}
            </button>
          ))}
        </div>
        {isVoiceMissing ? (
          <p className={ui["error"]} role="alert">
            {t("web.wizard.sound.voice_required")}
          </p>
        ) : null}
      </section>

      <section className={ui["stack"]}>
        <h2 id={languageTitle} className={styles["question"]}>
          {recipientName === null
            ? t("web.wizard.sound.language_title_noname")
            : t("web.wizard.sound.language_title", { name: recipientName })}
        </h2>
        <div role="group" aria-labelledby={languageTitle} className={ui["segmented"]}>
          {languages.map((language) => (
            <button
              key={language}
              type="button"
              lang={language === "uz_cyrl" ? "uz-Cyrl" : language === "uz_latn" ? "uz-Latn" : language}
              aria-pressed={value.outputLanguage === language}
              className={ui["chip"]}
              onClick={() => onChange({ ...value, outputLanguage: language })}
            >
              {languageLabel(t, language)}
            </button>
          ))}
        </div>
      </section>
    </div>
  );
}
