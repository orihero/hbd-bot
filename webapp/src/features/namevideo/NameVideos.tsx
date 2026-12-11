/**
 * `/yangi-yil` (NEW_YEAR_NAME_VIDEO_SPEC §6): the New Year name videos on the website and in
 * the Mini App. A small state machine — gallery → form → rendering → result — with every view
 * in memory: the URL carries only the optional `?t=` preselection from an `nv_<template>`
 * launch. The photo (if any) lives only in this component's memory until it is submitted.
 */
import { useCallback, useEffect, useRef, useState } from "react";

import type { NameVideoCatalog, NameVideoRender, NameVideoTemplate } from "@/api/schemas";
import { useApp } from "@/app/AppContext";
import { PATHS, useLocation } from "@/app/router";
import { SiteFooter } from "@/components/SiteFooter";
import ui from "@/components/ui.module.css";
import { useBackAction } from "@/components/useBackAction";

import { type NameVideoOffer, PURCHASE_ID, TEMPLATE_ID, failureMessage, startProblem } from "./namevideo";
import styles from "./NameVideos.module.css";
import { TemplateGallery } from "./TemplateGallery";
import { VideoForm, type VideoFormProblem, type VideoFormValues } from "./VideoForm";
import { VideoOffer } from "./VideoOffer";
import { VideoPaying } from "./VideoPaying";
import { VideoRendering } from "./VideoRendering";
import { VideoResult } from "./VideoResult";

export type View =
  | { readonly kind: "gallery" }
  | { readonly kind: "form"; readonly template: NameVideoTemplate }
  | { readonly kind: "rendering"; readonly id: string; readonly template: NameVideoTemplate | null }
  | { readonly kind: "offer"; readonly offer: NameVideoOffer; readonly template: NameVideoTemplate }
  | { readonly kind: "paying"; readonly purchaseId: string; readonly template: NameVideoTemplate | null }
  | { readonly kind: "result"; readonly render: NameVideoRender }
  | { readonly kind: "error"; readonly message: string; readonly template: NameVideoTemplate | null };

type CatalogState =
  | { readonly kind: "loading" }
  | { readonly kind: "failed" }
  | { readonly kind: "ready"; readonly data: NameVideoCatalog };

export function NameVideos() {
  const { t, api, language, platform, startSignIn } = useApp();
  const { search } = useLocation();
  const preselect = search.get("t");
  // `?p=<purchase>`: back from paying for an extra video (the order page sends payers here).
  const returning = search.get("p");
  const [catalog, setCatalog] = useState<CatalogState>({ kind: "loading" });
  const [view, setView] = useState<View>(() =>
    returning !== null && PURCHASE_ID.test(returning)
      ? { kind: "paying", purchaseId: returning, template: null }
      : { kind: "gallery" },
  );
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<VideoFormProblem | null>(null);
  const [values, setValues] = useState<VideoFormValues | null>(null);
  const preselected = useRef(false);

  const loadCatalog = useCallback(() => {
    let live = true;
    void api.listNameVideoTemplates().then((result) => {
      if (!live) return;
      // A failed REFRESH (after a render, for the remaining count) keeps the catalogue it had.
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

  // An `nv_<template>` launch (or a shared `?t=` link) opens that template's form once.
  useEffect(() => {
    if (preselected.current || catalog.kind !== "ready") return;
    preselected.current = true;
    if (preselect === null || !TEMPLATE_ID.test(preselect) || !catalog.data.enabled) return;
    const template = catalog.data.templates.find((item) => item.id === preselect);
    if (template !== undefined) setView({ kind: "form", template });
  }, [catalog, preselect]);

  const toGallery = useCallback(() => {
    setProblem(null);
    setView({ kind: "gallery" });
  }, []);

  const pick = (template: NameVideoTemplate) => {
    platform.haptic("selection");
    setProblem(null);
    setValues((previous) => (previous === null ? null : { ...previous, photo: null }));
    setView({ kind: "form", template });
  };

  const retry = (template: NameVideoTemplate) => {
    platform.haptic("selection");
    setProblem(null);
    setView({ kind: "form", template }); // keeps the name (and the photo) the customer typed
  };

  const signIn = () => {
    void startSignIn(PATHS.namevideo).then((left) => {
      if (!left) setProblem({ field: null, message: t("web.common.error") });
    });
  };

  const submit = async (template: NameVideoTemplate, form: VideoFormValues) => {
    setBusy(true);
    setProblem(null);
    setValues(form);
    const result = await api.startNameVideo({
      templateId: template.id,
      lang: form.lang,
      recipientName: form.recipientName,
      locale: language,
      ...(form.photo === null ? {} : { photo: { mime: form.photo.mime, data: form.photo.data } }),
    });
    setBusy(false);
    if (result.ok) {
      platform.haptic("impact");
      setView({ kind: "rendering", id: result.data.id, template });
      return;
    }
    platform.haptic("error");
    const next = startProblem(t, language, result);
    if (next.kind === "sign_in") signIn();
    else if (next.kind === "offer") setView({ kind: "offer", offer: next.offer, template });
    else if (next.kind === "busy") setView({ kind: "rendering", id: next.id, template });
    else if (next.kind === "field") setProblem({ field: next.field, message: next.message });
    else setProblem({ field: null, message: next.message });
  };

  const onDone = useCallback(
    (render: NameVideoRender) => {
      setView({ kind: "result", render });
      setValues(null); // the photo is not kept once the video exists
      loadCatalog(); // the remaining count moved
    },
    [loadCatalog],
  );

  const errorTemplate =
    view.kind === "rendering" || view.kind === "error" || view.kind === "paying" || view.kind === "offer"
      ? view.template
      : null;
  const offerExpired = useCallback(
    () =>
      setView({ kind: "error", message: t("web.namevideo.offer.expired"), template: errorTemplate }),
    [t, errorTemplate],
  );
  const onFailed = useCallback(
    (failure: NameVideoRender["failure"]) => {
      platform.haptic("error");
      setView({ kind: "error", message: failureMessage(t, failure), template: errorTemplate });
    },
    [t, platform, errorTemplate],
  );
  const onTimeout = useCallback(
    () => setView({ kind: "error", message: failureMessage(t, "timeout"), template: errorTemplate }),
    [t, errorTemplate],
  );

  const body = () => {
    // A finished video is shown whatever the catalogue says now: the switch flipping, or a
    // refresh failing, after the render must not hide the video the customer just made.
    if (view.kind === "result") return <VideoResult render={view.render} onAnother={toGallery} />;
    // A payment in flight is followed whatever the catalogue says now: the money is real.
    if (view.kind === "paying") {
      const template = view.template;
      return (
        <VideoPaying
          purchaseId={view.purchaseId}
          onStarted={(id) => setView({ kind: "rendering", id, template })}
          onCredit={() => {
            loadCatalog(); // the paid credit shows up in the catalogue
            setView({ kind: "error", message: t("web.namevideo.paying.credit"), template });
          }}
          onExpired={offerExpired}
          onMissing={toGallery}
          onBack={toGallery}
        />
      );
    }
    if (catalog.kind === "loading") {
      return <div className={ui["spinner"]} role="status" aria-label={t("web.common.loading")} />;
    }
    if (catalog.kind === "failed" || !catalog.data.enabled || catalog.data.templates.length === 0) {
      return (
        <p className={ui["notice"]} role="alert">
          {t("web.namevideo.error.unavailable")}
        </p>
      );
    }
    const ready = catalog.data;
    switch (view.kind) {
      case "gallery":
        return <TemplateGallery catalog={ready} onPick={pick} />;
      case "form":
        return (
          <VideoForm
            key={view.template.id}
            template={view.template}
            catalog={ready}
            busy={busy}
            problem={problem}
            initial={values}
            onSubmit={(form) => void submit(view.template, form)}
            onSignIn={signIn}
            onBack={toGallery}
          />
        );
      case "rendering":
        return (
          <VideoRendering
            id={view.id}
            onDone={onDone}
            onFailed={onFailed}
            onTimeout={onTimeout}
            onBack={toGallery}
            maxWaitMs={ready.maxWaitS * 1000}
          />
        );
      case "offer":
        return (
          <VideoOffer
            offer={view.offer}
            onPaying={(purchaseId) => setView({ kind: "paying", purchaseId, template: view.template })}
            onExpired={offerExpired}
            onBack={toGallery}
          />
        );
      case "error":
        return <ErrorView message={view.message} template={view.template} onRetry={retry} onBack={toGallery} />;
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
  readonly template: NameVideoTemplate | null;
  readonly onRetry: (template: NameVideoTemplate) => void;
  readonly onBack: () => void;
}

function ErrorView({ message, template, onRetry, onBack }: ErrorViewProps) {
  const { t } = useApp();
  useBackAction(onBack);
  return (
    <section className={ui["stack"]}>
      <p className={ui["notice"]} role="alert">
        {message}
      </p>
      {template === null ? null : (
        <button type="button" className={ui["primary"]} onClick={() => onRetry(template)}>
          {t("web.namevideo.retry")}
        </button>
      )}
      <button type="button" className={ui["secondary"]} onClick={onBack}>
        {t("web.namevideo.form.back")}
      </button>
    </section>
  );
}
