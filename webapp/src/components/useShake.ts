import { type RefObject, useEffect, useRef } from "react";

/** A short side-to-side nudge: "this is the part you missed". */
const SHAKE: Keyframe[] = [
  { transform: "translateX(0)" },
  { transform: "translateX(-8px)" },
  { transform: "translateX(8px)" },
  { transform: "translateX(-6px)" },
  { transform: "translateX(6px)" },
  { transform: "translateX(-3px)" },
  { transform: "translateX(0)" },
];

/**
 * Shake `ref`'s element each time `attempt` changes while `isInvalid` — one press of the
 * primary button on a step with this part missing. Skipped under prefers-reduced-motion (the
 * red outline and message still show) and where the Web Animations API is absent.
 */
export function useShake(ref: RefObject<HTMLElement | null>, attempt: number, isInvalid: boolean): void {
  // Read, not watched: clearing the error must not shake the part again.
  const invalid = useRef(isInvalid);
  invalid.current = isInvalid;
  useEffect(() => {
    if (!invalid.current || attempt === 0) return;
    const element = ref.current;
    if (element === null || typeof element.animate !== "function") return;
    const reduced =
      typeof window.matchMedia === "function" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (reduced) return;
    element.animate(SHAKE, { duration: 420, easing: "ease-in-out" });
  }, [ref, attempt]);
}
