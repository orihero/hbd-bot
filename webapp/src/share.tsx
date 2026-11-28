/**
 * The /g/<code> share page entry (WEB_AND_MINI_APP_BUILD_PLAN §4.7). M0 ships the entry so the
 * multi-page build and the wheel carry it; the player and the server-filled data are M1.
 */
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { DEFAULT_LANGUAGE, translate } from "./i18n";
import "./styles/index.css";

const root = document.getElementById("root");
if (root !== null) {
  createRoot(root).render(
    <StrictMode>
      <main style={{ padding: "32px 16px" }}>
        <h1>{translate(DEFAULT_LANGUAGE, "web.landing.title")}</h1>
      </main>
    </StrictMode>,
  );
}
