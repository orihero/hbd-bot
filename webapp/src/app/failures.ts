/**
 * One place that turns an `ApiFailure` into words a customer can act on. Screens handle the
 * codes that mean something on their own screen first (`version_conflict`, `checkout_paused`…)
 * and hand everything else here. The server's English `message` is never shown: it is for logs.
 */
import { CLIENT_ERROR_CODES } from "@bayram/api-core";

import type { ApiFailure } from "@/api/client";

import type { Translate } from "./AppContext";

export function describeFailure(t: Translate, failure: ApiFailure): string {
  if (failure.code === CLIENT_ERROR_CODES.network) return t("web.common.offline");
  if (failure.code === "rate_limited" || failure.status === 429) {
    return t("web.common.rate_limited");
  }
  return t("web.common.error");
}

/** The server's `draft_invalid` details: `{field, reason, messageKey?, limit?}`. */
export interface FieldProblem {
  readonly field: string;
  readonly message: string;
}

/**
 * A refused answer, worded with the bot's own message (mirrored as `web.<messageKey>`, e.g.
 * `web.wizard.name.too_long`), or the generic line when this build has no copy for it.
 */
export function fieldProblem(t: Translate, failure: ApiFailure): FieldProblem | null {
  if (failure.code !== "draft_invalid" || failure.details === null) return null;
  const field = failure.details["field"];
  if (typeof field !== "string") return null;
  const messageKey = failure.details["messageKey"];
  const limit = failure.details["limit"];
  const params = typeof limit === "number" ? { limit } : {};
  if (typeof messageKey === "string") {
    const key = `web.${messageKey}`;
    const message = t(key, params);
    if (message !== key) return { field, message };
  }
  if (field === "recipientName") return { field, message: t("web.wizard.name.unresolved") };
  return { field, message: t("web.common.error") };
}
