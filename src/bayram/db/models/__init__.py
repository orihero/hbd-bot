"""Every mapped class, imported here so ``Base.metadata`` is complete.

SQLAlchemy resolves the string annotations in a relationship against the declarative
registry, which only knows a class once its module has been imported. Importing them all
in one place is what makes ``create_all`` and Alembic autogenerate see the whole schema
regardless of which module a caller reached for first — a model missing from this list is
a table the migration test cannot see and the SQLite suite silently does without.
"""

from __future__ import annotations

from bayram.db.base import Base
from bayram.db.models.admin_audit import AdminAuditRow
from bayram.db.models.admin_session import AdminSessionRow
from bayram.db.models.admin_user import AdminUserRow
from bayram.db.models.asset import AssetRow
from bayram.db.models.audit_anchor import AuditChainAnchorRow
from bayram.db.models.bot_chat import BotChatRow
from bayram.db.models.bot_membership_event import BotMembershipEventRow
from bayram.db.models.brief import BriefRow
from bayram.db.models.broadcast import BroadcastRow
from bayram.db.models.broadcast_body import BroadcastBodyRow
from bayram.db.models.broadcast_recipient import BroadcastRecipientRow
from bayram.db.models.channel_attribution import ChannelAttributionRow
from bayram.db.models.chat_message import ChatMessageRow
from bayram.db.models.checkoutuz_payment import CheckoutUzPaymentRow
from bayram.db.models.commerce_settings_version import CommerceSettingsVersionRow
from bayram.db.models.credit_account import CreditAccountRow
from bayram.db.models.credit_ledger import CreditLedgerRow
from bayram.db.models.generation_attempt import GenerationAttemptRow
from bayram.db.models.lyric_budget import LyricBudgetRow
from bayram.db.models.name_record import NameRecordRow
from bayram.db.models.name_video import NameVideoRow
from bayram.db.models.name_video_budget import NameVideoBudgetRow
from bayram.db.models.name_video_media import NameVideoMediaRow
from bayram.db.models.name_video_purchase import NameVideoPurchaseRow
from bayram.db.models.newyear_card import NewYearCardRow
from bayram.db.models.newyear_card_budget import NewYearCardBudgetRow
from bayram.db.models.order import OrderRow
from bayram.db.models.payme_rpc_log import PaymeRpcLogRow
from bayram.db.models.payme_transaction import PaymeTransactionRow
from bayram.db.models.payment_intent import PaymentIntentRow
from bayram.db.models.plan_purchase import PlanPurchaseRow
from bayram.db.models.purge_run import PurgeRunRow
from bayram.db.models.rhmt_invoice import RhmtInvoiceRow
from bayram.db.models.share_link import ShareLinkRow, ShareLinkStatsRow
from bayram.db.models.support_ticket import SupportTicketRow
from bayram.db.models.support_ticket_event import SupportTicketEventRow
from bayram.db.models.topup_purchase import TopupPurchaseRow
from bayram.db.models.user import UserRow
from bayram.db.models.user_activity_snapshot import UserActivitySnapshotRow
from bayram.db.models.user_profile import UserProfileRow
from bayram.db.models.vendor_balance import VendorBalanceRow
from bayram.db.models.vendor_usage import VendorUsageRow
from bayram.db.models.web_draft import WebDraftRow
from bayram.db.models.web_session import WebSessionRow

__all__ = [
    "Base",
    "UserRow",
    "UserProfileRow",
    "OrderRow",
    "BriefRow",
    "ChatMessageRow",
    "AssetRow",
    "NameRecordRow",
    "GenerationAttemptRow",
    "AdminUserRow",
    "AdminSessionRow",
    "AdminAuditRow",
    "AuditChainAnchorRow",
    "CreditAccountRow",
    "CreditLedgerRow",
    "PlanPurchaseRow",
    "TopupPurchaseRow",
    "PaymentIntentRow",
    "PaymeTransactionRow",
    "PaymeRpcLogRow",
    "CheckoutUzPaymentRow",
    "RhmtInvoiceRow",
    "ShareLinkRow",
    "ShareLinkStatsRow",
    "WebDraftRow",
    "WebSessionRow",
    "LyricBudgetRow",
    "PurgeRunRow",
    "VendorUsageRow",
    "VendorBalanceRow",
    "BotMembershipEventRow",
    "BotChatRow",
    "UserActivitySnapshotRow",
    "BroadcastRow",
    "BroadcastBodyRow",
    "BroadcastRecipientRow",
    "ChannelAttributionRow",
    "SupportTicketRow",
    "SupportTicketEventRow",
    "NewYearCardRow",
    "NewYearCardBudgetRow",
    "NameVideoMediaRow",
    "NameVideoRow",
    "NameVideoBudgetRow",
    "NameVideoPurchaseRow",
    "CommerceSettingsVersionRow",
]
