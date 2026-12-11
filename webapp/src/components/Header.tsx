import { useEffect, useId, useRef, useState } from "react";

import { useApp } from "@/app/AppContext";
import { SUPPORT_PHONE_DISPLAY, SUPPORT_PHONE_TEL } from "@/app/contact";
import { Link, PATHS, navigate } from "@/app/router";
import { profileStore } from "@/app/storage";
import type { Language } from "@/i18n";

import { GlowText } from "./GlowText";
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

/** The signed-in account: the Telegram avatar, opening a menu (my songs, support, sign out). */
function AccountMenu() {
  const { t, signOut } = useApp();
  const [open, setOpen] = useState(false);
  const menuId = useId();
  const root = useRef<HTMLDivElement>(null);
  const profile = profileStore.get();
  const [photoFailed, setPhotoFailed] = useState(false);
  const initial = (profile?.firstName?.trim().charAt(0) ?? "").toUpperCase() || "👤";

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (root.current !== null && !root.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className={styles["account"]} ref={root}>
      <button
        type="button"
        className={styles["avatarButton"]}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        aria-label={t("web.menu.open")}
        onClick={() => setOpen((value) => !value)}
      >
        {profile?.photoUrl != null && !photoFailed ? (
          <img
            className={styles["avatar"]}
            src={profile.photoUrl}
            alt=""
            width={36}
            height={36}
            referrerPolicy="no-referrer"
            onError={() => setPhotoFailed(true)}
          />
        ) : (
          <span className={styles["avatarFallback"]} aria-hidden="true">
            {initial}
          </span>
        )}
        <span className={styles["caret"]} aria-hidden="true">
          ▾
        </span>
      </button>
      {open ? (
        <div id={menuId} role="menu" className={styles["menu"]}>
          {profile?.firstName != null ? (
            <p className={styles["menuName"]}>{profile.firstName}</p>
          ) : null}
          <button
            type="button"
            role="menuitem"
            className={styles["menuItem"]}
            onClick={() => {
              setOpen(false);
              navigate(PATHS.library);
            }}
          >
            🎵 {t("web.header.my_songs")}
          </button>
          <a role="menuitem" className={styles["menuItem"]} href={SUPPORT_PHONE_TEL}>
            📞 {t("web.menu.support")}
            <span className={styles["menuHint"]}>{SUPPORT_PHONE_DISPLAY}</span>
          </a>
          <button
            type="button"
            role="menuitem"
            className={styles["menuItem"]}
            onClick={() => {
              setOpen(false);
              profileStore.set(null);
              void signOut().then(() => navigate(PATHS.landing));
            }}
          >
            🚪 {t("web.header.sign_out")}
          </button>
        </div>
      ) : null}
    </div>
  );
}

/** The web header: robot mark + wordmark, the language switcher, and the account menu once signed in. */
export function Header({ trailing }: HeaderProps) {
  const { t, language, setLanguage, session, platform, catalog } = useApp();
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
            {/* Seasonal links only while the feature is on (NEW_YEAR_NAME_VIDEO_SPEC §2.13). */}
            {trailing === undefined && catalog?.features.nameVideos === true ? (
              <Link to={PATHS.namevideo} className={styles["navLink"]}>
                <GlowText text={t("web.namevideo.nav")} surface="band" />
              </Link>
            ) : null}
            {trailing === undefined && catalog?.features.newyearCards === true ? (
              <Link to={PATHS.newyear} className={styles["navLink"]}>
                {t("web.newyear.nav")}
              </Link>
            ) : null}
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
            {session?.isSignedIn === true ? <AccountMenu /> : null}
          </nav>
        </div>
      </header>
    </>
  );
}
