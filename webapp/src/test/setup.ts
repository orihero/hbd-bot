import "@testing-library/jest-dom/vitest";

import { cleanup } from "@testing-library/react";
import { afterEach, vi } from "vitest";

// The prerender's tests run in Node (`@vitest-environment node`), where there is no window.
if (typeof window !== "undefined") installBrowserFakes();

function installBrowserFakes(): void {
  // jsdom does not implement scrolling; the router scrolls to the top on every navigation.
  window.scrollTo = () => undefined;

  /** An in-memory Storage: on newer Node, jsdom's `localStorage` is shadowed and undefined. */
  class MemoryStorage implements Storage {
    private readonly items = new Map<string, string>();
    get length(): number {
      return this.items.size;
    }
    clear(): void {
      this.items.clear();
    }
    getItem(key: string): string | null {
      return this.items.get(key) ?? null;
    }
    key(index: number): string | null {
      return [...this.items.keys()][index] ?? null;
    }
    removeItem(key: string): void {
      this.items.delete(key);
    }
    setItem(key: string, value: string): void {
      this.items.set(key, value);
    }
  }

  for (const name of ["localStorage", "sessionStorage"] as const) {
    if (typeof (window as Partial<Window>)[name]?.getItem !== "function") {
      Object.defineProperty(window, name, { configurable: true, value: new MemoryStorage() });
    }
  }

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
    window.history.replaceState(null, "", "/");
    window.localStorage.clear();
    window.sessionStorage.clear();
  });
}
