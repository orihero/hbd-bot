/**
 * The /g/<code> share page entry (WEB_AND_MINI_APP_BUILD_PLAN §4.7, MOCKUP_SPEC W-3). The web
 * API serves share.html with the data island filled; a page without one (opened from the dev
 * server, or a fill that failed) renders the landing headline instead of a broken player.
 */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { SharePage } from "./features/share/SharePage";
import { readShareData } from "./features/share/shareData";
import { DEFAULT_LANGUAGE, translate } from "./i18n";
import "./styles/index.css";

const root = document.getElementById("root");
if (root !== null) {
  const data = readShareData();
  createRoot(root).render(
    <StrictMode>
      {data === null ? (
        <main style={{ padding: "32px 16px" }}>
          <h1>{translate(DEFAULT_LANGUAGE, "web.landing.title")}</h1>
        </main>
      ) : (
        <SharePage language={DEFAULT_LANGUAGE} data={data} />
      )}
    </StrictMode>,
  );
}
