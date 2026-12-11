import { useEffect, useRef } from "react";

import { useApp } from "@/app/AppContext";

/**
 * Wire Telegram's BackButton to `onBack` while the screen is mounted; `null` hides it. On the
 * website the browser's own Back is the back affordance, so this does nothing there.
 */
export function useBackAction(onBack: (() => void) | null): void {
  const { platform } = useApp();
  const latest = useRef(onBack);
  latest.current = onBack;
  const present = onBack !== null;
  const native = platform.rendersPrimaryActionNatively();

  useEffect(() => {
    if (!native) return;
    if (!present) {
      platform.setBackAction(null);
      return;
    }
    platform.setBackAction(() => latest.current?.());
    return () => platform.setBackAction(null);
  }, [native, platform, present]);
}
