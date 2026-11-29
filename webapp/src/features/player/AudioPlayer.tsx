import { useEffect, useId, useRef, useState } from "react";

import { useApp } from "@/app/AppContext";
import { formatTime } from "@/app/labels";

import styles from "./Player.module.css";

export interface AudioPlayerProps {
  readonly src: string;
  readonly durationS: number | null;
  /** The signed link expired (an hour) or failed: fetch a fresh one. */
  readonly onStale: () => void;
}

/**
 * MOCKUP_SPEC §0 "Player": a 64px play/pause, a scrubber and the time. A native `<input
 * type="range">` is the scrubber, so arrows, Home/End and screen readers work as they do
 * everywhere else; the `<audio>` is `preload="none"` until the first press.
 */
export function AudioPlayer({ src, durationS, onStale }: AudioPlayerProps) {
  const { t } = useApp();
  const audio = useRef<HTMLAudioElement>(null);
  const seekId = useId();
  const [playing, setPlaying] = useState(false);
  const [position, setPosition] = useState(0);
  const [duration, setDuration] = useState(durationS ?? 0);

  useEffect(() => {
    const element = audio.current;
    if (element === null) return;
    const onTime = () => setPosition(element.currentTime);
    const onMeta = () => {
      if (Number.isFinite(element.duration)) setDuration(element.duration);
    };
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onError = () => {
      setPlaying(false);
      onStale();
    };
    element.addEventListener("timeupdate", onTime);
    element.addEventListener("loadedmetadata", onMeta);
    element.addEventListener("play", onPlay);
    element.addEventListener("pause", onPause);
    element.addEventListener("ended", onPause);
    element.addEventListener("error", onError);
    return () => {
      element.removeEventListener("timeupdate", onTime);
      element.removeEventListener("loadedmetadata", onMeta);
      element.removeEventListener("play", onPlay);
      element.removeEventListener("pause", onPause);
      element.removeEventListener("ended", onPause);
      element.removeEventListener("error", onError);
    };
  }, [onStale]);

  const toggle = () => {
    const element = audio.current;
    if (element === null) return;
    if (element.paused) {
      element.play().catch(() => setPlaying(false));
    } else {
      element.pause();
    }
  };

  const seek = (seconds: number) => {
    const element = audio.current;
    if (element === null) return;
    element.currentTime = Math.max(0, Math.min(seconds, duration || seconds));
    setPosition(element.currentTime);
  };

  return (
    <div className={styles["player"]}>
      <audio ref={audio} src={src} preload="none" />
      <div className={styles["scrub"]}>
        <label htmlFor={seekId} className="visually-hidden">
          {t("web.player.seek")}
        </label>
        <input
          id={seekId}
          type="range"
          className={styles["range"]}
          min={0}
          max={Math.max(1, Math.round(duration))}
          step={1}
          value={Math.round(position)}
          aria-valuetext={`${formatTime(position)} / ${formatTime(duration)}`}
          onChange={(event) => seek(Number(event.target.value))}
        />
        <div className={styles["times"]} aria-hidden="true">
          <span>{formatTime(position)}</span>
          <span>{formatTime(duration)}</span>
        </div>
      </div>
      <div className={styles["controls"]}>
        <button
          type="button"
          className={styles["round"]}
          aria-label={t("web.player.back10")}
          onClick={() => seek(position - 10)}
        >
          ↺
        </button>
        <button
          type="button"
          className={styles["play"]}
          aria-label={playing ? t("web.player.pause") : t("web.player.play")}
          onClick={toggle}
        >
          <svg width="26" height="26" viewBox="0 0 24 24" aria-hidden="true">
            <path d={playing ? "M6 5h4v14H6zM14 5h4v14h-4z" : "M7 4v16l13-8z"} fill="currentColor" />
          </svg>
        </button>
        <span className={styles["roundSpacer"]} aria-hidden="true" />
      </div>
    </div>
  );
}
