/**
 * A deliberately small history router: the SPA has nine routes and no nested layouts, so a
 * dependency would buy nothing. Paths are Uzbek, as the product is (`/yangi`, `/tolov`,
 * `/qoshiqlarim`); the return page `/o/<ref>` is the server's (`return_url_for(WEB, ref)`).
 * The public, indexable pages (`/`, `/ru/`, …) come from the route registry (seo/registry.ts);
 * anything that is neither is `notFound`, which the server also answers with a 404
 * (SEO_AND_LLM_SEO_RESEARCH §5.2).
 *
 * The browser's Back button works everywhere — it is the web's stand-in for Telegram's
 * BackButton (platform/web.ts).
 */
import {
  type AnchorHTMLAttributes,
  type MouseEvent,
  type ReactNode,
  createContext,
  useCallback,
  useContext,
  useSyncExternalStore,
} from "react";

import { type PublicRoute, findPublicRoute } from "@/seo/registry";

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

/**
 * The URL being prerendered (entry-server.tsx). There is no `window` under `renderToString`,
 * so the server snapshot reads this instead; in a browser it is `null` and hydration reads the
 * real address, which is the one the server prerendered.
 */
export const ServerLocation = createContext<string | null>(null);

export function useLocation(): Location {
  const serverHref = useContext(ServerLocation);
  const href = useSyncExternalStore(subscribe, snapshot, () => serverHref ?? snapshot());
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
  | { readonly name: "public"; readonly route: PublicRoute }
  | { readonly name: "wizard" }
  | { readonly name: "checkout" }
  | { readonly name: "login" }
  | { readonly name: "order"; readonly ref: string }
  | { readonly name: "song"; readonly orderId: string }
  | { readonly name: "library" }
  | { readonly name: "terms" }
  | { readonly name: "privacy" }
  | { readonly name: "notFound" };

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
} as const;

export function matchRoute(pathname: string): Route {
  const path = pathname.replace(/\/+$/, "") || "/";
  if (path === PATHS.wizard) return { name: "wizard" };
  if (path === PATHS.checkout) return { name: "checkout" };
  if (path === PATHS.login) return { name: "login" };
  if (path === PATHS.library) return { name: "library" };
  if (path === PATHS.terms) return { name: "terms" };
  if (path === PATHS.privacy) return { name: "privacy" };
  const order = /^\/o\/([A-Za-z0-9_-]{1,62})$/.exec(path);
  if (order?.[1] !== undefined) return { name: "order", ref: order[1] };
  const song = /^\/qoshiq\/([0-9a-fA-F-]{36})$/.exec(path);
  if (song?.[1] !== undefined) return { name: "song", orderId: song[1] };
  const page = findPublicRoute(path);
  if (page !== null) return { name: "public", route: page };
  return { name: "notFound" };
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
