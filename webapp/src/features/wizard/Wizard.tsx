import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

import type { Draft, DraftAnswers } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure, fieldProblem } from "@/app/failures";
import { PATHS, navigate, useLocation } from "@/app/router";
import { Header } from "@/components/Header";
import { PrimaryBar } from "@/components/PrimaryBar";
import { TurnstileSlot, createTurnstileController } from "@/components/Turnstile";
import ui from "@/components/ui.module.css";
import type { LandingStart } from "@/features/landing/Landing";

import { LyricsStep } from "./LyricsStep";
import { OccasionStep } from "./OccasionStep";
import { RecipientStep } from "./RecipientStep";
import { type SoundChoice, SoundStep } from "./SoundStep";
import { useDraft } from "./useDraft";
import styles from "./Wizard.module.css";

export type WizardStepNumber = 1 | 2 | 3 | 4;
const STEP_KEYS = ["occasion", "recipient", "sound", "lyrics"] as const;
const TOTAL_STEPS = 4;

/** `/yangi?step=n`; anything else is step 1. */
export function stepFromSearch(search: URLSearchParams): WizardStepNumber {
  const value = Number(search.get("step"));
  return value === 2 || value === 3 || value === 4 ? value : 1;
}

/** The furthest step this draft can be shown on: a later URL is sent back to it. */
export function furthestStep(draft: Draft | null): WizardStepNumber {
  if (draft?.answers.occasion == null) return 1;
  if (draft.answers.recipientName === null) return 2;
  const { genre, vocalGender, outputLanguage } = draft.answers;
  if (genre === null || vocalGender === null || outputLanguage === null) return 3;
  return 4;
}

export interface WizardProps {
  /** The landing's try-it answers, applied once (MOCKUP_SPEC W-1 → W-2). */
  readonly seed?: LandingStart | null;
  readonly onSeedUsed?: () => void;
}

/**
 * MOCKUP_SPEC W-2: the create flow in four steps at `/yangi?step=n` — the browser's Back
 * works, and the draft lives on the server, so a reload resumes it. Anonymous throughout:
 * signing in happens at the pay step (W-4).
 */
export function Wizard({ seed = null, onSeedUsed }: WizardProps) {
  const { t, api, catalog, session, language, platform } = useApp();
  const { search } = useLocation();
  const requested = stepFromSearch(search);
  const { draft, status, save, reload, accept } = useDraft(api);
  const titleId = useId();
  const turnstile = useMemo(() => createTurnstileController(), []);

  const [occasion, setOccasion] = useState<string | null>(null);
  const [name, setName] = useState("");
  const [note, setNote] = useState("");
  const [sound, setSound] = useState<SoundChoice>({
    genre: null,
    vocalGender: null,
    outputLanguage: null,
  });
  const [busy, setBusy] = useState(false);
  const [writing, setWriting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [nameError, setNameError] = useState<string | null>(null);
  const [noteError, setNoteError] = useState<string | null>(null);
  const [lyricError, setLyricError] = useState<string | null>(null);

  // Mirror the server's draft into the form whenever a new one arrives.
  const syncedVersion = useRef<string | null>(null);
  // A name the server refused is kept in the field, not replaced by the draft's empty one.
  const keptName = useRef<string | null>(null);
  useEffect(() => {
    if (draft === null) return;
    const tag = `${draft.id}:${String(draft.version)}`;
    if (syncedVersion.current === tag) return;
    syncedVersion.current = tag;
    setOccasion(draft.answers.occasion);
    setName(keptName.current ?? draft.answers.recipientName ?? "");
    keptName.current = null;
    setNote(draft.answers.note ?? "");
    setSound({
      genre: draft.answers.genre,
      vocalGender: draft.answers.vocalGender,
      outputLanguage: draft.answers.outputLanguage,
    });
  }, [draft]);

  const step: WizardStepNumber = status === "loading" ? requested : Math.min(requested, furthestStep(draft)) as WizardStepNumber;

  // A URL ahead of the draft (a shared link, a stale tab) is sent back to where it can be.
  useEffect(() => {
    if (status === "ready" && step !== requested) navigate(PATHS.wizardStep(step), { replace: true });
  }, [status, step, requested]);

  const goTo = useCallback((next: WizardStepNumber) => {
    setError(null);
    navigate(PATHS.wizardStep(next));
  }, []);

  // Telegram's BackButton (M2) walks the steps; on the web the browser's Back does.
  useEffect(() => {
    if (!platform.rendersPrimaryActionNatively()) return;
    // Step 1 goes back to the Mini App's home (MA-1); later steps walk the history.
    platform.setBackAction(step === 1 ? () => navigate(PATHS.landing) : () => window.history.back());
    return () => platform.setBackAction(null);
  }, [platform, step]);

  const persist = useCallback(
    async (answers: DraftAnswers): Promise<Draft | null> => {
      setBusy(true);
      setError(null);
      const result = await save(answers);
      setBusy(false);
      if (result.ok) return result.data;
      if (result.code === "version_conflict") {
        setError(t("web.wizard.conflict"));
        return null;
      }
      const problem = fieldProblem(t, result);
      if (problem?.field === "recipientName") setNameError(problem.message);
      else if (problem?.field === "note") setNoteError(problem.message);
      else setError(problem?.message ?? describeFailure(t, result));
      return null;
    },
    [save, t],
  );

  // The landing's two answers (or MA-1's tile): one create, then the furthest step they reach.
  // The step is navigated to from an effect, once the saved draft has been committed: the
  // router's store re-renders synchronously on navigate, and a render that still held the
  // old (null) draft would read the new URL as "ahead of the draft" and send it back to 1.
  const seeded = useRef(false);
  const [seedStep, setSeedStep] = useState<WizardStepNumber | null>(null);
  useEffect(() => {
    if (seedStep === null) return;
    setSeedStep(null);
    navigate(PATHS.wizardStep(seedStep), { replace: true });
  }, [seedStep]);
  useEffect(() => {
    if (seed === null || seeded.current || status !== "ready") return;
    seeded.current = true;
    onSeedUsed?.();
    const answers: DraftAnswers =
      seed.recipientName === ""
        ? { occasion: seed.occasion, uiLanguage: language, step: "name" }
        : { occasion: seed.occasion, recipientName: seed.recipientName, uiLanguage: language, step: "genre" };
    void persist(answers).then((saved) => {
      if (saved === null && seed.recipientName !== "") {
        // The name was refused: keep what was typed, on the step that explains why.
        setOccasion(seed.occasion);
        setName(seed.recipientName);
        keptName.current = seed.recipientName;
        void save({ occasion: seed.occasion, uiLanguage: language, step: "name" }).then((made) => {
          setSeedStep(made.ok ? 2 : 1);
        });
        return;
      }
      setSeedStep(saved === null ? 1 : furthestStep(saved) === 2 ? 2 : 3);
    });
  }, [seed, status, persist, save, language, onSeedUsed]);

  const writeLyrics = useCallback(
    async (target: Draft) => {
      setWriting(true);
      setLyricError(null);
      const token = session?.isSignedIn === true ? null : await turnstile.getToken();
      const result = await api.writeLyrics(target.id, target.version, token);
      turnstile.consumed();
      setWriting(false);
      if (result.ok) {
        accept(result.data);
        return;
      }
      switch (result.code) {
        case "lyric_cap_reached": {
          const limit = result.details?.["limit"];
          setLyricError(
            t("web.wizard.lyrics.cap_reached", {
              limit: typeof limit === "number" ? limit : catalog?.limits.lyricWritesPerDraft ?? 5,
            }),
          );
          break;
        }
        case "lyrics_failed":
          setLyricError(t("web.wizard.lyrics.failed"));
          break;
        case "turnstile_failed":
          setLyricError(t("web.wizard.lyrics.check_failed"));
          break;
        case "draft_incomplete":
          setLyricError(t("web.wizard.lyrics.incomplete"));
          break;
        case "service_unavailable":
          setLyricError(t("web.wizard.lyrics.unavailable"));
          break;
        case "version_conflict":
          setLyricError(t("web.wizard.conflict"));
          break;
        default:
          setLyricError(describeFailure(t, result));
      }
      // A failed write may still have been charged on the draft (its version moved).
      await reload();
    },
    [api, accept, reload, session?.isSignedIn, turnstile, t, catalog?.limits.lyricWritesPerDraft],
  );

  const defaultLanguage = sound.outputLanguage ?? language;

  const onContinue = async () => {
    switch (step) {
      case 1: {
        if (occasion === null) {
          setError(t("web.wizard.occasion.required"));
          return;
        }
        const saved = await persist({ occasion, uiLanguage: language, step: "name" });
        if (saved !== null) goTo(2);
        return;
      }
      case 2: {
        setNameError(null);
        setNoteError(null);
        if (name.trim() === "") {
          setNameError(t("web.wizard.name.required"));
          return;
        }
        const saved = await persist({ recipientName: name, note, step: "genre" });
        if (saved !== null) goTo(3);
        return;
      }
      case 3: {
        if (sound.genre === null || sound.vocalGender === null) {
          setError(t("web.wizard.sound.required"));
          return;
        }
        const answersChanged =
          draft === null ||
          draft.answers.genre !== sound.genre ||
          draft.answers.vocalGender !== sound.vocalGender ||
          draft.answers.outputLanguage !== defaultLanguage;
        const saved = answersChanged
          ? await persist({
              genre: sound.genre,
              vocalGender: sound.vocalGender,
              outputLanguage: defaultLanguage,
              step: "lyrics",
            })
          : draft;
        if (saved === null) return;
        goTo(4);
        // Changing only what the words do not depend on keeps the lyric (WizardDraft.updated).
        if (saved.lyrics === null && saved.lyricWritesLeft > 0) await writeLyrics(saved);
        return;
      }
      case 4: {
        if (draft?.lyrics == null) return;
        const saved = await persist({ step: "confirm" });
        if (saved?.step === "confirm") navigate(PATHS.checkout);
        return;
      }
    }
  };

  const primaryLabel =
    step === 3
      ? t("web.wizard.sound.cta")
      : step === 4
        ? t("web.wizard.lyrics.approve")
        : t("web.wizard.continue");
  const primaryDisabled =
    (step === 2 && name.trim() === "") ||
    (step === 3 && (sound.genre === null || sound.vocalGender === null)) ||
    (step === 4 && (writing || draft?.lyrics == null));

  const priceAside =
    step === 4 && catalog !== null ? (
      <>
        <span className={styles["asideLabel"]}>{t("web.common.one_song")}</span>
        <strong className={styles["asidePrice"]}>
          {t("web.common.price", { price: catalog.price.amount })}
        </strong>
      </>
    ) : undefined;

  const recipient = draft?.answers.recipientName ?? (name.trim() === "" ? null : name.trim());
  const showTurnstile = (step === 3 || step === 4) && session !== null && !session.isSignedIn;

  return (
    <>
      <Header />
      <main id="main" className={ui["page"]} aria-labelledby={titleId}>
        <nav aria-label={t("web.wizard.progress_label", { current: step, total: TOTAL_STEPS })}>
          <ol className={styles["stepper"]}>
            {STEP_KEYS.map((key, index) => {
              const number = index + 1;
              return (
                <li
                  key={key}
                  className={styles["stepperItem"]}
                  aria-current={number === step ? "step" : undefined}
                  data-done={number <= step}
                >
                  <span className={styles["stepperBar"]} aria-hidden="true" />
                  <span className={styles["stepperLabel"]}>{t(`web.wizard.steps.${key}`)}</span>
                </li>
              );
            })}
          </ol>
        </nav>
        {step > 1 ? (
          <button type="button" className={styles["back"]} onClick={() => window.history.back()}>
            ‹ {t("web.wizard.back")}
          </button>
        ) : null}

        {status === "loading" ? (
          <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />
        ) : step === 1 ? (
          <OccasionStep
            value={occasion}
            titleId={titleId}
            onChange={(next) => {
              setOccasion(next);
              setError(null);
            }}
          />
        ) : step === 2 ? (
          <RecipientStep
            name={name}
            note={note}
            titleId={titleId}
            nameError={nameError}
            noteError={noteError}
            onName={(next) => {
              setName(next);
              setNameError(null);
            }}
            onNote={(next) => {
              setNote(next);
              setNoteError(null);
            }}
          />
        ) : step === 3 ? (
          <SoundStep
            value={{ ...sound, outputLanguage: defaultLanguage }}
            recipientName={recipient}
            titleId={titleId}
            onChange={(next) => {
              setSound(next);
              setError(null);
            }}
          />
        ) : (
          <LyricsStep
            lyrics={draft?.lyrics ?? null}
            recipientName={recipient}
            writing={writing}
            writesLeft={draft?.lyricWritesLeft ?? 0}
            error={lyricError}
            titleId={titleId}
            onWrite={() => {
              if (draft !== null) void writeLyrics(draft);
            }}
          />
        )}

        {showTurnstile ? (
          <TurnstileSlot
            siteKey={catalog?.client.turnstileSiteKey ?? null}
            controller={turnstile}
            language={language}
          />
        ) : null}

        {error === null ? null : (
          <p className={ui["notice"]} role="alert">
            {error}
          </p>
        )}
      </main>
      <PrimaryBar
        label={busy ? t("web.wizard.saving") : primaryLabel}
        onPress={() => void onContinue()}
        disabled={primaryDisabled}
        busy={busy}
        aside={priceAside}
      />
    </>
  );
}
