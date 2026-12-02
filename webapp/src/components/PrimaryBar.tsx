import { type ReactNode, useEffect, useRef } from "react";

import { useApp } from "@/app/AppContext";

import styles from "./PrimaryBar.module.css";

export interface PrimaryBarProps {
  readonly label: string;
  readonly onPress: () => void;
  readonly disabled?: boolean;
  readonly busy?: boolean;
  /** Left of the button on the web (the price, on W-2 step 4). */
  readonly aside?: ReactNode;
  /** Shown under the bar, e.g. the reassurance line. */
  readonly hint?: string;
}

/**
 * The screen's one primary action, through the platform adapter: Telegram's MainButton in the
 * Mini App, a sticky navy bar with a gold button on the web (MOCKUP_SPEC W-2 "a sticky bottom
 * bar holds the CTA, standing in for the MainButton").
 */
export function PrimaryBar({ label, onPress, disabled = false, busy = false, aside, hint }: PrimaryBarProps) {
  const { platform } = useApp();
  const press = useRef(onPress);
  press.current = onPress;
  const native = platform.rendersPrimaryActionNatively();

  useEffect(() => {
    if (!native) return;
    platform.setPrimaryAction({ label, onPress: () => press.current(), disabled, busy });
  }, [native, platform, label, disabled, busy]);

  useEffect(() => {
    if (!native) return;
    return () => platform.setPrimaryAction(null);
  }, [native, platform]);

  if (native) return null;
  return (
    <div className={styles["bar"]}>
      <div className={styles["inner"]}>
        {aside === undefined ? null : <div className={styles["aside"]}>{aside}</div>}
        <button
          type="button"
          className={styles["button"]}
          onClick={() => {
            if (!disabled && !busy) onPress();
          }}
          aria-disabled={disabled || busy}
          aria-busy={busy}
        >
          {busy ? <span className={styles["dot"]} aria-hidden="true" /> : null}
          {label}
        </button>
      </div>
      {hint === undefined ? null : <p className={styles["hint"]}>{hint}</p>}
    </div>
  );
}
