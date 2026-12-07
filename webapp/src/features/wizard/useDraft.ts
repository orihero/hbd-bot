/**
 * The one web draft this browser is filling in, kept on the server (`web_drafts`) and
 * addressed by the id in local storage. Every write names the `version` it read; a stale one
 * comes back `version_conflict`, and the hook re-reads so the screen shows what won.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import type { BayramApi } from "@/api/bayram";
import type { ApiResult } from "@/api/client";
import type { Draft, DraftAnswers } from "@/api/schemas";
import { draftIdStore } from "@/app/storage";

export type DraftStatus = "loading" | "ready";

export interface DraftHandle {
  readonly draft: Draft | null;
  readonly status: DraftStatus;
  /** Create the draft (first answer) or patch it at the version last read. */
  readonly save: (answers: DraftAnswers) => Promise<ApiResult<Draft>>;
  /** Re-read the draft (after a failed lyric write moved its version). */
  readonly reload: () => Promise<void>;
  /** Take a draft the server just answered with (a lyric write). */
  readonly accept: (draft: Draft) => void;
  /** Forget the stored draft and start a new one on the next save. */
  readonly forget: () => void;
}

export interface UseDraftOptions {
  /** Start a new song: forget the stored draft instead of resuming it. */
  readonly fresh?: boolean;
}

export function useDraft(api: BayramApi, { fresh = false }: UseDraftOptions = {}): DraftHandle {
  // Read once, before the first render's storage read: a new song never resumes the old draft.
  const cleared = useRef(false);
  if (fresh && !cleared.current) {
    cleared.current = true;
    draftIdStore.set(null);
  }
  const [draft, setDraft] = useState<Draft | null>(null);
  const [status, setStatus] = useState<DraftStatus>(() =>
    draftIdStore.get() === null ? "ready" : "loading",
  );
  const current = useRef<Draft | null>(null);

  const accept = useCallback((next: Draft | null) => {
    current.current = next;
    setDraft(next);
    draftIdStore.set(next === null ? null : next.id);
  }, []);

  const load = useCallback(
    async (id: string) => {
      const result = await api.getDraft(id);
      // An ordered draft belongs to a song already made: a new visit starts clean.
      if (result.ok) accept(result.data.isOrdered ? null : result.data);
      else if (result.status === 404) accept(null);
      setStatus("ready");
    },
    [api, accept],
  );

  useEffect(() => {
    const id = draftIdStore.get();
    if (id !== null) void load(id);
  }, [load]);

  const save = useCallback(
    async (answers: DraftAnswers): Promise<ApiResult<Draft>> => {
      const existing = current.current;
      const result =
        existing === null || existing.isOrdered
          ? await api.createDraft(answers)
          : await api.patchDraft(existing.id, existing.version, answers);
      if (result.ok) {
        accept(result.data);
      } else if (existing !== null && result.code === "version_conflict") {
        await load(existing.id);
      } else if (existing !== null && result.status === 404) {
        accept(null);
      }
      return result;
    },
    [api, accept, load],
  );

  const reload = useCallback(async () => {
    const existing = current.current;
    if (existing !== null) await load(existing.id);
  }, [load]);

  const forget = useCallback(() => accept(null), [accept]);

  return { draft, status, save, reload, accept, forget };
}
