import { useEffect, useState } from "react";

import { newIdempotencyKey } from "@/api/bayram";
import type { Balance, Draft } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { GENRE_EMOJI, OCCASION_EMOJI, VOICE_EMOJI, genreLabel, languageLabel, occasionLabel, voiceLabel } from "@/app/labels";
import { Link, PATHS, navigate } from "@/app/router";
import { checkoutUrlStore, draftIdStore, idempotencyStore } from "@/app/storage";
import { ExternalLink } from "@/components/ExternalLink";
import { Header, ROBOT_SMALL } from "@/components/Header";
import { PrimaryBar } from "@/components/PrimaryBar";
import { SignInButton } from "@/components/SignInButton";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { WelcomeGiftBanner } from "@/components/WelcomeGiftBanner";
import { highlightName } from "@/features/wizard/LyricsStep";
import { DEFAULT_BOT_USERNAME } from "@/seo/registry";

import styles from "./Checkout.module.css";

type Load = { readonly kind: "loading" } | { readonly kind: "none" } | { readonly kind: "ready"; readonly draft: Draft };

/** The summary line under the title: 🎂 occasion · 🌟 genre · 👩 voice · 🌐 language. */
export function summaryLine(t: (key: string) => string, draft: Draft): string {
  const { occasion, genre, vocalGender, outputLanguage } = draft.answers;
  const parts: string[] = [];
  if (occasion !== null) parts.push(`${OCCASION_EMOJI[occasion] ?? ""} ${occasionLabel(t, occasion)}`.trim());
  if (genre !== null) parts.push(`${GENRE_EMOJI[genre] ?? ""} ${genreLabel(t, genre)}`.trim());
  if (vocalGender !== null) parts.push(`${VOICE_EMOJI[vocalGender] ?? ""} ${voiceLabel(t, vocalGender)}`.trim());
  if (outputLanguage !== null) parts.push(`🌐 ${languageLabel(t, outputLanguage)}`);
  return parts.join(" · ");
}

/**
 * MOCKUP_SPEC W-4: sign in with Telegram (W-4a), then one rail — Rahmat, by card, in soʻm
 * (WEB_AND_MINI_APP_PLAN §0) — and a press that leaves for Rahmat's hosted page (W-4b). The
 * amount is the server's; the page only quotes it. The purchase is named by an
 * `Idempotency-Key` kept per draft, so a double tap or a reload is the same purchase.
 *
 * An account whose balance can pay for a song (a promo credit, a bought one, a plan's song) is
 * also offered to start the song from it, above the card rail. The server decides
 * (`canSpend`); the press is idempotent per draft, so a double tap or a retry lands on the same
 * song page. With nothing to spend, the screen is exactly the card checkout. A start still
 * waiting in the worker's queue (`still_starting`) says so and leaves the button pressable.
 *
 * When the operator has taken the song off sale (`catalog.price.forSale === false`,
 * DECISIONS.md D34) there is no card rail and no pay button: the unavailable notice stands in
 * their place, and a balance can still be spent. A welcome gift a sign-in just granted is
 * announced once above everything else.
 */
export function Checkout() {
  const { t, api, catalog, session, signOut, platform } = useApp();
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [paying, setPaying] = useState(false);
  const [balance, setBalance] = useState<Balance | null>(null);
  const [spending, setSpending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useBackAction(() => navigate(PATHS.wizardStep(4)));

  useEffect(() => {
    const id = draftIdStore.get();
    if (id === null) {
      setLoad({ kind: "none" });
      return;
    }
    let live = true;
    void api.getDraft(id).then((result) => {
      if (!live) return;
      setLoad(result.ok ? { kind: "ready", draft: result.data } : { kind: "none" });
    });
    return () => {
      live = false;
    };
    // Re-read once signed in: the sign-in claimed the anonymous draft for the account.
  }, [api, session?.isSignedIn]);

  const signedIn = session?.isSignedIn === true;

  useEffect(() => {
    if (!signedIn) {
      setBalance(null);
      return;
    }
    let live = true;
    // Fresh on every visit: a promo credit may have landed since the last one. Any failure
    // leaves the screen exactly as the card checkout.
    void api.getBalance().then((result) => {
      if (live) setBalance(result.ok ? result.data : null);
    });
    return () => {
      live = false;
    };
  }, [api, signedIn]);

  const draft = load.kind === "ready" ? load.draft : null;
  const name = draft?.answers.recipientName ?? null;
  const price = catalog?.price.amount ?? null;
  // Absent (an older server, or the catalog not loaded yet) reads as on sale.
  const forSale = catalog?.price.forSale !== false;

  const pay = async () => {
    if (draft === null || !signedIn || paying || spending) return;
    setPaying(true);
    setError(null);
    let key = idempotencyStore.get(draft.id);
    if (key === null) {
      key = newIdempotencyKey();
      idempotencyStore.set(draft.id, key);
    }
    const result = await api.checkout(draft.id, key);
    if (result.ok) {
      checkoutUrlStore.set(result.data.intentRef, result.data.checkoutUrl);
      // The next purchase (another song from a new draft) gets its own key.
      idempotencyStore.set(draft.id, null);
      if (result.data.devPaid === true) {
        // DEV free checkout: already settled server-side, so skip the payment page.
        navigate(PATHS.order(result.data.intentRef));
        return;
      }
      platform.openExternal(result.data.checkoutUrl);
      if (platform.staysOpenAfterExternal()) {
        // The Mini App: Rahmat opened in a browser over it. Wait for the payment on the order
        // page, which polls and re-checks the moment the customer comes back (MA-5c pending).
        navigate(PATHS.order(result.data.intentRef));
      }
      return;
    }
    setPaying(false);
    platform.haptic("error");
    switch (result.code) {
      case "checkout_paused":
        setError(t("web.checkout.paused"));
        break;
      case "checkout_unavailable":
      case "not_for_sale":
        setError(t("web.checkout.unavailable"));
        break;
      case "checkout_failed":
        idempotencyStore.set(draft.id, null);
        setError(t("web.checkout.failed"));
        break;
      case "already_ordered":
        setError(t("web.checkout.already_ordered"));
        break;
      case "draft_incomplete":
        setError(t("web.checkout.incomplete"));
        break;
      case "auth_required":
        setError(t("web.order.signin_needed"));
        break;
      default:
        setError(describeFailure(t, result));
    }
  };

  const spend = async () => {
    if (draft === null || !signedIn || paying || spending) return;
    setSpending(true);
    setError(null);
    const result = await api.spendCredit(draft.id);
    if (result.ok) {
      platform.haptic("success");
      // The card purchase this draft may have opened is moot now: the song has started.
      idempotencyStore.set(draft.id, null);
      navigate(PATHS.song(result.data.orderId));
      return;
    }
    setSpending(false);
    platform.haptic("error");
    switch (result.code) {
      case "no_balance":
        setBalance(null);
        setError(t("web.checkout.balance.none"));
        break;
      case "render_in_flight":
        setError(t("web.checkout.balance.busy"));
        break;
      case "still_starting":
        // The campaign rush: the start is queued behind other songs and keeps its place. The
        // button stays usable; pressing again joins the same start, never a second song.
        setError(t("web.checkout.balance.queued"));
        break;
      case "already_ordered":
        setError(t("web.checkout.already_ordered"));
        break;
      case "draft_incomplete":
        setError(t("web.checkout.incomplete"));
        break;
      case "auth_required":
        setError(t("web.order.signin_needed"));
        break;
      case "version_conflict": {
        // Another tab changed the draft: show what is there now, and let them press again.
        const fresh = await api.getDraft(draft.id);
        if (fresh.ok) setLoad({ kind: "ready", draft: fresh.data });
        setError(t("web.checkout.balance.unavailable"));
        break;
      }
      default:
        setError(t("web.checkout.balance.unavailable"));
    }
  };

  if (load.kind !== "ready" || draft === null) {
    return (
      <>
        <Header trailing={t("web.checkout.secure")} />
        <main id="main" className={ui["page"]}>
          {load.kind === "loading" ? (
            <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />
          ) : (
            <>
              <p className={ui["notice"]} role="alert">
                {t("web.checkout.no_draft")}
              </p>
              <Link to={PATHS.newSong} className={ui["primary"]}>
                {t("web.landing.cta")}
              </Link>
            </>
          )}
        </main>
      </>
    );
  }

  const ready = draft.isComplete && !draft.isOrdered;
  const canSpend = signedIn && ready && balance?.canSpend === true;
  const busy = paying || spending;
  const hook = draft.lyrics?.sections.find((section) => section.isNameHook) ?? draft.lyrics?.sections[0];

  return (
    <>
      <Header trailing={t("web.checkout.secure")} />
      <main id="main" className={styles["page"]}>
        <div className={styles["main"]}>
          <WelcomeGiftBanner />
          <Link to={PATHS.wizardStep(4)} className={styles["back"]}>
            {t("web.checkout.back")}
          </Link>
          <h1 className={styles["headline"]}>{t("web.checkout.headline")}</h1>

          <section className={styles["summary"]} aria-label={t("web.checkout.title")}>
            <img className={styles["cover"]} src={ROBOT_SMALL} alt="" width={72} height={72} />
            <div className={styles["summaryText"]}>
              <strong className={styles["summaryTitle"]}>
                {name === null
                  ? t("web.checkout.summary_title_noname")
                  : t("web.checkout.summary_title", { name })}
              </strong>
              <span className={ui["muted"]}>{summaryLine(t, draft)}</span>
              {draft.lyrics === null ? null : (
                <span className={ui["muted"]}>
                  «{draft.lyrics.title}» ·{" "}
                  <Link to={PATHS.wizardStep(4)}>{t("web.wizard.steps.lyrics")} ›</Link>
                </span>
              )}
            </div>
            <Link to={PATHS.wizardStep(2)} className={styles["edit"]}>
              {t("web.checkout.edit")}
            </Link>
          </section>

          {draft.isOrdered ? (
            <p className={ui["notice"]} role="alert">
              {t("web.checkout.already_ordered")}{" "}
              <Link to={PATHS.library}>{t("web.header.my_songs")}</Link>
            </p>
          ) : !draft.isComplete ? (
            <p className={ui["notice"]} role="alert">
              {t("web.checkout.incomplete")}
            </p>
          ) : null}

          <ol className={styles["steps"]}>
            <li className={signedIn ? styles["stepDone"] : styles["stepActive"]}>
              <div className={styles["stepHead"]}>
                <span className={signedIn ? styles["badgeDone"] : styles["badge"]} aria-hidden="true">
                  {signedIn ? "✓" : "1"}
                </span>
                <h2 className={styles["stepTitle"]}>{t("web.checkout.signin.title")}</h2>
              </div>
              {signedIn ? (
                <div className={styles["signedIn"]}>
                  <span className={ui["muted"]}>
                    {t("web.checkout.signin.done")} {t("web.checkout.signin.hint")}
                  </span>
                  {platform.kind === "telegram" ? null : (
                    // In the Mini App the account is the Telegram one the app was opened in.
                    <button type="button" className={ui["link"]} onClick={() => void signOut()}>
                      {t("web.checkout.signin.other_account")}
                    </button>
                  )}
                </div>
              ) : (
                <>
                  <p className={ui["muted"]}>{t("web.checkout.signin.hint")}</p>
                  <SignInButton returnPath={PATHS.checkout} />
                </>
              )}
            </li>
            <li className={signedIn ? styles["stepActive"] : styles["step"]}>
              <div className={styles["stepHead"]}>
                <span className={styles["badge"]} aria-hidden="true">
                  2
                </span>
                <h2 className={styles["stepTitle"]}>{t("web.checkout.title")}</h2>
              </div>
              {canSpend ? (
                <div className={styles["balance"]}>
                  <span className={styles["balanceLine"]}>
                    {t("web.checkout.balance.line", { count: balance.songs })}
                  </span>
                  <button
                    type="button"
                    className={ui["primary"]}
                    onClick={() => void spend()}
                    disabled={busy}
                    aria-busy={spending}
                  >
                    {spending ? t("web.checkout.balance.starting") : t("web.checkout.balance.use")}
                  </button>
                  {forSale ? (
                    <span className={styles["orPay"]}>{t("web.checkout.balance.or_pay")}</span>
                  ) : null}
                </div>
              ) : null}
              {forSale ? (
                <>
                  <div className={styles["rail"]}>
                    <span className={styles["railIcon"]} aria-hidden="true">
                      💳
                    </span>
                    <div className={styles["railText"]}>
                      <strong>{t("web.checkout.rail.title").replace(/^💳\s*/u, "")}</strong>
                      <span className={ui["muted"]}>{t("web.checkout.rail.hint")}</span>
                    </div>
                  </div>
                  <div className={styles["total"]}>
                    <span>{t("web.checkout.total")}</span>
                    <strong className={styles["totalAmount"]}>
                      {price === null ? "—" : t("web.common.price", { price })}
                    </strong>
                  </div>
                </>
              ) : (
                <p className={ui["notice"]} role="alert">
                  {t("web.checkout.unavailable")}
                </p>
              )}
              {error === null ? null : (
                <p className={ui["notice"]} role="alert">
                  {error}
                </p>
              )}
            </li>
          </ol>
          <div className={styles["trust"]}>
            <span>🔒 {t("web.checkout.trust")}</span>
            <span>
              {t("web.checkout.help_prefix")}{" "}
              <ExternalLink
                href={`https://t.me/${catalog?.client.telegramBotUsername ?? DEFAULT_BOT_USERNAME}`}
                rel="noopener"
              >
                {t("web.common.help")}
              </ExternalLink>
            </span>
          </div>
        </div>

        {hook === undefined ? null : (
          <aside className={styles["preview"]} aria-label={t("web.wizard.steps.lyrics")}>
            <div className={styles["previewHead"]}>
              <span className={styles["previewPlay"]} aria-hidden="true">
                ▶
              </span>
              <div className={styles["previewText"]}>
                <strong>«{draft.lyrics?.title}»</strong>
                <span>{t("web.checkout.preview_locked")}</span>
              </div>
            </div>
            <span className={styles["previewLabel"]}>{hook.label}</span>
            <p className={styles["previewLines"]}>
              {hook.lines.map((line, index) => (
                <span key={`${String(index)}:${line}`}>{highlightName(line, name)}</span>
              ))}
            </p>
          </aside>
        )}
      </main>
      {forSale ? (
        <PrimaryBar
          label={
            paying
              ? t("web.checkout.opening")
              : t("web.checkout.cta", { amount: price ?? "—" })
          }
          onPress={() => void pay()}
          disabled={!signedIn || !ready || price === null || spending}
          busy={paying}
          hint={t("web.checkout.reassurance")}
        />
      ) : null}
    </>
  );
}
