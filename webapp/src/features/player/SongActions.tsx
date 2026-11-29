import { useState } from "react";

import type { Order } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";

import styles from "./Player.module.css";
import { useTelegramSend } from "./useTelegramSend";

/** A signed `/m/` path made absolute: Telegram's download and story calls need a full URL. */
export function absoluteUrl(path: string, origin: string = window.location.origin): string {
  return new URL(path, origin).href;
}

/** "Dilnoza-uchun.mp3" (MA-7): the name kept to letters and digits, the rest dashes. */
export function songFileName(
  t: (key: string, params?: Readonly<Record<string, string>>) => string,
  name: string | null,
): string {
  const safe = (name ?? "")
    .normalize("NFC")
    .replace(/[^\p{L}\p{N}]+/gu, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 40);
  const base = safe === "" ? t("web.player.file_name_noname") : t("web.player.file_name", { name: safe });
  return `${base}.mp3`;
}

export interface SongActionsProps {
  readonly order: Order;
  /** Open the owner's share sheet; `notice` explains why it opened by itself. */
  readonly onOpenSheet: (notice: string | null) => void;
}

/**
 * MA-7's action row — Send, Story, Download, Link — each one shown only where the surface
 * can do it (platform/types.ts): in the Mini App `shareMessage`, `shareToStory` (when the
 * order has a 9:16 card) and `downloadFile`; on the website the `<a download>` and the share
 * sheet, whose Web Share button is the web's "send".
 */
export function SongActions({ order, onOpenSheet }: SongActionsProps) {
  const { t, platform, catalog } = useApp();
  const { busy, send } = useTelegramSend(order.id);
  const [message, setMessage] = useState<string | null>(null);
  const song = order.media.song;
  const story = order.media.storyCard;
  if (song === undefined) return null;

  const onSend = async () => {
    setMessage(null);
    const outcome = await send();
    if (outcome === "needs_link") onOpenSheet(t("web.player.send_needs_link"));
    else if (outcome === "failed") setMessage(t("web.player.send_failed"));
    else if (outcome === "sent") setMessage(t("web.player.sent"));
  };

  const onDownload = async () => {
    setMessage(null);
    const accepted = await platform.downloadFile({
      url: absoluteUrl(song.downloadUrl),
      fileName: songFileName(t, order.recipientName),
    });
    if (accepted) platform.haptic("impact");
  };

  return (
    <>
      <div className={styles["actions"]}>
        {platform.canShareMessage() ? (
          <button
            type="button"
            className={ui["secondary"]}
            disabled={busy}
            aria-busy={busy}
            onClick={() => void onSend()}
          >
            {t("web.player.send")}
          </button>
        ) : null}
        {story !== undefined && platform.canShareToStory() ? (
          <button
            type="button"
            className={ui["secondary"]}
            onClick={() =>
              platform.shareToStory({
                mediaUrl: absoluteUrl(story.url),
                text: t("web.player.story_caption", {
                  bot: catalog?.client.telegramBotUsername ?? "bayram_uzbot",
                }),
              })
            }
          >
            {t("web.player.story")}
          </button>
        ) : null}
        {platform.canDownloadFile() ? (
          <button type="button" className={ui["secondary"]} onClick={() => void onDownload()}>
            {t("web.player.download")}
          </button>
        ) : (
          <a className={ui["secondary"]} href={song.downloadUrl} download>
            {t("web.player.download")}
          </a>
        )}
        <button type="button" className={ui["secondary"]} onClick={() => onOpenSheet(null)}>
          {t("web.player.share")}
        </button>
      </div>
      <p className={ui["muted"]} role="status">
        {message ?? ""}
      </p>
    </>
  );
}
