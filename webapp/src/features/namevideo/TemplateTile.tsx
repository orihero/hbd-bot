import type { NameVideoTemplate } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { useInViewPlayback } from "@/components/useInViewPlayback";

import { defaultLang, previewFor, templateTitle } from "./namevideo";
import styles from "./NameVideos.module.css";

export interface TemplateTileProps {
  readonly template: NameVideoTemplate;
  readonly free: boolean;
  readonly onPick: (template: NameVideoTemplate) => void;
}

/**
 * One gallery tile (§6.3): the muted looping preview in the reader's default video language
 * over its poster (it plays while a quarter visible, on hover, or after the first tap), the title, a "Free" badge, and the
 * "photo optional" / "says the name" chips when they are true for this template.
 */
export function TemplateTile({ template, free, onPick }: TemplateTileProps) {
  const { t, language } = useApp();
  const playback = useInViewPlayback();
  const title = templateTitle(template, language);
  const preview = previewFor(template, defaultLang(template.languages, language), language);
  return (
    <li className={styles["tileItem"]}>
      <button
        type="button"
        className={styles["tile"]}
        aria-label={t("web.namevideo.tile.pick", { title })}
        onClick={() => onPick(template)}
        {...playback.hoverProps}
      >
        <span className={styles["frame"]}>
          {preview === null ? null : (
            <video
              ref={playback.ref}
              className={styles["media"]}
              src={preview.videoUrl}
              poster={preview.posterUrl}
              autoPlay
              muted
              loop
              playsInline
              preload="metadata"
              aria-hidden="true"
              tabIndex={-1}
              data-testid="namevideo-preview"
            />
          )}
          {preview !== null && playback.blocked ? (
            <span className={styles["playHint"]} aria-hidden="true" data-testid="preview-play-hint">
              ▶
            </span>
          ) : null}
          {free ? <span className={styles["badge"]}>{t("web.namevideo.badge.free")}</span> : null}
        </span>
        <span className={styles["tileTitle"]}>{title}</span>
        <span className={styles["chips"]}>
          {template.speaksName ? <span className={styles["chip"]}>{t("web.namevideo.badge.speaks")}</span> : null}
          {template.takesPhoto ? <span className={styles["chip"]}>{t("web.namevideo.badge.photo")}</span> : null}
        </span>
      </button>
    </li>
  );
}
