import { useEffect } from "react";

import { Landing } from "@/features/landing/Landing";
import { DEFAULT_LANGUAGE, translate } from "@/i18n";
import type { Platform } from "@/platform";

export interface AppProps {
  readonly platform: Platform;
}

export function App({ platform }: AppProps) {
  const language = DEFAULT_LANGUAGE;

  useEffect(() => {
    document.documentElement.dataset["theme"] = platform.colorScheme();
    platform.setPrimaryAction({
      label: translate(language, "web.landing.cta"),
      onPress: () => {
        /* The wizard arrives in M1. */
      },
    });
    platform.ready();
    return () => platform.setPrimaryAction(null);
  }, [platform, language]);

  return <Landing language={language} platform={platform} />;
}
