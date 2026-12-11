import type { NameVideoCatalog, NameVideoTemplate } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { GlowText } from "@/components/GlowText";

import { byOrder } from "./namevideo";
import styles from "./NameVideos.module.css";
import { TemplateTile } from "./TemplateTile";

export interface TemplateGalleryProps {
  readonly catalog: NameVideoCatalog;
  readonly onPick: (template: NameVideoTemplate) => void;
}

/** Every offered template, for everyone, signed in or not (§6.3): 2 columns on phones, 3 on desktop. */
export function TemplateGallery({ catalog, onPick }: TemplateGalleryProps) {
  const { t } = useApp();
  const remaining = catalog.remainingToday;
  return (
    <section className={styles["gallery"]} aria-labelledby="namevideo-page-title">
      <header className={styles["head"]}>
        <h1 id="namevideo-page-title" className={styles["title"]}>
          <GlowText text={t("web.namevideo.page.title")} />
        </h1>
        <p className={styles["lead"]}>{t("web.namevideo.page.lead")}</p>
        {remaining === null ? null : (
          <p className={styles["remaining"]} role="status">
            {t("web.namevideo.remaining", { count: remaining })}
          </p>
        )}
      </header>
      <ul className={styles["grid"]}>
        {byOrder(catalog.templates).map((template) => (
          <TemplateTile key={template.id} template={template} free={catalog.free} onPick={onPick} />
        ))}
      </ul>
    </section>
  );
}
