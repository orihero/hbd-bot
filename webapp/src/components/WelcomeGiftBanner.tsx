import { useApp } from "@/app/AppContext";

import ui from "./ui.module.css";

/**
 * The one-time "welcome gift" note (DECISIONS.md D34): shown when the sign-in that just
 * happened granted free songs, until dismissed. The server grants once per account, so it can
 * never come back; the balance line on the checkout is what offers to spend the gift.
 */
export function WelcomeGiftBanner() {
  const { t, welcomeGift, dismissWelcomeGift } = useApp();
  if (welcomeGift <= 0) return null;
  return (
    <div className={ui["gift"]} role="status">
      <span>{t("web.welcome_gift", { count: welcomeGift })}</span>
      <button type="button" className={ui["link"]} onClick={dismissWelcomeGift}>
        {t("common.done")}
      </button>
    </div>
  );
}
