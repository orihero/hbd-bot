import type { StartParam } from "./types";

/** Telegram's own bound on `startapp`: up to 512 of `[A-Za-z0-9_-]`. */
const START_PARAM = /^[A-Za-z0-9_-]{1,512}$/;
const PREFIXED = /^(ref|o|new|ny|nv)_(.+)$/;
/** An attribution code. Recorded only (M3 reads it); never sent anywhere yet. */
const REF_CODE = /^[A-Za-z0-9_-]{1,64}$/;
/** The order route's own pattern (router.tsx `/o/<ref>`), so a parsed ref always routes. */
const PAYMENT_REF = /^[A-Za-z0-9_-]{1,62}$/;
/** `bayram.cards.catalogue.STYLE_ID_PATTERN`; anything else opens the gallery unselected. */
const STYLE_ID = /^s[0-9]{2}$/;
/** A name-video template id (NEW_YEAR_NAME_VIDEO_SPEC §6.1); anything else opens the gallery unselected. */
const TEMPLATE_ID = /^[a-z][a-z0-9_]{1,23}$/;
/** A catalog occasion key; whether it is offered is the catalog's call, not this parser's. */
const OCCASION = /^[a-z][a-z_]{0,31}$/;

/**
 * Parse a Mini App launch's `start_param` (MOCKUP_SPEC §A "Global behaviour"). Anything that
 * is not one of the known shapes is `null`: an unknown launch opens the home screen, it never
 * routes somewhere half-understood.
 */
export function parseStartParam(raw: string | null | undefined): StartParam | null {
  if (raw === null || raw === undefined || !START_PARAM.test(raw)) return null;
  // The bare `ny` has no `_<value>`, so the prefixed regex below cannot see it.
  if (raw === "ny") return { kind: "newyear" };
  if (raw === "nv") return { kind: "namevideo" };
  const match = PREFIXED.exec(raw);
  const prefix = match?.[1];
  const value = match?.[2];
  if (prefix === undefined || value === undefined) return null;
  switch (prefix) {
    case "ref":
      return REF_CODE.test(value) ? { kind: "ref", code: value } : null;
    case "o":
      return PAYMENT_REF.test(value) ? { kind: "order", ref: value } : null;
    case "new":
      return OCCASION.test(value) ? { kind: "new", occasion: value } : null;
    case "ny":
      return STYLE_ID.test(value) ? { kind: "newyear", styleId: value } : { kind: "newyear" };
    case "nv":
      return TEMPLATE_ID.test(value) ? { kind: "namevideo", templateId: value } : { kind: "namevideo" };
    default:
      return null;
  }
}
