import { useEffect, useRef } from "react";

import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

/** How often the page asks about a paid-extra purchase while the payment lands. */
export const PURCHASE_POLL_MS = 3_000;

export interface VideoPayingProps {
  readonly purchaseId: string;
  /** The payment landed and its video started: follow the render. */
  readonly onStarted: (videoId: string) => void;
  /** Paid, but this video could not be made: the payment is kept for the next one. */
  readonly onCredit: () => void;
  readonly onExpired: () => void;
  readonly onMissing: () => void;
  readonly onBack: () => void;
  readonly pollMs?: number;
}

/**
 * NEW_YEAR_NAME_VIDEO_SPEC §10.6: wait for a paid-extra purchase. Polls
 * `GET /api/namevideo/purchases/{id}` and never trusts the URL: `used` with a video → the
 * render; `credit` → the payment is kept; `expired` → the offer lapsed unpaid. A transient
 * error just waits for the next tick, and coming back from the payment page asks at once.
 */
export function VideoPaying({
  purchaseId,
  onStarted,
  onCredit,
  onExpired,
  onMissing,
  onBack,
  pollMs = PURCHASE_POLL_MS,
}: VideoPayingProps) {
  const { t, api, platform } = useApp();
  const handlers = useRef({ onStarted, onCredit, onExpired, onMissing });
  handlers.current = { onStarted, onCredit, onExpired, onMissing };
  useBackAction(onBack);

  useEffect(() => {
    let live = true;
    let done = false;
    let inFlight = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      if (inFlight || done) return;
      inFlight = true;
      clearTimeout(timer);
      const result = await api.getNameVideoPurchase(purchaseId);
      inFlight = false;
      if (!live) return;
      if (!result.ok) {
        if (result.status === 404) {
          done = true;
          handlers.current.onMissing();
          return;
        }
        timer = setTimeout(() => void tick(), pollMs * 2);
        return;
      }
      const purchase = result.data;
      if (purchase.state === "used" && purchase.videoId !== null) {
        done = true;
        platform.haptic("success");
        handlers.current.onStarted(purchase.videoId);
        return;
      }
      if (purchase.state === "credit") {
        done = true;
        handlers.current.onCredit();
        return;
      }
      if (purchase.state === "expired") {
        done = true;
        handlers.current.onExpired();
        return;
      }
      timer = setTimeout(() => void tick(), pollMs);
    };
    void tick();
    const stopResume = platform.onResume(() => void tick());
    return () => {
      live = false;
      stopResume();
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [api, purchaseId, pollMs, platform]);

  return (
    <section className={ui["stack"]} aria-live="polite">
      <h1>{t("web.namevideo.paying.title")}</h1>
      <div className={ui["row"]}>
        <span className={ui["spinner"]} aria-hidden="true" />
        <span>{t("web.namevideo.paying.body")}</span>
      </div>
      <button type="button" className={ui["link"]} onClick={onBack}>
        {t("web.namevideo.form.back")}
      </button>
    </section>
  );
}
