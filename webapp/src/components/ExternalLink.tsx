import type { AnchorHTMLAttributes, MouseEvent } from "react";

import { useApp } from "@/app/AppContext";

export interface ExternalLinkProps extends AnchorHTMLAttributes<HTMLAnchorElement> {
  readonly href: string;
}

/**
 * An `<a>` to a page outside the app (help in the bot's chat, a share fallback, Rahmat).
 *
 * On the website it is a plain anchor. In the Mini App, following it would move the Mini App's
 * own webview (or Telegram Web's iframe) away from the app — losing the in-memory bearer and
 * the MainButton/BackButton wiring — so the click goes through
 * {@link Platform.openLinkNatively} instead (`openTelegramLink` for `t.me`, `openLink` for the
 * rest) and the anchor's default is cancelled.
 */
export function ExternalLink({ href, onClick, children, ...rest }: ExternalLinkProps) {
  const { platform } = useApp();
  const handle = (event: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(event);
    if (event.defaultPrevented) return;
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    if (platform.openLinkNatively(href)) event.preventDefault();
  };
  return (
    <a {...rest} href={href} onClick={handle}>
      {children}
    </a>
  );
}
