import { useId } from "react";

import { useApp } from "@/app/AppContext";
import { FALLBACK_GENRES, GENRE_EMOJI, genreLabel } from "@/app/labels";
import { Link } from "@/app/router";
import { Header, ROBOT_LARGE, ROBOT_SMALL } from "@/components/Header";
import { SiteFooter } from "@/components/SiteFooter";
import type { LandingStart } from "@/features/landing/Landing";
import landing from "@/features/landing/Landing.module.css";
import { TryItForm } from "@/features/landing/TryItForm";
import type { PublicPageProps } from "@/seo/pages";
import { BAKED_PRICE } from "@/seo/price";
import { DEFAULT_BOT_USERNAME, alternatesOf, botStartUrl, homePathFor } from "@/seo/registry";

import styles from "./Hub.module.css";
import { HubCards } from "./HubLinks";
import { HUB_CHROME, hubFaq, hubFor, withPrice } from "./hubs";
import type { HubItem } from "./types";

/**
 * SAMPLE SONGS SLOT (SEO_AND_LLM_SEO_RESEARCH §6.1 "3–6 real sample songs", §6.4). Empty on
 * purpose: publishing a customer's song needs the owner's consent decision (§6.4, §6.4.1),
 * and none is cleared. When samples exist, they render here — audio plus the lyrics as text —
 * and each hub gains an `AudioObject` in its JSON-LD (§5.6). Never a real customer render on a
 * page without that decision.
 */
function SampleSongsSlot(): null {
  return null;
}

/**
 * An occasion or recipient hub (SEO_AND_LLM_SEO_RESEARCH §6.1): the query as the H1, the
 * try-it form opening the wizard on the hub's occasion, the bot as an equal second way in,
 * the hub's own copy, how it works, the styles and the one price, the FAQ, and links across
 * to the sibling hubs. Built from the landing's parts so it looks like the landing.
 *
 * Prerendered like the landing (entry-server.tsx), so the first render reads no catalog: the
 * price is the baked one until the catalog answers.
 */
export function HubPage({ route, onStart }: PublicPageProps) {
  const { t, catalog } = useApp();
  const hub = hubFor(route);
  const howId = useId();
  const faqId = useId();
  if (hub === null) throw new Error(`HubPage on a page that is not a hub: ${route.path}`);
  const { copy, config } = hub;
  const { language } = route;
  const chrome = HUB_CHROME[language];
  const price = catalog?.price.amount ?? BAKED_PRICE;
  // D34: the owner can take the song off sale. The card then says so instead of quoting a
  // price and a card rail that checkout would refuse; a balance can still be spent.
  const forSale = catalog?.price.forSale !== false;
  const genres = catalog?.genres ?? FALLBACK_GENRES;
  const bot = botStartUrl(catalog?.client.telegramBotUsername ?? DEFAULT_BOT_USERNAME, route.path, language);
  const fill = (text: string) => withPrice(text, price);

  const start = (value: Pick<LandingStart, "recipientName" | "occasion">) =>
    onStart({ ...value, ...(copy.noteSeed === undefined ? {} : { note: copy.noteSeed }) });
  // The price card's button has no name to carry; a hub with no one occasion starts at step 1.
  const startBlank = () => (config.occasion === null ? onStart(null) : start({ recipientName: "", occasion: config.occasion }));

  /** A sibling hub an item is about, if it has a page in this language. */
  const siblingPath = (item: HubItem): string | null => {
    if (item.link === undefined) return null;
    const sibling = alternatesOf({ ...route, page: item.link }).find((candidate) => candidate.language === language);
    return sibling?.path ?? null;
  };

  return (
    <>
      <Header />
      <main id="main" className={landing["page"]}>
        <section className={landing["hero"]}>
          <div className={landing["heroInner"]}>
            <div className={landing["heroCopy"]}>
              <nav aria-label={chrome.breadcrumbLabel} className={styles["crumbs"]}>
                <ol>
                  <li>
                    <Link to={homePathFor(language)}>{t("web.header.home")}</Link>
                  </li>
                  <li aria-current="page">{copy.navLabel}</li>
                </ol>
              </nav>
              <p className={landing["eyebrow"]}>{copy.eyebrow}</p>
              <h1 className={landing["title"]}>{copy.h1}</h1>
              <p className={landing["lead"]}>{copy.lead}</p>
              <TryItForm occasion={config.occasion} onSubmit={start} hint={chrome.payNote} />
              <a className={`${landing["telegramCta"] ?? ""} ${styles["botCta"] ?? ""}`} href={bot} rel="noopener">
                {chrome.botCta}
              </a>
            </div>
            <div className={landing["heroArt"]}>
              <img
                className={landing["robot"]}
                src={ROBOT_LARGE}
                alt={t("web.seo.robot_alt")}
                width={440}
                height={440}
                decoding="async"
              />
            </div>
          </div>
        </section>

        <section className={landing["section"]}>
          <div className={styles["prose"]}>
            {copy.intro.map((paragraph) => (
              <p key={paragraph}>{fill(paragraph)}</p>
            ))}
          </div>
        </section>

        <SampleSongsSlot />

        {copy.sections.map((section) => (
          <section key={section.heading} className={landing["section"]}>
            <h2 className={landing["h2"]}>{section.heading}</h2>
            {section.paragraphs === undefined ? null : (
              <div className={styles["prose"]}>
                {section.paragraphs.map((paragraph) => (
                  <p key={paragraph}>{fill(paragraph)}</p>
                ))}
              </div>
            )}
            {section.items === undefined ? null : (
              <ul className={styles["items"]}>
                {section.items.map((item) => {
                  const path = siblingPath(item);
                  return (
                    <li key={item.title} className={styles["item"]}>
                      <h3 className={styles["itemTitle"]}>
                        {path === null ? item.title : <Link to={path}>{item.title}</Link>}
                      </h3>
                      <p className={styles["itemBody"]}>{fill(item.body)}</p>
                    </li>
                  );
                })}
              </ul>
            )}
          </section>
        ))}

        <section className={landing["section"]} aria-labelledby={howId}>
          <h2 id={howId} className={landing["h2"]}>
            {t("web.landing.how.title")}
          </h2>
          <ol className={landing["how"]}>
            {copy.how.map((step, index) => (
              <li key={step.title} className={landing["howCard"]}>
                <span className={landing["howNumber"]} aria-hidden="true">
                  {index + 1}
                </span>
                <strong className={landing["howTitle"]}>{step.title}</strong>
                <span className={landing["howBody"]}>{fill(step.body)}</span>
              </li>
            ))}
          </ol>
        </section>

        <section className={`${landing["section"] ?? ""} ${landing["split"] ?? ""}`}>
          <div className={landing["genres"]}>
            <h2 className={landing["h3"]}>{t("web.landing.genres.title")}</h2>
            <ul className={landing["genreList"]}>
              {genres.map((genre) => (
                <li key={genre} className={landing["genreChip"]}>
                  <span aria-hidden="true">{GENRE_EMOJI[genre] ?? "🎵"}</span> {genreLabel(t, genre)}
                </li>
              ))}
            </ul>
            <p className={landing["muted"]}>{fill(copy.genresLine)}</p>
          </div>
          <div className={landing["price"]}>
            <span className={landing["priceLabel"]}>{t("web.common.one_song")}</span>
            {forSale ? (
              <>
                <strong className={landing["priceAmount"]}>{t("web.common.price", { price })}</strong>
                <p className={landing["priceHonesty"]}>{t("web.landing.price.honesty")}</p>
                <span className={landing["priceRail"]}>{t("web.landing.price.rail")}</span>
              </>
            ) : (
              <p className={landing["priceHonesty"]}>{t("web.common.off_sale")}</p>
            )}
            <button type="button" className={landing["priceCta"]} onClick={startBlank}>
              {t("web.landing.cta")}
            </button>
          </div>
        </section>

        <section className={landing["section"]} aria-labelledby={faqId}>
          <h2 id={faqId} className={landing["h2"]}>
            {chrome.faqTitle}
          </h2>
          <div className={styles["faq"]}>
            {hubFaq(copy, language, price).map(({ question, answer }) => (
              <div key={question} className={styles["faqItem"]}>
                <h3 className={styles["faqQuestion"]}>{question}</h3>
                <p className={styles["faqAnswer"]}>{answer}</p>
              </div>
            ))}
          </div>
        </section>

        <HubCards language={language} title={chrome.moreTitle} exclude={hub.id} />

        <section className={landing["telegram"]}>
          <div className={landing["telegramInner"]}>
            <div className={landing["telegramCopy"]}>
              <img className={landing["telegramLogo"]} src={ROBOT_SMALL} alt="" width={64} height={64} />
              <div>
                <h2 className={landing["telegramTitle"]}>{t("web.landing.telegram.title")}</h2>
                <p className={landing["telegramBody"]}>
                  {t("web.landing.telegram.body", { bot: catalog?.client.telegramBotUsername ?? DEFAULT_BOT_USERNAME })}
                </p>
              </div>
            </div>
            <a className={landing["telegramCta"]} href={bot} rel="noopener">
              {t("web.landing.telegram.cta")}
            </a>
          </div>
        </section>

        <SiteFooter />
      </main>
    </>
  );
}
