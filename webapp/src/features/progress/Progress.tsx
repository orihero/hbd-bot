import { useEffect, useReducer } from "react";

import { followOrderEvents } from "@/api/events";
import type { EndFrame, Order, ProgressFrame } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { GENRE_EMOJI, OCCASION_EMOJI, genreLabel } from "@/app/labels";
import { Link, PATHS } from "@/app/router";
import { ExternalLink } from "@/components/ExternalLink";
import ui from "@/components/ui.module.css";
import { DEFAULT_BOT_USERNAME, botAppStartUrl } from "@/seo/registry";

import styles from "./Progress.module.css";

/** What the screen shows. It only ever moves forward (MA-6: "never moves backwards"). */
export interface ProgressView {
  readonly percent: number;
  readonly stepIndex: number;
  readonly stage: string | null;
  readonly attempt: number;
  readonly outcome: "running" | "delivered" | "failed" | "timed_out";
  readonly interrupted: boolean;
}

export const INITIAL_PROGRESS: ProgressView = {
  percent: 0,
  stepIndex: -1,
  stage: null,
  attempt: 1,
  outcome: "running",
  interrupted: false,
};

type ProgressAction =
  | { readonly type: "progress"; readonly frame: ProgressFrame }
  | { readonly type: "end"; readonly frame: EndFrame }
  | { readonly type: "interrupted" }
  | { readonly type: "open" };

export function progressReducer(view: ProgressView, action: ProgressAction): ProgressView {
  switch (action.type) {
    case "progress": {
      const { frame } = action;
      const attempt = Math.max(view.attempt, frame.attempt ?? 1);
      const index = frame.stepIndex ?? view.stepIndex;
      const percent = Math.max(view.percent, Math.round((frame.progress ?? 0) * 100));
      // A replay of an earlier stage (a reconnect, a retried attempt) keeps the later headline.
      const isForward = index >= view.stepIndex;
      return {
        ...view,
        percent: Math.min(percent, 99),
        stepIndex: Math.max(index, view.stepIndex),
        stage: isForward && frame.stage !== null ? frame.stage : view.stage,
        attempt,
        outcome: view.outcome === "timed_out" ? "running" : view.outcome,
        interrupted: false,
      };
    }
    case "end": {
      const { reason, final } = action.frame;
      if (reason === "delivered") return { ...view, percent: 100, outcome: "delivered" };
      if (!final) return { ...view, outcome: "timed_out" };
      return { ...view, outcome: reason === "timed_out" ? "timed_out" : "failed" };
    }
    case "interrupted":
      return { ...view, interrupted: true };
    case "open":
      return { ...view, interrupted: false };
  }
}

export interface ProgressProps {
  readonly order: Order;
  /** The song is ready: show the player. */
  readonly onDelivered: () => void;
}

/** The level meter: three rounded bars in the logo's 3:5:4 rhythm, filling as stages pass. */
function LevelMeter({ percent }: { readonly percent: number }) {
  const bars = [22, 36, 29];
  return (
    <svg className={styles["meter"]} viewBox="0 0 60 44" aria-hidden="true">
      {bars.map((height, index) => {
        const threshold = ((index + 1) / bars.length) * 100;
        const lit = percent >= threshold - 100 / bars.length / 2;
        return (
          <rect
            key={height}
            x={6 + index * 18}
            y={40 - height}
            width={9}
            height={height}
            rx={4.5}
            className={lit ? styles["barLit"] : styles["bar"]}
          />
        );
      })}
    </svg>
  );
}

/**
 * MA-6 on the web (W-2 "progress at /o/<ref>"): the stage headline from the order's SSE stream
 * (`GET /api/orders/{id}/events`), the percentage, the quote-back and "you can close this
 * page". The stream replays from `Last-Event-ID` on its own, so a reconnect loses nothing.
 */
export function Progress({ order, onDelivered }: ProgressProps) {
  const { t, eventSource, catalog, platform, homePath, language } = useApp();
  const [view, dispatch] = useReducer(progressReducer, INITIAL_PROGRESS);

  // MA-6: a stray vertical swipe must not close the Mini App mid-render (MOCKUP_SPEC §A).
  useEffect(() => {
    platform.setVerticalSwipes(false);
    return () => platform.setVerticalSwipes(true);
  }, [platform]);

  useEffect(
    () =>
      followOrderEvents(
        order.eventsPath,
        {
          onProgress: (frame) => dispatch({ type: "progress", frame }),
          onEnd: (frame) => dispatch({ type: "end", frame }),
          onInterrupted: () => dispatch({ type: "interrupted" }),
          onOpen: () => dispatch({ type: "open" }),
        },
        eventSource,
      ),
    [order.eventsPath, eventSource],
  );

  useEffect(() => {
    if (view.outcome === "delivered") {
      platform.haptic("success");
      onDelivered();
    } else if (view.outcome === "failed") {
      platform.haptic("error");
    }
  }, [view.outcome, onDelivered, platform]);

  const name = order.recipientName;
  let headline: string;
  if (view.outcome === "failed") headline = t("web.progress.failed");
  else if (view.outcome === "delivered") headline = t("web.progress.done");
  else if (view.stage === null) headline = t("web.order.starting");
  else headline = t(`web.progress.${view.stage}`);
  if (view.outcome === "running" && view.attempt > 1) {
    headline = `${headline} ${t("web.progress.retrying_suffix", { attempt: view.attempt })}`;
  }

  const quote = [
    name === null ? null : `${OCCASION_EMOJI[order.occasion] ?? "🎵"} ${t("web.progress.for_name", { name })}`,
    `${GENRE_EMOJI[order.genre] ?? "🎵"} ${genreLabel(t, order.genre)}`,
  ]
    .filter((part) => part !== null)
    .join(" · ");

  return (
    <section className={styles["progress"]} aria-labelledby="progress-headline">
      <h1 className="visually-hidden">{t("web.progress.title")}</h1>
      <div className={styles["dial"]}>
        <LevelMeter percent={view.percent} />
        <div
          className={styles["percent"]}
          role="progressbar"
          aria-label={t("web.progress.bar_label")}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={view.percent}
        >
          {t("web.progress.percent", { percent: view.percent })}
        </div>
      </div>
      <p id="progress-headline" className={styles["headline"]} role="status" aria-live="polite">
        {headline}
      </p>
      <p className={styles["quote"]}>{quote}</p>
      {view.outcome === "failed" ? (
        <div className={ui["stack"]}>
          <Link to={PATHS.newSong} className={ui["primary"]}>
            {t("web.progress.start_over")}
          </Link>
          <ExternalLink
            className={ui["secondary"]}
            href={botAppStartUrl(catalog?.client.telegramBotUsername ?? DEFAULT_BOT_USERNAME, "progress", language)}
            rel="noopener"
          >
            {t("web.common.help")}
          </ExternalLink>
        </div>
      ) : (
        <>
          {view.outcome === "timed_out" ? (
            <p className={ui["notice"]} role="alert">
              {t("web.progress.timed_out")}
            </p>
          ) : null}
          {view.interrupted ? <p className={ui["muted"]}>{t("web.progress.reconnecting")}</p> : null}
          <p className={styles["hint"]}>{t("web.progress.leave_hint")}</p>
          <Link to={homePath} className={ui["secondary"]}>
            {t("web.progress.home")}
          </Link>
        </>
      )}
    </section>
  );
}
