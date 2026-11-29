import { useApp } from "@/app/AppContext";
import { CUSTOM_OCCASION, FALLBACK_OCCASIONS, OCCASION_EMOJI, occasionLabel } from "@/app/labels";
import ui from "@/components/ui.module.css";

export interface OccasionStepProps {
  readonly value: string | null;
  readonly onChange: (occasion: string) => void;
  readonly titleId: string;
}

/** W-2 step 1 (MA-1's grid): the offered occasions, "✨ Boshqa sabab" as the last, wide row. */
export function OccasionStep({ value, onChange, titleId }: OccasionStepProps) {
  const { t, catalog } = useApp();
  const offered = catalog?.occasions ?? [...FALLBACK_OCCASIONS];
  const grid = offered.filter((occasion) => occasion !== CUSTOM_OCCASION);
  const hasCustom = offered.includes(CUSTOM_OCCASION);
  const chip = (occasion: string, className: string | undefined) => (
    <button
      key={occasion}
      type="button"
      aria-pressed={value === occasion}
      className={className}
      onClick={() => onChange(occasion)}
    >
      <span className={ui["chipEmoji"]} aria-hidden="true">
        {OCCASION_EMOJI[occasion] ?? "🎵"}
      </span>
      {occasionLabel(t, occasion)}
    </button>
  );
  return (
    <section className={ui["stack"]}>
      <h1 id={titleId} className={ui["title"]}>
        {t("web.wizard.occasion.title")}
      </h1>
      <div role="group" aria-labelledby={titleId} className={ui["stack"]}>
        <div className={ui["chipGrid"]}>{grid.map((occasion) => chip(occasion, ui["chip"]))}</div>
        {hasCustom ? chip(CUSTOM_OCCASION, ui["wideChip"]) : null}
      </div>
    </section>
  );
}
