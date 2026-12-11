import { useEffect, useRef, useState } from "react";

import { fetchMediaBlob } from "@/api/bayram";
import type { NewYearRender } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { PATHS } from "@/app/router";
import { ExternalLink } from "@/components/ExternalLink";
import { PrimaryBar } from "@/components/PrimaryBar";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { absoluteUrl } from "@/features/player/SongActions";

import styles from "./NewYearCards.module.css";

/** `CARD_STEM` on the server (§5.7): never the recipient's name. */
export const CARD_FILE_STEM = "bayram-yangi-yil";
/** After "send to my chat", how often and how many times to look for the delivery outcome. */
export const DELIVERY_POLL_MS = 3000;
export const DELIVERY_POLLS = 10;
/** `delivery.error` codes that mean the user has to open the bot and press Start (§5.5). */
const OPEN_BOT_ERRORS = new Set(["blocked", "chat_not_found"]);

export interface CardResultProps {
  readonly render: NewYearRender;
  readonly onAnother: () => void;
}

type Media = NonNullable<NewYearRender["media"]>;

/** The finished card: the looping video, download, share (web) or send-to-chat (Mini App). */
export function CardResult({ render, onAnother }: CardResultProps) {
  const { t, platform, api } = useApp();
  const [message, setMessage] = useState<string | null>(null);
  const [fallback, setFallback] = useState(false);
  const [sending, setSending] = useState(false);
  const [deliveryError, setDeliveryError] = useState<string | null>(render.delivery.error);
  const live = useRef(true);
  useBackAction(onAnother);

  useEffect(() => {
    platform.haptic("success");
  }, [platform]);

  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);

  const media: Media | null | undefined = render.media;
  if (media === null || media === undefined) return null;
  const telegram = platform.kind === "telegram";
  const siteLink = absoluteUrl(PATHS.newyear);
  const shareText = t("web.newyear.section.title");

  const download = async (url: string, fileName: string) => {
    setMessage(null);
    const accepted = await platform.downloadFile({ url: absoluteUrl(url), fileName });
    if (accepted) platform.haptic("impact");
  };

  const share = async () => {
    setMessage(null);
    const nav = navigator as Partial<Navigator>;
    const blob = await fetchMediaBlob(media.video.url);
    if (blob !== null) {
      const file = new File([blob], `${CARD_FILE_STEM}.mp4`, { type: media.video.mime });
      if (nav.canShare?.({ files: [file] }) === true && typeof nav.share === "function") {
        try {
          await nav.share({ files: [file], title: shareText });
          return;
        } catch {
          // A cancelled sheet or a refused share falls back to the links.
        }
      }
    }
    setFallback(true);
  };

  const watchDelivery = (polls: number) => {
    if (polls <= 0) return;
    setTimeout(() => {
      if (!live.current) return;
      void api.getNewYearCard(render.id).then((result) => {
        if (!live.current) return;
        if (!result.ok) return;
        const { deliveredAt, error } = result.data.delivery;
        if (error !== null) setDeliveryError(error);
        else if (deliveredAt === null) watchDelivery(polls - 1);
      });
    }, DELIVERY_POLL_MS);
  };

  const sendToChat = async () => {
    setMessage(null);
    setDeliveryError(null);
    setSending(true);
    const result = await api.sendNewYearCardToChat(render.id);
    if (!live.current) return;
    setSending(false);
    if (result.ok) {
      setMessage(t("web.newyear.result.sent_to_chat"));
      watchDelivery(DELIVERY_POLLS);
    } else {
      setMessage(describeFailure(t, result));
    }
  };

  const downloadButton = (url: string, fileName: string, label: string) =>
    platform.canDownloadFile() ? (
      <button type="button" className={ui["secondary"]} onClick={() => void download(url, fileName)}>
        {label}
      </button>
    ) : (
      <a className={ui["secondary"]} href={url} download={fileName}>
        {label}
      </a>
    );

  const canFileShare = typeof (navigator as Partial<Navigator>).canShare === "function";
  const showLinks = !telegram && (fallback || !canFileShare);

  return (
    <section className={styles["result"]} aria-labelledby="newyear-result-title">
      <h1 id="newyear-result-title" className={styles["title"]}>
        {t("web.newyear.result.title")}
      </h1>
      <span className={styles["frame"]}>
        <video
          className={styles["media"]}
          src={media.video.url}
          poster={media.still.url}
          controls
          autoPlay
          muted
          loop
          playsInline
          data-testid="newyear-result-video"
        />
      </span>
      <div className={styles["actions"]}>
        {downloadButton(media.video.downloadUrl, `${CARD_FILE_STEM}.mp4`, t("web.newyear.result.download_video"))}
        {downloadButton(media.still.downloadUrl, `${CARD_FILE_STEM}.jpg`, t("web.newyear.result.download_image"))}
        {telegram ? (
          <button
            type="button"
            className={ui["secondary"]}
            disabled={sending}
            aria-busy={sending}
            onClick={() => void sendToChat()}
          >
            {t("web.newyear.result.send_to_chat")}
          </button>
        ) : showLinks ? (
          <>
            <ExternalLink
              className={ui["secondary"]}
              href={`https://wa.me/?text=${encodeURIComponent(`${shareText} ${siteLink}`)}`}
              rel="noopener"
              target="_blank"
            >
              WhatsApp
            </ExternalLink>
            <ExternalLink
              className={ui["secondary"]}
              href={`https://t.me/share/url?url=${encodeURIComponent(siteLink)}&text=${encodeURIComponent(shareText)}`}
              rel="noopener"
              target="_blank"
            >
              Telegram
            </ExternalLink>
          </>
        ) : (
          <button type="button" className={ui["secondary"]} onClick={() => void share()}>
            {t("web.newyear.result.share")}
          </button>
        )}
      </div>
      {deliveryError !== null && OPEN_BOT_ERRORS.has(deliveryError) ? (
        <p className={ui["notice"]} role="alert">
          {t("web.newyear.result.open_bot")}
        </p>
      ) : null}
      <p className={ui["muted"]} role="status">
        {message ?? ""}
      </p>
      <PrimaryBar label={t("web.newyear.result.another")} onPress={onAnother} />
    </section>
  );
}
