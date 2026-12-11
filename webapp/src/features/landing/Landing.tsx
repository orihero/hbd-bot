import { type FormEvent, useId, useState } from "react";

import { useApp } from "@/app/AppContext";
import {
  CUSTOM_OCCASION,
  FALLBACK_GENRES,
  FALLBACK_OCCASIONS,
  GENRE_EMOJI,
  OCCASION_EMOJI,
  genreLabel,
  occasionLabel,
} from "@/app/labels";
import { Link, PATHS, navigate } from "@/app/router";
import { GlowText } from "@/components/GlowText";
import { ROBOT_LARGE, ROBOT_SMALL } from "@/components/Header";
import { PreviewLink } from "@/components/PreviewLink";
import { SiteFooter } from "@/components/SiteFooter";
import { templateTitle, useNameVideoPosters } from "@/features/namevideo/namevideo";
import { styleTitle, useNewYearPosters } from "@/features/newyear/cards";

import styles from "./Landing.module.css";

/** What the try-it widget hands the wizard (MOCKUP_SPEC W-1: "opens W-2 … with the fields filled"). */
export interface LandingStart {
  readonly recipientName: string;
  readonly occasion: string;
}

export interface LandingProps {
  /** Start the wizard with the hero's two answers; omitted → the wizard's first step. */
  readonly onStart?: (start: LandingStart | null) => void;
}

const HOW_STEPS = [1, 2, 3] as const;

/**
 * MOCKUP_SPEC W-1: the hero with the try-it widget, how it works, the ten styles, the one
 * price and the Telegram band. The sample carousel is not drawn: the spec allows only real
 * Bayram samples with consent, and none are cleared yet.
 */
export function Landing({ onStart }: LandingProps) {
  const { t, catalog, language } = useApp();
  const posters = useNewYearPosters();
  const videoPosters = useNameVideoPosters();
  const nameId = useId();
  const occasionId = useId();
  const hintId = useId();
  const occasions = (catalog?.occasions ?? [...FALLBACK_OCCASIONS]).filter(
    (value) => value !== CUSTOM_OCCASION,
  );
  const genres = catalog?.genres ?? FALLBACK_GENRES;
  const [name, setName] = useState("");
  const [occasion, setOccasion] = useState(occasions[0] ?? "birthday");
  const bot = catalog?.client.telegramBotUsername ?? "bayram_uzbot";
  const price = catalog?.price.amount ?? null;

  const start = (value: LandingStart | null) => {
    if (onStart !== undefined) onStart(value);
    else navigate(PATHS.newSong);
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    start({ recipientName: name.trim(), occasion });
  };

  return (
    <main id="main" className={styles["page"]}>
      <section className={styles["hero"]}>
        <div className={styles["heroInner"]}>
          <div className={styles["heroCopy"]}>
            <p className={styles["eyebrow"]}>{t("web.landing.eyebrow")}</p>
            <h1 className={styles["title"]}>{t("web.landing.title")}</h1>
            <p className={styles["subtitle"]}>{t("web.landing.subtitle")}</p>
            <form className={styles["tryIt"]} onSubmit={submit} aria-describedby={hintId}>
              <label htmlFor={nameId} className={styles["tryField"]}>
                {t("web.landing.try.name_label")}
                <input
                  id={nameId}
                  className={styles["tryInput"]}
                  value={name}
                  maxLength={catalog?.limits.recipientNameMaxChars ?? 40}
                  autoComplete="off"
                  placeholder={t("web.wizard.name.placeholder")}
                  onChange={(event) => setName(event.target.value)}
                />
              </label>
              <label htmlFor={occasionId} className={`${styles["tryField"] ?? ""} ${styles["trySelectField"] ?? ""}`}>
                {t("web.landing.try.occasion_label")}
                <select
                  id={occasionId}
                  className={styles["trySelect"]}
                  value={occasion}
                  onChange={(event) => setOccasion(event.target.value)}
                >
                  {occasions.map((value) => (
                    <option key={value} value={value}>
                      {`${OCCASION_EMOJI[value] ?? ""} ${occasionLabel(t, value)}`.trim()}
                    </option>
                  ))}
                </select>
              </label>
              <button type="submit" className={styles["trySubmit"]}>
                {t("web.landing.try.submit")}
              </button>
            </form>
            <p id={hintId} className={styles["tryHint"]}>
              {t("web.landing.try.hint")}
            </p>
          </div>
          <div className={styles["heroArt"]}>
            <img
              className={styles["robot"]}
              src={ROBOT_LARGE}
              alt=""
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
          <strong className={styles["priceAmount"]}>
            {price === null ? "—" : t("web.common.price", { price })}
          </strong>
          <p className={styles["priceHonesty"]}>{t("web.landing.price.honesty")}</p>
          <span className={styles["priceRail"]}>{t("web.landing.price.rail")}</span>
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

      <section className={styles["telegram"]}>
        <div className={styles["telegramInner"]}>
          <div className={styles["telegramCopy"]}>
            <img className={styles["telegramLogo"]} src={ROBOT_SMALL} alt="" width={64} height={64} />
            <div>
              <h2 className={styles["telegramTitle"]}>{t("web.landing.telegram.title")}</h2>
              <p className={styles["telegramBody"]}>{t("web.landing.telegram.body", { bot })}</p>
            </div>
          </div>
          <a className={styles["telegramCta"]} href={`https://t.me/${bot}`} rel="noopener">
            {t("web.landing.telegram.cta")}
          </a>
        </div>
      </section>

      <SiteFooter />
    </main>
  );
}
