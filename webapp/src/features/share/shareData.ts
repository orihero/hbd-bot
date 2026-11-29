/**
 * The /g/<code> page's data island (`<script id="bayram-share" type="application/json">`),
 * filled by the web API (bayram.webapi.share_page.share_page_data). It is the recipient-free
 * DTO and nothing more: there is no recipient field to read, by construction.
 */
import { z } from "zod";

export const SHARE_DATA_ELEMENT_ID = "bayram-share";

const shareDataSchema = z.object({
  code: z.string().regex(/^[0-9A-Za-z]{10,24}$/),
  senderDisplay: z.string().nullable(),
  audioPath: z.string().startsWith("/g/"),
  durationS: z.number().nonnegative(),
  lyricsPath: z.string().startsWith("/g/").nullable(),
  createUrl: z.string().url(),
  aboutUrl: z.string().url(),
});

export type ShareData = z.infer<typeof shareDataSchema>;

/** Parse the island; `null` for a missing, unfilled or malformed one (never throws). */
export function readShareData(doc: Document = document): ShareData | null {
  const element = doc.getElementById(SHARE_DATA_ELEMENT_ID);
  const text = element?.textContent ?? "";
  if (text.trim() === "" || text.includes("__BAYRAM_")) return null;
  try {
    const parsed = shareDataSchema.safeParse(JSON.parse(text));
    return parsed.success ? parsed.data : null;
  } catch {
    return null;
  }
}
