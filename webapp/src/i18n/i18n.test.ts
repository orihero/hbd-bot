import { describe, expect, it } from "vitest";

import en from "./generated/en.json";
import ru from "./generated/ru.json";
import uzCyrl from "./generated/uz_cyrl.json";
import uzLatn from "./generated/uz_latn.json";
import { translate } from "./index";

describe("translate", () => {
  it("fills placeholders and keeps unknown ones", () => {
    expect(translate("en", "web.landing.price_from", { price: "49 000" })).toBe(
      "From 49 000 soʻm",
    );
    expect(translate("en", "web.landing.price_from")).toBe("From {price} soʻm");
  });

  it("degrades a missing key to the key itself", () => {
    expect(translate("ru", "web.nope")).toBe("web.nope");
  });

  it("ships the same keys in every language", () => {
    const keys = Object.keys(en).sort();
    for (const catalog of [ru, uzCyrl, uzLatn]) expect(Object.keys(catalog).sort()).toEqual(keys);
  });
});
