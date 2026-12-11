import { useCallback, useState } from "react";

import { useApp } from "@/app/AppContext";

/**
 * `needs_link`: the owner has not turned the public link on — the prepared message carries
 * that link, and sharing is never turned on behind the owner's back (share.py
 * `prepare_share`), so the screen opens the share sheet instead.
 */
export type SendOutcome = "sent" | "cancelled" | "needs_link" | "failed";

/**
 * MA-7 "📤 Yuborish": ask the server for a Telegram-prepared message carrying the live share
 * link (`POST /api/orders/{id}/share/prepared`, made by the worker's bot), then open
 * Telegram's chat picker with it (`shareMessage`). Mini App only — `platform.canShareMessage()`
 * decides whether a screen offers it at all.
 */
export function useTelegramSend(orderId: string): {
  readonly busy: boolean;
  readonly send: () => Promise<SendOutcome>;
} {
  const { api, platform, language } = useApp();
  const [busy, setBusy] = useState(false);
  const send = useCallback(async (): Promise<SendOutcome> => {
    setBusy(true);
    try {
      const prepared = await api.prepareShareMessage(orderId, language);
      if (!prepared.ok) {
        const noLink =
          prepared.code === "share_unavailable" && prepared.details?.["reason"] === "no_share_link";
        if (!noLink) platform.haptic("error");
        return noLink ? "needs_link" : "failed";
      }
      const sent = await platform.shareMessage(prepared.data.preparedMessageId);
      if (sent) platform.haptic("success");
      return sent ? "sent" : "cancelled";
    } finally {
      setBusy(false);
    }
  }, [api, platform, language, orderId]);
  return { busy, send };
}
