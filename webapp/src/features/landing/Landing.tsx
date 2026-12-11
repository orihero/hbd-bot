import { useApp } from "@/app/AppContext";
import { FALLBACK_GENRES, GENRE_EMOJI, genreLabel } from "@/app/labels";
import { Link, PATHS, navigate } from "@/app/router";
import { GlowText } from "@/components/GlowText";
import { ROBOT_LARGE, ROBOT_SMALL } from "@/components/Header";
import { PreviewLink } from "@/components/PreviewLink";
import { SiteFooter } from "@/components/SiteFooter";
import { templateTitle, useNameVideoPosters } from "@/features/namevideo/namevideo";
import { styleTitle, useNewYearPosters } from "@/features/newyear/cards";
import { CopySections, FaqSection, type LinkTarget } from "@/features/hubs/CopySections";
import { HubCards } from "@/features/hubs/HubLinks";
import { HUB_CHROME, withPrice } from "@/features/hubs/hubs";
import { BAKED_PRICE } from "@/seo/price";
import { DEFAULT_BOT_USERNAME, PUBLIC_ROUTES, botStartUrl, homePathFor } from "@/seo/registry";

import { HOME_COPY, homeFaq } from "./homeCopy";
import styles from "./Landing.module.css";
import { TryItForm } from "./TryItForm";

/** What the try-it widget hands the wizard (MOCKUP_SPEC W-1: "opens W-2 … with the fields filled"). */
export interface LandingStart {
  readonly recipientName: string;
  readonly occasion: string;
  /** A first line for the note: an occasion hub's day, e.g. "Yangi yil." (hubs/types.ts). */
  readonly note?: string;
  /** The song's language, when the page is about one (hubs.ts `HubConfig.outputLanguage`). */
  readonly outputLanguage?: string;
}

export interface LandingProps {
  /** Start the wizard with the hero's two answers; omitted → the wizard's first step. */
  readonly onStart?: (start: LandingStart | null) => void;
}

const HOW_STEPS = [1, 2, 3] as const;

/**
 * MOCKUP_SPEC W-1: the hero with the try-it widget, how it works, the ten styles, the one
 * price, the occasion hubs and the Telegram band. The sample carousel is not drawn: the spec
 * allows only real Bayram samples with consent, and none are cleared yet.
 *
 * It is prerendered (entry-server.tsx), so the first render must not depend on the catalog:
 * the price is the baked one until the catalog answers, and the bot link its known username.
 * The H1 carries the query people type; the emotional line is the lead under it
 * (SEO_AND_LLM_SEO_RESEARCH §5.4 "H1 copy"). The hub cards are the internal links to the
 * occasion pages (§6.1), and the bot link says it came from here (§8.4). The home's own
 * sections and FAQ (homeCopy.ts, KEYWORD_RESEARCH_2026-12 §3.1–§3.4) follow "how it works";
 * the FAQ is the one the page's FAQPage JSON-LD quotes (seo/pages.tsx).
 */
export function Landing({ onStart }: LandingProps) {
  const { t, catalog, language } = useApp();
  const posters = useNewYearPosters();
  const videoPosters = useNameVideoPosters();
  const genres = catalog?.genres ?? FALLBACK_GENRES;
  const bot = catalog?.client.telegramBotUsername ?? DEFAULT_BOT_USERNAME;
  const price = catalog?.price.amount ?? BAKED_PRICE;
  // D34: the owner can take the song off sale. The card then says so instead of quoting a
  // price and a card rail that checkout would refuse; a balance can still be spent.
  const forSale = catalog?.price.forSale !== false;

  const fill = (text: string) => withPrice(text, price);
  /** A hub an item or a section points at, if it has a page in this language. */
  const hubPath = (target: LinkTarget): string | null =>
    PUBLIC_ROUTES.find((route) => route.page === target.link && route.language === language)?.path ?? null;

  const start = (value: LandingStart | null) => {
    if (onStart !== undefined) onStart(value);
    else navigate(PATHS.newSong);
  };

  return (
    <main id="main" className={styles["page"]}>
      <section className={styles["hero"]}>
        <div className={styles["heroInner"]}>
          <div className={styles["heroCopy"]}>
            <p className={styles["eyebrow"]}>{t("web.landing.eyebrow")}</p>
            <h1 className={styles["title"]}>{t("web.landing.h1")}</h1>
            <p className={styles["lead"]}>{t("web.landing.title")}</p>
            <p className={styles["subtitle"]}>{t("web.landing.subtitle")}</p>
            <TryItForm onSubmit={start} hint={t("web.landing.try.hint")} />
          </div>
          <div className={styles["heroArt"]}>
            <img
              className={styles["robot"]}
              src={ROBOT_LARGE}
              alt={t("web.seo.robot_alt")}
              width={440}
              height={440}
              decoding="async"
            />
          </div>
        </div>
      </section>

      <section className={styles["section"]} aria-labelledby="how-title">
        <h2 id="how-title" className={styles["h2"]}>
          {t("web.landing.how.title")}
        </h2>
        <ol className={styles["how"]}>
          {HOW_STEPS.map((step) => (
            <li key={step} className={styles["howCard"]}>
              <span className={styles["howNumber"]} aria-hidden="true">
                {step}
              </span>
              <strong className={styles["howTitle"]}>
                {t(`web.landing.how.step${String(step)}_title`)}
              </strong>
              <span className={styles["howBody"]}>{t(`web.landing.how.step${String(step)}_body`)}</span>
            </li>
          ))}
        </ol>
      </section>

      <CopySections sections={HOME_COPY[language].sections} fill={fill} linkFor={hubPath} />

      <section className={`${styles["section"] ?? ""} ${styles["split"] ?? ""}`}>
        <div className={styles["genres"]}>
          <h2 className={styles["h3"]}>{t("web.landing.genres.title")}</h2>
          <ul className={styles["genreList"]}>
            {genres.map((genre) => (
              <li key={genre} className={styles["genreChip"]}>
                <span aria-hidden="true">{GENRE_EMOJI[genre] ?? "🎵"}</span> {genreLabel(t, genre)}
              </li>
            ))}
          </ul>
          <p className={styles["muted"]}>{t("web.landing.genres.line")}</p>
        </div>
        <div className={styles["price"]}>
          <span className={styles["priceLabel"]}>{t("web.common.one_song")}</span>
          {forSale ? (
            <>
              <strong className={styles["priceAmount"]}>
                {t("web.common.price", { price })}
              </strong>
              <p className={styles["priceHonesty"]}>{t("web.landing.price.honesty")}</p>
              <span className={styles["priceRail"]}>{t("web.landing.price.rail")}</span>
            </>
          ) : (
            <p className={styles["priceHonesty"]}>{t("web.common.off_sale")}</p>
          )}
          <button type="button" className={styles["priceCta"]} onClick={() => start(null)}>
            {t("web.landing.cta")}
          </button>
        </div>
      </section>

      {videoPosters === null ? null : (
        <section className={styles["section"]} aria-labelledby="namevideo-title">
          <h2 id="namevideo-title" className={styles["h2"]}>
            <GlowText text={t("web.namevideo.section.title")} />
          </h2>
          <p className={styles["muted"]}>{t("web.namevideo.section.lead")}</p>
          <ul className={styles["namevideoPosters"]}>
            {videoPosters.map(({ template, posterUrl, videoUrl }) => (
              <li key={template.id}>
                <PreviewLink
                  to={PATHS.namevideoTemplate(template.id)}
                  title={templateTitle(template, language)}
                  videoUrl={videoUrl}
                  posterUrl={posterUrl}
                  shape="portrait"
                  testId="landing-namevideo-preview"
                />
              </li>
            ))}
          </ul>
          <Link to={PATHS.namevideo} className={`${styles["priceCta"] ?? ""} ${styles["newyearCta"] ?? ""}`}>
            {t("web.namevideo.section.cta")}
          </Link>
        </section>
      )}

      {posters === null ? null : (
        <section className={styles["section"]} aria-labelledby="newyear-title">
          <h2 id="newyear-title" className={styles["h2"]}>
            {t("web.newyear.section.title")}
          </h2>
          <p className={styles["muted"]}>{t("web.newyear.section.lead")}</p>
          <ul className={styles["newyearPosters"]}>
            {posters.map((style) => (
              <li key={style.id}>
                <PreviewLink
                  to={PATHS.newyearStyle(style.id)}
                  title={styleTitle(style, language)}
                  videoUrl={style.previewUrl}
                  posterUrl={style.posterUrl}
                  shape="card"
                  testId="landing-newyear-preview"
                />
              </li>
            ))}
          </ul>
          <Link to={PATHS.newyear} className={`${styles["priceCta"] ?? ""} ${styles["newyearCta"] ?? ""}`}>
            {t("web.newyear.section.cta")}
          </Link>
        </section>
      )}

      <FaqSection title={HUB_CHROME[language].faqTitle} items={homeFaq(language, price)} />

      <HubCards language={language} title={HUB_CHROME[language].hubsTitle} />

      <section className={styles["telegram"]}>
        <div className={styles["telegramInner"]}>
          <div className={styles["telegramCopy"]}>
            <img className={styles["telegramLogo"]} src={ROBOT_SMALL} alt="" width={64} height={64} />
            <div>
              <h2 className={styles["telegramTitle"]}>{t("web.landing.telegram.title")}</h2>
              <p className={styles["telegramBody"]}>{t("web.landing.telegram.body", { bot })}</p>
            </div>
          </div>
          <a
            className={styles["telegramCta"]}
            href={botStartUrl(bot, homePathFor(language), language)}
            rel="noopener"
          >
            {t("web.landing.telegram.cta")}
          </a>
        </div>
      </section>

      <SiteFooter />
    </main>
  );
}
