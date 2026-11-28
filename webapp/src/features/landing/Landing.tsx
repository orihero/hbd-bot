import { type Language, translate } from "@/i18n";
import type { Platform } from "@/platform";

import styles from "./Landing.module.css";

export interface LandingProps {
  readonly language: Language;
  readonly platform: Platform;
  readonly onStart?: () => void;
}

/** M0 placeholder: the brand, one line of copy and the primary action. The wizard is M1. */
export function Landing({ language, platform, onStart }: LandingProps) {
  const cta = translate(language, "web.landing.cta");
  return (
    <main className={styles["page"]}>
      <section className={styles["hero"]}>
        <h1 className={styles["title"]}>{translate(language, "web.landing.title")}</h1>
        <p className={styles["subtitle"]}>{translate(language, "web.landing.subtitle")}</p>
      </section>
      {platform.rendersPrimaryActionNatively() ? null : (
        <div className={styles["cta"]}>
          <button type="button" className={styles["button"]} onClick={onStart}>
            {cta}
          </button>
        </div>
      )}
    </main>
  );
}
