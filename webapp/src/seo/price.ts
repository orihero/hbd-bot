/**
 * The price the prerendered pages carry before the catalog answers (SEO_AND_LLM_SEO_RESEARCH
 * §5.1 step 5): the HTML a crawler reads says "15 000 soʻm", never "—". The live catalog still
 * refreshes it on load, so an operator's price change shows to every visitor at once and to
 * crawlers at the next release.
 *
 * It is `Settings.single_song_price_minor`'s default; `tests/test_webapi/test_site.py` fails
 * when the two drift apart.
 */
export const BAKED_PRICE_MINOR = 1_500_000;

/** U+00A0, as `bayram.app.catalog.pricing.format_amount` groups: a price never wraps. */
const GROUPING_SPACE = "\u00a0";

/** Whole soʻm, grouped in threes — the same string the catalog API's `price.amount` carries. */
export function formatAmount(amountMinor: number): string {
  const major = Math.floor(amountMinor / 100);
  return String(major).replace(/\B(?=(\d{3})+(?!\d))/g, GROUPING_SPACE);
}

export const BAKED_PRICE = formatAmount(BAKED_PRICE_MINOR);
