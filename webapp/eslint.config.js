import { strictConfig } from "@bayram/eslint-config";

export default strictConfig({ tsconfigRootDir: import.meta.dirname, ignores: ["dist-ssr"] });
