import { useApp } from "@/app/AppContext";
import { Link, PATHS } from "@/app/router";
import type { Language } from "@/i18n";

import styles from "./Header.module.css";

/** `UZ · ЎЗ · RU · EN` — each language named in its own script (MOCKUP_SPEC §B). */
const SWITCHER: readonly { readonly value: Language; readonly short: string; readonly lang: string }[] = [
  { value: "uz_latn", short: "UZ", lang: "uz-Latn" },
  { value: "uz_cyrl", short: "ЎЗ", lang: "uz-Cyrl" },
  { value: "ru", short: "RU", lang: "ru" },
  { value: "en", short: "EN", lang: "en" },
];

/** Instagram's in-app browser often cannot open the payment page; say how to leave it. */
export function isInstagramInAppBrowser(userAgent: string): boolean {
  return /\bInstagram\b/i.test(userAgent);
}

export const ROBOT_SMALL = "/assets/brand/robot-96-v1.png";
export const ROBOT_LARGE = "/assets/brand/robot-480-v1.jpg";

export interface HeaderProps {
  /** The minimal header (checkout): no switcher, a trust word instead. */
  readonly trailing?: string;
}

/** The web header: robot mark + wordmark, the language switcher, and "My songs" once signed in. */
export function Header({ trailing }: HeaderProps) {
  const { t, language, setLanguage, session, platform } = useApp();
  if (platform.kind === "telegram") return null;
  const showBanner =
    typeof navigator !== "undefined" && isInstagramInAppBrowser(navigator.userAgent);
  return (
    <>
      <a className={`${styles["skip"] ?? ""} visually-hidden`} href="#main">
        {t("web.header.skip")}
      </a>
      {showBanner ? (
        <p className={styles["banner"]} role="note">
          {t("web.header.inapp_banner")}
        </p>
      ) : null}
      <header className={styles["header"]}>
        <div className={styles["inner"]}>
          <Link
            to={PATHS.landing}
            className={styles["brand"]}
            aria-label={`${t("web.header.brand")} — ${t("web.header.home")}`}
          >
            <img className={styles["logo"]} src={ROBOT_SMALL} alt="" width={36} height={36} />
            <span className={styles["wordmark"]} aria-hidden="true">
              bayram<span className={styles["wordmarkGold"]}>_uzbot</span>
            </span>
          </Link>
          <nav className={styles["nav"]} aria-label={t("web.header.home")}>
            {trailing === undefined ? (
              <div role="group" aria-label={t("web.header.language")} className={styles["switcher"]}>
                {SWITCHER.map((item) => (
                  <button
                    key={item.value}
                    type="button"
                    lang={item.lang}
                    className={styles["lang"]}
                    aria-pressed={language === item.value}
                    aria-label={t(`language.${item.value}`)}
                    onClick={() => setLanguage(item.value)}
                  >
                    {item.short}
                  </button>
                ))}
              </div>
            ) : (
              <span className={styles["trailing"]}>{trailing}</span>
            )}
            {session?.isSignedIn === true ? (
              <Link to={PATHS.library} className={styles["navLink"]}>
                {t("web.header.my_songs")}
              </Link>
            ) : null}
          </nav>
        </div>
      </header>
    </>
  );
}
