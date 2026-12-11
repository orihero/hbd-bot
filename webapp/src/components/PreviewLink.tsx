import { Link } from "@/app/router";

import styles from "./PreviewLink.module.css";
import { useInViewPlayback } from "./useInViewPlayback";

export interface PreviewLinkProps {
  /** Where a tap goes: the gallery with this item preselected. */
  readonly to: string;
  readonly title: string;
  readonly videoUrl: string;
  readonly posterUrl: string;
  /** The preview's shape: 9:16 for the name videos, 4:5 for the cards. */
  readonly shape: "portrait" | "card";
  readonly testId?: string;
}

/**
 * An entry-point tile that is a PLAYING muted looping preview, not a still: the landing's New
 * Year greetings and cards sections. Playback is the galleries' (components/useInViewPlayback):
 * muted by attribute, in-view play, retry on the first interaction, play on hover, and a ▶ when
 * the browser still refuses.
 */
export function PreviewLink({ to, title, videoUrl, posterUrl, shape, testId }: PreviewLinkProps) {
  const playback = useInViewPlayback();
  return (
    <Link to={to} className={styles["link"]} {...playback.hoverProps}>
      <span className={`${styles["frame"] ?? ""} ${styles[shape] ?? ""}`}>
        <video
          ref={playback.ref}
          className={styles["media"]}
          src={videoUrl}
          poster={posterUrl}
          autoPlay
          muted
          loop
          playsInline
          preload="metadata"
          aria-hidden="true"
          tabIndex={-1}
          data-testid={testId}
        />
        {playback.blocked ? (
          <span className={styles["playHint"]} aria-hidden="true">
            ▶
          </span>
        ) : null}
      </span>
      <span className={styles["title"]}>{title}</span>
    </Link>
  );
}
