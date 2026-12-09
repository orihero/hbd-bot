/**
 * The occasion and recipient hubs (SEO_AND_LLM_SEO_RESEARCH §6.1): which occasion each one
 * opens the wizard on, its copy per language (content/*.ts), the words every hub shares, and
 * the head each one carries. React-free, so the prerender and the tests read it directly.
 * Bare section numbers in this file are that report's.
 *
 * WHERE a hub lives in each language is the route registry's (seo/registry.ts); a route whose
 * language has no copy here fails the build (`hubFor` throws) and the tests.
 */
import { type Language, translate } from "@/i18n";
import type { HeadCopy } from "@/seo/head";
import { BAKED_PRICE, BAKED_PRICE_MINOR } from "@/seo/price";
import {
  HREFLANG,
  type HubId,
  PUBLIC_ROUTES,
  type PublicRoute,
  homePathFor,
} from "@/seo/registry";
import { type FaqItem, breadcrumbLd, faqPageLd, organizationLd, serviceLd, webPageLd } from "@/seo/structuredData";

import { BIRTHDAY } from "./content/birthday";
import { DAD } from "./content/dad";
import { HAYIT } from "./content/hayit";
import { MUM } from "./content/mum";
import { NAVROZ } from "./content/navroz";
import { NEW_YEAR } from "./content/newYear";
import { HUSBAND, SWEETHEART, WIFE } from "./content/partner";
import { UZBEK_SONG } from "./content/uzbekSong";
import { WEDDING } from "./content/wedding";
import { WOMENS_DAY } from "./content/womensDay";
import type { HubChrome, HubCopy } from "./types";

export interface HubConfig {
  /**
   * The catalog occasion the wizard opens on (§3.4 "Bayram occasion key"); `null` lets the
   * reader pick it in the hero, as on the landing.
   */
  readonly occasion: string | null;
  /**
   * The song's language the wizard starts on, for a page that is about the language itself
   * (/ru/pesnya-na-uzbekskom: a Russian page selling an Uzbek song, KEYWORD_RESEARCH_2026-12
   * §4 W3). Omitted, the song takes the page's language, as everywhere else.
   */
  readonly outputLanguage?: Language;
  readonly copy: Partial<Record<Language, HubCopy>>;
}

export const HUBS: Readonly<Record<HubId, HubConfig>> = {
  newYear: { occasion: "holiday", copy: NEW_YEAR },
  birthday: { occasion: "birthday", copy: BIRTHDAY },
  // A Russian page selling an Uzbek song (KEYWORD_RESEARCH_2026-12 §4 W3).
  uzbekSong: { occasion: "birthday", outputLanguage: "uz_latn", copy: UZBEK_SONG },
  mum: { occasion: null, copy: MUM },
  // A recipient page with no one occasion, like the mother page (KEYWORD_RESEARCH_2026-12 §4 W6).
  dad: { occasion: null, copy: DAD },
  // Birthday, New Year or 14 February: the reader picks (KEYWORD_RESEARCH_2026-12 §4 W7).
  sweetheart: { occasion: null, copy: SWEETHEART },
  husband: { occasion: null, copy: HUSBAND },
  wife: { occasion: null, copy: WIFE },
  wedding: { occasion: "wedding", copy: WEDDING },
  womensDay: { occasion: "holiday", copy: WOMENS_DAY },
  // The day's name rides in the note, as on the New Year hub (KEYWORD_RESEARCH_2026-12 §4 W4).
  hayit: { occasion: "holiday", copy: HAYIT },
  navroz: { occasion: "holiday", copy: NAVROZ },
};

export const HUB_CHROME: Readonly<Record<Language, HubChrome>> = {
  uz_latn: {
    payNote: "Soʻzlarni koʻrish bepul. Toʻlov — Telegram orqali kirib, bank kartasi bilan.",
    botCta: "Telegram botda ochish",
    faqTitle: "Koʻp soʻraladigan savollar",
    moreTitle: "Boshqa qoʻshiqlar",
    hubsTitle: "Qaysi kun uchun qoʻshiq kerak?",
    footerTitle: "Qoʻshiqlar",
    breadcrumbLabel: "Sahifa yoʻli",
  },
  uz_cyrl: {
    payNote: "Сўзларни кўриш бепул. Тўлов — Телеграм орқали кириб, банк картаси билан.",
    botCta: "Телеграм ботда очиш",
    faqTitle: "Кўп сўраладиган саволлар",
    moreTitle: "Бошқа қўшиқлар",
    hubsTitle: "Қайси кун учун қўшиқ керак?",
    footerTitle: "Қўшиқлар",
    breadcrumbLabel: "Саҳифа йўли",
  },
  ru: {
    payNote: "Посмотреть слова — бесплатно. Оплата — после входа через Telegram, банковской картой.",
    botCta: "Открыть бота в Telegram",
    faqTitle: "Частые вопросы",
    moreTitle: "Другие песни",
    hubsTitle: "К какому празднику нужна песня?",
    footerTitle: "Песни",
    breadcrumbLabel: "Навигация",
  },
  en: {
    payNote: "Seeing the lyrics is free. To pay, you sign in with Telegram and pay by bank card.",
    botCta: "Open the bot in Telegram",
    faqTitle: "Frequently asked questions",
    moreTitle: "More songs",
    hubsTitle: "What is the song for?",
    footerTitle: "Songs",
    breadcrumbLabel: "Breadcrumb",
  },
};

/**
 * The questions every hub answers after its own (§6.3), answer-first and quotable. Only what
 * is true today: the web takes Rahmat cards only (the bot's own rails are not listed, as
 * which are switched on is UNVERIFIED, §6.3), "own lyrics" is a bot button the web lacks, and
 * no figure for how long a song takes (not measured, §6.3).
 */
export const COMMON_FAQ: Readonly<Record<Language, readonly FaqItem[]>> = {
  uz_latn: [
    {
      question: "Qoʻshiq sunʼiy intellekt bilan yaratiladimi?",
      answer:
        "Ha. Matn va musiqani sunʼiy intellekt siz yozgan gaplar asosida yaratadi. Taniqli xonandalar ovoziga taqlid qilinmaydi.",
    },
    {
      question: "Qoʻshiq qaysi tillarda boʻladi?",
      answer:
        "Oʻzbek (lotin yoki kirill yozuvidagi matn bilan), rus yoki ingliz tilida. Qoʻshiq tilini sayt tilidan alohida tanlaysiz.",
    },
    {
      question: "Qanday uslub va ovozlar bor?",
      answer:
        "Oʻn xil uslub: Oʻzbek estradasi, Oʻzbek xalq ohangi, shashmaqom, retro estrada, pop, hip-hop, rok, akustik ballada, raqs elektronikasi va jaz launj. Ovoz — ayol, erkak yoki duet.",
    },
    {
      question: "Qanday toʻlanadi?",
      answer:
        "Saytda — Telegram orqali kirib, bank kartasi bilan, Rahmat sahifasida. Qoʻshiqni Telegram botda ham buyurtma qilish mumkin.",
    },
    {
      question: "Oʻz matnimni yozsam boʻladimi?",
      answer:
        "Telegram botda — ha, «✍️ Oʻz matnim» tugmasi bor. Saytda matnni biz yozamiz: oʻqib chiqasiz va yoqmasa, boshqasini soʻraysiz.",
    },
  ],
  uz_cyrl: [
    {
      question: "Қўшиқ сунъий интеллект билан яратиладими?",
      answer:
        "Ҳа. Матн ва мусиқани сунъий интеллект сиз ёзган гаплар асосида яратади. Таниқли хонандалар овозига тақлид қилинмайди.",
    },
    {
      question: "Қўшиқ қайси тилларда бўлади?",
      answer:
        "Ўзбек (лотин ёки кирилл ёзувидаги матн билан), рус ёки инглиз тилида. Қўшиқ тилини сайт тилидан алоҳида танлайсиз.",
    },
    {
      question: "Қандай услуб ва овозлар бор?",
      answer:
        "Ўн хил услуб: Ўзбек эстрадаси, Ўзбек халқ оҳанги, шашмақом, ретро эстрада, поп, хип-хоп, рок, акустик баллада, рақс электроникаси ва жаз лаунж. Овоз — аёл, эркак ёки дуэт.",
    },
    {
      question: "Қандай тўланади?",
      answer:
        "Сайтда — Телеграм орқали кириб, банк картаси билан, Rahmat саҳифасида. Қўшиқни Телеграм ботда ҳам буюртма қилиш мумкин.",
    },
    {
      question: "Ўз матнимни ёзсам бўладими?",
      answer:
        "Телеграм ботда — ҳа, «✍️ Ўз матним» тугмаси бор. Сайтда матнни биз ёзамиз: ўқиб чиқасиз ва ёқмаса, бошқасини сўрайсиз.",
    },
  ],
  ru: [
    {
      question: "Песню создаёт искусственный интеллект?",
      answer:
        "Да. Текст и музыку по вашим словам создаёт искусственный интеллект. Голоса известных исполнителей не подделываются.",
    },
    {
      question: "На каких языках может быть песня?",
      answer:
        "На узбекском (текст латиницей или кириллицей), русском или английском. Язык песни выбирается отдельно от языка сайта.",
    },
    {
      question: "Какие есть стили и голоса?",
      answer:
        "Десять стилей: узбекская эстрада, узбекская народная, шашмаком, ретро-эстрада, поп, хип-хоп, рок, акустическая баллада, танцевальная электроника и джаз-лаунж. Голос — женский, мужской или дуэт.",
    },
    {
      question: "Как оплатить?",
      answer:
        "На сайте — банковской картой на странице Rahmat, после входа через Telegram. Заказать песню можно и в Telegram-боте.",
    },
    {
      // Worded as the query is typed: `заказать песню со своими словами` (KEYWORD_RESEARCH_2026-12 §3.2).
      question: "Можно ли заказать песню со своими словами?",
      answer:
        "В Telegram-боте — да, есть кнопка «✍️ Свой текст». На сайте текст пишем мы: вы читаете его и, если не нравится, просите другой.",
    },
  ],
  en: [
    {
      question: "Is the song made with AI?",
      answer:
        "Yes. AI writes the lyrics and the music from what you tell it. No famous singer's voice is imitated.",
    },
    {
      question: "Which languages can the song be in?",
      answer:
        "Uzbek (with the lyrics in Latin or Cyrillic script), Russian or English. You choose the song's language separately from the site's.",
    },
    {
      question: "Which styles and voices are there?",
      answer:
        "Ten styles: Uzbek pop, Uzbek folk, shashmaqom, retro estrada, pop, hip-hop, rock, acoustic ballad, dance / electronic and jazz lounge. The voice is female, male or a duet.",
    },
    {
      question: "How do I pay?",
      answer:
        "On the website, by bank card on Rahmat's page, after signing in with Telegram. You can also order in the Telegram bot.",
    },
    {
      question: "Can I write my own lyrics?",
      answer:
        "In the Telegram bot, yes — there is a “✍️ My own lyrics” button. On the website we write the lyrics: you read them and ask for another version if you don't like them.",
    },
  ],
};

const MONTHS: Readonly<Record<Language, readonly string[]>> = {
  uz_latn: ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avgust", "sentabr", "oktabr", "noyabr", "dekabr"],
  uz_cyrl: ["январь", "февраль", "март", "апрель", "май", "июнь", "июль", "август", "сентябрь", "октябрь", "ноябрь", "декабрь"],
  // Genitive: «7 декабря».
  ru: ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"],
  en: ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
};

/**
 * "Updated <date>" for a `YYYY-MM-DD` (the route's `lastmod`), spelt out per language by hand
 * rather than by `Intl`, so the prerender and the browser cannot disagree
 * (KEYWORD_RESEARCH_2026-12 §3.5: a visible date beside `dateModified`).
 */
export function updatedLine(language: Language, isoDate: string): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  const name = MONTHS[language][(month ?? 1) - 1] ?? "";
  const date = { year: String(year), day: String(day), month: name };
  switch (language) {
    case "uz_latn":
      return `Yangilangan: ${date.year}-yil ${date.day}-${date.month}`;
    case "uz_cyrl":
      return `Янгиланган: ${date.year}-йил ${date.day}-${date.month}`;
    case "ru":
      return `Обновлено ${date.day} ${date.month} ${date.year} г.`;
    case "en":
      return `Updated ${date.day} ${date.month} ${date.year}`;
  }
}

/** `{price}` filled in. The price is the one price (§5.4), never a number typed into copy. */
export function withPrice(text: string, price: string): string {
  return text.replaceAll("{price}", price);
}

export interface Hub {
  readonly id: HubId;
  readonly config: HubConfig;
  readonly copy: HubCopy;
}

/** The hub `route` shows, or `null` for a page that is not one (home). */
export function hubFor(route: PublicRoute): Hub | null {
  if (route.page === "home") return null;
  const config = HUBS[route.page];
  const copy = config.copy[route.language];
  if (copy === undefined) {
    throw new Error(`hub ${route.page} has a route in ${route.language} but no copy for it`);
  }
  return { id: route.page, config, copy };
}

/** Every hub with a page in `language`, in registry order: for the landing and the footer. */
export function hubRoutesIn(language: Language): readonly { readonly route: PublicRoute; readonly hub: Hub }[] {
  return PUBLIC_ROUTES.flatMap((route) => {
    if (route.language !== language) return [];
    const hub = hubFor(route);
    return hub === null ? [] : [{ route, hub }];
  });
}

/** The hub's own questions, then the shared ones (§6.3), with the price filled. */
export function hubFaq(copy: HubCopy, language: Language, price: string): readonly FaqItem[] {
  return [...copy.faq, ...COMMON_FAQ[language]].map(({ question, answer }) => ({
    question: withPrice(question, price),
    answer: withPrice(answer, price),
  }));
}

/**
 * A hub's `<head>` (§5.4) and JSON-LD (§5.6): the `Organization` its `Service` names as the
 * provider (by `@id`, so the node must be on this page too), the `WebPage` with its
 * `dateModified` (the route's `lastmod`, shown on the page too), `Service` with the one `Offer`,
 * `FAQPage` for the FAQ the page shows, and `BreadcrumbList` home → hub. Always the baked price: it is what
 * the prerendered body says too.
 */
export function hubHead(route: PublicRoute): HeadCopy {
  const hub = hubFor(route);
  if (hub === null) throw new Error(`not a hub: ${route.path}`);
  const { copy } = hub;
  const description = withPrice(copy.description, BAKED_PRICE);
  return {
    title: copy.title,
    description,
    jsonLd: [
      organizationLd(),
      webPageLd({ path: route.path, name: copy.title, inLanguage: HREFLANG[route.language], dateModified: route.lastmod }),
      serviceLd({
        name: copy.serviceName,
        description,
        path: route.path,
        inLanguage: HREFLANG[route.language],
        priceMinor: BAKED_PRICE_MINOR,
      }),
      faqPageLd(hubFaq(copy, route.language, BAKED_PRICE)),
      breadcrumbLd([
        { name: translate(route.language, "web.header.home"), path: homePathFor(route.language) },
        { name: copy.navLabel, path: route.path },
      ]),
    ],
  };
}
