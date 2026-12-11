import glow from "./Glow.module.css";

export interface GlowTextProps {
  readonly text: string;
  /** `light` (the page, cards) adds a faint dark edge; `band` is the royal-blue header. */
  readonly surface?: "light" | "band";
}

/**
 * The New Year greetings' glowing title, "Festive aurora" (components/Glow.module.css): the ONE
 * place the effect lives. Put it INSIDE the heading or link, so the element keeps its role and
 * its accessible name is exactly `text` (a plain text node).
 */
export function GlowText({ text, surface = "light" }: GlowTextProps) {
  const edge = surface === "light" ? ` ${glow["onLight"] ?? ""}` : "";
  return <span className={`${glow["glow"] ?? ""}${edge}`}>{text}</span>;
}
