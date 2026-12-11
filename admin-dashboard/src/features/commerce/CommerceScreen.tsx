/**
 * `/config` — Sales & promotions: prices, sale switches and the new-user welcome gift
 * (DECISIONS.md D34).
 *
 * ## Three numbers per field
 *
 * Every field shows what is IN FORCE, whether the owner has OVERRIDDEN it, and the ENV DEFAULT a
 * revert falls back to. "Unknown" is printed when the bot has not published its defaults — a
 * guessed price on a money screen is worse than an honest blank.
 *
 * ## One save, one version
 *
 * Edits collect locally; one Save sends only the keys whose stored value would change, plus the
 * version the edits were made from. The server refuses a stale version with a 409, and the
 * screen then reloads and says so rather than overwriting somebody else's save. The save goes
 * through a reason dialog (every money action carries a reason code) and, on the server's
 * `STEP_UP_REQUIRED`, through the shared `StepUpDialog` for `commerce.write` on `commerce`.
 *
 * ## Owner only, and everyone can look
 *
 * Every role reads; only the owner edits. Other roles get the same screen with the inputs
 * disabled and a sentence saying why, rather than a hidden section.
 */

import { useMemo, useState, type JSX, type ReactNode } from "react";

import {
  type CommerceConfig,
  type CommerceItem,
  type CommerceKey,
  type CommerceProduct,
  type CommerceVersion,
  type SetCommerceRequest,
} from "@/api/commerce";
import { stepUpTargetOf } from "@/api/reveal";
import { Badge } from "@/components/Badge";
import { ConfirmDialog } from "@/components/ConfirmDialog";
import { CELL_SECONDARY_CLASS, DataTable, type Column } from "@/components/DataTable";
import { EmptyState } from "@/components/EmptyState";
import { ErrorNote } from "@/components/ErrorNote";
import { Toolbar, ToolbarButton } from "@/components/Toolbar";
import { formatCount, formatInstant } from "@/features/dashboard/adapt";
import { StepUpDialog } from "@/features/reveal";
import { FIELD_CONTROL_CLASS } from "@/features/reveal/controls";
import {
  EMPTY_REASON,
  ReasonFieldset,
  canSubmitReason,
  reasonBodyOf,
  type ReasonState,
} from "@/features/users/ReasonFieldset";
import { useI18n } from "@/i18n";
import type { TranslationPath } from "@/i18n/types";
import { failureOf } from "@/lib/adminQuery";
import { useCanManageConfig } from "@/lib/rbac";

import {
  REVERT,
  buildChanges,
  changeCount,
  displayBounds,
  initialText,
  itemOf,
  parseEdit,
  toDisplay,
  worstCaseDailyLiabilityMinor,
  type Edit,
  type Edits,
} from "./commerceForm";
import { useCommerce, useCommerceHistory, useSetCommerce } from "./useCommerce";

/** The step-up subject: one settings document, so one fixed string. */
export const COMMERCE_STEP_UP_SUBJECT = "commerce";

const FIELD_LABEL_KEYS: Readonly<Record<CommerceKey, TranslationPath>> = {
  song_price_minor: "commerce.fields.songPriceMinor",
  song_sale_enabled: "commerce.fields.songSaleEnabled",
  postcard_price_minor: "commerce.fields.postcardPriceMinor",
  postcard_sale_enabled: "commerce.fields.postcardSaleEnabled",
  namevideo_enabled: "commerce.fields.namevideoEnabled",
  namevideo_price_credits: "commerce.fields.namevideoPriceCredits",
  welcome_credits_enabled: "commerce.fields.welcomeCreditsEnabled",
  welcome_credits: "commerce.fields.welcomeCredits",
  welcome_daily_cap: "commerce.fields.welcomeDailyCap",
};

const PRODUCT_KEYS: Readonly<
  Record<CommerceProduct, { readonly title: TranslationPath; readonly body: TranslationPath }>
> = {
  song: { title: "commerce.products.song.title", body: "commerce.products.song.body" },
  postcard: { title: "commerce.products.postcard.title", body: "commerce.products.postcard.body" },
  namevideo: {
    title: "commerce.products.namevideo.title",
    body: "commerce.products.namevideo.body",
  },
  welcome: { title: "commerce.products.welcome.title", body: "commerce.products.welcome.body" },
};

const PRODUCT_ORDER: readonly CommerceProduct[] = ["song", "postcard", "namevideo", "welcome"];

function isCommerceKey(name: string): name is CommerceKey {
  return name in FIELD_LABEL_KEYS;
}

export function CommerceScreen(): JSX.Element {
  const { t } = useI18n();
  const config = useCommerce();
  const history = useCommerceHistory();
  const save = useSetCommerce();
  const canEdit = useCanManageConfig();

  const [edits, setEdits] = useState<Edits>({});
  /** The version the edits were made FROM; a refetch underneath them must not move it. */
  const [editBase, setEditBase] = useState<number | null>(null);
  const [isDialogOpen, setDialogOpen] = useState(false);
  const [reason, setReason] = useState<ReasonState>(EMPTY_REASON);
  const [notice, setNotice] = useState<"conflict" | { readonly saved: number } | null>(null);
  /** The exact request a step-up refusal interrupted, replayed unchanged after the grant. */
  const [held, setHeld] = useState<SetCommerceRequest | null>(null);

  const failure = failureOf(save.error);
  const stepUpTarget = stepUpTargetOf(failure);
  const data = config.data;
  const built = useMemo(
    () => (data === undefined ? null : buildChanges(data, edits)),
    [data, edits],
  );
  const pending = built === null ? 0 : changeCount(built);
  const invalid = built?.invalid ?? [];

  function edit(key: CommerceKey, next: Edit | undefined): void {
    if (data !== undefined && editBase === null) setEditBase(data.version);
    setNotice(null);
    setEdits((current) => {
      const kept = Object.entries(current).filter(([name]) => name !== key);
      return Object.fromEntries(next === undefined ? kept : [...kept, [key, next]]);
    });
  }

  function discard(): void {
    setEdits({});
    setEditBase(null);
  }

  function closeDialog(): void {
    setDialogOpen(false);
    setReason(EMPTY_REASON);
    setHeld(null);
    save.reset();
  }

  function send(request: SetCommerceRequest): void {
    setHeld(request);
    save.mutate(request, {
      onSuccess: (result) => {
        discard();
        closeDialog();
        setNotice({ saved: result.version });
      },
      onError: (error) => {
        if (error.status === 409) {
          // Somebody saved in between. Their version is the truth now: reload, drop the
          // edits made against the old one, and say so.
          discard();
          closeDialog();
          setNotice("conflict");
          void config.refetch();
        }
      },
    });
  }

  function confirm(): void {
    const body = reasonBodyOf(reason);
    if (body === null || built === null || data === undefined) return;
    send({ ...body, baseVersion: editBase ?? data.version, changes: built.changes });
  }

  if (data === undefined) {
    return (
      <Shell title={t("commerce.title")} subtitle={t("commerce.subtitle")}>
        {config.error === null ? null : (
          <ErrorNote
            tone={config.error.status === 403 ? "denied" : "error"}
            title={t("commerce.loadFailed")}
            message={config.error.message}
            onRetry={() => {
              void config.refetch();
            }}
            isRetrying={config.isFetching}
            retryable={config.error.status !== 403}
          />
        )}
      </Shell>
    );
  }

  const subtitle =
    data.version === 0
      ? t("commerce.neverSaved")
      : t("commerce.lastSaved", {
          version: data.version,
          username: data.updatedBy ?? "—",
          at: data.updatedAt === null ? "—" : formatInstant(data.updatedAt),
        });

  return (
    <Shell
      title={t("commerce.title")}
      subtitle={subtitle}
      actions={
        canEdit ? (
          <>
            <ToolbarButton
              variant="secondary"
              disabled={pending === 0 && invalid.length === 0}
              onClick={discard}
            >
              {t("commerce.discard")}
            </ToolbarButton>
            <ToolbarButton
              variant="primary"
              disabled={pending === 0 || invalid.length > 0}
              onClick={() => {
                save.reset();
                setReason(EMPTY_REASON);
                setDialogOpen(true);
              }}
            >
              {pending === 0
                ? t("commerce.save")
                : t("commerce.saveCount", { count: pending })}
            </ToolbarButton>
          </>
        ) : null
      }
    >
      <Note testId="commerce-ttl-note">
        {t("commerce.ttlNote", { seconds: data.ttlSeconds })} {t("commerce.openIntentsNote")}
      </Note>
      {canEdit ? null : <Note testId="commerce-read-only">{t("commerce.readOnly")}</Note>}
      {data.envDefaultsKnown ? null : <Note>{t("commerce.envUnknown")}</Note>}
      {notice === "conflict" ? (
        <Note testId="commerce-conflict" tone="warning">
          {t("commerce.conflict")}
        </Note>
      ) : null}
      {notice !== null && notice !== "conflict" ? (
        <Note testId="commerce-saved">{t("commerce.saved", { version: notice.saved })}</Note>
      ) : null}

      <div className="grid gap-4 lg:grid-cols-2">
        {PRODUCT_ORDER.map((product) => (
          <ProductCard
            key={product}
            product={product}
            config={data}
            edits={edits}
            canEdit={canEdit}
            onEdit={edit}
          />
        ))}
      </div>

      <HistorySection
        versions={history.data?.versions ?? []}
        isLoading={history.isPending}
      />

      <ConfirmDialog
        isOpen={isDialogOpen && stepUpTarget === null}
        onClose={closeDialog}
        title={t("commerce.dialog.title")}
        description={t("commerce.dialog.body", { seconds: data.ttlSeconds })}
        confirmLabel={t("commerce.dialog.confirm", { count: pending })}
        pendingLabel={t("commerce.dialog.pending")}
        isPending={save.isPending}
        isConfirmDisabled={!canSubmitReason(reason) || pending === 0}
        onConfirm={confirm}
        reason={{
          label: t("commerce.dialog.reasonLabel"),
          hint: t("commerce.dialog.reasonHint"),
          value: reason.text,
          isRequired: false,
          onChange: (text) => {
            setReason((current) => ({ ...current, text }));
          },
        }}
        error={
          save.error === null || stepUpTarget !== null || save.error.status === 409 ? undefined : (
            <ErrorNote
              tone={save.error.status === 403 ? "denied" : "error"}
              title={t("commerce.failedTitle")}
              message={save.error.message}
              hint={
                save.error.correlationId === null
                  ? undefined
                  : `${save.error.endpoint} · ${save.error.correlationId}`
              }
              retryable={false}
            />
          )
        }
      >
        <div className="flex flex-col gap-3">
          <ul className="m-0 flex list-none flex-col gap-1 p-0" data-testid="commerce-change-list">
            {built === null
              ? null
              : Object.entries(built.changes).map(([key, value]) => {
                  if (!isCommerceKey(key)) return null;
                  const item = itemOf(data, key);
                  if (item === undefined) return null;
                  return (
                    <li key={key} className="text-[13px] leading-5 text-ink-800">
                      {t("commerce.dialog.changeLine", {
                        field: t(FIELD_LABEL_KEYS[key]),
                        from: describe(item, item.value, t),
                        to:
                          value === null
                            ? t("commerce.dialog.toDefault", {
                                value: describe(item, item.envDefault, t),
                              })
                            : describe(item, value, t),
                      })}
                    </li>
                  );
                })}
          </ul>
          <ReasonFieldset value={reason} onChange={setReason} isDisabled={save.isPending} />
        </div>
      </ConfirmDialog>

      <StepUpDialog
        isOpen={isDialogOpen && stepUpTarget !== null}
        /* Cancelling returns to the reason dialog with the reason and the edits intact. */
        onClose={() => {
          save.reset();
        }}
        action={stepUpTarget?.action ?? "commerce.write"}
        subjectId={stepUpTarget?.subjectId ?? COMMERCE_STEP_UP_SUBJECT}
        subjectLabel={t("commerce.title")}
        note={t("commerce.dialog.stepUpNote")}
        onGranted={() => {
          if (held !== null) send(held);
        }}
      />
    </Shell>
  );
}

/* -------------------------------------------------------------------------- */
/* Parts                                                                       */
/* -------------------------------------------------------------------------- */

type Translate = (path: TranslationPath, params?: Record<string, string | number>) => string;

function Shell({
  title,
  subtitle,
  actions,
  children,
}: {
  readonly title: string;
  readonly subtitle: string;
  readonly actions?: ReactNode;
  readonly children: ReactNode;
}): JSX.Element {
  return (
    <main className="py-6">
      <div className="mx-auto flex w-[min(1392px,100%-2rem)] flex-col gap-4">
        <Toolbar title={title} subtitle={subtitle} actions={actions} />
        {children}
      </div>
    </main>
  );
}

function Note({
  children,
  tone = "neutral",
  testId,
}: {
  readonly children: ReactNode;
  readonly tone?: "neutral" | "warning";
  readonly testId?: string;
}): JSX.Element {
  return (
    <p
      role={tone === "warning" ? "status" : undefined}
      data-testid={testId}
      className={`m-0 rounded-card border border-stroke px-4 py-3 text-[13px] leading-5 ${
        tone === "warning" ? "bg-warn-18 text-warn-deep" : "bg-card text-ink-500"
      }`}
    >
      {children}
    </p>
  );
}

/** A value as the owner reads it: soʻm for a price, On/Off for a switch, "unknown" for null. */
function describe(item: CommerceItem, value: number | boolean | null, t: Translate): string {
  if (value === null) return t("commerce.unknown");
  if (typeof value === "boolean") return value ? t("commerce.on") : t("commerce.off");
  if (item.kind === "price_minor") {
    return `${formatCount(toDisplay(item, value))} ${t("commerce.som")}`;
  }
  return formatCount(value);
}

function ProductCard({
  product,
  config,
  edits,
  canEdit,
  onEdit,
}: {
  readonly product: CommerceProduct;
  readonly config: CommerceConfig;
  readonly edits: Edits;
  readonly canEdit: boolean;
  readonly onEdit: (key: CommerceKey, next: Edit | undefined) => void;
}): JSX.Element {
  const { t } = useI18n();
  const items = config.items.filter((item) => item.product === product);
  const isPrepared = items.some((item) => item.isPrepared);
  const keys = PRODUCT_KEYS[product];

  return (
    <section
      aria-label={t(keys.title)}
      data-testid={`commerce-card-${product}`}
      className="flex flex-col gap-3 rounded-card border border-stroke bg-card p-4"
    >
      <header className="flex flex-wrap items-center gap-2">
        <h2 className="m-0 text-[16px] font-semibold leading-6 text-ink-900">{t(keys.title)}</h2>
        {isPrepared ? (
          <Badge tone="warning" title={t("commerce.preparedHint")}>
            {t("commerce.prepared")}
          </Badge>
        ) : null}
      </header>
      <p className="m-0 text-[13px] leading-5 text-ink-500">{t(keys.body)}</p>
      {isPrepared ? (
        <p className="m-0 text-[12px] leading-4 text-ink-400">{t("commerce.wiringNote")}</p>
      ) : null}
      {items.map((item) => (
        <FieldRow
          key={item.key}
          item={item}
          edit={edits[item.key]}
          canEdit={canEdit}
          onEdit={(next) => {
            onEdit(item.key, next);
          }}
        />
      ))}
      {product === "namevideo" ? <NameVideoWarning config={config} edits={edits} /> : null}
      {product === "welcome" ? <WelcomeFacts config={config} /> : null}
    </section>
  );
}

function FieldRow({
  item,
  edit,
  canEdit,
  onEdit,
}: {
  readonly item: CommerceItem;
  readonly edit: Edit | undefined;
  readonly canEdit: boolean;
  readonly onEdit: (next: Edit | undefined) => void;
}): JSX.Element {
  const { t } = useI18n();
  const label = t(FIELD_LABEL_KEYS[item.key]);
  const isReverting = edit === REVERT;
  const parsed = edit === undefined ? undefined : parseEdit(item, edit);
  const isInvalid = edit !== undefined && parsed === undefined;
  const bounds = displayBounds(item);
  const testId = `commerce-field-${item.key}`;

  const control =
    item.kind === "bool" ? (
      <label className="inline-flex items-center gap-2 text-[14px] text-ink-800">
        <input
          type="checkbox"
          data-testid={`${testId}-input`}
          checked={typeof edit === "boolean" ? edit : item.value === true}
          disabled={!canEdit}
          onChange={(event) => {
            const next = event.target.checked;
            onEdit(next === item.value ? undefined : next);
          }}
        />
        <span>{label}</span>
      </label>
    ) : (
      <label className="flex flex-col gap-1">
        <span className="text-[14px] font-medium leading-5 text-label">
          {label}
          {item.kind === "price_minor" ? ` (${t("commerce.som")})` : ""}
        </span>
        <input
          type="number"
          inputMode="numeric"
          data-testid={`${testId}-input`}
          min={bounds.min ?? undefined}
          max={bounds.max ?? undefined}
          step={1}
          disabled={!canEdit}
          aria-invalid={isInvalid}
          value={typeof edit === "string" ? edit : isReverting ? "" : initialText(item)}
          placeholder={isReverting ? describe(item, item.envDefault, t) : undefined}
          onChange={(event) => {
            onEdit(event.target.value);
          }}
          className={FIELD_CONTROL_CLASS}
        />
        {isInvalid ? (
          <span role="alert" className="text-[12px] leading-4 text-required-deep">
            {t("commerce.outOfRange", {
              min: formatCount(bounds.min ?? 0),
              max: formatCount(bounds.max ?? 0),
            })}
          </span>
        ) : null}
      </label>
    );

  return (
    <div data-testid={testId} className="flex flex-col gap-1 border-t border-stroke pt-3">
      {control}
      <div className={`${CELL_SECONDARY_CLASS} flex flex-wrap items-center gap-x-3 gap-y-1`}>
        <span data-testid={`${testId}-value`}>
          {t("commerce.inForce")}: {describe(item, item.value, t)}
        </span>
        <span data-testid={`${testId}-default`}>
          {t("commerce.envDefault")}: {describe(item, item.envDefault, t)}
        </span>
        <Badge tone={item.override === null ? "muted" : "accent"}>
          {item.override === null ? t("commerce.tracksDefault") : t("commerce.overridden")}
        </Badge>
        {edit === undefined ? null : <Badge tone="warning">{t("commerce.unsaved")}</Badge>}
        {canEdit && item.override !== null && !isReverting ? (
          <button
            type="button"
            className="text-[12px] font-medium text-ink-800 underline"
            onClick={() => {
              onEdit(REVERT);
            }}
          >
            {t("commerce.revert")}
          </button>
        ) : null}
        {canEdit && edit !== undefined ? (
          <button
            type="button"
            className="text-[12px] font-medium text-ink-800 underline"
            onClick={() => {
              onEdit(undefined);
            }}
          >
            {t("commerce.undo")}
          </button>
        ) : null}
      </div>
    </div>
  );
}

function NameVideoWarning({
  config,
  edits,
}: {
  readonly config: CommerceConfig;
  readonly edits: Edits;
}): JSX.Element | null {
  const { t } = useI18n();
  const item = itemOf(config, "namevideo_price_credits");
  if (item === undefined) return null;
  const edit = edits.namevideo_price_credits;
  const parsed = edit === undefined ? item.value : parseEdit(item, edit);
  const price = parsed === null ? item.envDefault : parsed;
  if (typeof price !== "number" || price === 0) return null;
  return (
    <Note tone="warning" testId="commerce-namevideo-warning">
      {t("commerce.namevideoPriceWarning")}
    </Note>
  );
}

function WelcomeFacts({ config }: { readonly config: CommerceConfig }): JSX.Element {
  const { t } = useI18n();
  const cap = itemOf(config, "welcome_daily_cap")?.value;
  const liability = worstCaseDailyLiabilityMinor(config);
  return (
    <div
      data-testid="commerce-welcome-facts"
      className="flex flex-col gap-1 border-t border-stroke pt-3 text-[13px] leading-5 text-ink-500"
    >
      <span>
        {config.welcomeSince === null
          ? t("commerce.welcome.neverOn")
          : t("commerce.welcome.since", { at: formatInstant(config.welcomeSince) })}
      </span>
      <span data-testid="commerce-welcome-today">
        {t("commerce.welcome.grantedToday", {
          count: config.welcomeGrantedToday,
          cap: typeof cap === "number" ? formatCount(cap) : "—",
        })}
      </span>
      <span data-testid="commerce-welcome-liability">
        {liability === null
          ? t("commerce.welcome.liabilityUnknown")
          : t("commerce.welcome.liability", { amount: formatCount(liability / 100) })}
      </span>
      <span className="text-[12px] leading-4 text-ink-400">{t("commerce.welcome.rules")}</span>
    </div>
  );
}

function HistorySection({
  versions,
  isLoading,
}: {
  readonly versions: readonly CommerceVersion[];
  readonly isLoading: boolean;
}): JSX.Element {
  const { t } = useI18n();
  const columns = useMemo<Column<CommerceVersion>[]>(
    () => [
      {
        key: "version",
        header: t("commerce.history.version"),
        width: "6rem",
        render: (row) => `v${String(row.version)}`,
      },
      {
        key: "when",
        header: t("commerce.history.when"),
        width: "12rem",
        render: (row) => formatInstant(row.createdAt),
      },
      {
        key: "by",
        header: t("commerce.history.by"),
        width: "10rem",
        render: (row) => row.createdByUsername,
      },
      {
        key: "reason",
        header: t("commerce.history.reason"),
        width: "12rem",
        render: (row) =>
          row.reasonRef === null ? row.reasonCode : `${row.reasonCode} · ${row.reasonRef}`,
      },
      {
        key: "changed",
        header: t("commerce.history.changed"),
        render: (row) =>
          row.changedKeys
            .map((key) => (isCommerceKey(key) ? t(FIELD_LABEL_KEYS[key]) : key))
            .join(", "),
      },
    ],
    [t],
  );

  return (
    <section aria-label={t("commerce.history.title")} className="flex min-w-0 flex-col gap-3">
      <h2 className="m-0 text-[16px] font-semibold leading-6 text-ink-900">
        {t("commerce.history.title")}
      </h2>
      <DataTable
        columns={columns}
        rows={versions}
        getRowKey={(row) => String(row.version)}
        isLoading={isLoading}
        skeletonRows={3}
        caption={t("commerce.history.title")}
        emptyMessage={
          <EmptyState title={t("commerce.history.empty")} message={t("commerce.neverSaved")} />
        }
      />
    </section>
  );
}
