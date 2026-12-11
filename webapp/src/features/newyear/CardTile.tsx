import type { NewYearStyle } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { useInViewPlayback } from "@/components/useInViewPlayback";

import { styleTitle } from "./cards";
import styles from "./NewYearCards.module.css";

export interface CardTileProps {
  readonly style: NewYearStyle;
  readonly free: boolean;
  readonly onPick: (style: NewYearStyle) => void;
}

/** One gallery tile: the looping muted preview over its poster, the title and a "Free" badge. */
export function CardTile({ style, free, onPick }: CardTileProps) {
  const { t, language } = useApp();
  const playback = useInViewPlayback();
  const title = styleTitle(style, language);
  return (
    <li className={styles["tileItem"]}>
      <button
        type="button"
        className={styles["tile"]}
        aria-label={t("web.newyear.tile.pick", { title })}
        onClick={() => onPick(style)}
        {...playback.hoverProps}
      >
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
            aria-hidden="true"
            tabIndex={-1}
            data-testid="newyear-preview"
          />
          {playback.blocked ? (
            <span className={styles["playHint"]} aria-hidden="true" data-testid="preview-play-hint">
              ▶
            </span>
          ) : null}
          {free ? <span className={styles["badge"]}>{t("web.newyear.badge.free")}</span> : null}
        </span>
        <span className={styles["tileTitle"]}>{title}</span>
      </button>
    </li>
  );
}
