"""Add Stitch marketplace payment, ledger, refund and payout records."""

from alembic import op
import sqlalchemy as sa

revision = "0039_network_stitch_payments"
down_revision = "0038_network_commercial_controls"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "network_payment_merchants",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False, server_default="stitch"),
        sa.Column("external_merchant_id", sa.String(64), nullable=True),
        sa.Column("provider_merchant_id", sa.String(160), nullable=True),
        sa.Column("onboarding_status", sa.String(24), nullable=False, server_default="not_submitted"),
        sa.Column("settlement_mode", sa.String(32), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("business_id", "provider", name="uq_network_payment_merchants_business_provider"),
        sa.UniqueConstraint("provider", "external_merchant_id", name="uq_network_payment_merchants_external_id"),
    )
    op.create_index("ix_network_payment_merchants_business_id", "network_payment_merchants", ["business_id"])
    op.create_index("ix_network_payment_merchants_onboarding_status", "network_payment_merchants", ["onboarding_status"])

    op.create_table(
        "network_payment_intents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("order_id", sa.String(36), sa.ForeignKey("network_orders.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("booking_id", sa.String(36), sa.ForeignKey("network_bookings.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("network_commission_assessments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("buyer_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider", sa.String(24), nullable=False, server_default="stitch"),
        sa.Column("provider_payment_id", sa.String(180), nullable=True),
        sa.Column("merchant_reference", sa.String(120), nullable=False),
        sa.Column("idempotency_key", sa.String(120), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("status", sa.String(32), nullable=False, server_default="created"),
        sa.Column("checkout_url", sa.Text(), nullable=True),
        sa.Column("provider_merchant_reference", sa.String(64), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("order_id", name="uq_network_payment_intents_order"),
        sa.UniqueConstraint("booking_id", name="uq_network_payment_intents_booking"),
        sa.UniqueConstraint("merchant_reference", name="uq_network_payment_intents_merchant_reference"),
        sa.UniqueConstraint("idempotency_key", name="uq_network_payment_intents_idempotency_key"),
        sa.UniqueConstraint("provider_payment_id", name="uq_network_payment_intents_provider_payment_id"),
        sa.CheckConstraint("(order_id IS NOT NULL AND booking_id IS NULL) OR (order_id IS NULL AND booking_id IS NOT NULL)", name="ck_network_payment_intents_one_transaction"),
        sa.CheckConstraint("amount > 0", name="ck_network_payment_intents_positive_amount"),
    )
    for col in ("assessment_id", "buyer_business_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_payment_intents_{col}", "network_payment_intents", [col])

    op.create_table(
        "network_payment_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_intent_id", sa.String(36), sa.ForeignKey("network_payment_intents.id", ondelete="SET NULL"), nullable=True),
        sa.Column("provider", sa.String(24), nullable=False, server_default="stitch"),
        sa.Column("provider_event_id", sa.String(180), nullable=False),
        sa.Column("event_type", sa.String(120), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("signature_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("processing_status", sa.String(24), nullable=False, server_default="received"),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("provider", "provider_event_id", name="uq_network_payment_events_provider_event"),
    )
    op.create_index("ix_network_payment_events_payment_intent_id", "network_payment_events", ["payment_intent_id"])
    op.create_index("ix_network_payment_events_processing_status", "network_payment_events", ["processing_status"])

    op.create_table(
        "network_ledger_entries",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_intent_id", sa.String(36), sa.ForeignKey("network_payment_intents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("network_commission_assessments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("account_code", sa.String(40), nullable=False),
        sa.Column("entry_side", sa.String(6), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("reversal_of_entry_id", sa.String(36), sa.ForeignKey("network_ledger_entries.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_network_ledger_entries_idempotency_key"),
        sa.CheckConstraint("entry_side IN ('debit', 'credit')", name="ck_network_ledger_entries_side"),
        sa.CheckConstraint("amount > 0", name="ck_network_ledger_entries_positive_amount"),
    )
    op.create_index("ix_network_ledger_entries_payment_intent_id", "network_ledger_entries", ["payment_intent_id"])
    op.create_index("ix_network_ledger_entries_assessment_id", "network_ledger_entries", ["assessment_id"])
    op.create_index("ix_network_ledger_entries_business_id", "network_ledger_entries", ["business_id"])
    op.create_index("ix_network_ledger_entries_payment_account", "network_ledger_entries", ["payment_intent_id", "account_code"])

    op.create_table(
        "network_supplier_payouts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_intent_id", sa.String(36), sa.ForeignKey("network_payment_intents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("assessment_id", sa.String(36), sa.ForeignKey("network_commission_assessments.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("supplier_business_id", sa.String(36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider_payout_id", sa.String(180), nullable=True),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("beneficiary_reference", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="held"),
        sa.Column("initiated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_network_supplier_payouts_idempotency_key"),
        sa.UniqueConstraint("provider_payout_id", name="uq_network_supplier_payouts_provider_payout_id"),
        sa.CheckConstraint("amount > 0", name="ck_network_supplier_payouts_positive_amount"),
    )
    for col in ("payment_intent_id", "assessment_id", "supplier_business_id", "status"):
        op.create_index(f"ix_network_supplier_payouts_{col}", "network_supplier_payouts", [col])

    op.create_table(
        "network_refunds",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("payment_intent_id", sa.String(36), sa.ForeignKey("network_payment_intents.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("provider_refund_id", sa.String(180), nullable=True, unique=True),
        sa.Column("idempotency_key", sa.String(160), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(24), nullable=False, server_default="requested"),
        sa.Column("requested_by_user_id", sa.String(36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("idempotency_key", name="uq_network_refunds_idempotency_key"),
        sa.CheckConstraint("amount > 0", name="ck_network_refunds_positive_amount"),
    )
    op.create_index("ix_network_refunds_payment_intent_id", "network_refunds", ["payment_intent_id"])
    op.create_index("ix_network_refunds_status", "network_refunds", ["status"])


def downgrade() -> None:
    op.drop_table("network_refunds")
    op.drop_table("network_supplier_payouts")
    op.drop_table("network_ledger_entries")
    op.drop_table("network_payment_events")
    op.drop_table("network_payment_intents")
    op.drop_table("network_payment_merchants")
