import { type ReactNode, useEffect, useState } from "react";

import type { Lyrics } from "@/api/schemas";
import { type Translate, useApp } from "@/app/AppContext";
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
 * The model labels sections with English structural tags (`verse-1`, `chorus`, `bridge`…).
 * Shown in the UI language; a tag this build does not know is shown tidied, never dropped.
 */
export function sectionLabel(t: Translate, raw: string): string {
  const tag = raw.trim().toLowerCase();
  const number = /(\d+)/.exec(tag)?.[1];
  if (/pre[\s_-]?chorus|предприпев/.test(tag)) return t("web.lyrics.section.pre_chorus");
  if (/chorus|hook|refrain|припев|naqarot|нақарот/.test(tag)) return t("web.lyrics.section.chorus");
  if (/verse|куплет|kuplet|band|банд/.test(tag)) {
    return number === undefined
      ? t("web.lyrics.section.verse_plain")
      : t("web.lyrics.section.verse", { n: Number(number) });
  }
  if (/bridge|бридж|koʻprik|ko'prik/.test(tag)) return t("web.lyrics.section.bridge");
  if (/intro|вступлен|kirish/.test(tag)) return t("web.lyrics.section.intro");
  if (/outro|концовк|yakun|final/.test(tag)) return t("web.lyrics.section.outro");
  const tidy = raw.replace(/[-_]+/g, " ").trim();
  return tidy.charAt(0).toUpperCase() + tidy.slice(1);
}

const PHASES = [
  "web.wizard.lyrics.phase_1",
  "web.wizard.lyrics.phase_2",
  "web.wizard.lyrics.phase_3",
  "web.wizard.lyrics.phase_4",
] as const;
const PHASE_MS = 4_500;

/** While the writer works: a pen over a page that writes itself, and what it is doing now. */
function WritingLyrics({ name, titleId }: { readonly name: string; readonly titleId: string }) {
  const { t } = useApp();
  const [phase, setPhase] = useState(0);
  useEffect(() => {
    const timer = window.setInterval(
      () => setPhase((current) => Math.min(current + 1, PHASES.length - 1)),
      PHASE_MS,
    );
    return () => window.clearInterval(timer);
  }, []);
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
      <h1 id={titleId} className={styles["writing"]}>
        {t("web.wizard.lyrics.writing", { name })}
      </h1>
      <p key={phase} className={styles["phase"]} role="status" aria-live="polite">
        {t(PHASES[phase] ?? PHASES[0], { name })}
      </p>
      <div className={styles["progress"]} aria-hidden="true">
        <span className={styles["progressFill"]} />
      </div>
      <p className={ui["muted"]}>{t("web.wizard.lyrics.writing_hint")}</p>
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

  const copy = () => {
    const text = [
      lyrics.title,
      "",
      ...lyrics.sections.map((section) =>
        [sectionLabel(t, section.label), ...section.lines].join("\n"),
      ),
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
        {lyrics.sections.map((section, index) => (
          <article
            key={index}
            className={section.isNameHook ? styles["sectionHook"] : styles["section"]}
          >
            <h2 className={styles["sectionLabel"]}>{sectionLabel(t, section.label)}</h2>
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
