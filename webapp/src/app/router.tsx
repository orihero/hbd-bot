/**
 * A deliberately small history router: the SPA has eleven routes and no nested layouts, so a
 * dependency would buy nothing. Paths are Uzbek, as the product is (`/yangi`, `/tolov`,
 * `/qoshiqlarim`, `/tabriknomalar`, `/yangi-yil`); the return page `/o/<ref>` is the
 * server's (`return_url_for(WEB, ref)`). The name videos' first path, `/ismli-video`, is kept
 * as a client-side redirect to `/yangi-yil` (query string preserved) so old links still land.
 *
 * The browser's Back button works everywhere — it is the web's stand-in for Telegram's
 * BackButton (platform/web.ts).
 */
import {
  type AnchorHTMLAttributes,
  type MouseEvent,
  type ReactNode,
  useCallback,
  useSyncExternalStore,
} from "react";

const NAVIGATE_EVENT = "bayram:navigate";

export interface Location {
  readonly pathname: string;
  readonly search: URLSearchParams;
  readonly hash: string;
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  window.addEventListener(NAVIGATE_EVENT, onChange);
  return () => {
    window.removeEventListener("popstate", onChange);
    window.removeEventListener(NAVIGATE_EVENT, onChange);
  };
}

function snapshot(): string {
  return window.location.pathname + window.location.search + window.location.hash;
}

export function useLocation(): Location {
  const href = useSyncExternalStore(subscribe, snapshot, snapshot);
  const url = new URL(href, "https://app.invalid");
  return { pathname: url.pathname, search: url.searchParams, hash: url.hash };
}

/** Go to a same-origin path. `replace` keeps Back from returning to the current entry. */
export function navigate(path: string, options: { readonly replace?: boolean } = {}): void {
  if (options.replace === true) window.history.replaceState(null, "", path);
  else window.history.pushState(null, "", path);
  window.dispatchEvent(new Event(NAVIGATE_EVENT));
  window.scrollTo(0, 0);
}

export function useNavigate(): typeof navigate {
  return useCallback(navigate, []);
}

export type Route =
  | { readonly name: "landing" }
  | { readonly name: "wizard" }
  | { readonly name: "checkout" }
  | { readonly name: "login" }
  | { readonly name: "order"; readonly ref: string }
  | { readonly name: "song"; readonly orderId: string }
  | { readonly name: "library" }
  | { readonly name: "terms" }
  | { readonly name: "privacy" }
  | { readonly name: "newyear" }
  | { readonly name: "namevideo" }
  /** The retired `/ismli-video`: App.tsx replaces it with `/yangi-yil`, query string kept. */
  | { readonly name: "namevideoLegacy" };

export const PATHS = {
  landing: "/",
  wizard: "/yangi",
  checkout: "/tolov",
  login: "/kirish",
  library: "/qoshiqlarim",
  order: (ref: string) => `/o/${encodeURIComponent(ref)}`,
  song: (orderId: string) => `/qoshiq/${encodeURIComponent(orderId)}`,
  wizardStep: (step: number) => `/yangi?step=${String(step)}`,
  /** A new song: the wizard forgets the stored draft, so nothing from the last one is prefilled. */
  newSong: "/yangi?step=1&new=1",
  terms: "/shartlar",
  privacy: "/maxfiylik",
  /** New Year cards (NEW_YEAR_CARDS_SPEC §6.1); the bot's web_app button opens it directly. */
  newyear: "/tabriknomalar",
  /** The gallery with one card preselected (a `ny_<style>` launch). */
  newyearStyle: (styleId: string) => `/tabriknomalar?style=${encodeURIComponent(styleId)}`,
  /** New Year name videos (NEW_YEAR_NAME_VIDEO_SPEC §6.1); the bot's web_app button opens it directly. */
  namevideo: "/yangi-yil",
  /** The feature's first path (owner, 2026-12-09: no "Ismli"); redirects to `namevideo`. */
  namevideoLegacy: "/ismli-video",
  /** The gallery with one template preselected (an `nv_<template>` launch). */
  namevideoTemplate: (templateId: string) => `/yangi-yil?t=${encodeURIComponent(templateId)}`,
  /** Back from paying for an extra name video (NEW_YEAR_NAME_VIDEO_SPEC §10.6). */
  namevideoPurchase: (purchaseId: string) => `/yangi-yil?p=${encodeURIComponent(purchaseId)}`,
} as const;

export function matchRoute(pathname: string): Route {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === PATHS.wizard) return { name: "wizard" };
  if (path === PATHS.checkout) return { name: "checkout" };
  if (path === PATHS.login) return { name: "login" };
  if (path === PATHS.library) return { name: "library" };
  if (path === PATHS.terms) return { name: "terms" };
  if (path === PATHS.privacy) return { name: "privacy" };
  if (path === PATHS.newyear) return { name: "newyear" };
  if (path === PATHS.namevideo) return { name: "namevideo" };
  if (path === PATHS.namevideoLegacy) return { name: "namevideoLegacy" };
  const order = /^\/o\/([A-Za-z0-9_-]{1,62})$/.exec(path);
  if (order?.[1] !== undefined) return { name: "order", ref: order[1] };
  const song = /^\/qoshiq\/([0-9a-fA-F-]{36})$/.exec(path);
  if (song?.[1] !== undefined) return { name: "song", orderId: song[1] };
  return { name: "landing" };
}

export interface LinkProps extends AnchorHTMLAttributes<HTMLAnchorElement> {
  readonly to: string;
  readonly children: ReactNode;
}

/** An `<a href>` that navigates in-app on a plain left click and lets the browser do the rest. */
export function Link({ to, children, onClick, ...rest }: LinkProps) {
  const handle = (event: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(event);
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.ctrlKey ||
      event.shiftKey ||
      event.altKey
    ) {
      return;
    }
    event.preventDefault();
    navigate(to);
  };
  return (
    <a href={to} onClick={handle} {...rest}>
      {children}
    </a>
  );
}
