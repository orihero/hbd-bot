import { useApp } from "@/app/AppContext";
import { Header } from "@/components/Header";
import { SiteFooter } from "@/components/SiteFooter";
import ui from "@/components/ui.module.css";
import type { Language } from "@/i18n";

import legal from "./legal.json";
import styles from "./Legal.module.css";

interface LegalDocument {
  readonly title: string;
  readonly sections: readonly (readonly [string, string])[];
}

export type LegalKind = "terms" | "privacy";
type Kind = LegalKind;

function documentFor(language: Language, kind: Kind): LegalDocument {
  const byLanguage = legal as unknown as Record<string, Record<Kind, LegalDocument> | undefined>;
  return (byLanguage[language] ?? byLanguage["uz_latn"])?.[kind] ?? { title: "", sections: [] };
}

/** The tab title of a legal page in `language`: the document's title, brand last. */
export function legalTitle(language: Language, kind: LegalKind): string {
  return `${documentFor(language, kind).title} · Bayram`;
}

/** `/shartlar` and `/maxfiylik`: the Terms of use and the Privacy policy (DRAFT copy). */
export function LegalPage({ kind }: { readonly kind: Kind }) {
  const { t, language } = useApp();
  const doc = documentFor(language, kind);
  return (
    <>
      <Header />
      <main id="main" className={ui["page"]}>
        <article className={styles["doc"]}>
          <h1 className={ui["title"]}>{doc.title}</h1>
          <p className={styles["meta"]}>{t("web.legal.updated", { date: legal.updated })}</p>
          <p className={styles["draft"]} role="note">
            {t("web.legal.draft_notice")}
          </p>
          {doc.sections.map(([heading, body]) => (
            <section key={heading} className={styles["section"]}>
              <h2 className={styles["heading"]}>{heading}</h2>
              <p className={styles["body"]}>{body}</p>
            </section>
          ))}
        </article>
      </main>
      <SiteFooter />
    </>
  );
}
