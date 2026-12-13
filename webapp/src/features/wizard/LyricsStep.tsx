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

/** The writer's opening and closing parts, by their English tag (or a native one). */
const INTRO_OR_OUTRO =
  /intro|outro|kirish|кириш|xotima|хотима|yakun|якун|вступлен|интро|аутро|концовк|финал/i;

/**
 * The sections shown on the lyrics step: everything but the intro and the outro (owner request
 * 2026-12-13). Display only; the song is still sung from the whole lyric. A lyric that is
 * nothing but those parts is shown whole rather than as an empty card.
 */
export function visibleSections(lyrics: Lyrics): Lyrics["sections"] {
  const kept = lyrics.sections.filter((section) => !INTRO_OR_OUTRO.test(section.label));
  return kept.length === 0 ? lyrics.sections : kept;
}

/** While the writer works: a pen over a page that writes itself, and the one status line. */
function WritingLyrics({ name, titleId }: { readonly name: string; readonly titleId: string }) {
  const { t } = useApp();
  return (
    <section className={styles["writingCard"]} aria-busy="true" aria-labelledby={titleId}>
      <div className={styles["writingArt"]} aria-hidden="true">
        <div className={styles["page"]}>
          {[0, 1, 2, 3, 4].map((line) => (
            <span key={line} className={styles["inkLine"]} />
          ))}
        </div>
        <span className={styles["pen"]}>✍️</span>
        <span className={`${styles["note"] ?? ""} ${styles["note1"] ?? ""}`}>♪</span>
        <span className={`${styles["note"] ?? ""} ${styles["note2"] ?? ""}`}>♫</span>
        <span className={`${styles["note"] ?? ""} ${styles["note3"] ?? ""}`}>♪</span>
      </div>
      <div role="status">
        <h1 id={titleId} className={styles["writing"]}>
          {t("web.wizard.lyrics.writing", { name })}
        </h1>
      </div>
      <div className={styles["progress"]} aria-hidden="true">
        <span className={styles["progressFill"]} />
      </div>
    </section>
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
    return <WritingLyrics name={recipientName ?? ""} titleId={titleId} />;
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

  const sections = visibleSections(lyrics);

  const copy = () => {
    const text = [
      lyrics.title,
      "",
      ...sections.map((section) => section.lines.join("\n")),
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
      {error === null ? null : (
        <p className={ui["notice"]} role="alert">
          {error}
        </p>
      )}
      <div className={styles["sections"]}>
        {sections.map((section, index) => (
          <article key={index} className={styles["section"]}>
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
