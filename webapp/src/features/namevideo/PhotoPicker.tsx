import { type ChangeEvent, useId, useRef, useState } from "react";

import { useApp } from "@/app/AppContext";
import ui from "@/components/ui.module.css";

import { type PreparedPhoto, preparePhoto } from "./namevideo";
import styles from "./NameVideos.module.css";

/** What the picker accepts; HEIC/HEIF only where the browser can decode it (§6.4 step 2). */
export const PHOTO_ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif";

export interface PhotoPickerProps {
  readonly photo: PreparedPhoto | null;
  /** A problem to show under the picker: the client's own, or the server's refusal. */
  readonly problem: string | null;
  readonly maxBytes: number;
  readonly onChange: (photo: PreparedPhoto | null, problem: string | null) => void;
  /** `true` while a picked file is being decoded and re-encoded. */
  readonly onPreparing: (preparing: boolean) => void;
}

/**
 * The optional photo (§6.3, §6.4): a file input, the client-side checks and re-encode, a
 * thumbnail with "remove", and the privacy line. Nothing leaves the browser until submit.
 */
export function PhotoPicker({ photo, problem, maxBytes, onChange, onPreparing }: PhotoPickerProps) {
  const { t } = useApp();
  const inputId = useId();
  const errorId = useId();
  const input = useRef<HTMLInputElement>(null);
  const [preparing, setPreparing] = useState(false);

  const pick = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = ""; // picking the same file again still fires `change`
    if (file === undefined) return;
    setPreparing(true);
    onPreparing(true);
    const result = await preparePhoto(file, maxBytes);
    setPreparing(false);
    onPreparing(false);
    if (typeof result === "string") onChange(null, t(`web.namevideo.error.photo.${result}`));
    else onChange(result, null);
  };

  return (
    <div className={ui["field"]}>
      <span className={ui["label"]}>{t("web.namevideo.form.photo_label")}</span>
      {photo === null ? (
        <button
          type="button"
          className={`${ui["secondary"] ?? ""} ${styles["photoAdd"] ?? ""}`}
          disabled={preparing}
          aria-busy={preparing}
          aria-describedby={problem === null ? undefined : errorId}
          onClick={() => input.current?.click()}
        >
          {t("web.namevideo.form.photo_add")}
        </button>
      ) : (
        <div className={styles["photoRow"]}>
          <img
            className={styles["photoThumb"]}
            src={`data:${photo.mime};base64,${photo.data}`}
            alt={t("web.namevideo.form.photo_label")}
            width={72}
            height={72}
          />
          <button type="button" className={ui["link"]} onClick={() => onChange(null, null)}>
            {t("web.namevideo.form.photo_remove")}
          </button>
        </div>
      )}
      <input
        ref={input}
        id={inputId}
        type="file"
        accept={PHOTO_ACCEPT}
        className="visually-hidden"
        tabIndex={-1}
        aria-label={t("web.namevideo.form.photo_add")}
        disabled={preparing}
        data-testid="namevideo-photo-input"
        onChange={(event) => void pick(event)}
      />
      {problem === null ? null : (
        <p id={errorId} className={ui["error"]} role="alert">
          {problem}
        </p>
      )}
    </div>
  );
}
