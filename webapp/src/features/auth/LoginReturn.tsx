import { useEffect, useRef, useState } from "react";

import type { TelegramLoginFields } from "@/api/bayram";
import { useApp } from "@/app/AppContext";
import { describeFailure } from "@/app/failures";
import { PATHS, navigate, useLocation } from "@/app/router";
import { afterLoginStore, profileStore } from "@/app/storage";
import { Header } from "@/components/Header";
import { SignInButton } from "@/components/SignInButton";
import ui from "@/components/ui.module.css";

/**
 * Decode Telegram's `#tgAuthResult=<base64 JSON>` — the signed login the hosted sign-in page
 * hands back. `null` for a cancelled sign-in (`false`), a missing fragment or anything that
 * is not a JSON object. The fields go to the server unchanged: only it can verify the hash.
 */
export function readTelegramAuthResult(hash: string): TelegramLoginFields | null {
  const match = /(?:^#|&)tgAuthResult=([^&]*)/.exec(hash);
  const raw = match?.[1];
  if (raw === undefined || raw === "" || raw === "false") return null;
  try {
    const base64 = decodeURIComponent(raw).replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64 + "=".repeat((4 - (base64.length % 4)) % 4);
    const bytes = Uint8Array.from(atob(padded), (char) => char.charCodeAt(0));
    const parsed: unknown = JSON.parse(new TextDecoder().decode(bytes));
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) return null;
    const fields: Record<string, string | number> = {};
    for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (typeof value === "string" || typeof value === "number") fields[key] = value;
    }
    return "hash" in fields && "id" in fields ? fields : null;
  } catch {
    return null;
  }
}

type LoginState = "verifying" | "failed" | "expired" | "cancelled" | "error";

/** `/kirish`: where Telegram's sign-in page sends the browser back (W-4a's round trip). */
export function LoginReturn() {
  const { t, api, acceptSession } = useApp();
  const { hash } = useLocation();
  const [state, setState] = useState<LoginState>("verifying");
  const [message, setMessage] = useState<string | null>(null);
  const started = useRef(false);
  const returnPath = afterLoginStore.get() ?? PATHS.checkout;

  useEffect(() => {
    if (started.current) return;
    started.current = true;
    const fields = readTelegramAuthResult(hash);
    // The signed result must not linger in the address bar or the history.
    window.history.replaceState(null, "", PATHS.login);
    if (fields === null) {
      setState("cancelled");
      return;
    }
    void api.signIn(fields).then((result) => {
      if (result.ok) {
        const firstName = fields["first_name"];
        const photoUrl = fields["photo_url"];
        profileStore.set({
          firstName: typeof firstName === "string" ? firstName : null,
          photoUrl: typeof photoUrl === "string" ? photoUrl : null,
        });
        acceptSession(result.data);
        afterLoginStore.set(null);
        navigate(returnPath, { replace: true });
        return;
      }
      if (result.code === "login_expired") setState("expired");
      else if (result.code === "login_invalid") setState("failed");
      else {
        setState("error");
        setMessage(describeFailure(t, result));
      }
    });
  }, [api, acceptSession, hash, returnPath, t]);

  return (
    <>
      <Header />
      <main id="main" className={ui["page"]}>
        <h1 className={ui["title"]}>{t("web.checkout.signin.title")}</h1>
        {state === "verifying" ? (
          <div className={ui["row"]} role="status">
            <span className={ui["spinner"]} aria-hidden="true" />
            {t("web.checkout.signin.progress")}
          </div>
        ) : (
          <>
            {state === "cancelled" ? null : (
              <p className={ui["notice"]} role="alert">
                {state === "expired"
                  ? t("web.checkout.signin.expired")
                  : state === "failed"
                    ? t("web.checkout.signin.failed")
                    : message}
              </p>
            )}
            <p className={ui["muted"]}>{t("web.checkout.signin.hint")}</p>
            <SignInButton returnPath={returnPath} />
          </>
        )}
      </main>
    </>
  );
}
