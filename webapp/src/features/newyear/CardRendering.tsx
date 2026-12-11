import { useEffect, useRef } from "react";

import type { NewYearRender } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import styles from "./NewYearCards.module.css";

/** §6.3: poll every 1.5 s for up to 120 s. */
export const POLL_INTERVAL_MS = 1500;
export const POLL_TIMEOUT_MS = 120_000;

export interface CardRenderingProps {
  readonly id: string;
  readonly onDone: (render: NewYearRender) => void;
  /** The server said `failed`, or forgot the card (404). */
  readonly onFailed: (failure: string | null) => void;
  readonly onTimeout: () => void;
  readonly onBack: () => void;
}

/**
 * The spinner while the worker renders. The status route is a single indexed read, so a
 * transient error (offline, 5xx) just waits for the next tick; only a 404 ends the wait early.
 */
export function CardRendering({ id, onDone, onFailed, onTimeout, onBack }: CardRenderingProps) {
  const { t, api } = useApp();
  const handlers = useRef({ onDone, onFailed, onTimeout });
  handlers.current = { onDone, onFailed, onTimeout };
  useBackAction(onBack);

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let waited = 0;
    const tick = async () => {
      const result = await api.getNewYearCard(id);
      if (!live) return;
      if (result.ok) {
        const render = result.data;
        if (render.status === "done" && render.media != null) {
          handlers.current.onDone(render);
          return;
        }
        if (render.status === "failed") {
          handlers.current.onFailed(render.failure);
          return;
        }
      } else if (result.status === 404) {
        handlers.current.onFailed(null);
        return;
      }
      if (waited >= POLL_TIMEOUT_MS) {
        handlers.current.onTimeout();
        return;
      }
      waited += POLL_INTERVAL_MS;
      timer = setTimeout(() => void tick(), POLL_INTERVAL_MS);
    };
    void tick();
    return () => {
      live = false;
      if (timer !== null) clearTimeout(timer);
    };
  }, [api, id]);

  return (
    <section className={styles["rendering"]} aria-labelledby="newyear-rendering-title" aria-busy="true">
      <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />
      <h1 id="newyear-rendering-title" className={styles["title"]}>
        {t("web.newyear.rendering.title")}
      </h1>
      <p className={ui["muted"]}>{t("web.newyear.rendering.body")}</p>
    </section>
  );
}
