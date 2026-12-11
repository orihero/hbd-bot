"""Enums that belong to persistence rather than to the domain contract.

``bayram.contracts`` owns everything the rest of the system speaks. These exist only because
a row needs to record something the contract has no opinion about: where a pronunciation
came from, which vendor call produced a row, who an operator is, and what set a retention
sweep going. They are deliberately NOT added to ``contracts.py`` — nothing outside the
database, the admin panel and the tuning query needs them.

Every value here is stored through ``bayram.db.base.enum_type``, which is a
``VARCHAR(ENUM_LENGTH)``: SQLite accepts an over-length value silently and Postgres
rejects it, so ``tests/test_db/test_enum_lengths.py`` asserts the fit rather than trusting
the unit suite to notice.
"""

from __future__ import annotations

from enum import StrEnum

__all__ = [
    "NameSource",
    "GenerationKind",
    "AdminRole",
    "PurgeTrigger",
    "CreditEntryKind",
    "CreditReason",
    "PlanKind",
    "TopupKind",
    # --- the redirect rail (DECISIONS.md D11, PAYME_INTEGRATION §2) -------------
    "IntentProduct",
    "PaymentIntentState",
    "PaymeState",
    # --- the checkout.uz rail (DECISIONS.md D28) --------------------------------
    "CheckoutUzPaymentState",
    # --- admin audit log (ADMIN_PANEL_PLAN §5.1) -------------------------------
    "AuditAction",
    "AuditReasonCode",
    # --- chat logging (ADMIN_PANEL_PLAN §5.7) ----------------------------------
    "ChatDirection",
    "ChatMessageKind",
    # --- public share links (WEB_AND_MINI_APP_BUILD_PLAN §4.4) -------------------
    "ShareLinkRevokeReason",
]


class NameSource(StrEnum):
    """Provenance of a ``name_records`` row.

    Provenance is load-bearing, not bookkeeping: a curated entry may be redistributed,
    an LLM-generated one is a guess to be verified, and a user-confirmed one is personal
    data with a retention clock (SoW FR-95, DAT-3).
    """

    CURATED = "curated"
    USER_CONFIRMED = "user_confirmed"
    LLM_GENERATED = "llm_generated"
    G2P = "g2p"

    @property
    def is_personal_data(self) -> bool:
        """True when the row came from a real user and therefore expires."""
        return self is NameSource.USER_CONFIRMED


class GenerationKind(StrEnum):
    """What a ``generation_attempts`` row is an attempt at.

    ``NAME_VERIFICATION`` is not a vendor render — it is the STT verdict on a rendered
    name chunk. It lives in the same table because the tuning question ("did strategy X
    survive verification?") needs the render and its verdict side by side.
    """

    SONG = "song"
    SONG_INPAINT = "song_inpaint"
    GREETING = "greeting"
    LYRICS = "lyrics"
    NAME_PREVIEW = "name_preview"
    NAME_VERIFICATION = "name_verification"
    COVER = "cover"


class AdminRole(StrEnum):
    """What an ``admin_users`` row is allowed to reach.

    Ordered most-privileged first because that is how the RBAC matrix reads, not because
    the values are comparable — ``StrEnum`` compares as text, and a permission check that
    relies on ordering is a bug waiting for a fifth role.
    """

    OWNER = "owner"
    ADMIN = "admin"
    SUPPORT = "support"
    VIEWER = "viewer"


class PurgeTrigger(StrEnum):
    """What set a retention sweep going.

    Recorded because the three are accountable differently: ``CRON`` is the routine clock,
    ``MANUAL`` is an operator who must appear in the audit log, and ``USER_REQUEST`` is a
    person exercising erasure, whose request has to be evidenced long after their data is
    gone.
    """

    CRON = "cron"
    MANUAL = "manual"
    USER_REQUEST = "user_request"


class CreditEntryKind(StrEnum):
    """What a ``credit_ledger`` row did to the balance.

    The four members are not interchangeable labels — each one is a different arithmetic
    sign, which is why ``ck_credit_ledger_delta_matches_kind`` exists: a ``DEBIT`` that
    somehow carried a positive ``delta`` would mint credits, and a ``REFUND`` with a
    negative one would burn them, and neither is a mistake a reviewer reliably spots in a
    diff. The database refuses both.

    ``CONSUME`` is the one that looks redundant and is not. It moves nothing (``delta``
    is exactly 0); it exists to mark a debit *settled*, which is what frees the in-flight
    slot derived from unsettled debits. Without a zero-delta member the only way to close
    a debit would be to refund it, and refunding a song the customer actually received is
    the exploit the settlement policy is written to avoid.
    """

    GRANT = "grant"
    DEBIT = "debit"
    REFUND = "refund"
    CONSUME = "consume"


class CreditReason(StrEnum):
    """Why a ``credit_ledger`` row was written.

    Deliberately a closed enum rather than a free-text note. Two reasons, both load-bearing:
    an operator reading a customer's history needs values a query can group by, and — more
    sharply — free text here would be text *about a person*, which would drag the ledger
    into ``tests/test_db/test_privacy_constraints.py``'s ``tables_with_personal_data`` and
    therefore onto a retention clock. An audit trail that deletes itself on a schedule
    cannot answer "why is this balance what it is" for the period that matters, so the
    ledger holds no personal data and outlives every purge instead.

    The longest value is ``order_not_delivered`` at 19 characters, comfortably inside
    ``ENUM_LENGTH`` (32) — ``tests/test_db/test_enum_lengths.py`` asserts that rather than
    trusting it, because SQLite would store an over-length value and only Postgres raises.
    """

    #: The one-off welcome allowance, minted the first time an account is opened.
    SIGNUP_ALLOWANCE = "signup_allowance"
    #: The rolling per-period allowance, keyed on a deterministic period index so a replay
    #: within the same window mints nothing.
    PERIOD_ALLOWANCE = "period_allowance"
    #: An operator comping a customer through the credits CLI.
    ADMIN_GRANT = "admin_grant"
    #: The debit taken when the worker gate authorises a render.
    ORDER_RENDER = "order_render"
    #: Terminal failure: the customer got nothing, so the debit is refunded.
    ORDER_FAILED = "order_failed"
    #: The kit reached the customer; the debit is consumed, not refunded.
    ORDER_DELIVERED = "order_delivered"
    #: The kit exists and is redeliverable but Telegram would not take it. Still consumed —
    #: refunding here is what would let someone block the bot mid-render for free songs.
    ORDER_NOT_DELIVERED = "order_not_delivered"
    #: The sweep closing a debit whose job never came back at all.
    STALE_SETTLEMENT = "stale_settlement"
    #: The shortfall covered so that a render could proceed while
    #: ``Settings.credits_enforced`` is off. The meter runs in full — account, allowance,
    #: block gate, in-flight cap, debit and settlement — but nobody is refused for having
    #: run out, so a customer whose balance is already 0 is topped up by exactly what the
    #: render costs. Counting these rows is how an operator sees what enforcement would
    #: have refused before switching it on.
    UNENFORCED_RENDER = "unenforced_render"
    #: A single song the customer BOUGHT, minted the moment a checkout provider reported the
    #: charge paid. It never expires: a top-up is money already spent, so nothing may take it
    #: back off the balance — which is exactly why plan songs are minted lazily rather than
    #: granted in a lump this reason could no longer be told apart from.
    TOPUP_PURCHASE = "topup_purchase"
    #: One song minted out of a LIVE ``plan_purchases`` row, at the instant it is charged for.
    #: There is deliberately no matching expiry reason and no sweep: a plan that runs out of
    #: days simply stops minting, so an unused plan song never became a credit and there is
    #: nothing to claw back. See :mod:`bayram.db.plan_sql`.
    PLAN_SONG = "plan_song"
    #: A free credit given to many accounts at once by a named campaign
    #: (``python -m bayram.tools.credits grant-campaign``), keyed
    #: ``grant:campaign:{campaign}:{telegram_user_id}``. Not a sale and not an operator's comp
    #: of one customer: finance groups by this reason to keep promotional liability apart from
    #: paid credits. Revenue never reads the ledger anyway — it is receipt-based.
    PROMO_GRANT = "promo_grant"
    #: The one-time gift a NEW account receives while the owner's welcome switch is on
    #: (``DECISIONS.md D34``), keyed ``grant:welcome:{telegram_user_id}`` — one per Telegram
    #: account for ever. Promotional liability, never revenue, and kept apart from
    #: :attr:`PROMO_GRANT` (campaign-keyed) and :attr:`SIGNUP_ALLOWANCE` (the rolling
    #: allowance's first window). ``/forget`` keeps ``idempotency_key``, so erasing an account
    #: and coming back cannot replay the gift.
    WELCOME_GRANT = "welcome_grant"


class PlanKind(StrEnum):
    """Which subscription a ``plan_purchases`` row records.

    Mirrors :class:`bayram.checkout.Plan` value for value rather than importing it: ``bayram.db``
    may import ``bayram.checkout`` (it implements that module's ports), but a mapped column
    naming a type from outside persistence is how ``bayram.contracts`` acquired the import cycle
    ``bayram.entitlements`` exists to document. The two are kept in step by
    ``bayram.db.purchases``, which is the one place a :class:`bayram.checkout.Plan` becomes one of
    these.

    **A second plan needs NO migration.** ``bayram.db.base.enum_type`` renders
    ``sa.Enum(..., native_enum=False, length=32)`` — a plain ``VARCHAR(32)`` with
    ``create_constraint`` off — so adding a member changes Python validation and no DDL. That
    is the same property that lets ``CreditReason.UNENFORCED_RENDER`` exist in the enum while
    being absent from migration 0006's literal reason list, and it is why revision 0015 adds
    two ``CreditReason`` members without touching a column.
    """

    STARTER = "starter"


class TopupKind(StrEnum):
    """Which one-off product a ``topup_purchases`` row is the receipt for.

    The counterpart to :class:`PlanKind`, and split from it for the reason
    :class:`bayram.checkout.Product` is split from :class:`bayram.checkout.Plan`: a top-up has a
    price and a credit count and NO duration, so it can never be a plan row — a
    ``plan_purchases`` row for a single song would be seen by ``plan_sql.live_plan``, would
    block the sale of a starter plan for the life of an invented end date, and would let
    ``claim_plan_song`` mint a SECOND song out of a purchase that already granted a credit
    directly.

    Mirrors the one-off half of :class:`bayram.checkout.Product` value for value rather than
    importing it, exactly as :class:`PlanKind` mirrors :class:`bayram.checkout.Plan`: a mapped
    column naming a type from outside persistence is how ``bayram.contracts`` acquired the
    import cycle ``bayram.entitlements`` exists to document.

    **A second one-off product needs NO migration.** ``bayram.db.base.enum_type`` renders a
    plain ``VARCHAR(32)`` with ``create_constraint`` off, so a member is Python validation
    and no DDL.
    """

    SINGLE = "single"


# ---------------------------------------------------------------------------
# The redirect rail (DECISIONS.md D11, PAYME_INTEGRATION §2)
# ---------------------------------------------------------------------------
# A redirect rail is a payment STARTED in one process and FINISHED in another, minutes
# later, on an inbound request nobody in the first process is awaiting. The three enums
# below are the persistence half of that vocabulary. Two of them mirror a type in
# ``bayram.checkout`` value-for-value and DO NOT import it, for the reason
# :class:`PlanKind` states: ``bayram.db`` may import ``bayram.checkout`` (it implements that
# module's ports), but a MAPPED COLUMN naming a type from outside persistence is how
# ``bayram.contracts`` acquired the import cycle ``bayram.entitlements`` exists to document. The
# third has no counterpart outside this package at all, deliberately: it is the RAIL's
# state machine, and the rail's own wire integers live in ``bayram.payme.protocol`` where the
# wire is.
# ---------------------------------------------------------------------------
class IntentProduct(StrEnum):
    """Which product a ``payment_intents`` row is an unfinished purchase of.

    Mirrors :class:`bayram.checkout.Product` value for value rather than importing it — see the
    note above this block — and mirrors the WHOLE of it rather than the one-off half,
    unlike :class:`TopupKind`. That is the one respect in which this enum is not simply a
    third copy of the same idea, and it is worth saying why: an intent is a payment for
    something not yet sold, and BOTH a single song and a starter plan are sold down a
    redirect rail, so the intent has to be able to name either. Which receipt table the
    settlement then writes — ``topup_purchases`` or ``plan_purchases`` — is decided from
    this column at Perform time, which is exactly why the two members must not be collapsed
    into one "it is a purchase" value.

    The longest value is ``starter`` at 7 characters, far inside ``ENUM_LENGTH`` (32).
    ``tests/test_db/test_enum_lengths.py`` asserts that rather than trusting it: SQLite
    stores an over-length value silently and only Postgres raises.

    **A second product needs NO migration.** ``bayram.db.base.enum_type`` renders a plain
    ``VARCHAR(32)`` with ``create_constraint`` off, so a member is Python validation and no
    DDL — the same property revision 0015 relies on for ``CreditReason``.
    """

    SINGLE = "single"
    STARTER = "starter"
    #: One extra New Year name video (NEW_YEAR_NAME_VIDEO_SPEC §10). Its settlement marks a
    #: ``name_video_purchases`` row paid and writes no receipt row and no credit.
    NAMEVIDEO = "namevideo"


class PaymentIntentState(StrEnum):
    """Where one started-but-unfinished payment has got to. Five states, one of them subtle.

    Mirrors :class:`bayram.checkout.PaymentIntentState` value for value rather than importing
    it, for the reason stated above this block. The full argument for each member lives on
    that class, because that is the one the rest of the system reads; what belongs HERE is
    the property the DATABASE is responsible for, which is that ``AWAITING`` is a HOLD:

    ``AWAITING`` means a live rail-side transaction is charging a card against this exact
    intent. Every state transition out of it is written as a CONDITIONAL ``UPDATE`` whose
    ``rowcount`` is the lock — the ``credit_sql.debit_balance`` / ``plan_sql.claim_plan_song``
    primitive this schema already uses — so a second rail-side transaction for an intent
    already in this state loses the ``UPDATE`` and is refused BEFORE a second card is
    touched, rather than after. That is the whole reason the state lives in a column instead
    of being inferred from the presence of a transaction row.

    It is also what makes merchant-side expiry structurally unable to refuse a payment the
    rail still considers open: the expiry predicate is ``state = 'pending' AND valid_until
    <= :now``, so an intent under a live transaction is not in the set the sweep can see.

    The longest value is ``cancelled`` at 9 characters, well inside ``ENUM_LENGTH`` (32).
    """

    #: Handed to the customer as a URL; nothing has happened since. The ONLY state a
    #: merchant-side clock may act on.
    PENDING = "pending"
    #: A live rail-side transaction holds this intent. Exclusive; see the class docstring.
    AWAITING = "awaiting"
    #: The money is ours, and the receipt and the credit grant were written in the same
    #: transaction that moved the intent here. Terminal.
    PAID = "paid"
    #: The rail gave up, or the card declined after the hold was released. Terminal.
    CANCELLED = "cancelled"
    #: The validity window lapsed with nobody paying. Terminal.
    EXPIRED = "expired"


class PaymeState(StrEnum):
    """What the RAIL thinks of one of its own transactions, spelled as text.

    The wire carries integers — 1 created, 2 performed, -1 cancelled, -2 cancelled after a
    performed charge — and this column deliberately does not. Two reasons, and the second is
    the one that matters. (1) A ``VARCHAR`` state is readable in a ``psql`` session at three
    in the morning, when the question is "what happened to this customer's payment" and
    nobody wants to remember whether -2 means refunded or expired. (2) The integers are the
    RAIL's vocabulary and belong at the wire boundary, in ``bayram.payme.protocol``, where a
    change to them is a protocol change; if they were the stored representation, every
    migration and every ad-hoc query would silently depend on a third party's numbering.

    ``cancel_reason`` on the same table takes the OPPOSITE decision and stays a bare integer.
    That is not an inconsistency: see
    :class:`bayram.db.models.payme_transaction.PaymeTransactionRow`, which argues it. The short
    version is that a state is OURS to name and a cancel reason is theirs to define, and
    mirroring theirs in a VARCHAR would be a translation table whose only possible failure mode
    is emitting a value the rail does not recognise.

    The longest value is ``cancelled_after_perform`` at 23 characters — the tightest fit of
    any enum in this module against ``ENUM_LENGTH`` (32), which is precisely why
    ``tests/test_db/test_enum_lengths.py`` asserts the fit rather than eyeballing it.
    """

    #: The rail has created a transaction and is charging a card. Wire state 1.
    CREATED = "created"
    #: The charge succeeded and the money is ours. Wire state 2. Terminal.
    PERFORMED = "performed"
    #: Cancelled from ``CREATED`` — a declined card, a timeout, or the customer walking
    #: away. No money moved. Wire state -1. Terminal.
    CANCELLED = "cancelled"
    #: Cancelled AFTER a successful charge — a refund made in the rail's own cabinet. Wire
    #: state -2. Terminal, and this deployment never writes it from an inbound request: a
    #: cancel of a performed transaction is refused, because ``credit_accounts.balance`` is
    #: a single fungible scalar with no lot structure (``plan_sql``) and a reversal could
    #: debit a credit the customer paid for in a different purchase. The member exists so a
    #: manually reconciled refund has somewhere true to be recorded.
    CANCELLED_AFTER_PERFORM = "cancelled_after_perform"


class CheckoutUzPaymentState(StrEnum):
    """Where one checkout.uz payment LINK has got to — not the intent it was minted for.

    A separate vocabulary from :class:`PaymentIntentState` because the two rows answer
    different questions. The intent is the customer's offer and lives twelve hours; a
    checkout.uz link lives one hour, so one intent can accumulate several links, and every one
    of them stays pollable because any of them may be the one somebody paid through. The
    intent's state says "did this purchase settle?"; this state says "has THIS link been
    looked at for the last time?" (DECISIONS.md D28).

    Every move is a conditional ``UPDATE`` naming the state it expects — the rowcount-is-the-
    lock primitive :mod:`bayram.db.payme_sql` is built on — and ``pending`` is the only state
    anything moves OUT of. The column is ``VARCHAR(16)``; the longest value is
    ``orphan_paid`` at 11 characters, and ``tests/test_db/test_enum_lengths.py`` checks the
    fit against the column's own declared length rather than ``ENUM_LENGTH``.
    """

    #: Minted at checkout.uz and handed to the customer; nothing confirmed since. The ONLY
    #: state the poller reads and the only state any transition starts from.
    PENDING = "pending"
    #: checkout.uz's ``status_payment`` said ``paid`` for this exact order and amount, and the
    #: intent was claimed and the sale written in the same commit that moved this row. Terminal.
    PAID = "paid"
    #: The link lapsed and the last-chance status check after the grace window still did not
    #: say paid. Terminal for THIS row only — the intent is never touched by it.
    EXPIRED = "expired"
    #: Confirmed paid, but the intent had ALREADY been settled through another link: the
    #: customer paid twice for one purchase. Nothing is granted for it; it exists so the
    #: second payment is a row an operator can find and refund by hand rather than a log line.
    ORPHAN_PAID = "orphan_paid"


# ---------------------------------------------------------------------------
# Admin audit log (ADMIN_PANEL_PLAN §5.1 and §12.4)
# ---------------------------------------------------------------------------
class AuditAction(StrEnum):
    """What an ``admin_audit_log`` row records an operator (or the system) doing.

    A **closed** taxonomy, not a free-text verb. The audit log is the one table an
    investigation reads under time pressure, and "show me every reveal this week" has to be
    an indexed equality filter rather than a guess about which spelling that quarter's code
    used. It is also what lets §12.2's matrix and this table be cross-checked: every
    step-up-gated permission has an action here that records its use.

    Values are dotted and deliberately short — the longest are ``moderation.approve`` and
    ``broadcast.schedule`` at 18 characters, comfortably inside ``ENUM_LENGTH`` (32).
    ``tests/test_db/test_enum_lengths.py`` asserts that rather than trusting it: SQLite would
    store an over-length value and only Postgres raises.
    """

    LOGIN_SUCCESS = "login.success"
    LOGIN_FAILURE = "login.failure"
    LOGIN_RATE_LIMITED = "login.limited"
    LOGOUT = "logout"
    STEP_UP_SUCCESS = "step_up.success"
    STEP_UP_FAILURE = "step_up.failure"
    SESSION_REVOKED = "session.revoked"
    REVEAL_PERSONAL = "reveal.personal"
    ASSET_STREAM = "asset.stream"
    #: One read of the dashboard's identified lists (``GET /api/metrics/dashboard/
    #: audience-lists``), which shows an ACCOUNT HOLDER's Telegram id, handle and first name
    #: with no reveal gate and no step-up. Its OWN action rather than a reuse of
    #: ``reveal.personal``, and the distinction is the reason both exist: a reveal row is a
    #: gated, budgeted, subject-scoped disclosure of one record, and an investigator filtering
    #: on ``reveal.personal`` is asking which of those were spent. These reads are neither
    #: gated nor budgeted — the log is the entire control the owner accepted in their place —
    #: so folding them in would make every reveal count a lie in the direction that hides the
    #: gated ones among the ungated. ``record_count`` carries how many identified rows the
    #: caller was shown; ``subject_type`` is ``"system"`` because the subject is a LIST and not
    #: one of the people on it.
    AUDIENCE_LIST_READ = "audience.list"
    ORDER_RETRY = "order.retry"
    ORDER_REENQUEUE = "order.reenqueue"
    ORDER_FORCE_DELIVER = "order.deliver"
    ORDER_CANCEL = "order.cancel"
    USER_BLOCK = "user.block"
    USER_UNBLOCK = "user.unblock"
    USER_PURGE_REQUESTED = "user.purge.req"
    USER_PURGE_COMPLETED = "user.purge.done"
    USER_PURGE_FAILED = "user.purge.fail"
    MODERATION_APPROVE = "moderation.approve"
    MODERATION_REJECT = "moderation.reject"
    CONFIG_VALIDATE = "config.validate"
    CONFIG_COMMIT = "config.commit"
    CONFIG_ROLLBACK = "config.rollback"
    RETENTION_EXTENDED = "retention.extended"
    RETENTION_RUN = "retention.run"
    EXPORT_AGGREGATE = "export.aggregate"
    EXPORT_ORDER = "export.order"
    EXPORT_AUDIT = "export.audit"
    ADMIN_CREATE = "admin.create"
    ADMIN_UPDATE_ROLE = "admin.role"
    ADMIN_DEACTIVATE = "admin.deactivate"
    ADMIN_PASSWORD_CHANGE = "admin.password"
    PERMISSION_DENIED = "permission.denied"
    CREDIT_GRANT = "credit.grant"
    BROADCAST_CREATE = "broadcast.create"
    BROADCAST_REVISE = "broadcast.revise"
    #: The INTENT row, written in the request transaction: an operator authorised a message
    #: to ``record_count`` accounts. Whether it landed is a different fact — see
    #: :data:`BROADCAST_SENT`.
    BROADCAST_SCHEDULE = "broadcast.schedule"
    BROADCAST_PAUSE = "broadcast.pause"
    BROADCAST_RESUME = "broadcast.resume"
    BROADCAST_CANCEL = "broadcast.cancel"
    #: The OUTCOME row, written by the worker when the run finishes, with the operator who
    #: scheduled it as the actor. Two rows and not one, because "we tried" is knowable in the
    #: request and "it landed" is only knowable an hour later.
    BROADCAST_SENT = "broadcast.sent"
    BROADCAST_TEST = "broadcast.test"
    #: An operator closed the redirect rail to NEW checkouts, and opened it again. Two
    #: members rather than one with a boolean payload, because the audit log's whole value is
    #: that "who switched sales off, and when" is an indexed equality filter on ``action``
    #: instead of a scan that has to parse a field. ``subject_type`` is ``"config"`` with
    #: ``subject_id="payme_rail"``: the pause is a Redis key the bot's checkout path consults,
    #: which is configuration and is not a payment — filing it under ``payment`` would put a
    #: deployment-wide switch in the same population as one customer's money.
    RAIL_PAUSED = "rail.paused"
    RAIL_RESUMED = "rail.resumed"
    #: An operator re-enqueued the settlement confirmation for ONE paid intent — the message
    #: the customer was already owed and did not get. It mints nothing and moves no money, so
    #: it is deliberately not a ``credit.grant``; the row exists because "who told this
    #: customer, and when" is the first question of the support call that follows.
    PAYMENT_NOTIFY = "payment.notify"
    #: The four things an operator does to a support ticket from the panel. Four members
    #: rather than one ``ticket.update`` with the verb in a field, for this enum's founding
    #: reason: "show me every reply we sent this week" has to be an indexed equality on
    #: ``action``, and an investigation under time pressure must not have to parse
    #: ``field_names`` to tell a note nobody saw from a message we put in a customer's phone.
    #:
    #: ``ticket.reply`` is the one of the four that leaves the building, and it is filed here
    #: rather than under a reveal or a broadcast action because it is neither: it discloses
    #: nothing about anybody and it reaches exactly one person, who asked. ``ticket.note`` is
    #: its deliberate opposite — an internal line the customer never sees — and keeping the
    #: two apart in the taxonomy is what makes "was this ever actually answered?" a query.
    #:
    #: All four are ``subject_type="ticket"`` with the ticket's UUID as the subject; see
    #: ``bayram.db.admin.audit.SUBJECT_TYPES``. Longest value is 13 characters, well inside
    #: ``ENUM_LENGTH`` (32).
    TICKET_STATUS = "ticket.status"
    TICKET_NOTE = "ticket.note"
    TICKET_REPLY = "ticket.reply"
    TICKET_ASSIGN = "ticket.assign"
    #: Where every FUTURE ticket card is posted, chosen and unchosen from the panel
    #: (``SUPPORT_TICKETS_SPEC §3.8``). Not a ``ticket.*`` member and not filed under them:
    #: those four are one operator acting on ONE customer's complaint, and these two are a
    #: deployment-wide setting that decides where the next thousand complaints are published.
    #: Folding them in would make "show me everything we did to tickets this week" return the
    #: act that redirected all of them, which is the opposite of what that filter is for.
    #:
    #: **Two members and not one ``support.group.set`` with the chat in a field**, for this
    #: enum's founding reason: "who turned the support inbox off, and when" has to be an
    #: indexed equality on ``action`` rather than a scan that parses ``field_names``. Clearing
    #: is the one that stops cards being posted at all, so it is the one an incident review
    #: looks for first, and it must not be hidden inside the same value as a routine move.
    #:
    #: ``subject_type`` is ``"bot_chat"`` with ``bot_chats.chat_id`` as the subject — for the
    #: clear, the chat that WAS selected, because "nothing" is not a subject and a row whose
    #: subject is null has lost the only fact worth having. Not ``"config"``: the pause switch
    #: is a Redis key with no row behind it, while this names a row in a table the panel lists.
    #: See ``bayram.db.admin.audit.SUBJECT_TYPES``. Longest value is 20 characters, inside
    #: ``ENUM_LENGTH`` (32).
    SUPPORT_GROUP_SELECT = "support.group.select"
    SUPPORT_GROUP_CLEAR = "support.group.clear"


class AuditReasonCode(StrEnum):
    """Why an operator did it — structured, because the free-text version is a privacy leak.

    Every destructive action requires a reason, and the row carrying it lives 730 days in the
    one table ``purge_user`` deliberately does not touch and ``REVOKE`` makes undeletable
    (§12.4). Real support reasons read *"Dilnoza asked us to delete her mother's song"*, so a
    free-text-only reason would make the longest-clocked, purge-immune table in the system the
    place customer names accumulate. The accountability is carried by this code plus
    ``reason_ref`` (a ticket id); the optional ``reason_text`` beside them is capped, excluded
    from the chain HMAC and swept at 90 days.
    """

    CUSTOMER_REQUEST = "customer_request"
    GDPR_ERASURE = "gdpr_erasure"
    ABUSE_REPORT = "abuse_report"
    SUPPORT_INVESTIGATION = "support_investigation"
    INCIDENT = "incident"
    BAKE_OFF = "bake_off"
    ROUTINE_OPS = "routine_ops"
    OTHER = "other"


class ChatDirection(StrEnum):
    """Direction of a chat line (ADMIN_PANEL_PLAN §5.7)."""

    INBOUND = "inbound"
    OUTBOUND = "outbound"


class ChatMessageKind(StrEnum):
    """Format and intent of a chat message (ADMIN_PANEL_PLAN §5.7)."""

    TEXT = "text"
    CALLBACK = "callback"
    SCREEN = "screen"
    AUDIO = "audio"
    VOICE = "voice"
    TOAST = "toast"
    ACTION = "action"


class ShareLinkRevokeReason(StrEnum):
    """Why a ``share_links`` row stopped working before its clock ran out.

    Kept on the revoked row so "when did this link die, and why" stays answerable — the
    ``admin_sessions.revoked_at`` argument. ``/forget`` does not appear: an erasure DELETES the
    owner's links rather than revoking them, and the absence of the row is the record.
    """

    #: The sender turned the link off, or replaced it with a new one.
    OWNER = "owner"
    #: The order was refunded (FR-104), in the same transaction as the refund.
    REFUND = "refund"
    #: An operator took it down.
    OPERATOR = "operator"
