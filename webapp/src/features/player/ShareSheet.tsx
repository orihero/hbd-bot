import { useEffect, useId, useRef, useState } from "react";

import type { ShareLink } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { ExternalLink } from "@/components/ExternalLink";
import ui from "@/components/ui.module.css";

import styles from "./Player.module.css";
import { useTelegramSend } from "./useTelegramSend";

export interface ShareSheetProps {
  readonly orderId: string;
  readonly onClose: () => void;
  /** Why the sheet opened by itself (MA-7 "Send" with no live link yet). */
  readonly notice?: string | null;
}

/**
 * MA-7's share-page sheet, the owner's one place to decide about the public link — the same
 * component on the website and in the Mini App: a public link is OFF until the owner turns
 * the toggle on, the lyrics stay hidden unless chosen, "From" is optional, and the note says
 * the name never shows in the preview. Once on: the URL, copy, a way to send it — Telegram's
 * chat picker (`shareMessage`) in the Mini App, the system share sheet (Web Share API) with
 * WhatsApp/Telegram fallbacks on the web — and "turn off" (WEB_AND_MINI_APP_BUILD_PLAN §4.4
 * part 3, §11).
 */
export function ShareSheet({ orderId, onClose, notice = null }: ShareSheetProps) {
  const { t, api, platform } = useApp();
  const telegram = useTelegramSend(orderId);
  const dialog = useRef<HTMLDialogElement>(null);
  const titleId = useId();
  const fromId = useId();
  const lyricsId = useId();
  const [link, setLink] = useState<ShareLink | null>(null);
  const [loaded, setLoaded] = useState(false);
  const [showLyrics, setShowLyrics] = useState(false);
  const [sender, setSender] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const element = dialog.current;
    if (element !== null && !element.open) {
      if (typeof element.showModal === "function") element.showModal();
      else element.setAttribute("open", "");
    }
  }, []);

  useEffect(() => {
    let live = true;
    void api.getShare(orderId).then((result) => {
      if (!live) return;
      setLoaded(true);
      if (result.ok) {
        setLink(result.data.link);
        setShowLyrics(result.data.link?.showLyrics ?? false);
        setSender(result.data.link?.senderDisplay ?? "");
      } else {
        setError(describeFailure(t, result));
      }
    });
    return () => {
      live = false;
    };
  }, [api, orderId, t]);

  const enable = async () => {
    setBusy(true);
    setError(null);
    const result = await api.enableShare(orderId, {
      showLyrics,
      senderDisplay: sender.trim() === "" ? null : sender.trim(),
    });
    setBusy(false);
    if (result.ok) {
      setLink(result.data.link);
      platform.haptic("selection");
    } else if (result.code === "share_unavailable") setError(t("web.share_sheet.unavailable"));
    else setError(describeFailure(t, result));
  };

  const revoke = async () => {
    setBusy(true);
    setError(null);
    const result = await api.revokeShare(orderId);
    setBusy(false);
    if (result.ok) {
      setLink(null);
      setCopied(false);
    } else {
      setError(describeFailure(t, result));
    }
  };

  const copy = () => {
    if (link === null) return;
    const clipboard = (navigator as Partial<Navigator>).clipboard;
    if (clipboard === undefined) return;
    void clipboard.writeText(link.url).then(
      () => setCopied(true),
      () => setCopied(false),
    );
  };

  const sendInTelegram = async () => {
    setError(null);
    const outcome = await telegram.send();
    if (outcome === "failed" || outcome === "needs_link") setError(t("web.player.send_failed"));
  };

  const shareText = t("web.share.eyebrow");
  const canWebShare = typeof (navigator as Partial<Navigator>).share === "function";
  const send = () => {
    if (link === null || !canWebShare) return;
    navigator.share({ title: shareText, url: link.url }).catch(() => undefined);
  };

  return (
    <dialog
      ref={dialog}
      className={styles["sheet"]}
      aria-labelledby={titleId}
      onClose={onClose}
      onCancel={onClose}
    >
      <div className={styles["sheetHead"]}>
        <h2 id={titleId} className={styles["sheetTitle"]}>
          {t("web.share_sheet.title")}
        </h2>
        <button type="button" className={ui["link"]} onClick={onClose}>
          {t("web.share_sheet.close")}
        </button>
      </div>

      {!loaded ? (
        <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />
      ) : (
        <div className={ui["stack"]}>
          {notice === null || link !== null ? null : <p className={ui["notice"]}>{notice}</p>}
          <button
            type="button"
            className={styles["toggle"]}
            aria-pressed={link !== null}
            disabled={busy}
            aria-busy={busy}
            onClick={() => void (link === null ? enable() : revoke())}
          >
            <span>{t("web.share_sheet.toggle")}</span>
            <span className={styles["switch"]} aria-hidden="true" />
          </button>
          <label className={styles["check"]} htmlFor={lyricsId}>
            <input
              id={lyricsId}
              type="checkbox"
              checked={showLyrics}
              onChange={(event) => setShowLyrics(event.target.checked)}
            />
            {t("web.share_sheet.show_lyrics")}
          </label>
          <div className={ui["field"]}>
            <label htmlFor={fromId} className={ui["label"]}>
              {t("web.share_sheet.from_label")}
            </label>
            <input
              id={fromId}
              className={ui["input"]}
              value={sender}
              maxLength={64}
              autoComplete="nickname"
              placeholder={t("web.share_sheet.from_placeholder")}
              onChange={(event) => setSender(event.target.value)}
            />
          </div>
          <p className={ui["muted"]}>{t("web.share_sheet.note")}</p>

          {link === null ? null : (
            <>
              <button
                type="button"
                className={ui["secondary"]}
                disabled={busy}
                onClick={() => void enable()}
              >
                {t("web.share_sheet.save")}
              </button>
              <output className={styles["url"]}>{link.url}</output>
              <div className={styles["shareActions"]}>
                <button type="button" className={ui["secondary"]} onClick={copy}>
                  {copied ? t("web.share_sheet.copied") : t("web.share_sheet.copy")}
                </button>
                {platform.canShareMessage() ? (
                  <button
                    type="button"
                    className={ui["secondary"]}
                    disabled={telegram.busy}
                    aria-busy={telegram.busy}
                    onClick={() => void sendInTelegram()}
                  >
                    {t("web.player.send")}
                  </button>
                ) : canWebShare ? (
                  <button type="button" className={ui["secondary"]} onClick={send}>
                    {t("web.share_sheet.send")}
                  </button>
                ) : (
                  <>
                    <ExternalLink
                      className={ui["secondary"]}
                      href={`https://wa.me/?text=${encodeURIComponent(`${shareText} ${link.url}`)}`}
                      rel="noopener"
                      target="_blank"
                    >
                      WhatsApp
                    </ExternalLink>
                    <ExternalLink
                      className={ui["secondary"]}
                      href={`https://t.me/share/url?url=${encodeURIComponent(link.url)}&text=${encodeURIComponent(shareText)}`}
                      rel="noopener"
                      target="_blank"
                    >
                      Telegram
                    </ExternalLink>
                  </>
                )}
              </div>
              <p className={ui["muted"]}>
                {t("web.share_sheet.stats", { views: link.views, plays: link.plays })}
              </p>
              <button
                type="button"
                className={ui["danger"]}
                disabled={busy}
                onClick={() => void revoke()}
              >
                {t("web.share_sheet.revoke")}
              </button>
            </>
          )}
          <p className="visually-hidden" role="status">
            {copied ? t("web.share_sheet.copied") : ""}
          </p>
          {error === null ? null : (
            <p className={ui["notice"]} role="alert">
              {error}
            </p>
          )}
        </div>
      )}
    </dialog>
  );
}
