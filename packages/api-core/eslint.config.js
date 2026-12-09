import { strictConfig } from "@bayram/eslint-config";

/* This package IS the API layer, so the whole of src/ may name `fetch`. */
export default strictConfig({
  tsconfigRootDir: import.meta.dirname,
  apiGlobs: ["src/**/*.ts"],
});
