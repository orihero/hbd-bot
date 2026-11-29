import { type ReactNode, useState } from "react";

import type { Lyrics } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";

import styles from "./Wizard.module.css";

export interface LyricsStepProps {
  readonly lyrics: Lyrics | null;
  readonly recipientName: string | null;
  readonly writing: boolean;
  readonly writesLeft: number;
  readonly error: string | null;
  readonly onWrite: () => void;
  readonly titleId: string;
}

function escapeRegExp(text: string): string {
  return text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** One lyric line with every occurrence of the name marked (MA-4: "highlighted in flame"). */
export function highlightName(line: string, name: string | null): ReactNode {
  if (name === null || name.trim() === "") return line;
  const parts = line.split(new RegExp(`(${escapeRegExp(name.trim())})`, "giu"));
  if (parts.length === 1) return line;
  return parts.map((part, index) =>
    index % 2 === 1 ? (
      <mark key={index} className={styles["name"]}>
        {part}
      </mark>
    ) : (
      part
    ),
  );
}

/**
 * W-2 step 4 (MA-4): the free half. While the writer works, a skeleton; then the exact words
 * that will be sung, the name marked, with "write different lyrics" (and the tries left) and
 * copy. Approving is the sticky bar's job.
 */
export function LyricsStep({
  lyrics,
  recipientName,
  writing,
  writesLeft,
  error,
  onWrite,
  titleId,
}: LyricsStepProps) {
  const { t } = useApp();
  const [copied, setCopied] = useState(false);

  if (writing) {
    return (
      <section className={ui["stack"]} aria-busy="true" aria-labelledby={titleId}>
        <p id={titleId} className={styles["writing"]} role="status">
          {t("web.wizard.lyrics.writing", { name: recipientName ?? "" })}
        </p>
        <div className={styles["skeleton"]} aria-hidden="true">
          {[0, 1, 2, 3].map((block) => (
            <div key={block} className={styles["skeletonBlock"]} />
          ))}
        </div>
      </section>
    );
  }

  if (lyrics === null) {
    return (
      <section className={ui["stack"]}>
        <h1 id={titleId} className={ui["title"]}>
          {t("web.wizard.steps.lyrics")}
        </h1>
        {error === null ? null : (
          <p className={ui["notice"]} role="alert">
            {error}
          </p>
        )}
        <button
          type="button"
          className={ui["secondary"]}
          onClick={onWrite}
          disabled={writesLeft === 0}
        >
          {error === null ? t("web.wizard.sound.cta") : t("web.wizard.lyrics.try_again")}
        </button>
      </section>
    );
  }

  const copy = () => {
    const text = [
      lyrics.title,
      "",
      ...lyrics.sections.map((section) => [section.label, ...section.lines].join("\n")),
    ].join("\n\n");
    const clipboard = (navigator as Partial<Navigator>).clipboard;
    if (clipboard === undefined) return;
    clipboard.writeText(text).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  };

  return (
    <section className={ui["stack"]}>
      <h1 id={titleId} className={ui["title"]}>
        «{lyrics.title}»
      </h1>
      <p className={ui["muted"]}>{t("web.wizard.lyrics.disclaimer")}</p>
      {error === null ? null : (
        <p className={ui["notice"]} role="alert">
          {error}
        </p>
      )}
      <div className={styles["sections"]}>
        {lyrics.sections.map((section, index) => (
          <article
            key={index}
            className={section.isNameHook ? styles["sectionHook"] : styles["section"]}
          >
            <h2 className={styles["sectionLabel"]}>{section.label}</h2>
            <p className={styles["sectionLines"]}>
              {section.lines.map((line, lineIndex) => (
                <span key={lineIndex} className={styles["line"]}>
                  {highlightName(line, recipientName)}
                </span>
              ))}
            </p>
          </article>
        ))}
      </div>
      <div className={styles["lyricActions"]}>
        <button
          type="button"
          className={ui["secondary"]}
          onClick={onWrite}
          disabled={writesLeft === 0}
        >
          {t("web.wizard.lyrics.regenerate")}
          <span className={styles["badge"]}>
            {t("web.wizard.lyrics.writes_left", { count: writesLeft })}
          </span>
        </button>
        <button type="button" className={ui["secondary"]} onClick={copy}>
          {copied ? t("web.wizard.lyrics.copied") : t("web.wizard.lyrics.copy")}
        </button>
      </div>
      <p className="visually-hidden" role="status">
        {copied ? t("web.wizard.lyrics.copied") : ""}
      </p>
    </section>
  );
}
