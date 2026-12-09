/**
 * The shape of an occasion hub's copy (SEO_AND_LLM_SEO_RESEARCH §6.1). Bare section numbers in
 * this file are that report's.
 *
 * **Why the hub copy is not in the locale catalogues.** The catalogues hold interface strings
 * that every language translates key for key; a hub is long-form page copy written natively per
 * language (§6.1: "written natively, not translated boilerplate"), exists in some languages and
 * not others, and differs in structure from one language to the next (the Russian birthday hub
 * names other recipients than the Uzbek one). So each hub keeps its words in one module, a
 * language per record, next to the page that draws them. The interface words the hubs share
 * with the landing (`web.landing.*`, `web.common.*`) still come from the catalogues.
 *
 * `{price}` in any string is the one price, filled at render time (hubs.ts `withPrice`) — never
 * a number typed into the copy.
 */
import type { PublicPageId } from "@/seo/registry";
import type { FaqItem } from "@/seo/structuredData";

export interface HubItem {
  readonly title: string;
  readonly body: string;
  /** A sibling page this item is about; drawn as a link when it exists in the page's language. */
  readonly link?: PublicPageId;
}

/** A link from a section to the sibling page that now owns its keyword (KEYWORD_RESEARCH_2026-12 §6.2). */
export interface HubSectionLink {
  readonly label: string;
  readonly link: PublicPageId;
}

export interface HubSection {
  readonly heading: string;
  readonly paragraphs?: readonly string[];
  readonly items?: readonly HubItem[];
  /** Drawn under the section when the page exists in the section's language. */
  readonly more?: HubSectionLink;
}

export interface HubStep {
  readonly title: string;
  readonly body: string;
}

export interface HubCopy {
  /** The hub's name wherever it is linked from (landing, footer, sibling hubs, breadcrumb). */
  readonly navLabel: string;
  /** One line under the link on the landing. */
  readonly teaser: string;
  /** `<title>`: ≤ about 60 characters, keyword first, brand last (§5.4). */
  readonly title: string;
  /** Meta description: ≤ about 155 characters, with `{price}` (§5.4). */
  readonly description: string;
  /** The `Service` JSON-LD name (§5.6). */
  readonly serviceName: string;
  readonly eyebrow: string;
  /** The query people type (§6.1 table). */
  readonly h1: string;
  /**
   * Written into the wizard's note when the reader starts here. For a hub whose occasion is
   * the generic `holiday` it is how the lyrics learn WHICH day it is (the note is all the
   * lyric prompt reads beyond the occasion); the reader keeps or edits it on step 2.
   */
  readonly noteSeed?: string;
  readonly lead: string;
  /** The unique introduction, 150–300 words (§6.1). */
  readonly intro: readonly string[];
  readonly sections: readonly HubSection[];
  readonly how: readonly [HubStep, HubStep, HubStep];
  /** Which of the ten styles suit this occasion, in a sentence. */
  readonly genresLine: string;
  /** Hub-specific questions; the shared ones (hubs.ts `COMMON_FAQ`) follow them (§6.3). */
  readonly faq: readonly FaqItem[];
}

/**
 * The words every hub frames its copy with, per language. The interface words the hubs share
 * with the landing (`web.landing.*`, `web.common.*`) come from the catalogues instead.
 */
export interface HubChrome {
  /** The Telegram-login wall, said up front next to the CTA (§6.1 "Design the CTA"). */
  readonly payNote: string;
  /** The equal second CTA: the bot, for visitors who already have Telegram open (§6.1). */
  readonly botCta: string;
  readonly faqTitle: string;
  /** Over the sibling-hub links at the foot of a hub. */
  readonly moreTitle: string;
  /** Over the hub cards on the landing. */
  readonly hubsTitle: string;
  /** Over the hub links in the site footer. */
  readonly footerTitle: string;
  /** The breadcrumb `<nav>`'s accessible name. */
  readonly breadcrumbLabel: string;
}
