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
  uz_latn: {
    sections: [],
    faq: [],
  },

  uz_cyrl: {
    sections: [
      {
        // Seasonal, until 31 December 2026: it stands in for the skipped /uz-cyrl/yangi-yil hub
        // (KEYWORD_RESEARCH_2026-12 §1 #19, §3.3, §4 W1). Remove or shrink it in January.
        heading: "Янги йил табриги 2027 — исми билан қўшиқ",
        paragraphs: [
          "Бу йил Янги йил табригини одатдаги расм ёки шеър билан эмас, яқинингиз исми куйланган қўшиқ билан юборинг. Исмни ва у ҳақда бир-икки оғиз гап ёзасиз, изоҳга эса «Янги йил» деб қўшасиз — қўшиқ қайси кун учун эканини шундан билади. Матнни ёзиб олишдан олдин бепул ўқийсиз.",
          "Табрик сўзлари керак бўлса, қуйидагилардан бирини изоҳга ёзинг — қўшиқ матни шу сўзлар асосида ёзилади.",
        ],
        items: [
          {
            title: "Онамга",
            body: "«Онажон, Янги йилингиз муборак бўлсин! Дастурхонингиз доим тўкин, уйингиз фарзандларингиз билан гавжум бўлсин.»",
          },
          {
            title: "Дадамга",
            body: "«Дадажон, Янги йилда сизга соғлик, куч-қувват ва хотиржамлик тилайман. Оиламизнинг таянчи бўлганингиз учун раҳмат.»",
          },
          {
            title: "Акажонимга",
            body: "«Акажон, Янги йилингиз билан! Ҳар доим ёнимда бўлганингиз учун раҳмат — 2027 йил сизга омад олиб келсин.»",
          },
          {
            title: "Қудамга",
            body: "«Ҳурматли қудажон, Янги йилингиз муборак! Икки оиламиз орасидаги ҳурмат ва меҳр янги йилда ҳам бардавом бўлсин.»",
          },
        ],
      },
    ],
    faq: [],
  },

  ru: {
    sections: [],
    faq: [],
  },

  en: {
    sections: [],
    faq: [],
  },
};

/** The home's own questions, then the shared ones (SEO_AND_LLM_SEO_RESEARCH §6.3), price filled. */
export function homeFaq(language: Language, price: string): readonly FaqItem[] {
  return [...HOME_COPY[language].faq, ...COMMON_FAQ[language]].map(({ question, answer }) => ({
    question: withPrice(question, price),
    answer: withPrice(answer, price),
  }));
}
