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
/** A required answer the customer pressed past: outlined in red, shaken, explained. */
export type MissingPart = "occasion" | "name" | "genre" | "voice";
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
  const { t, api, catalog, session, language, platform, homePath } = useApp();
  const { search } = useLocation();
  const requested = stepFromSearch(search);
  // `?new=1` (PATHS.newSong), or a landing seed: a new song, so the last one's answers are dropped.
  const fresh = useRef(search.get("new") === "1" || seed !== null).current;
  const { draft, status, save, reload, accept } = useDraft(api, { fresh });
  // Drop `new=1` from the address once used, so a reload resumes this draft, not a blank one.
  const isNewLink = search.get("new") === "1";
  useEffect(() => {
    if (isNewLink) navigate(PATHS.wizardStep(requested), { replace: true });
  }, [isNewLink, requested]);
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
  const [missing, setMissing] = useState<ReadonlySet<MissingPart>>(() => new Set());
  // Bumped on every press that found something missing: re-shakes and re-focuses it.
  const [attempt, setAttempt] = useState(0);
  const flagMissing = useCallback((parts: readonly MissingPart[]) => {
    setMissing(new Set(parts));
    setAttempt((n) => n + 1);
  }, []);
  const answered = useCallback((part: MissingPart) => {
    setMissing((prev) => {
      if (!prev.has(part)) return prev;
      const next = new Set(prev);
      next.delete(part);
      return next;
    });
  }, []);
  // Bring the first missing part into view and put the keyboard on it.
  useEffect(() => {
    if (attempt === 0) return;
    const first = document.querySelector<HTMLElement>('[data-missing="true"]');
    if (first === null) return;
    if (typeof first.scrollIntoView === "function") first.scrollIntoView({ block: "center", behavior: "smooth" });
    const target = first.matches("input, textarea, button") ? first : first.querySelector<HTMLElement>("button, input");
    target?.focus({ preventScroll: true });
  }, [attempt]);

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

  // A step change is navigated to from an effect, once the draft the save returned has been
  // committed. Navigating straight after `await save()` re-rendered the router with the OLD
  // draft still in state: the new step read as "ahead of the draft", the guard above sent it
  // back, and every step needed a second press (owner report, 2026-12-02).
  const [pendingStep, setPendingStep] = useState<{
    readonly step: WizardStepNumber;
    readonly replace: boolean;
  } | null>(null);
  useEffect(() => {
    if (pendingStep === null) return;
    setPendingStep(null);
    navigate(PATHS.wizardStep(pendingStep.step), { replace: pendingStep.replace });
  }, [pendingStep]);

  const goTo = useCallback((next: WizardStepNumber) => {
    setError(null);
    setMissing(new Set());
    setPendingStep({ step: next, replace: false });
  }, []);

  // Telegram's BackButton (M2) walks the steps; on the web the browser's Back does.
  useEffect(() => {
    if (!platform.rendersPrimaryActionNatively()) return;
    // Step 1 goes back to the Mini App's home (MA-1); later steps walk the history.
    platform.setBackAction(step === 1 ? () => navigate(homePath) : () => window.history.back());
    return () => platform.setBackAction(null);
  }, [platform, step, homePath]);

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

  // The landing's two answers (or MA-1's tile): one create, then the furthest step they reach,
  // through the same committed-draft navigation as goTo. An occasion hub's seed also carries
  // the first words of the note ("Yangi yil."); that one stops on step 2, where the note is,
  // so the reader sees it and adds to it (SEO_AND_LLM_SEO_RESEARCH §6.1).
  const seeded = useRef(false);
  const setSeedStep = useCallback(
    (step: WizardStepNumber) => setPendingStep({ step, replace: true }),
    [],
  );
  useEffect(() => {
    if (seed === null || seeded.current || status !== "ready") return;
    seeded.current = true;
    onSeedUsed?.();
    const note = seed.note === undefined ? {} : { note: seed.note };
    // A page about the song's language (/ru/pesnya-na-uzbekskom) pre-picks it for step 3.
    const song = seed.outputLanguage === undefined ? {} : { outputLanguage: seed.outputLanguage };
    const stopAtNote = seed.note !== undefined;
    const answers: DraftAnswers =
      seed.recipientName === ""
        ? { occasion: seed.occasion, ...note, ...song, uiLanguage: language, step: "name" }
        : {
            occasion: seed.occasion,
            recipientName: seed.recipientName,
            ...note,
            ...song,
            uiLanguage: language,
            step: stopAtNote ? "name" : "genre",
          };
    void persist(answers).then((saved) => {
      if (saved === null && seed.recipientName !== "") {
        // The name was refused: keep what was typed, on the step that explains why.
        setOccasion(seed.occasion);
        setName(seed.recipientName);
        keptName.current = seed.recipientName;
        void save({ occasion: seed.occasion, ...note, ...song, uiLanguage: language, step: "name" }).then((made) => {
          setSeedStep(made.ok ? 2 : 1);
        });
        return;
      }
      setSeedStep(saved === null ? 1 : stopAtNote || furthestStep(saved) === 2 ? 2 : 3);
    });
  }, [seed, status, persist, save, language, onSeedUsed, setSeedStep]);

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
          flagMissing(["occasion"]);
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
          flagMissing(["name"]);
          return;
        }
        const saved = await persist({ recipientName: name, note, step: "genre" });
        if (saved !== null) goTo(3);
        return;
      }
      case 3: {
        if (sound.genre === null || sound.vocalGender === null) {
          const parts: MissingPart[] = [];
          if (sound.genre === null) parts.push("genre");
          if (sound.vocalGender === null) parts.push("voice");
          flagMissing(parts);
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
  // Never disabled for a missing answer: a press must say WHAT is missing (flagMissing), not
  // do nothing. Only the lyric step waits — for words being written, or none written yet.
  const primaryDisabled = step === 4 && (writing || draft?.lyrics == null);

  const priceAside =
    step === 4 && catalog !== null ? (
      <>
        <span className={styles["asideLabel"]}>{t("web.common.one_song")}</span>
        {catalog.price.forSale !== false ? (
          <strong className={styles["asidePrice"]}>
            {t("web.common.price", { price: catalog.price.amount })}
          </strong>
        ) : (
          <span className={styles["asideLabel"]}>{t("web.common.off_sale")}</span>
        )}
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
            isMissing={missing.has("occasion")}
            attempt={attempt}
            onChange={(next) => {
              setOccasion(next);
              setError(null);
              answered("occasion");
            }}
          />
        ) : step === 2 ? (
          <RecipientStep
            name={name}
            note={note}
            titleId={titleId}
            nameError={nameError}
            noteError={noteError}
            isNameMissing={missing.has("name")}
            attempt={attempt}
            onName={(next) => {
              setName(next);
              setNameError(null);
              answered("name");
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
            isGenreMissing={missing.has("genre")}
            isVoiceMissing={missing.has("voice")}
            attempt={attempt}
            onChange={(next) => {
              setSound(next);
              setError(null);
              if (next.genre !== null) answered("genre");
              if (next.vocalGender !== null) answered("voice");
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
