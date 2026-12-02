/**
 * The strict flat ESLint config, as a factory, so each package passes its own tsconfig root.
 *
 * Taken from admin-dashboard/eslint.config.js (WEB_AND_MINI_APP_BUILD_PLAN §4.7). The admin
 * console still carries its own copy of the same rules; moving it onto this package is a later,
 * separate change, so the two must be edited together until then.
 *
 * The one rule that is a design decision rather than hygiene: `fetch` may be named only under
 * the package's API directory (`apiGlobs`), because the client there never throws and a bare
 * `fetch` elsewhere is how an unhandled rejection reaches a screen.
 */

import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

/**
 * @param {object} options
 * @param {string} options.tsconfigRootDir  `import.meta.dirname` of the calling config file.
 * @param {string[]} [options.project]      tsconfig(s) for type-aware linting.
 * @param {string[]} [options.files]        what the strict, typed block lints.
 * @param {string[]} [options.apiGlobs]     the only files allowed to name `fetch`.
 * @param {string[]} [options.ignores]
 */
export function strictConfig({
  tsconfigRootDir,
  project = ["./tsconfig.json"],
  files = ["src/**/*.{ts,tsx}"],
  apiGlobs = ["src/api/**/*.ts"],
  ignores = [],
}) {
  return tseslint.config(
    { ignores: ["dist", "node_modules", "**/*.d.ts", ...ignores] },
    {
      extends: [js.configs.recommended, ...tseslint.configs.strictTypeChecked],
      files,
      languageOptions: {
        ecmaVersion: 2022,
        globals: globals.browser,
        parserOptions: { project, tsconfigRootDir },
      },
      plugins: { "react-hooks": reactHooks },
      rules: {
        ...reactHooks.configs.recommended.rules,
        /* The client never throws; a rejected promise nobody awaited is how it starts to. */
        "@typescript-eslint/no-floating-promises": "error",
        "@typescript-eslint/consistent-type-imports": [
          "error",
          { prefer: "type-imports", fixStyle: "inline-type-imports" },
        ],
        "@typescript-eslint/use-unknown-in-catch-callback-variable": "error",
        "no-restricted-globals": [
          "error",
          { name: "fetch", message: "Call the API through the never-throw client in src/api/." },
        ],
        /* Zustand's documented action idiom is `(x) => set({x})`; bracing every one buys nothing. */
        "@typescript-eslint/no-confusing-void-expression": "off",
        /* `ApiResult<void>` is the right type for an empty 204. */
        "@typescript-eslint/no-invalid-void-type": "off",
      },
    },
    {
      files: apiGlobs,
      rules: { "no-restricted-globals": "off" },
    },
    {
      files: ["*.config.ts", "*.config.js"],
      extends: [js.configs.recommended, ...tseslint.configs.recommended],
      languageOptions: {
        globals: globals.node,
        parserOptions: { project: null },
      },
    },
  );
}
