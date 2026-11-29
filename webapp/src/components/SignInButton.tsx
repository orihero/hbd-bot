import { useState } from "react";

import { useApp } from "@/app/AppContext";

import ui from "./ui.module.css";

export interface SignInButtonProps {
  /** Where the round trip through Telegram should land. */
  readonly returnPath: string;
  readonly className?: string;
}

/**
 * "✈️ Telegram orqali kirish" (MOCKUP_SPEC W-4a). A full-page trip to Telegram's own sign-in
 * page and back to `/kirish` — no third-party script, no popup an in-app browser would block.
 */
export function SignInButton({ returnPath, className }: SignInButtonProps) {
  const { t, startSignIn } = useApp();
  const [state, setState] = useState<"idle" | "busy" | "unavailable">("idle");
  return (
    <div className={ui["stack"]}>
      <button
        type="button"
        className={className ?? ui["primary"]}
        aria-busy={state === "busy"}
        disabled={state === "busy"}
        onClick={() => {
          setState("busy");
          void startSignIn(returnPath).then((started) => {
            if (!started) setState("unavailable");
          });
        }}
      >
        {t("web.checkout.signin.cta")}
      </button>
      {state === "unavailable" ? (
        <p className={ui["error"]} role="alert">
          {t("web.checkout.signin.unavailable")}
        </p>
      ) : null}
    </div>
  );
}
