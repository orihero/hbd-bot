import { describe, expect, it } from "vitest";

import { translate } from "@/i18n";

import { sectionLabel } from "./LyricsStep";

const uz = (key: string, params?: Readonly<Record<string, string | number>>) =>
  translate("uz_latn", key, params);
const ru = (key: string, params?: Readonly<Record<string, string | number>>) =>
  translate("ru", key, params);

describe("sectionLabel", () => {
  it("shows the model's English tags in the UI language", () => {
    expect(sectionLabel(uz, "verse-1")).toBe("1-kuplet");
    expect(sectionLabel(uz, "chorus")).toBe("Naqarot");
    expect(sectionLabel(uz, "hook")).toBe("Naqarot");
    expect(sectionLabel(uz, "bridge")).toBe("Koʻprik");
    expect(sectionLabel(ru, "Verse 2")).toBe("Куплет 2");
    expect(sectionLabel(ru, "pre-chorus")).toBe("Предприпев");
    expect(sectionLabel(ru, "outro")).toBe("Концовка");
  });

  it("tidies a tag it does not know instead of dropping it", () => {
    expect(sectionLabel(uz, "spoken_part")).toBe("Spoken part");
  });
});
