/**
 * The home pages' long-form copy: the H2 sections under "how it works" and the home's own FAQ
 * questions (KEYWORD_RESEARCH_2026-12 §3.1–§3.4). Kept here, a language per record, for the
 * reason features/hubs/types.ts gives for the hubs: it is page copy written natively per
 * language and shaped differently in each, not interface strings translated key for key. The
 * home's title, description and hero still come from the catalogues (`web.seo.home.*`,
 * `web.landing.*`).
 *
 * Ownership (KEYWORD_RESEARCH_2026-12 §6.2 row 1): the homes own the order and format terms;
 * every birthday phrase belongs to the birthday hubs, so no `tugʻilgan kun` / `туғилган кун`
 * / `день рождения` in a home's headings or questions.
 *
 * `{price}` in any string is the one price, filled at render time — never a typed number.
 */
import type { Language } from "@/i18n";
import { COMMON_FAQ, withPrice } from "@/features/hubs/hubs";
import type { HubSection } from "@/features/hubs/types";
import type { FaqItem } from "@/seo/structuredData";

export interface HomeCopy {
  readonly sections: readonly HubSection[];
  /** The home's own questions; the shared ones (hubs.ts `COMMON_FAQ`) follow them. */
  readonly faq: readonly FaqItem[];
}

export const HOME_COPY: Readonly<Record<Language, HomeCopy>> = {
  // §3.1: the home owns `qoʻshiq buyurtma berish` and `tabriklash xizmati`.
  uz_latn: {
    sections: [
      {
        heading: "Tabriklash xizmati: ismi kuylangan qoʻshiq-tabrik, {price} soʻm",
        paragraphs: [
          "Odatda tabriklash xizmati deganda telefon orqali tabrik yoki tadbirga chaqiriladigan tabrikchi tushuniladi: vaqtini kelishasiz, matni hammaga bir xil, tabrik bir marta eshitiladi va unutiladi.",
          "Bu yerda qoʻshiq buyurtma berish uchun hech kim bilan kelishish shart emas: ism va bir-ikki ogʻiz gap yozasiz, qoʻshiq matnini bepul oʻqiysiz, toʻlovdan soʻng qoʻshiq yozib olinadi va Telegramga ham keladi. U faqat bitta odamga atab yoziladi va yaqiningizda qoladi — uni istalgan payt qayta tinglash mumkin.",
        ],
      },
    ],
    faq: [
      {
        question: "Qoʻshiq buyurtma berish qancha turadi?",
        answer:
          "Bitta qoʻshiq {price} soʻm. Matnni bepul oʻqiysiz va kerak boʻlsa boshqasini yozdirasiz; pul faqat yozib olish uchun toʻlanadi.",
      },
      {
        question: "Bu oddiy tabriklash xizmatidan nimasi bilan farq qiladi?",
        answer:
          "Tabrikchi yoki telefon orqali yuboriladigan tabrik hammaga bir xil va bir marta eshitiladi. Bu yerda qoʻshiq bitta odam uchun, uning ismi va siz yozgan gaplar asosida yoziladi, MP3 boʻlib qoladi va uni qayta-qayta tinglash mumkin.",
      },
      {
        question: "Qaysi ismga qoʻshiq yozsa boʻladi?",
        answer: "Istalgan ismga. Ismni uyda qanday chaqirsangiz, shunday yozing: «Malika», «Malikaxon» yoki «Oyijon».",
      },
    ],
  },

  // §3.3: the home owns the bare `исмига кушик` (§6.2). DECISIONS.md D33: the <title>
  // (`web.seo.home.title`) uses that typed spelling; the description and the first paragraph
  // quote it once, and the headings and FAQ below stay correctly spelt.
  uz_cyrl: {
    sections: [
      {
        heading: "Яқинингиз исмига қўшиқ",
        paragraphs: [
          "Интернетда «исмига кушик» деб қидирсангиз, тайёр қўшиқлар ва бошқа одамларга аталган табриклар чиқади. Бу ерда эса қўшиқ фақат сиз танлаган одам учун ёзилади: унинг исми, одатлари ва сиз айтмоқчи бўлган гаплар билан.",
          "Исм ва бир-икки оғиз гап ёзасиз, услуб ва овозни танлайсиз. Қўшиқ матнини ёзиб олишдан олдин бепул ўқийсиз; ёқмаса, бошқасини ёздирасиз. Тайёр қўшиқ Телеграмга ҳам келади, уни MP3 қилиб юклаб олиш мумкин.",
        ],
      },
      {
        // Seasonal, until 31 December 2026: it stands in for the skipped /uz-cyrl/yangi-yil hub
        // (KEYWORD_RESEARCH_2026-12 §1 #19, §3.3, §4 W1). Remove or shrink it in January.
        heading: "Янги йил табриги 2027 — исми билан қўшиқ",
        paragraphs: [
          "Бу йил Янги йил табригини одатдаги расм ёки шеър билан эмас, яқинингиз исми куйланган қўшиқ билан юборинг. Исмни ва у ҳақда бир-икки оғиз гап ёзасиз, изоҳга эса «Янги йил» деб қўшасиз — қўшиқ қайси кун учун эканини шундан биламиз. Матнни ёзиб олишдан олдин бепул ўқийсиз.",
          "Табрик сўзлари керак бўлса, қуйидагилардан бирини изоҳга ёзинг — қўшиқ матни шу сўзлар асосида ёзилади.",
        ],
        items: [
          {
            title: "Онамга",
            body: "«Онажон, Янги йилингиз муборак бўлсин! Дастурхонингиз доим тўкин, уйингиз фарзандларингиз билан гавжум бўлсин.»",
            link: "mum",
          },
          {
            title: "Дадамга",
            body: "«Дадажон, Янги йилда сизга соғлик, куч-қувват ва хотиржамлик тилайман. Оиламизнинг таянчи бўлганингиз учун раҳмат.»",
          },
          {
            title: "Акажонимга",
            body: "«Акажон, Янги йилингиз билан! Ҳар доим ёнимда бўлганингиз учун раҳмат — 2027-йил сизга омад олиб келсин.»",
          },
          {
            title: "Қудамга",
            body: "«Ҳурматли қудажон, Янги йилингиз муборак! Икки оиламиз орасидаги ҳурмат ва меҳр янги йилда ҳам бардавом бўлсин.»",
          },
        ],
      },
    ],
    faq: [
      {
        question: "Исмига қўшиқ қандай буюртма қилинади?",
        answer:
          "Исмни ва у ҳақда бир-икки оғиз гап ёзинг, услуб ва овозни танланг. Матнни бепул ўқийсиз; тўловдан сўнг қўшиқ ёзиб олинади. Битта қўшиқ {price} сўм.",
      },
    ],
  },

  // §3.2: the home owns `именная песня на заказ`, `заказать песню` and `песня на заказ (цена)`
  // — never with `день рождения`, which /ru/pesnya-na-den-rozhdeniya owns (§6.2 row 1).
  ru: {
    sections: [
      {
        heading: "Песня на заказ: цена и сроки",
        paragraphs: [
          "Одна песня — {price} сум, и это всё: текст вы читаете бесплатно, а платите только за запись. Студийная песня на заказ обычно стоит намного дороже и делается неделями; здесь запись начинается сразу после оплаты, а за ходом можно следить на странице.",
          "Заказать песню можно на сайте — банковской картой через Rahmat, после входа через Telegram — или прямо в Telegram-боте. Готовая песня придёт в Telegram, её можно скачать в MP3.",
        ],
      },
      {
        heading: "Песня на узбекском языке с именем",
        paragraphs: [
          "Язык песни выбирается отдельно от языка сайта: страницу можно читать по-русски, а песню заказать на узбекском — с текстом латиницей или кириллицей. Так часто дарят бабушкам, дедушкам и родителям, для которых родной язык — узбекский.",
          "Для узбекской песни есть свои стили: узбекская эстрада, народный мотив и шашмаком. Имя пишите так, как его произносят дома: «Дилноза», «Дилнозахон» или «Ойижон».",
        ],
        // §3.2: links to the §4 W3 page now that it exists.
        more: { label: "Как заказать песню на узбекском, если вы пишете по-русски", link: "uzbekSong" },
      },
    ],
    faq: [
      {
        question: "Сколько стоит заказать песню?",
        answer:
          "Одна песня — {price} сум. Текст вы читаете бесплатно и при желании просите другой вариант; платите только за запись.",
      },
      {
        question: "Можно ли заказать песню по своей истории?",
        answer:
          "Да. Напишите историю в комментарии: как вы познакомились, что пережили вместе, какие у человека привычки и любимые слова, — текст напишут по ней. Вы прочитаете его до записи.",
      },
      {
        question: "Можно ли песню на узбекском языке?",
        answer:
          "Да. Песня может быть на узбекском (текст латиницей или кириллицей), русском или английском; язык песни выбирается отдельно от языка сайта.",
      },
    ],
  },

  // §3.4 (low priority: English is 1–5 % of likely traffic).
  en: {
    sections: [],
    faq: [
      {
        question: "How much does a custom song cost?",
        answer:
          "One song is {price} UZS. You read the lyrics for free and can ask for another version; you pay only for the recording.",
      },
    ],
  },
};

/** The home's own questions, then the shared ones (SEO_AND_LLM_SEO_RESEARCH §6.3), price filled. */
export function homeFaq(language: Language, price: string): readonly FaqItem[] {
  return [...HOME_COPY[language].faq, ...COMMON_FAQ[language]].map(({ question, answer }) => ({
    question: withPrice(question, price),
    answer: withPrice(answer, price),
  }));
}
