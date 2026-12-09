import { Link } from "@/app/router";
import { ROBOT_SMALL } from "@/components/Header";
import { type Language, translate } from "@/i18n";
import { HREFLANG, homePathFor } from "@/seo/registry";

import styles from "./NotFound.module.css";

/** Uzbek first: it is the site's default and the root's language. */
const LANGUAGES: readonly Language[] = ["uz_latn", "ru", "uz_cyrl", "en"];

/**
 * The page under a real 404 (SEO_AND_LLM_SEO_RESEARCH §5.2): a stale or mistyped link learns
 * it is wrong and gets a way home. It says so in all four languages at once — the URL names
 * no language, and a page that reads the stored preference would differ from the prerendered
 * one the server sends with the 404.
 */
export function NotFound() {
  return (
    <main id="main" className={styles["page"]}>
      <img className={styles["robot"]} src={ROBOT_SMALL} alt="Bayram" width={72} height={72} />
      <p className={styles["code"]} aria-hidden="true">
        404
      </p>
      <ul className={styles["list"]}>
        {LANGUAGES.map((language) => (
          <li key={language} lang={HREFLANG[language]} className={styles["item"]}>
            {language === "uz_latn" ? (
              <h1 className={styles["title"]}>{translate(language, "web.not_found.title")}</h1>
            ) : (
              <h2 className={styles["title"]}>{translate(language, "web.not_found.title")}</h2>
            )}
            <p className={styles["body"]}>{translate(language, "web.not_found.body")}</p>
            <Link to={homePathFor(language)} className={styles["home"]}>
              {translate(language, "web.not_found.home")} →
            </Link>
          </li>
        ))}
      </ul>
    </main>
  );
}
