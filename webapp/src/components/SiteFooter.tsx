import { useApp } from "@/app/AppContext";
import { INSTAGRAM_URL, SUPPORT_PHONE_DISPLAY, SUPPORT_PHONE_TEL } from "@/app/contact";
import { Link, PATHS } from "@/app/router";
import { ExternalLink } from "@/components/ExternalLink";

import styles from "./SiteFooter.module.css";

/** The site footer: contact phone, Instagram, the Terms and the Privacy policy. */
export function SiteFooter() {
  const { t } = useApp();
  return (
    <footer className={styles["footer"]}>
      <div className={styles["inner"]}>
        <div className={styles["contact"]}>
          <span className={styles["label"]}>{t("web.footer.contact")}</span>
          <a href={SUPPORT_PHONE_TEL} className={styles["phone"]}>
            {SUPPORT_PHONE_DISPLAY}
          </a>
        </div>
        <nav className={styles["links"]} aria-label={t("web.footer.contact")}>
          <ExternalLink href={INSTAGRAM_URL} target="_blank" rel="noopener noreferrer">
            {t("web.footer.instagram")}
          </ExternalLink>
          <Link to={PATHS.terms}>{t("web.footer.terms")}</Link>
          <Link to={PATHS.privacy}>{t("web.footer.privacy")}</Link>
        </nav>
        {/* Prerendered at build time: a year that has turned since is not a hydration error. */}
        <span className={styles["copy"]} suppressHydrationWarning>
          {`© ${String(new Date().getFullYear())} Bayram`}
        </span>
      </div>
    </footer>
  );
}
