import { useState } from "react";

import { type Language, translate } from "@/i18n";

import styles from "./SharePage.module.css";
import type { ShareData } from "./shareData";

export interface SharePageProps {
  readonly language: Language;
  readonly data: ShareData;
}

/**
 * MOCKUP_SPEC W-3: the public song page. It never prints the recipient's name — the name is
 * heard only in the audio, and seen in the lyric card only if the sender chose to show it.
 */
export function SharePage({ language, data }: SharePageProps) {
  const [isLyricsOpen, setLyricsOpen] = useState(false);
  return (
    <main className={styles["page"]}>
      <section className={styles["card"]}>
        <p className={styles["eyebrow"]}>{translate(language, "web.share.eyebrow")}</p>
        {data.senderDisplay === null ? null : (
          <p className={styles["sender"]}>
            {translate(language, "web.share.from", { name: data.senderDisplay })}
          </p>
        )}
        <audio
          className={styles["player"]}
          controls
          preload="none"
          src={data.audioPath}
          aria-label={translate(language, "web.share.player_label")}
        />
      </section>
      {data.lyricsPath === null ? null : (
        <section className={styles["lyrics"]}>
          {isLyricsOpen ? (
            <img
              className={styles["lyricsCard"]}
              src={data.lyricsPath}
              alt={translate(language, "web.share.lyrics_alt")}
            />
          ) : (
            <button
              type="button"
              className={styles["secondary"]}
              onClick={() => setLyricsOpen(true)}
            >
              {translate(language, "web.share.show_lyrics")}
            </button>
          )}
        </section>
      )}
      <div className={styles["actions"]}>
        <a className={styles["primary"]} href={data.createUrl}>
          {translate(language, "web.share.cta")}
        </a>
        <a className={styles["link"]} href={data.aboutUrl}>
          {translate(language, "web.share.about")}
        </a>
      </div>
      <footer className={styles["footer"]}>{translate(language, "web.share.footer")}</footer>
    </main>
  );
}
