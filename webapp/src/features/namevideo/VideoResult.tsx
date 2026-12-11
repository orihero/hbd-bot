import { useEffect, useRef, useState } from "react";

import { fetchMediaBlob } from "@/api/bayram";
import type { NameVideoRender } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { PATHS } from "@/app/router";
import { ExternalLink } from "@/components/ExternalLink";
import { PrimaryBar } from "@/components/PrimaryBar";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { absoluteUrl } from "@/features/player/SongActions";

import styles from "./NameVideos.module.css";

/** `NAMEVIDEO_STEM` on the server (§5.7): never the recipient's name. */
export const VIDEO_FILE_STEM = "bayram-yangi-yil-tabrik";
/** After "send to my chat", how often and how many times to look for the delivery outcome. */
export const DELIVERY_POLL_MS = 3000;
export const DELIVERY_POLLS = 10;
/** `delivery.error` codes that mean the user has to open the bot and press Start (§5.6). */
const OPEN_BOT_ERRORS = new Set(["blocked", "chat_not_found"]);
/** Telegram's story caption limit for a non-Premium account. */
const STORY_TEXT_MAX = 200;

export interface VideoResultProps {
  readonly render: NameVideoRender;
  readonly onAnother: () => void;
}

type Media = NonNullable<NameVideoRender["media"]>;

/**
 * The finished video (§6.5) with its controls and sound — no muted autoplay, the point is the
 * voice — then download, share (web: the file, else links to the page, never the signed URL),
 * and in the Mini App "send to my chat" and Share to Story.
 */
export function VideoResult({ render, onAnother }: VideoResultProps) {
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
  const siteLink = absoluteUrl(PATHS.namevideo);
  const shareText = t("web.namevideo.section.title");
  const fileName = `${VIDEO_FILE_STEM}.mp4`;

  const download = async () => {
    setMessage(null);
    const accepted = await platform.downloadFile({ url: absoluteUrl(media.video.downloadUrl), fileName });
    if (accepted) platform.haptic("impact");
  };

  const share = async () => {
    setMessage(null);
    const nav = navigator as Partial<Navigator>;
    const blob = await fetchMediaBlob(media.video.url);
    if (blob !== null) {
      const file = new File([blob], fileName, { type: media.video.mime });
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
      void api.getNameVideo(render.id).then((result) => {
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
    const result = await api.sendNameVideoToChat(render.id);
    if (!live.current) return;
    setSending(false);
    if (result.ok) {
      platform.haptic("success");
      setMessage(t("web.namevideo.result.sent_to_chat"));
      watchDelivery(DELIVERY_POLLS);
    } else {
      platform.haptic("error");
      setMessage(describeFailure(t, result));
    }
  };

  const story = () => {
    platform.haptic("impact");
    platform.shareToStory({
      mediaUrl: absoluteUrl(media.video.url),
      text: shareText.slice(0, STORY_TEXT_MAX),
    });
  };

  const canFileShare = typeof (navigator as Partial<Navigator>).canShare === "function";
  const showLinks = !telegram && (fallback || !canFileShare);

  return (
    <section className={styles["result"]} aria-labelledby="namevideo-result-title">
      <h1 id="namevideo-result-title" className={styles["title"]}>
        {t("web.namevideo.result.title")}
      </h1>
      <span className={styles["frame"]}>
        <video
          className={styles["media"]}
          src={media.video.url}
          poster={media.poster.url}
          controls
          playsInline
          preload="metadata"
          data-testid="namevideo-result-video"
        />
      </span>
      <div className={styles["actions"]}>
        {platform.canDownloadFile() ? (
          <button type="button" className={ui["secondary"]} onClick={() => void download()}>
            {t("web.namevideo.result.download")}
          </button>
        ) : (
          <a className={ui["secondary"]} href={media.video.downloadUrl} download={fileName}>
            {t("web.namevideo.result.download")}
          </a>
        )}
        {telegram ? (
          <>
            <button
              type="button"
              className={ui["secondary"]}
              disabled={sending}
              aria-busy={sending}
              onClick={() => void sendToChat()}
            >
              {t("web.namevideo.result.send_to_chat")}
            </button>
            {platform.canShareToStory() ? (
              <button type="button" className={ui["secondary"]} onClick={story}>
                {t("web.namevideo.result.story")}
              </button>
            ) : null}
          </>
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
            {t("web.namevideo.result.share")}
          </button>
        )}
      </div>
      {deliveryError !== null && OPEN_BOT_ERRORS.has(deliveryError) ? (
        <p className={ui["notice"]} role="alert">
          {t("web.namevideo.result.open_bot")}
        </p>
      ) : null}
      <p className={ui["muted"]} role="status">
        {message ?? ""}
      </p>
      <PrimaryBar label={t("web.namevideo.result.another")} onPress={onAnother} />
    </section>
  );
}
