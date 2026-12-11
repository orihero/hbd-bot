import { useEffect, useId, useState } from "react";

import type { Order } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { CUSTOM_OCCASION, FALLBACK_OCCASIONS, OCCASION_EMOJI, occasionLabel } from "@/app/labels";
import { Link, PATHS } from "@/app/router";
import { ExternalLink } from "@/components/ExternalLink";
import { ROBOT_SMALL } from "@/components/Header";
import { SiteFooter } from "@/components/SiteFooter";
import { GlowText } from "@/components/GlowText";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { WelcomeGiftBanner } from "@/components/WelcomeGiftBanner";
import type { LandingStart } from "@/features/landing/Landing";
import { statusOf } from "@/features/library/Library";
import { useNameVideoPosters } from "@/features/namevideo/namevideo";
import { useNewYearPosters } from "@/features/newyear/cards";
import { DEFAULT_BOT_USERNAME } from "@/seo/registry";

import styles from "./MiniAppHome.module.css";

/** How many of the latest songs the home screen shows (MA-1 "the last 2 songs"). */
export const RECENT_SONGS = 2;

export interface MiniAppHomeProps {
  /** A tile was tapped: start the wizard with that occasion (it lands on MA-2). */
  readonly onStart: (start: LandingStart) => void;
}

/**
 * MOCKUP_SPEC MA-1, the Mini App's home: the hero card, the occasion grid (a tap selects and
 * goes straight to MA-2 — no MainButton here), the latest two songs with their status, a
 * "still in the studio" banner while one renders, and help. The website's `/` is the W-1
 * landing instead; App.tsx picks by platform.
 */
export function MiniAppHome({ onStart }: MiniAppHomeProps) {
  const { t, api, catalog, session, platform } = useApp();
  const gridId = useId();
  const songsId = useId();
  const [recent, setRecent] = useState<readonly Order[] | null>(null);
  const signedIn = session?.isSignedIn === true;
  const posters = useNewYearPosters();
  const videoPosters = useNameVideoPosters();
  useBackAction(null);

  useEffect(() => {
    if (!signedIn) return;
    let live = true;
    void api.listOrders().then((result) => {
      if (live && result.ok) setRecent(result.data.orders.slice(0, RECENT_SONGS));
    });
    return () => {
      live = false;
    };
  }, [api, signedIn]);

  const offered = catalog?.occasions ?? [...FALLBACK_OCCASIONS];
  const grid = offered.filter((occasion) => occasion !== CUSTOM_OCCASION);
  const hasCustom = offered.includes(CUSTOM_OCCASION);
  const start = (occasion: string) => {
    platform.haptic("selection");
    onStart({ occasion, recipientName: "" });
  };
  const tile = (occasion: string, className: string | undefined) => (
    <button key={occasion} type="button" className={className} onClick={() => start(occasion)}>
      <span className={styles["tileEmoji"]} aria-hidden="true">
        {OCCASION_EMOJI[occasion] ?? "🎵"}
      </span>
      {occasionLabel(t, occasion)}
    </button>
  );
  const inStudio = recent?.find((order) => statusOf(order) === "studio");
  const bot = catalog?.client.telegramBotUsername ?? DEFAULT_BOT_USERNAME;

  return (
    <main id="main" className={ui["page"]}>
      <WelcomeGiftBanner />
      {inStudio === undefined ? null : (
        <Link to={PATHS.song(inStudio.id)} className={styles["banner"]}>
          {t("web.miniapp.home.in_studio")}
        </Link>
      )}
      <section className={styles["hero"]}>
        <img className={styles["mark"]} src={ROBOT_SMALL} alt="" width={40} height={40} />
        <h1 className={styles["headline"]}>{t("web.miniapp.home.headline")}</h1>
        <p className={ui["muted"]}>{t("web.miniapp.home.subline")}</p>
      </section>

      <section className={ui["stack"]}>
        <h2 id={gridId} className={styles["sectionTitle"]}>
          {t("web.wizard.occasion.title")}
        </h2>
        <div role="group" aria-labelledby={gridId} className={ui["stack"]}>
          <div className={styles["grid"]}>{grid.map((occasion) => tile(occasion, styles["tile"]))}</div>
          {hasCustom ? tile(CUSTOM_OCCASION, styles["wideTile"]) : null}
        </div>
      </section>

      {videoPosters?.[0] === undefined ? null : (
        <section className={ui["stack"]}>
          <Link to={PATHS.namevideo} className={styles["namevideoTile"]}>
            <img
              className={styles["namevideoPoster"]}
              src={videoPosters[0].posterUrl}
              alt=""
              width={360}
              height={640}
              decoding="async"
            />
            <span className={styles["newyearCopy"]}>
              <strong className={styles["sectionTitle"]}>
                <GlowText text={t("web.namevideo.section.title")} />
              </strong>
              <span className={ui["muted"]}>{t("web.namevideo.section.lead")}</span>
              <span className={styles["newyearCta"]}>{t("web.namevideo.section.cta")} →</span>
            </span>
          </Link>
        </section>
      )}

      {posters?.[0] === undefined ? null : (
        <section className={ui["stack"]}>
          <Link to={PATHS.newyear} className={styles["newyearTile"]}>
            <img
              className={styles["newyearPoster"]}
              src={posters[0].posterUrl}
              alt=""
              width={540}
              height={675}
              decoding="async"
            />
            <span className={styles["newyearCopy"]}>
              <strong className={styles["sectionTitle"]}>{t("web.newyear.section.title")}</strong>
              <span className={ui["muted"]}>{t("web.newyear.section.lead")}</span>
              <span className={styles["newyearCta"]}>{t("web.newyear.section.cta")} →</span>
            </span>
          </Link>
        </section>
      )}

      {recent === null || recent.length === 0 ? null : (
        <section className={ui["stack"]} aria-labelledby={songsId}>
          <div className={styles["songsHead"]}>
            <h2 id={songsId} className={styles["sectionTitle"]}>
              {t("web.header.my_songs")}
            </h2>
            <Link to={PATHS.library}>{t("web.miniapp.home.all")}</Link>
          </div>
          <ul className={styles["songs"]}>
            {recent.map((order) => {
              const status = statusOf(order);
              const title =
                order.recipientName === null
                  ? t("web.library.item_title_noname")
                  : t("web.library.item_title", { name: order.recipientName });
              return (
                <li key={order.id}>
                  <Link to={PATHS.song(order.id)} className={styles["song"]}>
                    <span aria-hidden="true">{OCCASION_EMOJI[order.occasion] ?? "🎵"}</span>
                    <strong className={styles["songTitle"]}>{title}</strong>
                    <span className={styles[`pill_${status}`]}>{t(`web.library.status_${status}`)}</span>
                  </Link>
                </li>
              );
            })}
          </ul>
        </section>
      )}

      <footer className={styles["footer"]}>
        {/* A plain chat link, never `?start=…`: a /start resets the customer's bot session
            and redraws the menu (bot/handlers/start.py), which is not help. */}
        <ExternalLink href={`https://t.me/${bot}`} rel="noopener">
          ❓ {t("web.common.help")}
        </ExternalLink>
      </footer>
      <SiteFooter />
    </main>
  );
}
