import { useCallback, useEffect, useId, useState } from "react";

import type { Order } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { GENRE_EMOJI, OCCASION_EMOJI, formatTime } from "@/app/labels";
import { Link, PATHS, navigate } from "@/app/router";
import { Header, ROBOT_SMALL } from "@/components/Header";
import { PrimaryBar } from "@/components/PrimaryBar";
import { SignInButton } from "@/components/SignInButton";
import { SiteFooter } from "@/components/SiteFooter";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import styles from "./Library.module.css";

export type LibraryFilter = "all" | "ready" | "progress";
const FILTERS: readonly LibraryFilter[] = ["all", "ready", "progress"];
const FAILED_STATES = new Set(["failed", "cancelled"]);

type Status = "ready" | "studio" | "failed";

export function statusOf(order: Order): Status {
  if (order.state === "delivered") return "ready";
  if (FAILED_STATES.has(order.state)) return "failed";
  return "studio";
}

export function matchesFilter(order: Order, filter: LibraryFilter): boolean {
  if (filter === "all") return true;
  return filter === "ready" ? statusOf(order) === "ready" : statusOf(order) === "studio";
}

/**
 * MA-8 on the web, `/qoshiqlarim`: every paid-for song of the signed-in account, newest first,
 * with a status pill (Tayyor · Studiyada · Bekor qilingan) and a filter. Drafts awaiting
 * payment are not listed yet: the library API lists orders only.
 */
export function Library() {
  const { t, api, session, language, homePath } = useApp();
  const titleId = useId();
  const [orders, setOrders] = useState<readonly Order[] | null>(null);
  const [next, setNext] = useState<string | null>(null);
  const [filter, setFilter] = useState<LibraryFilter>("all");
  const [error, setError] = useState<string | null>(null);
  const signedIn = session?.isSignedIn === true;
  useBackAction(() => navigate(homePath));

  const loadPage = useCallback(
    async (before?: string) => {
      const result = await api.listOrders(before);
      if (!result.ok) {
        setError(describeFailure(t, result));
        return;
      }
      setError(null);
      setOrders((previous) =>
        before === undefined ? result.data.orders : [...(previous ?? []), ...result.data.orders],
      );
      // A short page is the last one; the server caps a page at 50.
      setNext(result.data.orders.length >= 50 ? result.data.next : null);
    },
    [api, t],
  );

  useEffect(() => {
    if (signedIn) void loadPage();
  }, [signedIn, loadPage]);

  const dateFormat = new Intl.DateTimeFormat(language === "en" ? "en" : language === "ru" ? "ru" : "uz", {
    day: "numeric",
    month: "short",
    year: "numeric",
  });

  let body;
  if (session === null || (signedIn && orders === null && error === null)) {
    body = <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />;
  } else if (!signedIn) {
    body = (
      <div className={ui["stack"]}>
        <p className={ui["notice"]}>{t("web.library.signin_needed")}</p>
        <SignInButton returnPath={PATHS.library} />
      </div>
    );
  } else if (orders === null) {
    body = (
      <p className={ui["notice"]} role="alert">
        {error}
      </p>
    );
  } else if (orders.length === 0) {
    body = <p className={styles["empty"]}>{t("web.library.empty")}</p>;
  } else {
    const shown = orders.filter((order) => matchesFilter(order, filter));
    body = (
      <>
        <div role="group" aria-label={t("web.library.filter_label")} className={styles["filters"]}>
          {FILTERS.map((value) => (
            <button
              key={value}
              type="button"
              className={styles["filter"]}
              aria-pressed={filter === value}
              onClick={() => setFilter(value)}
            >
              {t(`web.library.filter_${value}`)}
            </button>
          ))}
        </div>
        <ul className={styles["list"]} aria-labelledby={titleId}>
          {shown.map((order) => {
            const status = statusOf(order);
            const title =
              order.recipientName === null
                ? t("web.library.item_title_noname")
                : t("web.library.item_title", { name: order.recipientName });
            const duration = order.media.song?.durationS;
            return (
              <li key={order.id} className={styles["row"]}>
                <div className={styles["thumb"]}>
                  <img src={ROBOT_SMALL} alt="" width={56} height={56} />
                  {duration === undefined ? null : (
                    <span className={styles["duration"]}>{formatTime(duration)}</span>
                  )}
                </div>
                <div className={styles["meta"]}>
                  <strong className={styles["rowTitle"]}>{title}</strong>
                  <span className={styles["rowSub"]}>
                    <span aria-hidden="true">
                      {OCCASION_EMOJI[order.occasion] ?? "🎵"} · {GENRE_EMOJI[order.genre] ?? "🎵"}
                    </span>{" "}
                    <time dateTime={order.createdAt}>{dateFormat.format(new Date(order.createdAt))}</time>
                  </span>
                  <span className={styles[`pill_${status}`]}>
                    {t(`web.library.status_${status}`)}
                  </span>
                </div>
                {status === "failed" ? null : (
                  <Link
                    to={PATHS.song(order.id)}
                    className={styles["cta"]}
                    aria-label={`${status === "ready" ? t("web.library.listen") : t("web.library.follow")}: ${title}`}
                  >
                    {status === "ready" ? "▶" : "…"}
                  </Link>
                )}
              </li>
            );
          })}
        </ul>
        {next === null ? null : (
          <button type="button" className={ui["secondary"]} onClick={() => void loadPage(next)}>
            {t("web.library.more")}
          </button>
        )}
        {error === null ? null : (
          <p className={ui["notice"]} role="alert">
            {error}
          </p>
        )}
      </>
    );
  }

  return (
    <>
      <Header />
      <main id="main" className={ui["page"]}>
        <h1 id={titleId} className={ui["title"]}>
          {t("web.library.title")}
        </h1>
        {body}
      </main>
      <SiteFooter />
      <PrimaryBar label={t("web.library.new_song")} onPress={() => navigate(PATHS.newSong)} />
    </>
  );
}
