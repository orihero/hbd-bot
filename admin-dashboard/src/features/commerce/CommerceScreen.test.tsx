/**
 * Sales & promotions (DECISIONS.md D34). What this screen would be wrong without:
 *
 * 1. **Every field shows what is in force and the default**, and a price in whole soʻm.
 * 2. **Save sends only the changed keys, the version they were made from and a reason.**
 * 3. **A 409 reloads and says so** instead of overwriting somebody else's save.
 * 4. **A `STEP_UP_REQUIRED` opens the password prompt** for `commerce.write` on `commerce`,
 *    then replays the identical body.
 * 5. **Non-owners read it all and can change nothing.**
 */

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { ApiFailure } from "@/api/client";
import type { CommerceConfig } from "@/api/commerce";
import { en } from "@/i18n/locales/en";
import type { AdminRole } from "@/lib/rbac";
import { useAuthStore } from "@/state/auth";

import { CommerceScreen } from "./CommerceScreen";
import { NOTHING_SAVED } from "./fixtures";

const { getCommerce, setCommerce, getCommerceHistory, stepUp } = vi.hoisted(() => ({
  getCommerce: vi.fn(),
  setCommerce: vi.fn(),
  getCommerceHistory: vi.fn(),
  stepUp: vi.fn(),
}));

vi.mock("@/api/commerce", async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>();
  return { ...actual, getCommerce, setCommerce, getCommerceHistory };
});

vi.mock("@/api/reveal", async (importOriginal) => {
  const actual = await importOriginal<Record<string, unknown>>();
  return { ...actual, stepUp };
});

function failure(code: string, status: number, details: Record<string, unknown> | null = null): ApiFailure {
  return {
    ok: false,
    code,
    message: code,
    status,
    endpoint: "POST /api/config/commerce",
    correlationId: "c0ffee",
    issues: null,
    details,
    retryAfterS: null,
  };
}

const SAVED: CommerceConfig = {
  ...NOTHING_SAVED,
  version: 1,
  updatedAt: "2026-12-09T10:00:00Z",
  updatedBy: "owner_user",
  items: NOTHING_SAVED.items.map((item) =>
    item.key === "song_price_minor" ? { ...item, value: 2_000_000, override: 2_000_000 } : item,
  ),
};

function signIn(role: AdminRole): void {
  useAuthStore.setState({
    account: {
      id: "1",
      username: `${role}_user`,
      role,
      mustChangePassword: false,
      lastLoginAt: null,
    },
  });
}

function renderScreen(): void {
  const client = new QueryClient({
    defaultOptions: { queries: { retry: false, gcTime: 0 }, mutations: { retry: false } },
  });
  render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={["/config"]}>
        <CommerceScreen />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

async function changeSongPrice(user: ReturnType<typeof userEvent.setup>, som: string): Promise<void> {
  const input = await screen.findByTestId("commerce-field-song_price_minor-input");
  await user.clear(input);
  await user.type(input, som);
}

async function saveWithReason(user: ReturnType<typeof userEvent.setup>): Promise<HTMLElement> {
  await user.click(screen.getByRole("button", { name: /^Save 1 change/ }));
  const dialog = await screen.findByRole("dialog");
  await user.selectOptions(within(dialog).getByTestId("reason-code"), "routine_ops");
  await user.click(within(dialog).getByRole("button", { name: /^Save 1 change/ }));
  return dialog;
}

beforeEach(() => {
  vi.clearAllMocks();
  getCommerce.mockResolvedValue({ ok: true, data: NOTHING_SAVED });
  getCommerceHistory.mockResolvedValue({ ok: true, data: { versions: [] } });
  setCommerce.mockResolvedValue({ ok: true, data: SAVED });
  stepUp.mockResolvedValue({
    ok: true,
    data: {
      scope: "commerce.write:commerce",
      grantedAt: "2026-12-09T10:00:00Z",
      expiresAt: "2026-12-09T10:05:00Z",
    },
  });
});

afterEach(() => {
  useAuthStore.setState({ account: null });
});

describe("CommerceScreen", () => {
  it("renders each field's value in force and its default, prices in soʻm", async () => {
    signIn("owner");
    renderScreen();

    const price = await screen.findByTestId("commerce-field-song_price_minor");
    expect(within(price).getByTestId("commerce-field-song_price_minor-value")).toHaveTextContent(
      "In force: 15 000 soʻm",
    );
    expect(within(price).getByTestId("commerce-field-song_price_minor-default")).toHaveTextContent(
      "Default: 15 000 soʻm",
    );
    expect(screen.getByTestId("commerce-field-song_price_minor-input")).toHaveValue(15000);
    // The two prepared products carry the badge; the song does not.
    expect(within(screen.getByTestId("commerce-card-postcard")).getByText(en.commerce.prepared))
      .toBeInTheDocument();
    expect(within(screen.getByTestId("commerce-card-song")).queryByText(en.commerce.prepared))
      .not.toBeInTheDocument();
    expect(screen.getByTestId("commerce-ttl-note")).toHaveTextContent("about 10 seconds");
    expect(screen.getByTestId("commerce-welcome-liability")).toHaveTextContent(
      "Worst case per day: 4 500 000 soʻm",
    );
  });

  it("sends only the changed key, in tiyin, with baseVersion and the reason", async () => {
    const user = userEvent.setup();
    signIn("owner");
    renderScreen();

    await changeSongPrice(user, "20000");
    await saveWithReason(user);

    await waitFor(() => {
      expect(setCommerce).toHaveBeenCalledTimes(1);
    });
    expect(setCommerce.mock.calls[0]?.[0]).toEqual({
      reasonCode: "routine_ops",
      baseVersion: 0,
      changes: { song_price_minor: 2_000_000 },
    });
    expect(await screen.findByTestId("commerce-saved")).toHaveTextContent("version 1");
  });

  it("withholds Save while a value is out of bounds", async () => {
    const user = userEvent.setup();
    signIn("owner");
    renderScreen();

    await changeSongPrice(user, "5");

    expect(screen.getByRole("alert")).toHaveTextContent("1 000 to 1 000 000");
    expect(screen.getByRole("button", { name: /^Save/ })).toBeDisabled();
  });

  it("reloads with a notice on a 409 instead of overwriting", async () => {
    const user = userEvent.setup();
    signIn("owner");
    setCommerce.mockResolvedValueOnce(failure("CONFLICT", 409, { currentVersion: 1 }));
    renderScreen();
    await screen.findByTestId("commerce-field-song_price_minor");
    getCommerce.mockResolvedValue({ ok: true, data: SAVED });

    await changeSongPrice(user, "20000");
    await saveWithReason(user);

    expect(await screen.findByTestId("commerce-conflict")).toHaveTextContent(
      en.commerce.conflict,
    );
    await waitFor(() => {
      expect(getCommerce).toHaveBeenCalledTimes(2);
    });
    expect(setCommerce).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
  });

  it("answers a step-up refusal with the prompt for commerce.write, then replays the body", async () => {
    const user = userEvent.setup();
    signIn("owner");
    setCommerce
      .mockResolvedValueOnce(
        failure("STEP_UP_REQUIRED", 403, { stepUpAction: "commerce.write", subjectId: "commerce" }),
      )
      .mockResolvedValueOnce({ ok: true, data: SAVED });
    renderScreen();

    await changeSongPrice(user, "20000");
    await saveWithReason(user);

    const prompt = await screen.findByTestId("step-up-dialog");
    expect(within(prompt).getByText("commerce.write")).toBeInTheDocument();
    await user.type(within(prompt).getByLabelText(/password/i), "the-owners-own-password");
    await user.click(
      within(prompt).getByRole("button", { name: en.reveal.stepUpDialog.submit }),
    );

    await waitFor(() => {
      expect(setCommerce).toHaveBeenCalledTimes(2);
    });
    expect(setCommerce.mock.calls[1]?.[0]).toEqual(setCommerce.mock.calls[0]?.[0]);
    expect(stepUp.mock.calls[0]?.[0]).toMatchObject({
      scope: "commerce.write",
      subjectId: "commerce",
    });
  });

  it("is read-only for a non-owner", async () => {
    signIn("admin");
    renderScreen();

    expect(await screen.findByTestId("commerce-read-only")).toHaveTextContent(
      en.commerce.readOnly,
    );
    expect(screen.getByTestId("commerce-field-song_price_minor-input")).toBeDisabled();
    expect(screen.getByTestId("commerce-field-song_sale_enabled-input")).toBeDisabled();
    expect(screen.queryByRole("button", { name: /^Save/ })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: en.commerce.revert })).not.toBeInTheDocument();
  });

  it("offers revert on an overridden key and sends null for it", async () => {
    const user = userEvent.setup();
    signIn("owner");
    getCommerce.mockResolvedValue({ ok: true, data: SAVED });
    renderScreen();

    await user.click(await screen.findByRole("button", { name: en.commerce.revert }));
    await user.click(screen.getByRole("button", { name: /^Save 1 change/ }));
    const dialog = await screen.findByRole("dialog");
    await user.selectOptions(within(dialog).getByTestId("reason-code"), "routine_ops");
    await user.click(within(dialog).getByRole("button", { name: /^Save 1 change/ }));

    await waitFor(() => {
      expect(setCommerce).toHaveBeenCalledTimes(1);
    });
    expect(setCommerce.mock.calls[0]?.[0]).toMatchObject({
      baseVersion: 1,
      changes: { song_price_minor: null },
    });
  });

  it("warns that a name-video price above 0 keeps the videos off", async () => {
    const user = userEvent.setup();
    signIn("owner");
    renderScreen();

    const input = await screen.findByTestId("commerce-field-namevideo_price_credits-input");
    expect(screen.queryByTestId("commerce-namevideo-warning")).not.toBeInTheDocument();
    await user.clear(input);
    await user.type(input, "1");

    expect(screen.getByTestId("commerce-namevideo-warning")).toHaveTextContent("§2.4");
  });
});
