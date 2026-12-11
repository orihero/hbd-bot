/**
 * `/tabriknomalar` (NEW_YEAR_CARDS_SPEC §6): the New Year cards on the website and in the Mini
 * App. A small state machine — gallery → form → rendering → result — with every view in
 * memory: the URL carries only the optional `?style=` preselection from a `ny_<style>` launch.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import type { NewYearCatalog, NewYearRender, NewYearStyle } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { PATHS, useLocation } from "@/app/router";
import { SiteFooter } from "@/components/SiteFooter";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import { STYLE_ID, startProblem } from "./cards";
import { CardForm, type CardFormProblem, type CardFormValues } from "./CardForm";
import { CardGallery } from "./CardGallery";
import { CardRendering } from "./CardRendering";
import { CardResult } from "./CardResult";
import styles from "./NewYearCards.module.css";

export type View =
  | { readonly kind: "gallery" }
  | { readonly kind: "form"; readonly style: NewYearStyle }
  | { readonly kind: "rendering"; readonly id: string; readonly style: NewYearStyle | null }
  | { readonly kind: "result"; readonly render: NewYearRender }
  | { readonly kind: "error"; readonly message: string; readonly style: NewYearStyle | null };

type CatalogState =
  | { readonly kind: "loading" }
  | { readonly kind: "failed" }
  | { readonly kind: "ready"; readonly data: NewYearCatalog };

export function NewYearCards() {
  const { t, api, language, platform, startSignIn } = useApp();
  const { search } = useLocation();
  const preselect = search.get("style");
  const [catalog, setCatalog] = useState<CatalogState>({ kind: "loading" });
  const [view, setView] = useState<View>({ kind: "gallery" });
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<CardFormProblem | null>(null);
  const [values, setValues] = useState<CardFormValues | null>(null);
  const preselected = useRef(false);

  const loadCatalog = useCallback(() => {
    let live = true;
    void api.listNewYearCards().then((result) => {
      if (!live) return;
      // A failed REFRESH (after a render, for the remaining count) keeps the catalogue it had:
      // only a first load that fails has nothing to show.
      setCatalog((previous) =>
        result.ok
          ? { kind: "ready", data: result.data }
          : previous.kind === "ready"
            ? previous
            : { kind: "failed" },
      );
    });
    return () => {
      live = false;
    };
  }, [api]);

  useEffect(() => loadCatalog(), [loadCatalog]);

  // A `ny_<style>` launch (or a shared `?style=` link) opens that card's form once.
  useEffect(() => {
    if (preselected.current || catalog.kind !== "ready") return;
    preselected.current = true;
    if (preselect === null || !STYLE_ID.test(preselect) || !catalog.data.enabled) return;
    const style = catalog.data.styles.find((item) => item.id === preselect);
    if (style !== undefined) setView({ kind: "form", style });
  }, [catalog, preselect]);

  const toGallery = useCallback(() => {
    setProblem(null);
    setView({ kind: "gallery" });
  }, []);

  const pick = (style: NewYearStyle) => {
    platform.haptic("selection");
    setProblem(null);
    setValues(null);
    setView({ kind: "form", style });
  };

  const signIn = () => {
    void startSignIn(PATHS.newyear).then((left) => {
      if (!left) setProblem({ field: null, message: t("web.common.error") });
    });
  };

  const submit = async (style: NewYearStyle, form: CardFormValues) => {
    setBusy(true);
    setProblem(null);
    setValues(form);
    const result = await api.startNewYearCard({
      styleId: style.id,
      recipientName: form.recipientName,
      ...(form.senderName === "" ? {} : { senderName: form.senderName }),
      locale: form.locale,
    });
    setBusy(false);
    if (result.ok) {
      setView({ kind: "rendering", id: result.data.id, style });
      return;
    }
    const next = startProblem(t, language, result);
    if (next.kind === "sign_in") signIn();
    else if (next.kind === "busy") setView({ kind: "rendering", id: next.id, style });
    else if (next.kind === "field") setProblem({ field: next.field, message: next.message });
    else setProblem({ field: null, message: next.message });
  };

  const onDone = useCallback(
    (render: NewYearRender) => {
      setView({ kind: "result", render });
      loadCatalog(); // the remaining count moved
    },
    [loadCatalog],
  );

  const errorStyle = view.kind === "rendering" || view.kind === "error" ? view.style : null;
  const onFailed = useCallback(
    (failure: string | null) =>
      setView({
        kind: "error",
        message: t(failure === "timeout" ? "web.newyear.error.timeout" : "web.newyear.error.failed"),
        style: errorStyle,
      }),
    [t, errorStyle],
  );
  const onTimeout = useCallback(
    () => setView({ kind: "error", message: t("web.newyear.error.timeout"), style: errorStyle }),
    [t, errorStyle],
  );

  const body = () => {
    // A finished card is shown whatever the catalogue says now: the kill switch flipping, or a
    // refresh failing, after the render must not hide the card the user just made.
    if (view.kind === "result") return <CardResult render={view.render} onAnother={toGallery} />;
    if (catalog.kind === "loading") {
      return <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />;
    }
    if (catalog.kind === "failed" || !catalog.data.enabled) {
      return (
        <p className={ui["notice"]} role="alert">
          {t("web.newyear.error.unavailable")}
        </p>
      );
    }
    const ready = catalog.data;
    switch (view.kind) {
      case "gallery":
        return <CardGallery catalog={ready} onPick={pick} />;
      case "form":
        return (
          <CardForm
            key={view.style.id}
            style={view.style}
            catalog={ready}
            busy={busy}
            problem={problem}
            initial={values}
            onSubmit={(form) => void submit(view.style, form)}
            onSignIn={signIn}
            onBack={toGallery}
          />
        );
      case "rendering":
        return (
          <CardRendering
            id={view.id}
            onDone={onDone}
            onFailed={onFailed}
            onTimeout={onTimeout}
            onBack={toGallery}
          />
        );
      case "error":
        return <ErrorView message={view.message} style={view.style} onRetry={pick} onBack={toGallery} />;
    }
  };

  return (
    <main id="main" className={`${ui["page"] ?? ""} ${styles["page"] ?? ""}`}>
      {body()}
      {platform.kind === "telegram" ? null : <SiteFooter />}
    </main>
  );
}

interface ErrorViewProps {
  readonly message: string;
  readonly style: NewYearStyle | null;
  readonly onRetry: (style: NewYearStyle) => void;
  readonly onBack: () => void;
}

function ErrorView({ message, style, onRetry, onBack }: ErrorViewProps) {
  const { t } = useApp();
  useBackAction(onBack);
  return (
    <section className={ui["stack"]}>
      <p className={ui["notice"]} role="alert">
        {message}
      </p>
      {style === null ? null : (
        <button type="button" className={ui["primary"]} onClick={() => onRetry(style)}>
          {t("web.newyear.retry")}
        </button>
      )}
      <button type="button" className={ui["secondary"]} onClick={onBack}>
        {t("web.newyear.form.back")}
      </button>
    </section>
  );
}
