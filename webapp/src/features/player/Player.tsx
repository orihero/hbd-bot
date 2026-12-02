import { useCallback, useEffect, useState } from "react";

import type { Order } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { Link, PATHS, navigate } from "@/app/router";
import { Header, ROBOT_LARGE } from "@/components/Header";
import { PrimaryBar } from "@/components/PrimaryBar";
import { SignInButton } from "@/components/SignInButton";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { Progress } from "@/features/progress/Progress";

import { AudioPlayer } from "./AudioPlayer";
import styles from "./Player.module.css";
import { ShareSheet } from "./ShareSheet";
import { SongActions } from "./SongActions";

type Load =
  | { readonly kind: "loading" }
  | { readonly kind: "missing" }
  | { readonly kind: "error"; readonly message: string }
  | { readonly kind: "ready"; readonly order: Order };

const TERMINAL_FAILURES = new Set(["failed", "cancelled"]);

export interface OrderViewProps {
  readonly orderId: string;
}

/**
 * The song's page, `/qoshiq/<orderId>`: the progress view while the studio works (MA-6), then
 * the player (MA-7 on the web — W-2 "result"): cover, title, player, the lyric card, MP3
 * download, the share sheet and "make another".
 */
export function OrderView({ orderId }: OrderViewProps) {
  const { t, api, session } = useApp();
  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [lyricsOpen, setLyricsOpen] = useState(false);
  const [sharing, setSharing] = useState(false);
  const [sheetNotice, setSheetNotice] = useState<string | null>(null);

  const fetchOrder = useCallback(async () => {
    const result = await api.getOrder(orderId);
    if (result.ok) setLoad({ kind: "ready", order: result.data });
    else if (result.status === 404) setLoad({ kind: "missing" });
    else setLoad({ kind: "error", message: describeFailure(t, result) });
  }, [api, orderId, t]);

  useEffect(() => {
    if (session?.isSignedIn !== true) return;
    void fetchOrder();
  }, [fetchOrder, session?.isSignedIn]);

  const refresh = useCallback(() => void fetchOrder(), [fetchOrder]);

  if (session === null || (session.isSignedIn && load.kind === "loading")) {
    return <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />;
  }
  if (!session.isSignedIn) {
    return (
      <div className={ui["stack"]}>
        <p className={ui["notice"]}>{t("web.player.signin_needed")}</p>
        <SignInButton returnPath={PATHS.song(orderId)} />
      </div>
    );
  }
  if (load.kind === "missing") {
    return (
      <p className={ui["notice"]} role="alert">
        {t("web.player.not_found")}
      </p>
    );
  }
  if (load.kind === "error") {
    return (
      <p className={ui["notice"]} role="alert">
        {load.message}
      </p>
    );
  }
  if (load.kind !== "ready") return null;
  const { order } = load;
  if (order.state !== "delivered" || order.media.song === undefined) {
    if (TERMINAL_FAILURES.has(order.state)) {
      return (
        <div className={ui["stack"]}>
          <p className={ui["notice"]} role="alert">
            {t("web.progress.failed")}
          </p>
          <Link to={PATHS.wizardStep(1)} className={ui["primary"]}>
            {t("web.progress.start_over")}
          </Link>
        </div>
      );
    }
    return <Progress order={order} onDelivered={refresh} />;
  }

  const song = order.media.song;
  const card = order.media.lyricCard;
  const name = order.recipientName;
  return (
    <>
      <article className={styles["result"]} aria-labelledby="song-title">
        <img className={styles["cover"]} src={ROBOT_LARGE} alt="" width={280} height={280} />
        <div className={styles["titleBlock"]}>
          <h1 id="song-title" className={ui["title"]}>
            {name === null ? t("web.player.title_noname") : t("web.player.title", { name })}
          </h1>
          <p className={ui["muted"]}>
            {name === null
              ? t("web.player.subtitle_noname")
              : t("web.player.subtitle", { name })}
          </p>
        </div>
        <AudioPlayer src={song.url} durationS={song.durationS ?? null} onStale={refresh} />
        <SongActions
          order={order}
          onOpenSheet={(notice) => {
            setSheetNotice(notice);
            setSharing(true);
          }}
        />
        {card === undefined ? null : (
          <section className={ui["stack"]}>
            <button
              type="button"
              className={ui["secondary"]}
              aria-expanded={lyricsOpen}
              onClick={() => setLyricsOpen((open) => !open)}
            >
              {t("web.player.lyrics_toggle")}
            </button>
            {lyricsOpen ? (
              <img className={styles["card"]} src={card.url} alt={t("web.player.lyrics_alt")} />
            ) : null}
          </section>
        )}
      </article>
      {sharing ? (
        <ShareSheet orderId={order.id} notice={sheetNotice} onClose={() => setSharing(false)} />
      ) : null}
    </>
  );
}

export interface PlayerPageProps {
  readonly orderId: string;
}

/** `/qoshiq/<orderId>` with its header and the "make another" bar. */
export function PlayerPage({ orderId }: PlayerPageProps) {
  const { t } = useApp();
  useBackAction(() => navigate(PATHS.library));
  return (
    <>
      <Header />
      <main id="main" className={ui["page"]}>
        <OrderView orderId={orderId} />
      </main>
      <PrimaryBar label={t("web.player.make_another")} onPress={() => navigate(PATHS.wizardStep(1))} />
    </>
  );
}
