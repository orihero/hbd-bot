import { defineConfig } from "vitest/config";

/* Node, not jsdom: the client needs `fetch`, `Response` and `DOMException`, all global in Node. */
export default defineConfig({
  test: {
    environment: "node",
    include: ["src/**/*.test.ts"],
  },
});
