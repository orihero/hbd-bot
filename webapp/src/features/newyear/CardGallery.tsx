import type { NewYearCatalog, NewYearStyle } from "@/api/schemas";
import { useApp } from "@/app/AppContext";

import { byOrder } from "./cards";
import { CardTile } from "./CardTile";
import styles from "./NewYearCards.module.css";

export interface CardGalleryProps {
  readonly catalog: NewYearCatalog;
  readonly onPick: (style: NewYearStyle) => void;
}

/** All the cards, for everyone, signed in or not (§6.3): 2 columns on phones, 3–4 on desktop. */
export function CardGallery({ catalog, onPick }: CardGalleryProps) {
  const { t } = useApp();
  const remaining = catalog.remainingToday;
  return (
    <section className={styles["gallery"]} aria-labelledby="newyear-page-title">
      <header className={styles["head"]}>
        <h1 id="newyear-page-title" className={styles["title"]}>
          {t("web.newyear.page.title")}
        </h1>
        <p className={styles["lead"]}>{t("web.newyear.page.lead")}</p>
        {remaining === null ? null : (
          <p className={styles["remaining"]} role="status">
            {t("web.newyear.remaining", { count: remaining })}
          </p>
        )}
      </header>
      <ul className={styles["grid"]}>
        {byOrder(catalog.styles).map((style) => (
          <CardTile key={style.id} style={style} free={catalog.free} onPick={onPick} />
        ))}
      </ul>
    </section>
  );
}
