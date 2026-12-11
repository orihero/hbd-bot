/*
 * The Mini App guard (SEO_AND_LLM_SEO_RESEARCH §5.1 step 6; webapp/src/entry-server.tsx).
 * Runs before the first paint of a prerendered page: on a Telegram launch it marks <html> so
 * styles/index.css hides the prerendered landing until main.tsx has rendered MiniAppHome.
 * The same test as platform/sdk.ts isTelegramLaunch(). Versioned by name (-v1) because
 * /assets/ is cached immutable: change it by adding -v2, never by editing this file in place.
 */
(function () {
  try {
    var launch = /(?:^#|&)tgWebApp(?:Data|Version|Platform)=/.test(window.location.hash);
    if (!launch) launch = window.sessionStorage.getItem("__telegram__initParams") !== null;
    if (launch) document.documentElement.classList.add("tg-launch");
  } catch (error) {
    /* Storage can throw; the page then shows, and main.tsx still swaps it. */
  }
})();
