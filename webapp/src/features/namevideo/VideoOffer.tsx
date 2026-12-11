import { useState } from "react";

import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { checkoutUrlStore } from "@/app/storage";
import { PrimaryBar } from "@/components/PrimaryBar";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import type { NameVideoOffer } from "./namevideo";

export interface VideoOfferProps {
  readonly offer: NameVideoOffer;
  /** The payment is open (Mini App), was already paid, or was settled in dev: wait for it. */
  readonly onPaying: (purchaseId: string) => void;
  readonly onExpired: () => void;
  readonly onBack: () => void;
}

/**
 * NEW_YEAR_NAME_VIDEO_SPEC §10.6: today's free video is used, so the request was kept as an
 * offer. "Next video: 5 000 soʻm" and one pay button — Rahmat, the web's only rail (D30), with
 * the song checkout's own hand-off: the website leaves for the payment page and comes back to
 * `/o/<ref>`, the Mini App opens it over itself and waits here.
 */
export function VideoOffer({ offer, onPaying, onExpired, onBack }: VideoOfferProps) {
  const { t, api, platform } = useApp();
  const [paying, setPaying] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useBackAction(onBack);
  const price = t("web.common.price", { price: offer.amount });

  const pay = async () => {
    if (paying) return;
    setPaying(true);
    setError(null);
    const result = await api.payNameVideo(offer.purchaseId);
    if (!result.ok) {
      setPaying(false);
      platform.haptic("error");
      if (result.code === "video_offer_expired") {
        onExpired();
        return;
      }
      setError(result.code === "checkout_paused" ? t("web.checkout.paused") : describeFailure(t, result));
      return;
    }
    const payment = result.data;
    if (payment.checkoutUrl === null || payment.devPaid === true) {
      onPaying(offer.purchaseId);
      return;
    }
    if (payment.intentRef !== undefined) checkoutUrlStore.set(payment.intentRef, payment.checkoutUrl);
    platform.openExternal(payment.checkoutUrl);
    if (platform.staysOpenAfterExternal()) onPaying(offer.purchaseId);
  };

  return (
    <section className={ui["stack"]} aria-labelledby="namevideo-offer-title">
      <h1 id="namevideo-offer-title">{t("web.namevideo.offer.title")}</h1>
      <p>{t("web.namevideo.offer.body", { price })}</p>
      {offer.resetsAt === null ? null : (
        <p className={ui["muted"]}>{t("web.namevideo.offer.free_again", { time: offer.resetsAt })}</p>
      )}
      {error === null ? null : (
        <p className={ui["notice"]} role="alert">
          {error}
        </p>
      )}
      <button type="button" className={ui["link"]} onClick={onBack}>
        {t("web.namevideo.form.back")}
      </button>
      <PrimaryBar label={t("web.namevideo.offer.pay", { price })} onPress={() => void pay()} busy={paying} />
    </section>
  );
}
