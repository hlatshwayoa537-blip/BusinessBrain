"""Add platform EFT invoices, submissions, settlements and audit events.

This migration preserves historical PayFast tables and records. It creates a
separate ledger for the replacement EFT workflow.
"""
from alembic import op
import sqlalchemy as sa

revision = "0035_platform_eft_ledger"
down_revision = "0034_payfast_token_index"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "platform_billing_invoices",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("business_id", sa.String(length=36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("invoice_reference", sa.String(length=40), nullable=False),
        sa.Column("billing_period", sa.String(length=7), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="ZAR"),
        sa.Column("terminal_count", sa.Integer(), nullable=False),
        sa.Column("unit_price", sa.Numeric(10, 2), nullable=False),
        sa.Column("total_amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("referral_discount_applied", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="issued"),
        sa.Column("issued_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("invoice_reference", name="uq_platform_billing_invoice_reference"),
        sa.UniqueConstraint("business_id", "billing_period", name="uq_platform_billing_invoice_business_period"),
    )
    op.create_index("ix_platform_billing_invoices_business_id", "platform_billing_invoices", ["business_id"])
    op.create_index("ix_platform_billing_invoices_invoice_reference", "platform_billing_invoices", ["invoice_reference"])
    op.create_index("ix_platform_billing_invoices_status", "platform_billing_invoices", ["status"])

    op.create_table(
        "eft_payment_submissions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("platform_billing_invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("business_id", sa.String(length=36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submitted_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("customer_bank_reference", sa.String(length=100), nullable=False),
        sa.Column("proof_storage_key", sa.String(length=500), nullable=False),
        sa.Column("proof_filename", sa.String(length=255), nullable=False),
        sa.Column("proof_content_type", sa.String(length=100), nullable=False),
        sa.Column("proof_size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="submitted"),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("proof_storage_key", name="uq_eft_payment_submissions_proof_storage_key"),
    )
    op.create_index("ix_eft_payment_submissions_invoice_id", "eft_payment_submissions", ["invoice_id"])
    op.create_index("ix_eft_payment_submissions_business_id", "eft_payment_submissions", ["business_id"])
    op.create_index("ix_eft_payment_submissions_status", "eft_payment_submissions", ["status"])
    op.create_index(
        "uq_eft_payment_submissions_one_open_per_invoice",
        "eft_payment_submissions", ["invoice_id"], unique=True,
        postgresql_where=sa.text("status IN ('upload_pending', 'submitted')"),
        sqlite_where=sa.text("status IN ('upload_pending', 'submitted')"),
    )

    op.create_table(
        "eft_settlements",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("platform_billing_invoices.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("submission_id", sa.String(length=36), sa.ForeignKey("eft_payment_submissions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("business_id", sa.String(length=36), sa.ForeignKey("businesses.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("amount", sa.Numeric(14, 2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False, server_default="ZAR"),
        sa.Column("bank_deposit_reference", sa.String(length=100), nullable=False),
        sa.Column("cleared_on", sa.Date(), nullable=False),
        sa.Column("verified_by_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("invoice_id", name="uq_eft_settlement_invoice"),
        sa.UniqueConstraint("submission_id", name="uq_eft_settlements_submission_id"),
        sa.UniqueConstraint("bank_deposit_reference", name="uq_eft_settlement_bank_deposit_reference"),
    )
    op.create_index("ix_eft_settlements_invoice_id", "eft_settlements", ["invoice_id"])
    op.create_index("ix_eft_settlements_business_id", "eft_settlements", ["business_id"])

    op.create_table(
        "platform_billing_audit_events",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("business_id", sa.String(length=36), sa.ForeignKey("businesses.id", ondelete="SET NULL"), nullable=True),
        sa.Column("invoice_id", sa.String(length=36), sa.ForeignKey("platform_billing_invoices.id", ondelete="SET NULL"), nullable=True),
        sa.Column("submission_id", sa.String(length=36), sa.ForeignKey("eft_payment_submissions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("actor_user_id", sa.String(length=36), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("details_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_platform_billing_audit_events_business_id", "platform_billing_audit_events", ["business_id"])
    op.create_index("ix_platform_billing_audit_events_invoice_id", "platform_billing_audit_events", ["invoice_id"])
    op.create_index("ix_platform_billing_audit_events_submission_id", "platform_billing_audit_events", ["submission_id"])


def downgrade() -> None:
    op.drop_table("platform_billing_audit_events")
    op.drop_table("eft_settlements")
    op.drop_index("uq_eft_payment_submissions_one_open_per_invoice", table_name="eft_payment_submissions")
    op.drop_table("eft_payment_submissions")
    op.drop_table("platform_billing_invoices")
