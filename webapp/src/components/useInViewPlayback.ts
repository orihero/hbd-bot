/**
 * Muted looping previews that actually play, in every browser we ship to (NEW_YEAR_CARDS_SPEC
 * §6.3, NEW_YEAR_NAME_VIDEO_SPEC §6.3) — the cards' tiles, the cards' form preview and the
 * name-video tiles share it.
 *
 * Why so many hooks into play(): Safari and Telegram's iOS WebView only autoplay a video that is
 * muted BY ATTRIBUTE (React sets the `muted` property, never the attribute), and may still
 * refuse until the page has seen a gesture. So, in order:
 *
 *   1. on mount the node is forced muted — property, `defaultMuted` and the attribute;
 *   2. it plays while at least {@link VISIBLE_RATIO} of it is on screen and pauses otherwise;
 *   3. it (re)tries once its first frame is in (`loadeddata`) if it should be playing;
 *   4. a refused play() (NotAllowedError) arms a one-shot retry on the next pointerdown /
 *      touchstart / keydown / scroll anywhere on the page, and sets `blocked` so the tile can
 *      draw a ▶ overlay — a still poster must at least LOOK like a video;
 *   5. hovering the tile plays it on desktop (`hoverProps`).
 *
 * Without IntersectionObserver the video simply tries to play once loaded.
 */
import { type RefObject, useCallback, useEffect, useRef, useState } from "react";

/** A tile plays while at least a quarter of it is on screen. */
export const VISIBLE_RATIO = 0.25;

const RETRY_EVENTS = ["pointerdown", "touchstart", "keydown", "scroll"] as const;

/** Play, reporting a refusal; jsdom has no `play`, and that is not a refusal. */
export function playQuietly(video: HTMLVideoElement, onRefused?: () => void, onStarted?: () => void): void {
  if (typeof video.play !== "function") return;
  try {
    const started = video.play() as Promise<void> | undefined;
    if (started !== undefined && typeof started.then === "function") {
      started.then(
        () => onStarted?.(),
        (error: unknown) => {
          if (error instanceof Error && error.name === "NotAllowedError") onRefused?.();
        },
      );
    }
  } catch {
    // jsdom throws "not implemented".
  }
}

export function pauseQuietly(video: HTMLVideoElement): void {
  if (typeof video.pause !== "function") return;
  try {
    video.pause();
  } catch {
    // As above.
  }
}

/** Force a video muted the way every engine reads it. */
export function forceMuted(video: HTMLVideoElement): void {
  video.muted = true;
  video.defaultMuted = true;
  video.setAttribute("muted", "");
}

export interface InViewPlayback {
  readonly ref: RefObject<HTMLVideoElement>;
  /** The browser refused to start it: draw a ▶ so the poster reads as a video. */
  readonly blocked: boolean;
  /** Spread on the tile: hovering plays the preview on desktop. */
  readonly hoverProps: { readonly onMouseEnter: () => void; readonly onMouseLeave: () => void };
}

export function useInViewPlayback(): InViewPlayback {
  const ref = useRef<HTMLVideoElement>(null);
  const visible = useRef(false);
  const hovered = useRef(false);
  const [blocked, setBlocked] = useState(false);
  const tryPlay = useRef<() => void>(() => undefined);

  useEffect(() => {
    const video = ref.current;
    if (video === null) return;
    forceMuted(video);
    const hasObserver = typeof IntersectionObserver !== "undefined";
    let armed = false;
    const disarm = () => {
      if (!armed) return;
      armed = false;
      for (const name of RETRY_EVENTS) document.removeEventListener(name, retry, true);
    };
    const retry = () => {
      disarm();
      if (visible.current || hovered.current || !hasObserver) tryPlay.current();
    };
    const arm = () => {
      setBlocked(true);
      if (armed) return;
      armed = true;
      for (const name of RETRY_EVENTS) {
        document.addEventListener(name, retry, { capture: true, passive: true });
      }
    };
    tryPlay.current = () => {
      forceMuted(video);
      playQuietly(video, arm, () => setBlocked(false));
    };
    const onLoaded = () => {
      if (visible.current || hovered.current || !hasObserver) tryPlay.current();
    };
    const onPlaying = () => setBlocked(false);
    video.addEventListener("loadeddata", onLoaded);
    video.addEventListener("playing", onPlaying);

    let observer: IntersectionObserver | null = null;
    if (hasObserver) {
      observer = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            visible.current = entry.isIntersecting && entry.intersectionRatio >= VISIBLE_RATIO;
            if (visible.current) tryPlay.current();
            else if (!hovered.current) pauseQuietly(video);
          }
        },
        { threshold: [0, VISIBLE_RATIO, 0.5, 1] },
      );
      observer.observe(video);
    } else {
      tryPlay.current();
    }
    return () => {
      observer?.disconnect();
      disarm();
      video.removeEventListener("loadeddata", onLoaded);
      video.removeEventListener("playing", onPlaying);
      tryPlay.current = () => undefined;
      pauseQuietly(video);
    };
  }, []);

  const onMouseEnter = useCallback(() => {
    hovered.current = true;
    tryPlay.current();
  }, []);
  const onMouseLeave = useCallback(() => {
    hovered.current = false;
    const video = ref.current;
    if (video !== null && !visible.current) pauseQuietly(video);
  }, []);

  return { ref, blocked, hoverProps: { onMouseEnter, onMouseLeave } };
}
