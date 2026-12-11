import { useId } from "react";

import { Link } from "@/app/router";
import landing from "@/features/landing/Landing.module.css";
import type { Language } from "@/i18n";
import type { HubId } from "@/seo/registry";

import styles from "./Hub.module.css";
import { hubRoutesIn } from "./hubs";

export interface HubCardsProps {
  readonly language: Language;
  readonly title: string;
  /** The hub being read, left out of its own "more songs". */
  readonly exclude?: HubId;
}

/**
 * The hubs in `language` as cards — the landing's links down to them and each hub's links
 * across to its siblings (SEO_AND_LLM_SEO_RESEARCH §6.1: hubs are found by crawling links,
 * not only from the sitemap). Real `<a href>`s, prerendered.
 */
export function HubCards({ language, title, exclude }: HubCardsProps) {
  const titleId = useId();
  const hubs = hubRoutesIn(language).filter(({ hub }) => hub.id !== exclude);
  if (hubs.length === 0) return null;
  return (
    <section className={landing["section"]} aria-labelledby={titleId}>
      <h2 id={titleId} className={landing["h2"]}>
        {title}
      </h2>
      <ul className={styles["cards"]}>
        {hubs.map(({ route, hub }) => (
          <li key={route.path}>
            <Link to={route.path} className={styles["card"]}>
              <strong className={styles["cardTitle"]}>{hub.copy.navLabel}</strong>
              <span className={styles["cardTeaser"]}>{hub.copy.teaser}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
