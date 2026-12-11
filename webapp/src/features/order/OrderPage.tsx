import { useEffect, useState } from "react";

import type { Payment } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { Link, PATHS, navigate } from "@/app/router";
import { checkoutUrlStore } from "@/app/storage";
import { ExternalLink } from "@/components/ExternalLink";
import { Header } from "@/components/Header";
import { SignInButton } from "@/components/SignInButton";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";
import { OrderView } from "@/features/player/Player";

/** How often the return page asks about the payment while it is open. */
export const PAYMENT_POLL_MS = 3_000;

type Poll =
  | { readonly kind: "checking" }
  | { readonly kind: "payment"; readonly payment: Payment }
  | { readonly kind: "missing" }
  | { readonly kind: "signin" }
  | { readonly kind: "error"; readonly message: string };

export interface OrderPageProps {
  readonly paymentRef: string;
  readonly pollMs?: number;
}

/**
 * MOCKUP_SPEC W-4c, `/o/<ref>?paid=1` — where Rahmat sends the payer back. It polls
 * `GET /api/payments/{ref}` and never trusts the query string: only the server's `state`
 * decides. Paid with the order started → the progress view, then the player, on this page.
 */
export function OrderPage({ paymentRef, pollMs = PAYMENT_POLL_MS }: OrderPageProps) {
  const { t, api, session, platform } = useApp();
  const [poll, setPoll] = useState<Poll>({ kind: "checking" });
  const signedIn = session?.isSignedIn === true;
  useBackAction(() => navigate(PATHS.library));

  useEffect(() => {
    if (!signedIn) return;
    let live = true;
    let done = false;
    let inFlight = false;
    let wasPaid = false;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const tick = async () => {
      if (inFlight || done) return;
      inFlight = true;
      clearTimeout(timer);
      const result = await api.getPayment(paymentRef);
      inFlight = false;
      if (!live) return;
      if (!result.ok) {
        if (result.status === 404) {
          done = true;
          setPoll({ kind: "missing" });
          return;
        }
        if (result.status === 401 || result.code === "auth_required") {
          // The session died between paying and coming back: polling cannot recover it.
          done = true;
          setPoll({ kind: "signin" });
          return;
        }
        setPoll({ kind: "error", message: describeFailure(t, result) });
        timer = setTimeout(() => void tick(), pollMs * 2);
        return;
      }
      const payment = result.data;
      const purchaseId = payment.nameVideoPurchaseId ?? null;
      if (purchaseId !== null) {
        // A paid extra name video, not a song: its own page follows the purchase (§10.6).
        done = true;
        navigate(PATHS.namevideoPurchase(purchaseId), { replace: true });
        return;
      }
      setPoll({ kind: "payment", payment });
      if (payment.isPaid && !wasPaid) {
        wasPaid = true;
        platform.haptic("success");
      }
      done =
        payment.state === "cancelled" ||
        payment.state === "expired" ||
        (payment.isPaid && payment.orderId !== null && payment.isOrderStarted);
      if (!done) timer = setTimeout(() => void tick(), pollMs);
    };
    void tick();
    // Back from Rahmat's page (the Mini App's browser closed, or the tab refocused): ask now
    // rather than at the next tick, which a hidden page may have throttled.
    const stopResume = platform.onResume(() => void tick());
    return () => {
      live = false;
      stopResume();
      if (timer !== undefined) clearTimeout(timer);
    };
  }, [api, paymentRef, pollMs, signedIn, t, platform]);

  let body;
  if (session === null) {
    body = <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />;
  } else if (!signedIn || poll.kind === "signin") {
    body = (
      <div className={ui["stack"]}>
        <p className={ui["notice"]}>{t("web.order.signin_needed")}</p>
        <SignInButton returnPath={PATHS.order(paymentRef)} />
      </div>
    );
  } else if (poll.kind === "missing") {
    body = (
      <div className={ui["stack"]}>
        <p className={ui["notice"]} role="alert">
          {t("web.order.not_found")}
        </p>
        <Link to={PATHS.library} className={ui["secondary"]}>
          {t("web.header.my_songs")}
        </Link>
      </div>
    );
  } else if (poll.kind === "checking" || poll.kind === "error") {
    body = <Checking paymentRef={paymentRef} error={poll.kind === "error" ? poll.message : null} />;
  } else {
    const { payment } = poll;
    if (payment.state === "expired") {
      body = (
        <div className={ui["stack"]}>
          <p className={ui["notice"]} role="alert">
            {t("web.order.expired")}
          </p>
          <button type="button" className={ui["primary"]} onClick={() => navigate(PATHS.checkout)}>
            {t("web.order.new_link")}
          </button>
        </div>
      );
    } else if (payment.state === "cancelled") {
      body = (
        <div className={ui["stack"]}>
          <p className={ui["notice"]} role="alert">
            {t("web.order.failed")}
          </p>
          <button type="button" className={ui["primary"]} onClick={() => navigate(PATHS.checkout)}>
            {t("web.wizard.lyrics.try_again")}
          </button>
        </div>
      );
    } else if (payment.isPaid && payment.orderId !== null && payment.isOrderStarted) {
      body = <OrderView orderId={payment.orderId} />;
    } else if (payment.isPaid) {
      body = (
        <div className={ui["stack"]}>
          <p className={ui["success"]} role="status">
            {t("web.order.paid")}
          </p>
          <div className={ui["row"]}>
            <span className={ui["spinner"]} aria-hidden="true" />
            <span>{t("web.order.starting")}</span>
          </div>
        </div>
      );
    } else {
      body = <Checking paymentRef={paymentRef} error={null} />;
    }
  }

  return (
    <>
      <Header />
      <main id="main" className={ui["page"]}>
        {body}
      </main>
    </>
  );
}

function Checking({ paymentRef, error }: { readonly paymentRef: string; readonly error: string | null }) {
  const { t } = useApp();
  const back = checkoutUrlStore.get(paymentRef);
  return (
    <div className={ui["stack"]}>
      <h1 className={ui["title"]}>{t("web.order.checking")}</h1>
      <div className={ui["row"]} role="status">
        <span className={ui["spinner"]} aria-hidden="true" />
        <span className="visually-hidden">{t("web.order.checking")}</span>
      </div>
      {error === null ? null : <p className={ui["muted"]}>{error}</p>}
      {back === null ? null : (
        // Through the platform (WEB_AND_MINI_APP_BUILD_PLAN §11): in the Mini App Rahmat's page
        // must open over the app, never inside its webview, exactly as Checkout opens it.
        <ExternalLink className={ui["secondary"]} href={back}>
          {t("web.order.back_to_payment")}
        </ExternalLink>
      )}
    </div>
  );
}
