import { useId } from "react";

import { Link } from "@/app/router";
import landing from "@/features/landing/Landing.module.css";
import type { PublicPageId } from "@/seo/registry";
import type { FaqItem } from "@/seo/structuredData";

import styles from "./Hub.module.css";
import type { HubSection } from "./types";

/** Anything that may point at a sibling page: an item, or a section's `more` link. */
export interface LinkTarget {
  readonly link?: PublicPageId;
}

export interface CopySectionsProps {
  readonly sections: readonly HubSection[];
  /** `{price}` filled in (hubs.ts `withPrice`). */
  readonly fill: (text: string) => string;
  /** Where a `link` points in this page's language, or `null` to draw no link. */
  readonly linkFor: (target: LinkTarget) => string | null;
}

/**
 * The long-form copy of an occasion hub or a home page (SEO_AND_LLM_SEO_RESEARCH §6.1): one
 * H2 per section, its paragraphs, and its items as H3 cards — the recipient and occasion
 * headings the searches name (KEYWORD_RESEARCH_2026-12 §3).
 */
export function CopySections({ sections, fill, linkFor }: CopySectionsProps) {
  return (
    <>
      {sections.map((section) => (
        <section key={section.heading} className={landing["section"]}>
          <h2 className={landing["h2"]}>{fill(section.heading)}</h2>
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
                const path = linkFor(item);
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
          <MoreLink section={section} linkFor={linkFor} />
        </section>
      ))}
    </>
  );
}

/** A section's onward link, only when the page it names exists in this language. */
function MoreLink({ section, linkFor }: { readonly section: HubSection; readonly linkFor: CopySectionsProps["linkFor"] }) {
  if (section.more === undefined) return null;
  const path = linkFor(section.more);
  if (path === null) return null;
  return (
    <p className={styles["more"]}>
      <Link to={path}>{section.more.label} →</Link>
    </p>
  );
}

export interface FaqSectionProps {
  readonly title: string;
  /** Already filled: the same list the page's FAQPage JSON-LD quotes (§5.6). */
  readonly items: readonly FaqItem[];
}

/** Every answer visible, as FAQPage markup requires (SEO_AND_LLM_SEO_RESEARCH §5.6, §6.3). */
export function FaqSection({ title, items }: FaqSectionProps) {
  const faqId = useId();
  return (
    <section className={landing["section"]} aria-labelledby={faqId}>
      <h2 id={faqId} className={landing["h2"]}>
        {title}
      </h2>
      <div className={styles["faq"]}>
        {items.map(({ question, answer }) => (
          <div key={question} className={styles["faqItem"]}>
            <h3 className={styles["faqQuestion"]}>{question}</h3>
            <p className={styles["faqAnswer"]}>{answer}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
