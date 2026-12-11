import { useEffect, useRef } from "react";

import type { NameVideoRender } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import styles from "./NameVideos.module.css";

/**
 * §5.5: poll every 2 s until the row is `done` or `failed`, for at most the catalogue's
 * `maxWaitS` (the worker's job bound plus headroom, 600 s by default). A render that waited
 * for the shared slot is still healthy at 300 s, so the bound is the server's, not a guess.
 */
export const POLL_INTERVAL_MS = 2000;
export const DEFAULT_POLL_TIMEOUT_MS = 600_000;

export interface VideoRenderingProps {
  readonly id: string;
  readonly onDone: (render: NameVideoRender) => void;
  /** The server said `failed` (with its `failure`), or forgot the video (404 → `null`). */
  readonly onFailed: (failure: NameVideoRender["failure"]) => void;
  readonly onTimeout: () => void;
  readonly onBack: () => void;
  /** The catalogue's `maxWaitS` in ms; {@link DEFAULT_POLL_TIMEOUT_MS} when absent. */
  readonly maxWaitMs?: number;
}

/**
 * The spinner while the worker renders. The status route is a single indexed read, so a
 * transient error (offline, 5xx) just waits for the next tick; only a 404 ends the wait early.
 */
export function VideoRendering({
  id,
  onDone,
  onFailed,
  onTimeout,
  onBack,
  maxWaitMs = DEFAULT_POLL_TIMEOUT_MS,
}: VideoRenderingProps) {
  const { t, api } = useApp();
  const handlers = useRef({ onDone, onFailed, onTimeout });
  handlers.current = { onDone, onFailed, onTimeout };
  useBackAction(onBack);

  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    let waited = 0;
    const tick = async () => {
      const result = await api.getNameVideo(id);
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
      if (waited >= maxWaitMs) {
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
  }, [api, id, maxWaitMs]);

  return (
    <section className={styles["rendering"]} aria-labelledby="namevideo-rendering-title" aria-busy="true">
      <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />
      <h1 id="namevideo-rendering-title" className={styles["title"]}>
        {t("web.namevideo.rendering.title")}
      </h1>
      <p className={ui["muted"]}>{t("web.namevideo.rendering.body")}</p>
    </section>
  );
}
